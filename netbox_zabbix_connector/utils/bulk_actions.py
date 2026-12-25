from django.utils.translation import gettext_lazy as _
"""Validated bulk mutations. Each NetBox row is committed independently."""
import ipaddress
import re
from django.db import transaction
from django.http import QueryDict
from dcim.models import Device, Interface
from ipam.models import IPAddress
from netbox_zabbix_connector.models import ZabbixDeviceLink
from netbox_zabbix_connector.utils import ZabbixConnection
from netbox_zabbix_connector.utils.host_creation import agent_settings


def require(user, permission):
    if not user.has_perm(permission):
        raise ValueError('Missing permission: ' + permission)


def tag_dependent_hosts(main, changes):
    """Merge plugin tags while retaining the host's unrelated tags."""
    ids = list(main.dependent_hosts.filter(zabbixserver=main.zabbixserver).values_list('hostid', flat=True))
    dependent_tags = {'netbox_host_type': 'dependent_icmp', 'netbox_parent_hostid': str(main.hostid), 'netbox_device_id': str(main.device_id)}
    with ZabbixConnection(main.zabbixserver) as api:
        hosts = api.host.get(hostids=[main.hostid, *ids], output=['hostid'], selectTags='extend')
        for host in hosts:
            original = [{'tag': tag['tag'], 'value': tag.get('value', '')} for tag in host.get('tags', [])]
            if host['hostid'] == main.hostid:
                if not any(tag['tag'] == 'netbox_host_type' and tag['value'] == 'dependent_icmp' for tag in original):
                    continue
                desired = {'netbox_host_type': 'main', 'netbox_device_id': str(main.device_id)}
                remove = {'netbox_parent_hostid', *desired}
            else:
                desired = dependent_tags
                remove = set(desired)
            tags = [tag for tag in original if tag['tag'] not in remove] + [{'tag': key, 'value': value} for key, value in desired.items()]
            if sorted((tag['tag'], tag.get('value', '')) for tag in original) == sorted((tag['tag'], tag['value']) for tag in tags):
                continue
            changes.append((main.zabbixserver, host['hostid'], original))
            api.host.update(hostid=host['hostid'], tags=tags)
    return sum(host['hostid'] in ids for host in hosts)


def restore_dependent_tags(changes):
    for server, hostid, tags in reversed(changes):
        with ZabbixConnection(server) as api:
            api.host.update(hostid=hostid, tags=tags)


def create_dependent_icmp(user, main, selected, created, allowed_existing=()):
    """Create ICMP hosts for validated device interface/IP pairs."""
    if not selected:
        return set()
    require(user, 'netbox_zabbix_connector.add_zabbixdevicelink')
    available = {f'{interface.pk}:{ip.pk}': (interface, ip) for interface in main.device.interfaces.prefetch_related('ip_addresses').all() for ip in interface.ip_addresses.all()}
    selected = set(selected)
    if not selected.issubset(available):
        raise ValueError(_('Choose interface IPs belonging to this device.'))
    plans = []
    managed = set()
    for key in sorted(selected):
        interface, ip = available[key]
        count = sum(available[other][0].pk == interface.pk for other in selected)
        hostname = re.sub(r'[^A-Za-z0-9_.-]+', '-', (main.device.name or main.host) + '-' + interface.name).strip('-')
        if count > 1:
            hostname += '-' + re.sub(r'[^A-Za-z0-9]+', '-', str(ip.address.ip))
        if len(hostname) > 128:
            raise ValueError('The generated ICMP hostname is too long: ' + hostname)
        plans.append((hostname, interface, ip))
    if len({item[0] for item in plans}) != len(plans):
        raise ValueError(_('Selected interface names generate duplicate ICMP hostnames.'))
    with ZabbixConnection(main.zabbixserver) as api:
        parent = api.host.get(hostids=[main.hostid], output=['hostid'], selectHostGroups=['groupid'])
        if not parent or not parent[0].get('hostgroups'):
            raise ValueError(_('The main Zabbix host must exist and belong to a host group.'))
        template = next((item for item in api.template.get(output=['templateid', 'host', 'name']) if item.get('host') == 'ICMP Ping' or item.get('name') == 'ICMP Ping'), None)
        if not template:
            raise ValueError(_('The Zabbix server has no ICMP Ping template.'))
        remote = {item['host']: item for item in api.host.get(filter={'host': [item[0] for item in plans]}, output=['hostid', 'host', 'name'])}
        for hostname, unused_interface, unused_ip in plans:
            if hostname in remote and remote[hostname]['hostid'] == main.hostid:
                raise ValueError(_('The main host cannot also be a dependent ICMP host.'))
            if hostname in remote and remote[hostname]['hostid'] not in allowed_existing:
                raise ValueError('Zabbix host ' + hostname + ' already exists. Select it in the existing dependent hosts list.')
        for hostname, interface, ip in plans:
            if hostname in remote:
                hostid = remote[hostname]['hostid']
                display = remote[hostname].get('name') or hostname
            else:
                display = hostname
                result = api.host.create(host=hostname, name=display, groups=[{'groupid': group['groupid']} for group in parent[0]['hostgroups']], templates=[{'templateid': template['templateid']}], interfaces=[{'type': 1, 'main': 1, 'useip': 1, 'ip': str(ip.address.ip), 'dns': '', 'port': '10050'}], tags=[{'tag': 'netbox_device_id', 'value': str(main.device_id)}, {'tag': 'netbox_host_type', 'value': 'dependent_icmp'}, {'tag': 'netbox_parent_hostid', 'value': main.hostid}])
                hostid = result['hostids'][0]
                created.append(hostid)
            managed.add(hostid)
            child = main.dependent_hosts.filter(zabbixserver=main.zabbixserver, hostid=hostid).first()
            if not child:
                child = ZabbixDeviceLink(device=main.device, zabbixserver=main.zabbixserver, hostid=hostid, host=hostname, name=display, parent=main, is_icmp=True)
                child.full_clean()
                child.save()
    return managed


def link_hosts(user, device, server, hostid, dependent_ids=(), delete_removed=False, icmp_interfaces=(), template_ids=(), hostgroup_ids=()):
    from .template_groups import add_missing, add_host_groups
    old = ZabbixDeviceLink.objects.filter(device=device, parent__isnull=True).first()
    require(user, 'netbox_zabbix_connector.change_zabbixdevicelink' if old else 'netbox_zabbix_connector.add_zabbixdevicelink')
    ids = set(map(str, dependent_ids))
    if str(hostid) in ids:
        raise ValueError(_('The main host cannot also be a dependent host.'))
    with ZabbixConnection(server) as api:
        hosts = {host['hostid']: host for host in api.host.get(hostids=[str(hostid), *ids], output=['hostid', 'host', 'name'])}
    if str(hostid) not in hosts or not ids.issubset(hosts):
        raise ValueError(_('A selected host is missing or inaccessible. Refresh the parameters.'))
    old_server = old.zabbixserver if old else None
    allowed_existing = set(old.dependent_hosts.values_list('hostid', flat=True)) if old and old.zabbixserver_id == server.pk else set()
    created = []
    added_templates = []
    added_groups = []
    tag_changes = []
    try:
        with transaction.atomic():
            if old:
                old.snapshot()
                promoted = old.dependent_hosts.filter(zabbixserver=server, hostid=str(hostid))
                if promoted.exists():
                    require(user, 'netbox_zabbix_connector.delete_zabbixdevicelink')
                    promoted.delete()
            main = old or ZabbixDeviceLink(device=device)
            main.zabbixserver = server
            main.hostid = str(hostid)
            main.host = hosts[str(hostid)]['host']
            main.name = hosts[str(hostid)].get('name', '')
            main.full_clean()
            main.save()
            for child_id in ids:
                child = main.dependent_hosts.filter(zabbixserver=server, hostid=child_id).first() or ZabbixDeviceLink(device=device, parent=main, zabbixserver=server, hostid=child_id, is_icmp=True)
                if child.pk:
                    child.snapshot()
                else:
                    require(user, 'netbox_zabbix_connector.add_zabbixdevicelink')
                child.host = hosts[child_id]['host']
                child.name = hosts[child_id].get('name', '')
                child.full_clean()
                child.save()
            managed = create_dependent_icmp(user, main, icmp_interfaces, created, allowed_existing)
            removed = list(main.dependent_hosts.exclude(zabbixserver=server, hostid__in=ids | managed))
            if removed:
                require(user, 'netbox_zabbix_connector.delete_zabbixdevicelink')
                main.dependent_hosts.filter(pk__in=[child.pk for child in removed]).delete()
            tag_dependent_hosts(main, tag_changes)
            if hostgroup_ids or template_ids:
                with ZabbixConnection(server) as api:
                    added_groups = add_host_groups(api, hostid, hostgroup_ids)
                    added_templates = add_missing(api, hostid, template_ids)
            if delete_removed and removed:
                retained = set(main.dependent_hosts.filter(zabbixserver=old_server).values_list('hostid', flat=True))
                removed_ids = [child.hostid for child in removed if child.hostid not in retained and not (old_server.pk == server.pk and child.hostid == str(hostid))]
                if removed_ids:
                    with ZabbixConnection(old_server) as api:
                        remote = api.host.get(hostids=removed_ids, output=['hostid'])
                        if remote:
                            api.host.delete(*(host['hostid'] for host in remote))
    except Exception as exc:
        rollback_errors = []
        if added_groups:
            try:
                with ZabbixConnection(server) as api:
                    api.host.massremove(hostids=[str(hostid)], groupids=added_groups)
            except Exception:
                rollback_errors.append('Unable to undo newly added host groups.')
        if added_templates:
            try:
                with ZabbixConnection(server) as api:
                    api.host.massremove(hostids=[str(hostid)], templateids=added_templates)
            except Exception:
                rollback_errors.append('Unable to unlink newly added templates.')
        try:
            restore_dependent_tags(tag_changes)
        except Exception:
            rollback_errors.append('Unable to restore dependent host tags.')
        if created:
            try:
                with ZabbixConnection(server) as api:
                    api.host.delete(*created)
            except Exception:
                rollback_errors.append('Unable to remove new ICMP hosts: ' + ', '.join(created))
        if rollback_errors:
            raise ValueError(' '.join(rollback_errors)) from exc
        raise
    return main


def create_host(user, device, server, data):
    require(user, 'netbox_zabbix_connector.add_zabbixdevicelink')
    old = ZabbixDeviceLink.objects.filter(device=device, parent__isnull=True).first()
    if old:
        require(user, 'netbox_zabbix_connector.change_zabbixdevicelink')
        if old.zabbixserver_id != server.pk and old.dependent_hosts.exists():
            require(user, 'netbox_zabbix_connector.delete_zabbixdevicelink')
    params = QueryDict('', mutable=True)
    for key, value in data.items():
        if isinstance(value, (list, tuple)):
            params.setlist(key, [str(item) for item in value])
        elif value is not None:
            params[key] = str(value) if not isinstance(value, bool) else ('on' if value else '')
    interfaces, options = agent_settings(params)
    created = []
    tag_changes = []
    try:
        with ZabbixConnection(server) as api:
            ping_template = None
            if data.get('icmp_interfaces'):
                ping_template = next((item for item in api.template.get(output=['templateid', 'host', 'name']) if item.get('host') == 'ICMP Ping' or item.get('name') == 'ICMP Ping'), None)
                if not ping_template:
                    raise ValueError(_('The server has no ICMP Ping template.'))
            template_ids = list(dict.fromkeys(data.get('templates', [])))
            result = api.host.create(host=data['host'], name=data.get('name') or device.name, groups=[{'groupid': value} for value in data['hostgroups']], templates=[{'templateid': value} for value in template_ids], interfaces=interfaces, inventory_mode=0, inventory={'serialno_a': device.serial or ''}, tags=[{'tag': 'netbox_device_id', 'value': str(device.pk)}], **options)
            created.extend(result['hostids'])
            with transaction.atomic():
                if old:
                    old.snapshot()
                    if old.zabbixserver_id != server.pk:
                        old.dependent_hosts.all().delete()
                main = old or ZabbixDeviceLink(device=device)
                main.zabbixserver = server
                main.hostid = created[0]
                main.host = data['host']
                main.name = data.get('name') or device.name
                main.full_clean()
                main.save()
                for selected in data.get('icmp_interfaces', []):
                    interface_id, ip_id = selected.split(':')
                    interface = device.interfaces.get(pk=interface_id)
                    ip = interface.ip_addresses.get(pk=ip_id)
                    hostname = re.sub(r'[^A-Za-z0-9_.-]+', '-', data['host'] + '-' + interface.name)
                    result = api.host.create(host=hostname, groups=[{'groupid': value} for value in data['hostgroups']], templates=[{'templateid': ping_template['templateid']}], interfaces=[{'type': 1, 'main': 1, 'useip': 1, 'ip': str(ip.address.ip), 'dns': '', 'port': '10050'}], tags=[{'tag': 'netbox_host_type', 'value': 'dependent_icmp'}, {'tag': 'netbox_parent_hostid', 'value': created[0]}, {'tag': 'netbox_device_id', 'value': str(device.pk)}])
                    created.extend(result['hostids'])
                    child = ZabbixDeviceLink(device=device, zabbixserver=server, hostid=result['hostids'][0], host=hostname, parent=main, is_icmp=True)
                    child.full_clean()
                    child.save()
                tag_dependent_hosts(main, tag_changes)
        return main
    except Exception as exc:
        rollback_errors = []
        try:
            restore_dependent_tags(tag_changes)
        except Exception:
            rollback_errors.append('Unable to restore dependent host tags.')
        if created:
            try:
                with ZabbixConnection(server) as api:
                    api.host.delete(*created)
            except Exception:
                rollback_errors.append('Unable to remove new Zabbix hosts: ' + ', '.join(created))
        if rollback_errors:
            raise ValueError(' '.join(rollback_errors)) from exc
        raise


def import_host(user, server, host, data, targets):
    require(user, 'netbox_zabbix_connector.add_zabbixdevicelink')
    tag_changes = []
    try:
        with transaction.atomic():
            if data['mode'] == 'create':
                require(user, 'dcim.add_device')
                device = Device(name=data['name'], site=data['site'], role=data['role'], device_type=data['device_type'], status=data['status'], serial=data.get('serial', ''), description=data.get('description', ''), platform=data.get('platform'))
                device.full_clean()
                device.save()
                device.snapshot()
                addresses = list(dict.fromkeys(interface['ip'] for interface in host.get('interfaces', []) if interface.get('ip')))
                for number, address in enumerate(addresses):
                    parsed = ipaddress.ip_address(address)
                    if parsed.is_unspecified:
                        continue
                    require(user, 'dcim.add_interface')
                    require(user, 'ipam.add_ipaddress')
                    interface = Interface(device=device, name='eth' + str(number), type='virtual')
                    interface.full_clean()
                    interface.save()
                    prefix = str(parsed) + ('/32' if parsed.version == 4 else '/128')
                    existing = IPAddress.objects.select_for_update().filter(address__net_host=str(parsed), vrf__isnull=True).first()
                    if existing and existing.assigned_object_id:
                        raise ValueError('IP ' + address + ' is already assigned. Link to the existing device or correct the IP first.')
                    ip = existing or IPAddress(address=prefix, status='active')
                    if existing:
                        require(user, 'ipam.change_ipaddress')
                        ip.snapshot()
                    ip.assigned_object = interface
                    ip.full_clean()
                    ip.save()
                    if parsed.version == 4 and not device.primary_ip4_id:
                        device.primary_ip4 = ip
                    elif parsed.version == 6 and not device.primary_ip6_id:
                        device.primary_ip6 = ip
                device.full_clean()
                device.save()
            else:
                target = data['target']
                if target.startswith('host:'):
                    device = targets.get(target.split(':', 1)[1])
                    if not device:
                        raise ValueError(_('The selected parent host must be successfully imported earlier in this batch.'))
                else:
                    device = data['_device_queryset'].get(pk=target.split(':', 1)[1])
            if data['mode'] == 'link' and data.get('_matched_site_id'):
                from .site_matching import should_move
                device = Device.objects.restrict(user, 'view').select_for_update().get(pk=device.pk)
                matched = data['_matched_site_id']
                if should_move(data['mode'], device.site_id, data.get('_default_site_id'), matched):
                    require(user, 'dcim.change_device')
                    editable = Device.objects.restrict(user, 'change')
                    if not editable.filter(pk=device.pk).exists():
                        raise ValueError(_('You cannot change the site of this device.'))
                    device.snapshot()
                    device.site_id = matched
                    device.full_clean()
                    device.save()
                    if not editable.filter(pk=device.pk).exists():
                        raise ValueError(_('You cannot change the site of this device.'))
            if data['mode'] == 'dependent':
                main = ZabbixDeviceLink.objects.filter(device=device, zabbixserver=server, parent__isnull=True).first()
                if not main:
                    raise ValueError(_('The target device needs a main host link on this server first.'))
                existing = ZabbixDeviceLink.objects.filter(zabbixserver=server, hostid=host['hostid']).first()
                if existing and (existing.device_id != device.pk or existing.parent_id != main.pk):
                    raise ValueError(_('This Zabbix host is already linked elsewhere.'))
                if not existing:
                    child = ZabbixDeviceLink(device=device, zabbixserver=server, hostid=host['hostid'], host=host['host'], name=host.get('name', ''), parent=main, is_icmp=True)
                    child.full_clean()
                    child.save()
                tag_dependent_hosts(main, tag_changes)
            else:
                current = ZabbixDeviceLink.objects.filter(device=device, parent__isnull=True).first()
                children = list(current.dependent_hosts.filter(zabbixserver=server).values_list('hostid', flat=True)) if current else []
                link_hosts(user, device, server, host['hostid'], children)
    except Exception:
        restore_dependent_tags(tag_changes)
        raise
    return device

"""Opt-in reconciliation of dependent ICMP hosts, scoped to one Zabbix server."""
from collections import defaultdict
from ipaddress import ip_address
import re

from .topology import router_protocol


def assignments(settings, server_id):
    prefix = f'{server_id}:'
    return {key: [{field: value[len(prefix):]} for value in values if value.startswith(prefix)]
            for key, field, values in [('groups', 'groupid', settings.icmp_groups),
                                       ('templates', 'templateid', settings.icmp_templates)]}


def manual_assignments(server):
    """Manual creation uses saved selections independently of the scheduler."""
    from django.utils.translation import gettext
    from netbox_zabbix_connector.models import ZabbixInventorySyncSettings

    config = assignments(ZabbixInventorySyncSettings.load(), server.pk)
    if not all(config.values()):
        raise ValueError(gettext(
            'Select dependent ICMP host groups and templates for %(server)s in Inventory Sync Settings.'
        ) % {'server': server.name})
    return config


def targets(main, selected, router_types, native, log):
    result = {}
    for port in main.device.interfaces.prefetch_related('ip_addresses'):
        observed = router_types.get(port.name)
        source = (observed or native.get(port.pk) or port.name).lower()
        protocol = router_protocol(source) or next((k for k in ('sstp','eoip','vxlan') if source.startswith(k)), None)
        if 'nb:' + port.type not in selected and protocol not in selected:
            continue
        ips = {str(obj.address.ip) for obj in port.ip_addresses.all()}
        base = re.sub('[^A-Za-z0-9_.-]+', '-', f'{main.device.name or main.host}-{port.name}').strip('-')
        for ip in sorted(ips):
            suffix = '-' + re.sub('[^A-Za-z0-9]+', '-', ip) if len(ips) > 1 else ''
            if ip in result:
                log.warning('ICMP %s assigned to multiple selected interfaces, skipping', ip)
                result[ip] = None
            else:
                result[ip] = base[:128-len(suffix)] + suffix
    return {ip: name for ip, name in result.items() if name}


def lookup(api, ips):
    matches = defaultdict(set)
    if ips:
        for row in api.hostinterface.get(filter={'ip': list(ips)}, output=['ip','hostid','useip']):
            if str(row['useip']) == '1':
                matches[str(ip_address(row['ip']))].add(str(row['hostid']))
    return matches


def reconcile(api, main, config, plans, existing, update, attach, log, lock):
    counts = dict(icmp_created=0, icmp_linked=0, icmp_updated=0, icmp_errors=0)
    matches = lookup(api, plans)
    ids = (set(existing) if update else set()).union(*matches.values())
    ids.discard(str(main.hostid))
    hosts = {str(h['hostid']): h for h in api.host.get(
        hostids=sorted(ids), output=['hostid','host','name'], selectTags=['tag','value'],
        selectHostGroups=['groupid'], selectParentTemplates=['templateid'])} if ids else {}
    markers = {'netbox_host_type': 'dependent_icmp', 'netbox_parent_hostid': str(main.hostid),
               'netbox_device_id': str(main.device_id)}
    tags = [dict(tag=k, value=v) for k,v in markers.items()]
    linked = set(existing)
    matched = set()
    for ip, name in plans.items():
        try:
            hits = matches[ip]
            if not hits:
                # A different device job can encounter this address in another VRF.
                with lock(f'netbox-zabbix-icmp:{main.zabbixserver_id}:{ip}') as acquired:
                    if not acquired or lookup(api, [ip]).get(ip):
                        log.warning('ICMP %s is being processed or appeared during lookup, deferring to next sync', ip)
                        continue
                    result = api.host.create(host=name, name=name, tags=tags, interfaces=[
                        dict(type=1, main=1, useip=1, ip=ip, dns='', port='10050')], **config)
                    key = str(result['hostids'][0])
                    counts['icmp_created'] += 1
                    attach(key, name, name)
                    counts['icmp_linked'] += 1
                    log.info('Created dependent ICMP host %s for %s', name, ip)
                continue
            if len(hits) != 1 or str(main.hostid) in hits:
                log.warning('ICMP %s matches the main host or multiple hosts, skipping', ip)
                continue
            key = next(iter(hits))
            matched.add(key)
            if key in linked:
                continue
            host = hosts[key]
            if any(t['tag'] in markers and t['value'] != markers[t['tag']] for t in host['tags']):
                log.warning('ICMP %s has conflicting ownership tags, skipping host %s', ip, key)
                continue
            attach(key, host['host'], host.get('name') or '')
            linked.add(key)
            counts['icmp_linked'] += 1
            log.info('Linked dependent ICMP host %s for %s', key, ip)
        except Exception as exc:
            counts['icmp_errors'] += 1
            log.error('ICMP discovery failed for %s (%s): %s', ip, name, exc)
    # Retry missing ownership tags after a previous API failure. Never change
    # groups or templates unless the independent update option is enabled.
    for key in sorted(linked if update else linked.intersection(matched)):
        try:
            host = hosts.get(key)
            if not host:
                log.warning('Dependent ICMP host %s missing or inaccessible', key)
                continue
            changes = {}
            if any(t['tag'] in markers and t['value'] != markers[t['tag']] for t in host['tags']):
                log.warning('Conflicting owner for dependent host %s, skipping', key)
                continue
            if not all(t in host['tags'] for t in tags):
                changes['tags'] = [t for t in host['tags'] if t['tag'] not in markers] + tags
            if update:
                for field, remote, attr in [('groups','hostgroups','groupid'),('templates','parentTemplates','templateid')]:
                    if {str(x[attr]) for x in host[remote]} != {x[attr] for x in config[field]}:
                        changes[field] = config[field]
            if changes:
                api.host.update(hostid=key, **changes)
                counts['icmp_updated'] += 1
                log.info('Updated ICMP host %s fields %s', key, sorted(changes))
        except Exception as exc:
            counts['icmp_errors'] += 1
            log.error('Dependent ICMP host %s update failed: %s', key, exc)
    return counts


def sync_icmp(main, settings, router_types, log):
    from django.contrib.contenttypes.models import ContentType
    from django.db import transaction
    from dcim.models import Interface
    from vpn.models import TunnelTermination
    from netbox_zabbix_connector.models import ZabbixDeviceLink
    from .inventory_lock import advisory_lock
    from .zabbixconnection import ZabbixConnection

    config = assignments(settings, main.zabbixserver_id)
    if not all(config.values()):
        log.debug('No ICMP policy for server %s', main.zabbixserver_id)
        return {}
    native = dict(TunnelTermination.objects.filter(
        termination_type=ContentType.objects.get_for_model(Interface),
        termination_id__in=main.device.interfaces.values('pk')).values_list('termination_id','tunnel__encapsulation'))
    plans = targets(main, settings.icmp_types, router_types, native, log)
    existing = set(main.dependent_hosts.filter(zabbixserver=main.zabbixserver, is_icmp=True).values_list('hostid', flat=True))

    @transaction.atomic
    def attach(key, host, name):
        ZabbixDeviceLink.objects.select_for_update().get(pk=main.pk, hostid=main.hostid,
            device_id=main.device_id, zabbixserver=main.zabbixserver, parent__isnull=True)
        child = ZabbixDeviceLink(device=main.device, parent=main, zabbixserver=main.zabbixserver,
                                 is_icmp=True, hostid=key, host=host, name=name)
        child.full_clean()
        child.save()

    if not plans and not (existing and settings.sync_existing_icmp):
        return {}
    with ZabbixConnection(main.zabbixserver) as api:
        return reconcile(api, main, config, plans, existing, settings.sync_existing_icmp, attach, log, advisory_lock)

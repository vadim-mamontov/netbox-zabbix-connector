"""Live sample-server smoke check. Creates and removes only uniquely named fixtures."""
import json
import uuid
from django.contrib.auth import get_user_model
from django.core import signing
from django.contrib.contenttypes.models import ContentType
from django.test import Client
from django.test.utils import setup_test_environment
from dcim.models import Device, Site, DeviceRole, DeviceType, Interface
from ipam.models import IPAddress
from netbox_zabbix_connector.models import ZabbixServer, ZabbixDeviceLink
from netbox_zabbix_connector.utils import ZabbixConnection
from netbox_zabbix_connector.utils.bulk_matching import probable_hosts, probable_device

setup_test_environment()
prefix = 'bulk-check-' + uuid.uuid4().hex[:8]
server = ZabbixServer.objects.first()
client = Client()
client.force_login(get_user_model().objects.get(username='admin'))
to_url = '/plugins/netbox-zabbix-connector/sync-to-zabbix/'
from_url = '/plugins/netbox-zabbix-connector/sync-from-zabbix/'
devices = []
ips = []
remote_ids = []


def values(form):
    result = {}
    for name in form.fields:
        value = form[name].value()
        if getattr(form.fields[name].widget, 'allow_multiple_selected', False) and not value:
            result[form.add_prefix(name)] = []
            continue
        if value is True:
            value = 'on'
        if value is False or value is None:
            value = ''
        result[form.add_prefix(name)] = [str(item) for item in value] if isinstance(value, (list, tuple)) else [str(value)]
    return result


def select(url, ids=None, query='', all_rows=False):
    response = client.post(url + ('?' + query if query else ''), {'server': server.pk, 'selected_json': json.dumps(ids or []), **({'select_all_filtered': '1'} if all_rows else {})})
    assert response.status_code == 200, response.status_code
    assert response.context and 'rows' in response.context, response.content.decode()[-3000:]
    return response


def apply(url, response, selected=None, changes=None):
    rows = response.context['rows']
    payload = {}
    for row in rows:
        if row.get('form'):
            payload.update(values(row['form']))
    payload.update(changes or {})
    data = {'stage': 'apply', 'selection_token': response.context['selection_token'], 'selected_json': json.dumps(selected if selected is not None else [row['id'] for row in rows]), 'rows_json': json.dumps(payload)}
    response = client.post(url, data)
    assert response.status_code == 200, response.status_code
    return response, data


def check_results(response):
    errors = [(row['label'], row['error'], str(row.get('form').errors) if row.get('form') else '') for row in response.context['rows'] if row['checked'] or row['error']]
    assert not errors, errors


with ZabbixConnection(server) as api:
    try:
        site, role, dtype = Site.objects.first(), DeviceRole.objects.first(), DeviceType.objects.first()
        assert site and role and dtype, 'Sample requires a site, role and device type'
        for suffix, address in [('match', '192.0.2.221'), ('new', '192.0.2.222')]:
            assert not IPAddress.objects.filter(address=address + '/32').exists(), 'Fixture IP already exists'
            device = Device(name=prefix + '-' + suffix, site=site, role=role, device_type=dtype, status='active', serial=prefix + '-' + suffix)
            device.full_clean(); device.save(); devices.append(device.pk)
            interface = Interface(device=device, name='eth0', type='virtual'); interface.full_clean(); interface.save()
            ip = IPAddress(address=address + '/32', assigned_object=interface, status='active'); ip.full_clean(); ip.save(); ips.append(ip.pk)
            device.primary_ip4 = ip; device.save()
        match = Device.objects.get(pk=devices[0])
        ping = next(template for template in api.template.get(output=['templateid', 'host']) if template['host'] == 'ICMP Ping')
        for name, address, dependent in [(match.name, '192.0.2.221', False), (match.name + '-eth0', '192.0.2.221', True), (prefix + '-incoming', '198.51.100.221', False), (prefix + '-incoming-eth0', '198.51.100.222', True)]:
            assert not IPAddress.objects.filter(address=address + '/32').exists() or address.startswith('192.'), 'Fixture IP already exists'
            result = api.host.create(host=name, groups=[{'groupid': '2'}], interfaces=[{'type': 1, 'main': 1, 'useip': 1, 'ip': address, 'dns': '', 'port': '10050'}], inventory_mode=0, inventory={'serialno_a': match.serial if name == match.name else ''}, templates=[{'templateid': ping['templateid']}] if dependent else [], tags=[{'tag': 'netbox_host_type', 'value': 'dependent_icmp'}, {'tag': 'sample_owner', 'value': 'preserve-me'}] if dependent else [])
            remote_ids.extend(result['hostids'])
        response = client.get(to_url, {'q': prefix, 'server': server.pk})
        assert response.status_code == 200 and len(response.context['items']) == 2
        all_response = select(to_url, query='q=' + prefix, all_rows=True)
        assert len(all_response.context['rows']) == 2
        state = signing.loads(all_response.context['selection_token'], salt='netbox-zabbix-connector.bulk')
        assert set(state['ids']) == set(map(str, devices))
        print('FILTERED_SELECTION_AND_CHECK_ALL OK')
        unchecked, _ = apply(to_url, all_response, selected=[str(devices[0])], changes={'row-' + str(devices[1]) + '-hostgroups': []})
        check_results(unchecked)
        assert not ZabbixDeviceLink.objects.filter(device_id=devices[1]).exists()
        print('UNCHECKED_INVALID_ROW_NOT_APPLIED OK')
        failed, _ = apply(to_url, all_response, selected=[str(devices[1])], changes={'row-' + str(devices[1]) + '-hostgroups': []})
        assert any(row['error'] and row['form'].errors for row in failed.context['rows'] if row['id'] == str(devices[1]))
        assert not ZabbixDeviceLink.objects.filter(device_id=devices[1]).exists()
        print('ROW_VALIDATION_ISOLATION OK')

        response = select(to_url, [str(devices[0])], 'q=' + prefix)
        row = response.context['rows'][0]
        assert row['form'].initial['mode'] == 'link'
        assert row['form'].initial['hostid'] == remote_ids[0]
        assert remote_ids[1] in row['form'].initial['dependent_hostids']
        result, repeat_data = apply(to_url, response)
        check_results(result)
        assert ZabbixDeviceLink.objects.filter(device_id=devices[0]).count() == 2
        repeated = client.post(to_url, repeat_data)
        assert repeated.status_code == 200 and ZabbixDeviceLink.objects.filter(device_id=devices[0]).count() == 2
        tags = {tag['tag']: tag['value'] for tag in api.host.get(hostids=[remote_ids[1]], selectTags='extend')[0]['tags']}
        assert tags['netbox_host_type'] == 'dependent_icmp' and tags['netbox_parent_hostid'] == remote_ids[0] and tags['sample_owner'] == 'preserve-me'
        print('TO_LINK_DEPENDENTS_AND_REPEAT_RECEIPT OK')
        lean = select(to_url, [str(devices[0])], 'q=' + prefix)
        lean_data = {'row-' + str(devices[0]) + '-mode': ['link'], 'row-' + str(devices[0]) + '-hostid': [remote_ids[0]], 'row-' + str(devices[0]) + '-dependent_hostids': [remote_ids[1]]}
        lean_result = client.post(to_url, {'stage': 'apply', 'selection_token': lean.context['selection_token'], 'selected_json': json.dumps([str(devices[0])]), 'rows_json': json.dumps(lean_data)})
        assert lean_result.status_code == 200
        check_results(lean_result)
        print('LEAN_BATCH_PAYLOAD OK')
        extra_keys = []
        for number, address in [(1, '192.0.2.223'), (2, '192.0.2.224')]:
            assert not IPAddress.objects.filter(address__net_host=address).exists()
            interface = Interface(device=match, name='eth' + str(number), type='virtual'); interface.full_clean(); interface.save()
            ip = IPAddress(address=address + '/32', status='active', assigned_object=interface); ip.full_clean(); ip.save(); ips.append(ip.pk)
            extra_keys.append(str(interface.pk) + ':' + str(ip.pk))
        edit_url = '/plugins/netbox-zabbix-connector/device/' + str(match.pk) + '/link/'
        edit_data = {'action': 'modify', 'server': server.pk, 'hostid': remote_ids[0], 'dependent_hostids': [remote_ids[1]], 'create_link_icmp': '1', 'link_icmp_interfaces': [extra_keys[0]]}
        edited = client.post(edit_url, edit_data)
        assert edited.status_code == 302
        parent = ZabbixDeviceLink.objects.get(device=match, parent__isnull=True)
        added = parent.dependent_hosts.get(host=match.name + '-eth1'); remote_ids.append(added.hostid)
        assert parent.hostid == remote_ids[0]
        details = api.host.get(hostids=[added.hostid], selectInterfaces='extend', selectHostGroups=['groupid'], selectParentTemplates=['templateid'])[0]
        assert details['interfaces'][0]['ip'] == '192.0.2.223'
        assert any(item['templateid'] == ping['templateid'] for item in details['parentTemplates'])
        assert any(item['groupid'] == '2' for item in details['hostgroups'])
        previous_child_pk = added.pk
        repeated = client.post(edit_url, edit_data)
        assert repeated.status_code == 302 and parent.dependent_hosts.get(hostid=added.hostid).pk == previous_child_pk
        assert parent.dependent_hosts.count() == 2
        print('EDIT_CREATES_ICMP_AND_REPEAT_PRESERVES_LINK OK')
        rejected = client.post(edit_url, {**edit_data, 'link_icmp_interfaces': ['999999999:999999999']})
        assert rejected.status_code == 302 and parent.dependent_hosts.count() == 2
        print('EDIT_INVALID_INTERFACE_ROLLBACK OK')
        response = select(to_url, [str(match.pk)], 'q=' + prefix)
        bulk_form = response.context['rows'][0]['form']
        bulk_added, _ = apply(to_url, response, changes={bulk_form.add_prefix('icmp_interfaces'): [extra_keys[1]]})
        check_results(bulk_added)
        added_bulk = parent.dependent_hosts.get(host=match.name + '-eth2'); remote_ids.append(added_bulk.hostid)
        assert parent.dependent_hosts.count() == 3
        print('BULK_LINK_CREATES_ICMP OK')

        response = select(to_url, [str(devices[1])], 'q=' + prefix)
        row = response.context['rows'][0]; form = row['form']
        assert form.initial['mode'] == 'create'
        changes = {form.add_prefix('interface_type'): ['2'], form.add_prefix('templates'): [], form.add_prefix('snmp_community'): ['sample-community'], form.add_prefix('icmp_interfaces'): [form.fields['icmp_interfaces'].choices[0][0]]}
        result, _ = apply(to_url, response, changes=changes)
        check_results(result)
        created = list(ZabbixDeviceLink.objects.filter(device_id=devices[1]).values_list('hostid', flat=True)); remote_ids.extend(created)
        assert len(created) == 2
        main = ZabbixDeviceLink.objects.get(device_id=devices[1], parent__isnull=True)
        remote = api.host.get(hostids=[main.hostid], selectInterfaces='extend')[0]
        assert remote['interfaces'][0]['type'] == '2'
        assert remote['interfaces'][0]['details']['community'] == 'sample-community'
        print('TO_CREATE_SNMP_AND_ICMP OK')
        previous_main = main.hostid
        response = select(to_url, [str(devices[1])], 'q=' + prefix)
        replacement_form = response.context['rows'][0]['form']
        replaced, _ = apply(to_url, response, changes={replacement_form.add_prefix('mode'): ['create'], replacement_form.add_prefix('host'): [prefix + '-replacement'], replacement_form.add_prefix('name'): [prefix + '-replacement'], replacement_form.add_prefix('templates'): []})
        check_results(replaced)
        main.refresh_from_db(); remote_ids.append(main.hostid)
        assert main.hostid != previous_main and api.host.get(hostids=[previous_main], output=['hostid'])
        assert main.dependent_hosts.count() == 1
        child = main.dependent_hosts.first()
        tags = {tag['tag']: tag['value'] for tag in api.host.get(hostids=[child.hostid], selectTags='extend')[0]['tags']}
        assert tags['netbox_parent_hostid'] == main.hostid
        print('TO_CREATE_REPLACEMENT_PRESERVES_DEPENDENTS OK')

        spare = IPAddress(address='198.51.100.221/24', status='active'); spare.full_clean(); spare.save(); ips.append(spare.pk)
        response = select(from_url, remote_ids[2:4], 'q=' + prefix + '-incoming')
        rows = response.context['rows']
        assert len(rows) == 2
        assert any(row['form'].initial['mode'] == 'create' for row in rows)
        assert any(row['form'].initial['mode'] == 'dependent' for row in rows)
        result, _ = apply(from_url, response)
        check_results(result)
        imported = ZabbixDeviceLink.objects.get(zabbixserver=server, hostid=remote_ids[2])
        devices.append(imported.device_id)
        ips.extend(IPAddress.objects.filter(assigned_object_type=ContentType.objects.get_for_model(Interface), assigned_object_id__in=Interface.objects.filter(device_id=imported.device_id).values('pk')).values_list('pk', flat=True))
        assert imported.device.primary_ip4_id == spare.pk
        assert ZabbixDeviceLink.objects.get(zabbixserver=server, hostid=remote_ids[3]).parent_id == imported.pk
        tags = {tag['tag']: tag['value'] for tag in api.host.get(hostids=[remote_ids[3]], selectTags='extend')[0]['tags']}
        assert tags['netbox_host_type'] == 'dependent_icmp' and tags['netbox_parent_hostid'] == remote_ids[2] and tags['sample_owner'] == 'preserve-me'
        print('FROM_CREATE_DEVICE_IP_AND_DEPENDENT OK')
        print('DEPENDENT_TAGS_PRESERVE_UNRELATED_TAGS OK')
        response = select(from_url, [remote_ids[0]], 'q=' + prefix)
        conflict_form = response.context['rows'][0]['form']
        rejected, _ = apply(from_url, response, changes={conflict_form.add_prefix('mode'): ['create'], conflict_form.add_prefix('name'): [prefix + '-conflict']})
        assert rejected.context['rows'][0]['error']
        assert not Device.objects.filter(name=prefix + '-conflict').exists()
        print('ASSIGNED_IP_CONFLICT_ROLLBACK OK')
        response = select(from_url, [remote_ids[0]], 'q=' + prefix)
        row = response.context['rows'][0]
        assert row['form'].initial['target'] == 'device:' + str(devices[0])
        result, _ = apply(from_url, response); check_results(result)
        print('FROM_LINK_EXISTING OK')
        tampered = client.post(to_url, {'stage': 'apply', 'selection_token': response.context['selection_token'], 'selected_json': json.dumps([str(devices[0])])})
        assert tampered.status_code == 403
        print('SIGNED_SELECTION_DIRECTION_PROTECTION OK')
        parent.refresh_from_db()
        children = list(parent.dependent_hosts.exclude(hostid=added_bulk.hostid).values_list('hostid', flat=True))
        promoted = client.post(edit_url, {'action': 'modify', 'server': server.pk, 'hostid': added_bulk.hostid, 'dependent_hostids': children})
        assert promoted.status_code == 302
        parent.refresh_from_db(); assert parent.hostid == added_bulk.hostid
        tags = {tag['tag']: tag['value'] for tag in api.host.get(hostids=[parent.hostid], selectTags='extend')[0]['tags']}
        assert tags['netbox_host_type'] == 'main' and 'netbox_parent_hostid' not in tags
        print('PROMOTED_MAIN_NOT_TAGGED_DEPENDENT OK')

        page = client.get('/dcim/devices/' + str(devices[0]) + '/zabbix/')
        assert page.status_code == 200 and b'Zabbix Connector' in page.content and b'Zabbix Stats' in page.content
        print('RENAMED_TABS OK')
    finally:
        fixture_devices = Device.objects.filter(name__startswith=prefix)
        ips.extend(IPAddress.objects.filter(assigned_object_type=ContentType.objects.get_for_model(Interface), assigned_object_id__in=Interface.objects.filter(device__in=fixture_devices).values('pk')).values_list('pk', flat=True))
        ZabbixDeviceLink.objects.filter(device__in=fixture_devices).delete()
        IPAddress.objects.filter(pk__in=ips).delete()
        fixture_devices.delete()
        # Include hosts whose creation succeeded before an assertion failed.
        remaining = api.host.get(search={'host': prefix}, output=['hostid'])
        if remaining:
            api.host.delete(*(host['hostid'] for host in remaining))
        print('FIXTURE_CLEANUP OK')

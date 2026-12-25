"""Shared discovery and conservative matching for both bulk sync directions."""
import ipaddress
import re
import json
from netbox_zabbix_connector.utils import ZabbixConnection


def normalize(value):
    return re.sub(r'[^a-z0-9]+', '-', str(value or '').lower()).strip('-')


def host_addresses(host):
    if '_bulk_addresses' in host:
        return host['_bulk_addresses']
    addresses = set()
    for interface in host.get('interfaces', []):
        try:
            addresses.add(str(ipaddress.ip_address(interface.get('ip', ''))))
        except ValueError:
            pass
    host['_bulk_addresses'] = addresses
    return addresses


def device_addresses(device):
    if not hasattr(device, '_bulk_addresses'):
        device._bulk_addresses = {str(ip.address.ip) for interface in device.interfaces.all() for ip in interface.ip_addresses.all()}
    return device._bulk_addresses


def is_icmp(host):
    tags = {tag['tag']: tag.get('value', '') for tag in host.get('tags', [])}
    templates = host.get('parentTemplates', [])
    return tags.get('netbox_host_type') == 'dependent_icmp' or bool(templates and all('icmp' in (t.get('name') or t.get('host', '')).lower() for t in templates)) or bool(host.get('_ping_only'))


def polling_type(host):
    labels=host.get('_polling_types') or []
    if labels:
        return ', '.join(labels)
    if is_icmp(host):
        return 'ICMP'
    names={'1':'Agent','2':'SNMP','3':'IPMI','4':'JMX'}
    labels=sorted({names[str(i['type'])] for i in host.get('interfaces',[]) if str(i.get('type')) in names})
    return ', '.join(labels) if labels else 'Unknown'


def discover(server):
    with ZabbixConnection(server) as api:
        hosts = api.host.get(output=['hostid', 'host', 'name', 'status'], selectInterfaces='extend', selectHostGroups=['groupid', 'name'], selectInventory='extend', selectTags='extend', selectParentTemplates=['templateid', 'host', 'name'], sortfield='host')
        if hosts:
            items = api.item.get(hostids=[host['hostid'] for host in hosts], filter={'status': '0', 'type': [0,1,3,4,6,7,10,12,13,14,16,19,20,21,22]}, output=['hostid', 'key_', 'type'])
            by_host = {}
            labels = {0:'Agent',1:'SNMP',4:'SNMP',6:'SNMP',7:'Agent (active)',10:'External',12:'IPMI',13:'SSH',14:'Telnet',16:'JMX',19:'HTTP',20:'SNMP',21:'Script',22:'Browser'}
            for item in items:
                label = 'ICMP' if item.get('key_', '').startswith('icmpping') else labels.get(int(item.get('type', -1)))
                if label:
                    by_host.setdefault(item['hostid'], set()).add(label)
            model_items = api.item.get(hostids=[host['hostid'] for host in hosts], search={'key_':['system.hw.model','system.hw.vendor','system.descr','system.objectid','std.snmp.inventory.hardware.json']}, searchByAny=True, output=['hostid','key_','lastvalue','state'])
            hardware = {}
            for item in model_items:
                value=str(item.get('lastvalue') or '').strip()
                if not value or str(item.get('state','0'))!='0':
                    continue
                entry=hardware.setdefault(item['hostid'], {'models':[], 'vendor':'', 'description':''})
                key=item['key_']
                if key.startswith('system.hw.model'):
                    if value not in entry['models']:
                        entry['models'].append(value)
                elif key.startswith('system.hw.vendor'):
                    entry['vendor']=value
                elif key.startswith('system.descr') or key.startswith('system.objectid'):
                    entry['description']+=' '+value
                elif key=='std.snmp.inventory.hardware.json':
                    try:
                        rows=json.loads(value).get('rows',[])
                        chassis=[r for r in rows if r.get('entity_class')=='chassis']
                        # Ignore line cards, PSUs and transceivers when choosing a device model.
                        if len(chassis)==1:
                            if chassis[0].get('model'):
                                entry['models'].append(chassis[0]['model'])
                            if chassis[0].get('manufacturer'):
                                entry['vendor']=chassis[0]['manufacturer']
                    except (ValueError,TypeError,AttributeError):
                        pass
            for host in hosts:
                host['_polling_types'] = sorted(by_host.get(host['hostid'], set()))
                host['_ping_only'] = host['_polling_types'] == ['ICMP']
                info=hardware.get(host['hostid'], {})
                host['_model_values'] = info.get('models',[])
                host['_model'] = next(iter(host['_model_values']), '')
                host['_vendor'] = info.get('vendor','')
                host['_system_description'] = info.get('description','')
        groups = api.hostgroup.get(output=['groupid', 'name'])
        templates = api.template.get(output=['templateid', 'name', 'host'], selectTemplateGroups=['groupid', 'name'])
    return hosts, groups, templates


def score(device, host):
    reasons = []
    points = 0
    device_name = normalize(device.name)
    names = {normalize(host.get('host')), normalize(host.get('name'))}
    if device_name and device_name in names:
        points += 100
        reasons.append('name')
    elif device_name and any(name.startswith(device_name + '-') for name in names):
        points += 35
        reasons.append('device/interface name')
    if device_addresses(device) & host_addresses(host):
        points += 80
        reasons.append('interface IP')
    serial = (device.serial or '').strip().casefold()
    inventory = host.get('inventory') or {}
    if serial and serial in {str(inventory.get(key, '')).strip().casefold() for key in ('serialno_a', 'serialno_b')}:
        points += 120
        reasons.append('serial number')
    return points, ', '.join(reasons)


def probable_hosts(device, hosts):
    ranked = sorted(((score(device, host), host) for host in hosts if not is_icmp(host)), key=lambda item: item[0][0], reverse=True)
    main = ranked[0][1] if ranked and ranked[0][0][0] else None
    reason = ranked[0][0][1] if main else ''
    dependents = [host['hostid'] for host in hosts if is_icmp(host) and score(device, host)[0]]
    return main, dependents, reason


def probable_device(host, devices):
    ranked = sorted(((score(device, host), device) for device in devices), key=lambda item: item[0][0], reverse=True)
    return (ranked[0][1], ranked[0][0][1]) if ranked and ranked[0][0][0] else (None, '')

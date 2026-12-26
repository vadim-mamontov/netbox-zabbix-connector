import json
import logging
import re
from collections import defaultdict
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from dcim.models import Cable, Device, DeviceType, Interface, Manufacturer, Site
from ipam.models import IPAddress

from netbox_zabbix_connector.models import ZabbixDeviceLink, ZabbixInventorySyncSettings
from netbox_zabbix_connector.utils.zabbixconnection import ZabbixConnection

logger = logging.getLogger(__name__)

from .routeros import KEYS, REVIEW, normalize
from .site_matching import inventory_site

SNAPSHOT_KEYS = KEYS + (
    'std.snmp.inventory.interfaces.json', 'std.snmp.inventory.ipv4.json',
    'cisco.inventory.ipv4.json', 'std.snmp.inventory.fdb.qbridge.json',
    'std.snmp.inventory.fdb.bridge.json', 'cisco.inventory.fdb.qbridge.json',
    'cisco.inventory.fdb.context.json',
    'std.snmp.inventory.hardware.json', 'std.snmp.inventory.connectors.json',
    'std.snmp.inventory.lag.json', 'std.snmp.inventory.lldp.json', 'mikrotik.inventory.bridge-vlans.json',
)


def _clean(value):
    return str(value or '').strip()


def _safe_name(value, fallback):
    value = re.sub(r'[^\w.:-]+', '_', _clean(value), flags=re.UNICODE).strip('_')
    return (value or fallback)[:64]


def _snapshot(value):
    if not value:
        return {}
    try:
        result = json.loads(value)
        return result if isinstance(result, dict) else {}
    except (TypeError, ValueError):
        return {}


def _has_data(value):
    if isinstance(value, dict):
        return any(_has_data(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_data(v) for v in value)
    return value is not None and value != '' and value is not False


def _api_snapshot(api, hostid, log=logger, *, max_age_minutes):
    now = int(timezone.now().timestamp())
    items = api.item.get(output=['key_', 'lastvalue', 'lastclock', 'state', 'error', 'status'], hostids=hostid, filter={'key_': list(SNAPSHOT_KEYS)})
    snapshots = {}
    issues = []
    # The collector publishes the first page last. Its manifest is authoritative,
    # even if Zabbix returns older overflow items before the first page.
    host_key = 'mikrotik.ssh.hosts.json'
    overflow = {f'mikrotik.ssh.hosts{i}.json' for i in range(1,8)}
    manifest = next((_snapshot(i.get('lastvalue')) for i in items if i['key_'] == host_key), {})
    pages = manifest.get('pages',1)
    if type(pages) is not int or not 1 <= pages <= 8:
        issues.append('Invalid page count: ' + host_key)
        pages = 1
    required = {f'mikrotik.ssh.hosts{i}.json' for i in range(1,pages)}
    unused = overflow - required
    if manifest:
        log.debug('SSH bridge hosts: %s page(s) required, %s unused overflow items ignored.',pages,len(unused))
    for item in items:
        if item['key_'] in unused:
            continue
        if str(item.get('state', '1')) != '0' or str(item.get('status', '1')) != '0' or item.get('error'):
            issues.append(f"Unsupported/disabled item {item['key_']}: {item.get('error') or 'no item error supplied'}")
            continue
        if int(item.get('lastclock') or 0) < now - 86400:
            issues.append(f"No fresh value within 24 hours: {item['key_']}")
            continue
        if item['key_'] in KEYS and int(item['lastclock']) < now - max_age_minutes * 60:
            issues.append(f'SSH snapshot older than {max_age_minutes} minutes: ' + item['key_'])
            continue
        value = _snapshot(item.get('lastvalue'))
        if item['key_'] in KEYS and value.get('error'):
            detail = ' '.join(str(value['error']).split())[:200]
            issues.append(f"SSH collection failed: {item['key_']} ({detail})")
            continue
        if not value or not _has_data(value.get('rows', [])) and not _has_data(value.get('aggregators', [])):
            log.info('Snapshot %s is empty; collection ignored.', item['key_'])
            continue
        if value.get('schema_version', 1) != 1 or not isinstance(value.get('rows'), list) or value.get('row_count', len(value['rows'])) != len(value['rows']):
            issues.append(f"Invalid/missing schema_version, rows or row_count: {item['key_']}")
            continue
        value['rows'] = [row for row in value['rows'] if isinstance(row, dict) and _has_data(row)]
        value['_clock'] = int(item.get('lastclock') or 0)
        snapshots[item['key_']] = value
        log.info('Snapshot %s: rows=%s, coverage=%s, collected=%s', item['key_'], len(value['rows']), value.get('coverage'), item.get('lastclock'))
    if host_key in snapshots:
        for key in sorted(required):
            page = snapshots.get(key)
            if not page or not page['rows']:
                if not any(key in issue for issue in issues):
                    issues.append('Missing required bridge host page: ' + key)
            elif not manifest.get('batch') or page.get('batch') != manifest['batch']:
                issues.append('Bridge host page belongs to another batch: ' + key)
    for issue in issues:
        log.warning('%s; this collection is skipped; its existing records are preserved.', issue)
    missing = sorted(set(SNAPSHOT_KEYS) - unused - {i['key_'] for i in items})
    if missing:
        log.info('Snapshot items not attached/visible: %s', ', '.join(missing))
    if any(i['key_'] == 'mikrotik.ssh.hosts.json' and str(i.get('status')) == '0' for i in items):
        # A stale or failed SSH run must not switch back to heuristic FDB cabling.
        snapshots = {k: v for k, v in snapshots.items() if '.fdb.' not in k}
    return snapshots, issues


def _host_inventory(api, hostid):
    rows = api.host.get(output=['hostid', 'host', 'name'], selectInventory=True, selectParentTemplates=['host', 'name'], selectTags='extend', hostids=hostid)
    if not rows:
        return {}
    inventory = dict(rows[0].get('inventory') or {})
    inventory['_vendor_evidence'] = ' '.join(t.get('name', t.get('host', '')) for t in rows[0].get('parentTemplates', [])) + ' ' + ' '.join(t.get('value', '') for t in rows[0].get('tags', []) if t.get('tag', '').lower() in ('vendor', 'manufacturer'))
    return inventory


def infer_vendor(inventory, evidence=''):
    vendor = _clean(inventory.get('vendor'))
    if vendor and not vendor.isdigit() and vendor.lower() not in ('unknown', 'unknown manufacturer', 'n/a'):
        return vendor
    model = _clean(inventory.get('model') or inventory.get('hardware') or inventory.get('hardware_full'))
    text = ' '.join([model, evidence])
    if re.search(r'(?i)\bmikrotik\b|\brouteros\b|1\.3\.6\.1\.4\.1\.14988(?:\.|$)', text) or re.match(r'(?i)^(?:CCR|CRS|CSS|RB)\d|^(?:hAP|hEX|LHG|cAP|wAP)\b', model):
        return 'MikroTik'
    if re.search(r'(?i)\bcisco\b|1\.3\.6\.1\.4\.1\.9(?:\.|$)', text) or re.match(r'(?i)^(?:WS-C|C[139]\d{3}|N[3579]K-|ISR\d|ASR\d|CISCO\d)', model):
        return 'Cisco'
    return ''


def interface_type(name, data):
    raw = data.get('if_type') or data.get('ifType') or data.get('interface_type')
    try:
        number = int(raw)
    except (ValueError, TypeError):
        number = None
    if number == 209:
        return 'bridge'
    if number == 161:
        return 'lag'
    if number in (24, 53, 131, 135, 136):
        return 'virtual'
    if re.match(r'(?i)^(?:port[- ]?channel|po\d|bond(?:ing)?[-_]?\d|lag[-_]?\d)', name):
        return 'lag'
    if re.match(r'(?i)^(?:vlan|vl\d|loopback|lo\d|bridge|br\d|tunnel|tun\d|tap\d|wireguard|wg|ovpn|openvpn|l2tp|pptp|sstp|pppoe|ppp[-_]?\d|gre|eoip|ipip|ipsec|vti|vxlan|vpn)', name) or re.search(r'\.\d+$', name):
        return 'virtual'
    return None


def enrich_host_inventory(api, hostid, inventory, log=logger):
    inventory = dict(inventory)
    items = api.item.get(hostids=hostid, output=['key_', 'lastvalue', 'state'], search={'key_': ['system.descr', 'system.objectid', 'system.hw.']}, searchByAny=True)
    values = {i['key_']: _clean(i.get('lastvalue')) for i in items if str(i.get('state', '0')) == '0'}
    for field, prefix in [('model', 'system.hw.model'), ('vendor', 'system.hw.vendor'), ('serialno_a', 'system.hw.serialnumber')]:
        if not _clean(inventory.get(field)) or (field == 'vendor' and not infer_vendor(inventory)):
            value = next((v for k,v in values.items() if k.startswith(prefix) and v), '')
            if value:
                inventory[field] = value
    evidence = ' '.join(str(v) for v in inventory.values() if v) + ' ' + ' '.join(values.values())
    vendor = infer_vendor(inventory, evidence)
    if vendor:
        inventory['vendor'] = vendor
        log.info('Manufacturer resolved to %s from model, system items or Zabbix template evidence.', vendor)
    return inventory


def _ensure_device_type(device, inventory):
    vendor = infer_vendor(inventory, ' '.join(str(v) for v in inventory.values() if v))
    if vendor.isdigit() or vendor.lower() in ('n/a', 'unknown manufacturer'):
        vendor = ''
    model = _clean(inventory.get('model') or inventory.get('hardware') or inventory.get('hardware_full'))
    if not model:
        return
    if not vendor:
        vendor = 'Unknown'
    manufacturer = Manufacturer.objects.filter(name__iexact=vendor[:100]).first()
    if manufacturer is None:
        manufacturer, _ = Manufacturer.objects.get_or_create(name=vendor[:100], defaults={'slug':_safe_name(vendor, 'unknown').lower()[:100]})
    dtype = DeviceType.objects.filter(manufacturer=manufacturer, model__iexact=model[:100]).first()
    if dtype is None:
        dtype, _ = DeviceType.objects.get_or_create(manufacturer=manufacturer, model=model[:100], defaults={'slug':_safe_name(model, 'device').lower()[:100]})
    if device.device_type_id != dtype.pk:
        device.device_type = dtype


def _ensure_ip(device, iface, row, log=logger, skipped=None):
    address = _clean(row.get('cidr'))
    ip_text = _clean(row.get('ipv4'))
    if not address and ip_text:
        address = f'{ip_text}/{int(row.get("prefix_length") or 32)}'
    if not address:
        return None
    try:
        ipaddress = IPAddress.objects.filter(address__net_host=address.split('/')[0], vrf__isnull=True).first()
        if ipaddress is None:
            ipaddress = IPAddress(address=address, status='active')
        elif ipaddress.assigned_object_id and ipaddress.assigned_object != iface:
            log.warning('Skipping IP %s for %s: already assigned to %s. Other inventory will continue.', address, iface, ipaddress.assigned_object)
            if skipped is not None:
                skipped.append(address)
            return None
        ipaddress.address = address
        ipaddress.assigned_object = iface
        ipaddress.save()
        return ipaddress
    except Exception:
        raise


def _apply_inventory_site(device, host, log):
    default = ZabbixInventorySyncSettings.load().default_site_id
    if not default or device.site_id != default:
        return 0
    target = inventory_site(host, device.site_id, default, Site.objects.values_list('pk', 'slug'))
    if not target:
        log.info('Site unchanged for %s: no unique hostname match to a different site.', device)
        return 0
    try:
        with transaction.atomic():
            site = Site.objects.get(pk=target)
            previous = device.site
            device.site = site
            device.full_clean()
            device.save(update_fields=['site'])
    except (ValidationError, IntegrityError, Site.DoesNotExist) as exc:
        device.refresh_from_db()
        log.warning('Site change skipped for %s: %s. Continuing inventory.', device, exc)
        return 0
    log.info('Site updated for %s: %s -> %s (Zabbix hostname %s, slug %s).',
             device, previous, site, host.get('host') or host.get('name'), site.slug)
    return 1


def _sync_device(link, inventory, snapshots, allow_delete=False, log=logger, source=None, host=None):
    from netbox_zabbix_connector.utils.inventory_reconcile import Reconciler
    reconcile = Reconciler(link, log=log, source=source)
    with transaction.atomic():
        device = Device.objects.select_for_update(of=('self',)).select_related('device_type').get(pk=link.device_id)
        from netbox_zabbix_connector.utils.inventory_audit import device_inventory_state, log_inventory_changes
        before = device_inventory_state(device)
        site_updated = _apply_inventory_site(device, host, log) if host and not link.parent_id else 0
        _ensure_device_type(device, inventory)
        serial = _clean(inventory.get('serialno_a') or inventory.get('serialno_b'))
        if serial:
            device.serial = serial[:50]
        device.save()

        by_name = {}
        for key, row in snapshots.items():
            if key not in ('std.snmp.inventory.interfaces.json', 'std.snmp.inventory.ipv4.json', 'cisco.inventory.ipv4.json'):
                continue
            for interface in row.get('rows', []) if isinstance(row, dict) else []:
                name = _clean(interface.get('interface'))
                if name:
                    by_name.setdefault(name, {}).update({k: v for k, v in interface.items() if v not in (None, '')})
        # Merge all configured IPv4 snapshots onto the interfaces snapshot rows.
        address_rows = []
        for key, snap in snapshots.items():
            if key.endswith('.ipv4.json') and isinstance(snap, dict):
                address_rows.extend(snap.get('rows', []))
        for row in address_rows:
            name = _clean(row.get('interface'))
            if name:
                by_name.setdefault(name, {}).setdefault('ipv4_rows', []).append(row)

        skipped_ips = []
        iface_by_name = {}
        for name, data in by_name.items():
            iface_name = name[:64]
            if not Interface.objects.filter(device=device, name=iface_name).exists():
                legacy = _safe_name(name, f'if-{data.get("if_index", "unknown")}')
                if Interface.objects.filter(device=device, name=legacy).exists():
                    iface_name = legacy
            detected_type = interface_type(iface_name, data)
            kind = detected_type or 'other'
            identity = f'interface:{data.get("if_index") or name}'
            iface = reconcile.get(Interface, identity, device=device, name=iface_name)
            iface.name = iface_name
            if not iface.pk:
                iface.type = kind
            iface.save()
            reconcile.remember(iface, identity)
            if detected_type and iface.type != detected_type and not (iface.cable_id and detected_type in ('virtual','lag','bridge')):
                if iface.type == 'lag' and (iface.zbx_virtual_a.filter(source='manual_lag',status='active').exists()
                        or iface.zbx_virtual_b.filter(source='manual_lag',status='active').exists()):
                    log.warning('Preserving manual LAG endpoint %s despite reported type %s',iface,detected_type)
                else:
                    iface.type = detected_type
            from netbox_zabbix_connector.utils.connection_inventory import save_interface_mac
            save_interface_mac(iface, data.get('interface_mac') or data.get('mac'), reconcile, log)
            iface.save()
            from netbox_zabbix_connector.utils.interface_inventory import apply_interface_fields
            apply_interface_fields(iface, data, log)
            iface_by_name[name] = iface
            for iprow in data.get('ipv4_rows', []):
                ipobj = _ensure_ip(device, iface, iprow, log=log, skipped=skipped_ips)
                if ipobj:
                    reconcile.remember(ipobj, f'ip:{ipobj.address}')
                if ipobj and not device.primary_ip4_id:
                    device.primary_ip4 = ipobj
        from netbox_zabbix_connector.utils.interface_inventory import apply_interface_relations
        for name, iface in iface_by_name.items():
            apply_interface_relations(device, iface, by_name[name], log)
        imported_cables = 0

        from netbox_zabbix_connector.utils.inventory_extended import sync_extended
        extended = sync_extended(device, snapshots, reconcile)
        vlan_memberships = 0
        if 'mikrotik.inventory.bridge-vlans.json' in snapshots:
            from netbox_zabbix_connector.utils.bridge_vlan_inventory import sync_bridge_vlans
            vlan_memberships = sync_bridge_vlans(device, snapshots['mikrotik.inventory.bridge-vlans.json'], log)
        reconcile.finish(link, allow_delete)
        device.save()
        audit_count = log_inventory_changes(device, before, device_inventory_state(device), link, source)
        log.info('Device Change Log: %s inventory changes recorded.', audit_count)
        return {'site_updated': site_updated, 'interfaces': len(iface_by_name), 'addresses': len(address_rows), 'cables': imported_cables, 'skipped_ips': len(skipped_ips), 'vlan_memberships': vlan_memberships, **extended}


def sync_linked_device(link, log=logger, phase="all"):
    """Import supported inventory snapshots from one main Zabbix host."""
    if log is logger:
        from netbox_zabbix_connector.systemjobs.sync_linked_inventory import InventoryJobLogger
        log = InventoryJobLogger(logger)
    with ZabbixConnection(link.zabbixserver) as api:
        hosts = api.host.get(output=['hostid', 'status', 'host', 'name'], hostids=link.hostid, selectInterfaces=['available','main','type','useip','ip','dns'])
        if not hosts or str(hosts[0].get('status')) != '0':
            raise ValueError('Zabbix host is missing, not visible to the API user, or disabled')
        availability = [str(i.get('available')) for i in hosts[0].get('interfaces', [])]
        log.info('Zabbix host polling availability: %s (0=unknown, 1=available, 2=unavailable)', availability)
        if '2' in availability:
            raise ValueError('Zabbix reports a host polling interface unavailable')
        healthy = bool(availability) and all(v == '1' for v in availability)
        if not healthy:
            log.warning('Polling availability is unknown. Fresh snapshots can update inventory; deletion is disabled.')
        inventory = enrich_host_inventory(api, link.hostid, _host_inventory(api, link.hostid), log=log)
        log.info('Host inventory: %s nonempty fields; vendor/model present=%s/%s, serial present=%s', sum(bool(v) for v in inventory.values()), bool(inventory.get('vendor')), bool(inventory.get('model')), bool(inventory.get('serialno_a') or inventory.get('serialno_b')))
        policy = ZabbixInventorySyncSettings.load()
        snapshots, issues = _api_snapshot(
            api, link.hostid, log=log, max_age_minutes=policy.snapshot_max_age_minutes)
        from .topology import router_protocol
        router_types = {str(r['name']):str(r['type']).lower() for r in
                        snapshots.get('mikrotik.ssh.interfaces.json',{}).get('rows',[])
                        if r.get('name') and r.get('type')}
        ssh_interfaces = snapshots.get('mikrotik.ssh.interfaces.json',{})
        bond_macs = {r['name']:r['mac-address'] for r in ssh_interfaces.get('rows',[])
                     if r.get('name') and r.get('mac-address') and r.get('type') in ('bond','bonding')}
        bond_times = dict.fromkeys(bond_macs,ssh_interfaces.get('_clock',0))
        bond_table = snapshots.get('mikrotik.ssh.bonds.json',{})
        for bond in bond_table.get('rows',[]):
            if bond.get('name') and bond.get('mac-address'):
                bond_macs[bond['name']] = bond['mac-address']
                bond_times[bond['name']] = bond_table.get('_clock',0)
        reported_parents = {r['name']:[r['parent_interface'],r.get('vlan_id')]
                            for r in ssh_interfaces.get('rows',[]) if r.get('name') and r.get('parent_interface')}
        bond_members = normalize(snapshots, inventory, log)
        for r in snapshots.get('std.snmp.inventory.interfaces.json',{}).get('rows',[]):
            if router_protocol(router_types.get(r.get('interface'))):
                r['if_type'] = 131
        try:
            type_items = api.item.get(hostids=link.hostid, output=['key_', 'lastvalue', 'state'], search={'key_': ['net.if.type', 'net.if.alias', 'net.if.descr', 'net.if.mtu', 'net.if.speed', 'net.if.duplex', 'net.if.adminstatus']}, searchByAny=True)
            metadata_by_index = {}
            fields = {'net.if.type': 'if_type', 'net.if.alias': 'alias', 'net.if.descr': 'description', 'net.if.mtu': 'mtu', 'net.if.speed': 'speed_bps', 'net.if.adminstatus': 'admin_status'}
            for item in type_items:
                match = re.search(r'(?:\.|\[)(\d+)\]$', item['key_'])
                if match and str(item.get('state', '0')) == '0':
                    key = item['key_'].split('[')[0]
                    field = fields.get(key)
                    if field and item.get('lastvalue') not in (None, ''):
                        metadata_by_index.setdefault(int(match[1]), {})[field] = item['lastvalue']
                    if key == 'net.if.duplex':
                        duplex = {'2': 'half', '3': 'full'}.get(str(item.get('lastvalue')))
                        if duplex:
                            metadata_by_index.setdefault(int(match[1]), {})['duplex'] = duplex
            for snapshot in snapshots.values():
                for row in snapshot.get('rows', []):
                    for field, value in metadata_by_index.get(row.get('if_index'), {}).items():
                        if row.get(field) in (None, ''):
                            row[field] = value
        except Exception as exc:
            log.warning('Optional interface detail items unavailable: %s; using reported JSON type or interface-name classification.', exc)

        if not snapshots:
            log.warning('No usable inventory JSON snapshots: importing available Zabbix host inventory fields only. Interface/hardware/connector/LAG collections are skipped; deletion is disabled.')
    if phase not in ('all', 'inventory'):
        raise ValueError('Unsupported synchronization phase')
    topology = {key: value for key,value in snapshots.items() if key == REVIEW or '.fdb.' in key or '.lldp.' in key}
    ip_tables = [s for k,s in snapshots.items() if k.endswith('.ipv4.json')]
    lag_snapshot = snapshots.get('std.snmp.inventory.lag.json',{})
    topology['_health'] = dict(device_name=link.device.name, router_types=router_types,
        lacp_aggregates=lag_snapshot.get('aggregators',[]), lag_clock=lag_snapshot.get('_clock',0),
        bond_macs=bond_macs,bond_times=bond_times,
        bond_members=bond_members,bond_members_clock=bond_table.get('_clock',0),
        lacp_bonds=[b['name'] for b in bond_table.get('rows',[]) if b.get('name') and b.get('mode')=='802.3ad'
                    and b['name'] in bond_members.values()],
        vlan_parents={r['interface']:[r['parent_interface'],r.get('vlan_id')]
                      for r in snapshots.get('std.snmp.inventory.interfaces.json',{}).get('rows',[])
                      if r.get('interface') and r.get('parent_interface')} | reported_parents,
        memberships=snapshots.get('mikrotik.inventory.bridge-vlans.json',{}).get('rows',[]),
        healthy=healthy and not any(any(key in issue for key in ('.fdb.', '.hosts', '.ipv4.', '.addresses.', '.lldp.', '.neighbors.')) for issue in issues),
        ip=max((s.get('_clock',0) for s in ip_tables), default=0),
        addresses=[[str(r['interface']), str(r.get('cidr') or r.get('ipv4')).split('/')[0]]
                   for s in ip_tables for r in s['rows'] if r.get('interface') and (r.get('cidr') or r.get('ipv4'))])
    snapshots = {key: value for key,value in snapshots.items() if key not in topology}
    with transaction.atomic():
        current = ZabbixDeviceLink.objects.select_for_update().get(
            pk=link.pk, device_id=link.device_id, zabbixserver_id=link.zabbixserver_id,
            hostid=link.hostid, parent__isnull=True)
        totals = _sync_device(current, inventory, {}, log=log, host=hosts[0])
    totals['failed_tables'] = 0
    # Address/interface collections run before forwarding tables that reference them.
    ordered = sorted(snapshots.items(), key=lambda item: (2 if '.fdb.' in item[0] or '.lldp.' in item[0] else 1 if 'bridge-vlans' in item[0] else 0, item[0]))
    for key, snapshot in ordered:
        if key == REVIEW:
            continue
        allow_delete = '.fdb.' not in key and '.lldp.' not in key and healthy and snapshot.get('coverage') in ('observed_rows', 'entity_class_table_observed', 'candidates_observed', 'member_evidence_observed')
        log.info('Table %s: updating independently; stale removal=%s', key, allow_delete)
        try:
            with transaction.atomic():
                current = ZabbixDeviceLink.objects.select_for_update().get(pk=link.pk)
                stats = _sync_device(current, {}, {key: snapshot}, allow_delete=allow_delete, log=log, source=key)
            for name, count in stats.items():
                totals[name] = totals.get(name, 0) + count
            log.info('Table %s committed: %s', key, stats)
        except Exception as exc:
            totals['failed_tables'] += 1
            log.error('Table %s failed (%s): %s. Its changes/removals were rolled back; other tables continue.', key, type(exc).__name__, exc)
    from netbox_zabbix_connector.utils.primary_ip import polling_primary
    totals['primary_ip_updated'] = polling_primary(link, hosts[0].get('interfaces', []), log)
    if policy.sync_dependent_icmp:
        from .dependent_icmp import sync_icmp
        try:
            totals.update(sync_icmp(link, policy, router_types, log))
        except Exception as exc:
            totals['icmp_errors'] = 1
            log.error('ICMP synchronization failed for device %s: %s', link.device_id, exc)
    if phase == 'inventory':
        totals['topology_snapshots'] = topology
    elif not totals['failed_tables']:
        from .logical_links import sync_logical_links
        counts = {}
        sync_logical_links({link.device_id}, log, {link.device_id: topology}, counts)
        totals['cables'] = counts.get('created', 0)
    return totals


def run_inventory_sync():
    from netbox_zabbix_connector.systemjobs.sync_linked_inventory import InventoryJobLogger
    log = InventoryJobLogger(logger)
    settings = ZabbixInventorySyncSettings.load()
    now = timezone.now()
    if not settings.enabled or (settings.last_run and now < settings.last_run + timedelta(minutes=settings.interval_minutes)):
        return 0
    settings.last_run = now
    settings.save(update_fields=['last_run'])
    links = ZabbixDeviceLink.objects.filter(parent__isnull=True).select_related('device', 'zabbixserver')
    successful = set()
    observations = {}
    succeeded = 0
    for link in links.iterator():
        try:
            stats = sync_linked_device(link, phase='inventory')
            observations[link.device_id] = stats.pop('topology_snapshots')
            log.info('Imported Zabbix inventory for %s: %s interfaces, %s addresses', link.device, stats['interfaces'], stats['addresses'])
            if not stats.get('failed_tables'):
                successful.add(link.device_id)
            succeeded += 1
        except Exception:
            logger.exception('Zabbix inventory import failed for NetBox device %s (host %s)', link.device_id, link.hostid)
    from .logical_links import sync_logical_links
    sync_logical_links(successful, log, observations)
    return succeeded

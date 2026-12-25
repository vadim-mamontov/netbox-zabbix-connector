"""Build review rows independently from the batch topology decision."""
from collections import defaultdict
from django.contrib.contenttypes.models import ContentType
from dcim.models import Interface, MACAddress
from .connection_inventory import normalized_mac


def candidates(link, snapshot):
    observations = snapshot['rows']
    local = {i.name: i for i in Interface.objects.filter(device_id=link.device_id)}
    owners = defaultdict(set)
    arp = defaultdict(set)
    for r in observations:
        mac = normalized_mac(r.get('mac-address'))
        if mac and r['evidence'] == 'arp':
            arp[mac].add(str(r.get('address', '')))
    macs = {normalized_mac(r.get('mac-address') or r.get('partner-sys-id') or r.get('partner-system-id')) for r in observations} - {None}
    for value, pk in MACAddress.objects.filter(
            assigned_object_type=ContentType.objects.get_for_model(Interface),
            mac_address__in=list(macs)).values_list('mac_address', 'assigned_object_id'):
        if pk:
            owners[normalized_mac(value)].add(pk)
    peers = Interface.objects.in_bulk([next(iter(ids)) for ids in owners.values() if len(ids) == 1])
    result = []
    for r in observations:
        source = r['evidence']
        if source == 'arp':
            continue
        name = str(r.get('on-interface') or r.get('interface') or r.get('name') or r.get('port') or '')
        mac = normalized_mac(r.get('mac-address') or r.get('partner-sys-id') or r.get('partner-system-id'))
        ids = owners.get(mac, set())
        peer = peers.get(next(iter(ids))) if len(ids) == 1 else None
        if peer and peer.device_id == link.device_id:
            continue
        port = local.get(name)
        reason = 'LACP partner' if source == 'lacp' else 'Neighbor report' if source == 'neighbors' else 'Learned MAC'
        if port and (port.type == 'lag' or port.lag_id):
            reason += ' / LAG'
        if len(ids) > 1:
            reason += ' / shared MAC'
        result.append(dict(link_id=link.pk, device=link.device_id, server=link.zabbixserver_id, local=name,
                           remote=peer.device_id if peer else None, peer=peer.name if peer else '',
                           mac=mac or '', vid=r.get('vid', ''), evidence=reason,
                           hint=str(r.get('identity') or r.get('partner-sys-id') or ''),
                           remote_port=str(r.get('interface-name') or r.get('partner-port-num') or r.get('partner-port') or ''),
                           ips=', '.join(sorted(arp.get(mac, set())))))
    return result

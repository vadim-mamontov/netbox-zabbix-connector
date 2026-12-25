"""Reconcile virtual peers in the indexed logical connection table without creating cable paths."""
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Func, IntegerField
from dcim.models import Interface
from django.utils import timezone
from ipam.models import IPAddress

from netbox_zabbix_connector.models import ZabbixDeviceLink, LogicalConnection
from .subnet_peers import pairs
from .topology import endpoint, endpoints


def addresses():
    ct = ContentType.objects.get_for_model(Interface)
    return IPAddress.objects.filter(
        assigned_object_type=ct, assigned_object_id__isnull=False, status='active'
    ).annotate(mask=Func('address', function='MASKLEN', output_field=IntegerField())).filter(mask=30)


@transaction.atomic
def sync_logical_links(successful, log, observations=None, counts=None):
    if not successful:
        return 0, 0
    links = dict(ZabbixDeviceLink.objects.select_for_update().filter(
        parent__isnull=True).order_by('pk').values_list('device_id', 'pk'))
    ready = links.keys() & successful
    blocked = links.keys() - ready
    if not ready:
        return 0, 0
    rows = list(addresses().order_by('pk').values_list('pk', 'vrf_id', 'address', 'assigned_object_id'))
    vrfs = {pk: vrf for pk, vrf, _, _ in rows}
    ids = {row[3] for row in rows}
    if observations is not None:
        observations = {d:t for d,t in observations.items() if d in ready}
        ids.update(Interface.objects.filter(device_id__in=ready).values_list('pk', flat=True))
        from netbox_zabbix_connector.models import ZabbixInventorySyncSettings
        settings = ZabbixInventorySyncSettings.objects.select_for_update().get(pk=1)
        max_skew = settings.mac_max_skew_minutes * 60
    stored = list(LogicalConnection.objects.select_for_update().order_by('pk'))
    for item in stored:
        ids.update((item.interface_a_id, item.interface_b_id))
    ports = {p.pk: p for p in Interface.objects.select_for_update(of=('self',)).filter(
        pk__in=ids).order_by('pk')}
    reserved, disabled, previous = set(), set(), {}
    for item in stored:
        key = item.interface_a_id, item.interface_b_id
        if item.status == 'disabled':
            disabled.add(key)
            continue
        if item.source not in ('ipv4_30','lag') or any(ports[n].device_id in blocked for n in key):
            if item.status == 'active':
                reserved.update(key)
            continue
        previous[key] = item
    now = timezone.now()
    inserts, updates = [], []
    lags, clocks, health = set(), {}, {}
    if observations is not None:
        from .managed_connections import reconcile
        lags, clocks, health = reconcile(
            ports, observations, rows, disabled, blocked, log, counts if counts is not None else {}, settings)
    debug = getattr(log,'debug_enabled',False)
    if debug:
        for pair in lags:
            if pair in disabled or reserved.intersection(pair):
                log.debug('LAG %s skipped: %s', endpoints(ports,pair),
                          'explicitly disconnected' if pair in disabled else 'endpoint reserved by manual link or unavailable peer')
    matches = pairs(rows, ports)
    lags = {k for k in lags if k not in disabled and not reserved.intersection(k)}
    occupied = {i for k in lags for i in k}
    matches = {k:v for k,v in matches.items() if not occupied.intersection(k)}
    matches.update({k:(None,None,'LAG') for k in lags})
    for (a,b), (left,right,prefix) in matches.items():
        da, db = ports[a].device_id, ports[b].device_id
        if (a,b) in disabled or {a,b} & reserved or {da,db} & blocked or not {da,db} & ready:
            if debug:
                log.debug('Logical pair %s skipped: %s',endpoints(ports,(a,b)),
                          'explicitly disconnected' if (a,b) in disabled else
                          'reserved endpoint' if {a,b} & reserved else 'missing successful device inventory')
            continue
        item = previous.pop((a,b), None)
        if item is None:
            item = LogicalConnection(interface_a_id=a, interface_b_id=b)
            inserts.append(item)
            log.info('Virtual connection %s: device %s / %s to device %s / %s',
                     prefix, da, ports[a].name, db, ports[b].name)
        else:
            updates.append(item)
        item.owner_id = links[da if da in ready else db]
        item.source = 'lag' if (a,b) in lags or all(
            getattr(ports[i],'type',None) == 'lag' for i in (a,b)) else 'ipv4_30'
        if item.source == 'lag':
            left, right, prefix = None, None, 'LAG'
        item.address_a_id, item.address_b_id = left, right
        item.vrf_id, item.prefix = vrfs.get(left), prefix
        item.status, item.last_verified = 'active', now
    stale = []
    for key,item in previous.items():
        devices = [ports[i].device_id for i in key]
        if item.status != 'active' or not ready.intersection(devices):
            continue
        if observations is not None and not any(ports[i].cable_id for i in key):
            if not all(health.get(d,{}).get('healthy') for d in devices):
                continue
            if item.source == 'lag':
                if not occupied.intersection(key) and not (all(i in clocks for i in key)
                        and abs(clocks[key[0]] - clocks[key[1]]) <= max_skew):
                    continue
            elif not all(health[d].get('ip') for d in devices):
                continue
        stale.append(item.pk)
    if stale:
        LogicalConnection.objects.filter(pk__in=stale).update(status='stale')
    LogicalConnection.objects.bulk_create(inserts, batch_size=500)
    LogicalConnection.objects.bulk_update(updates, ['source','owner','address_a','address_b','vrf','prefix','status','last_verified'],
                                          batch_size=500)
    log.info('Virtual connections: %s created, %s reverified, %s marked stale.',
             len(inserts), len(updates), len(stale))
    if debug:
        decisions = {}
        retired = set(stale)
        for item in stored + inserts:
            key = item.interface_a_id,item.interface_b_id
            if item.status == 'disabled':
                log.debug('Logical pair %s disabled by user; rediscovery suppressed',endpoints(ports,key))
                continue
            if item.pk in retired:
                log.debug('Logical pair %s retired after healthy evidence changed',endpoints(ports,key))
            if item.status != 'active' or item.pk in retired:
                continue
            for i,peer in (key,key[::-1]):
                if getattr(ports[i],'type',None) == 'lag':
                    decisions[i] = f'{item.source} peer {endpoint(ports,peer)}'
        for i,p in ports.items():
            if getattr(p,'type',None) == 'lag':
                log.debug('LAG result %s: %s',endpoint(ports,i),decisions.get(i,
                          'device inventory unavailable' if p.device_id not in ready else
                          'no active link; no eligible unique peer remained'))
    return len(inserts), len(stale)

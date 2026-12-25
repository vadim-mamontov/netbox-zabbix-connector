"""NetBox 4.7 MAC storage and conservative physical-neighbor matching."""
import re
from django.contrib.contenttypes.models import ContentType
from django.db.models import Q
from netaddr import EUI, mac_unix_expanded
from dcim.models import MACAddress, Interface, Device, Cable


def normalized_mac(value):
    try:
        mac = EUI(str(value)); mac.dialect = mac_unix_expanded
        text = str(mac).lower()
        return None if text in ('00:00:00:00:00:00','ff:ff:ff:ff:ff:ff') else text
    except Exception:
        return None


def mac_interfaces(value):
    mac = normalized_mac(value)
    if not mac:
        return Interface.objects.none()
    ct = ContentType.objects.get_for_model(Interface)
    ids = MACAddress.objects.filter(mac_address=mac, assigned_object_type=ct).values('assigned_object_id')
    return Interface.objects.filter(pk__in=ids).select_related('device')


def save_interface_mac(iface, value, reconcile, log):
    mac = normalized_mac(value)
    if not mac:
        if value:
            log.warning('Invalid interface MAC on %s: %s',iface,value)
        return
    ct = ContentType.objects.get_for_model(Interface)
    obj, created = MACAddress.objects.get_or_create(mac_address=mac,assigned_object_type=ct,assigned_object_id=iface.pk)
    if iface.primary_mac_address_id != obj.pk:
        iface.primary_mac_address = obj
        iface.save()
    reconcile.remember(obj, f'mac:{iface.pk}:{mac}')
    if created:
        log.info('Created MACAddress %s for %s',mac,iface)


def physical(iface):
    return iface.type not in ('lag','virtual','bridge')


def port_name(value):
    value = re.sub(r'\s+', '', str(value or '')).lower()
    for full, short in [('tengigabitethernet','te'),('gigabitethernet','gi'),('fastethernet','fa'),('ethernet','eth'),('ether','eth'),('port-channel','po'),('portchannel','po')]:
        if value.startswith(full):
            return short + value[len(full):]
    return value


def find_port(device, names, mac=None):
    names = {str(n).strip() for n in names if n}
    interfaces = list(Interface.objects.filter(device=device))
    canonical={port_name(n) for n in names}
    direct=[i for i in interfaces if i.name in names or port_name(i.name) in canonical]
    physical_matches={i.pk:i for i in direct if physical(i)}
    # RouterOS LLDP Port Description can be bridge/bond/member while Port ID is logical.
    for value in names:
        if '/' not in value:
            continue
        parents=value.split('/')[:-1]
        member=value.split('/')[-1]
        known_parent=any(not physical(i) and any(port_name(i.name)==port_name(parent) for parent in parents) for i in interfaces)
        if known_parent or re.match(r'(?i)^(?:bridge|bond)', value):
            for i in interfaces:
                if physical(i) and port_name(i.name)==port_name(member):
                    physical_matches[i.pk]=i
    if len(physical_matches)==1:
        return next(iter(physical_matches.values()))
    if len(physical_matches)>1:
        return None
    if len(direct)==1:
        return direct[0]
    if mac:
        matches=list(mac_interfaces(mac).filter(device=device))
        if len(matches)==1:
            return matches[0]
    return None


def lldp_pairs(device, snapshot, log):
    for row in snapshot.get('rows',[]):
        local=find_port(device,[row.get('local_interface'),row.get('local_port_id'),row.get('local_port_description')],row.get('local_port_mac'))
        remote_name=str(row.get('remote_system_name') or '').strip()
        candidates=Device.objects.none()
        if remote_name:
            candidates=Device.objects.filter(Q(name__iexact=remote_name)|Q(zabbix_links__host__iexact=remote_name)|Q(zabbix_links__name__iexact=remote_name)).exclude(pk=device.pk).distinct()
        if not candidates.exists() and '.' in remote_name:
            short=remote_name.split('.')[0]
            candidates=Device.objects.filter(Q(name__iexact=short)|Q(zabbix_links__host__iexact=short)|Q(zabbix_links__name__iexact=short)).exclude(pk=device.pk).distinct()
        if candidates.count()!=1 and row.get('remote_chassis_mac'):
            ids=mac_interfaces(row['remote_chassis_mac']).exclude(device=device).values('device_id')
            candidates=Device.objects.filter(pk__in=ids)
        if not local or candidates.count()!=1:
            log.warning('LLDP unresolved: local port=%s, remote system=%s, matching devices=%s. Peer inventory may need to run first.',str([row.get('local_port_id'),row.get('local_port_description')]),remote_name,candidates.count())
            continue
        remote=candidates.first()
        peer=find_port(remote,[row.get('remote_port_id'),row.get('remote_port_description')],row.get('remote_port_mac'))
        if not peer:
            log.warning('LLDP unresolved: remote port %s on %s is missing or ambiguous.',str([row.get('remote_port_id'),row.get('remote_port_description')]),remote)
            continue
        if (local.lag_id or peer.lag_id) and not (
                (row.get('local_interface') or row.get('local_port_id') or row.get('local_port_description'))
                and (row.get('remote_port_id') or row.get('remote_port_description'))):
            local, peer = local.lag or local, peer.lag or peer
        yield local, peer

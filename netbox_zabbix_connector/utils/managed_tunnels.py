"""Represent inferred point-to-point peers as native VPN tunnels."""
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q
from dcim.models import Interface
from vpn.models import Tunnel, TunnelTermination
from .topology import router_protocol, tunnel


def protocol(a, b):
    observed = {router_protocol(getattr(p,'router_type','')) for p in (a,b)} - {None}
    if len(observed) == 1:
        return observed.pop(), 'ZBX-AUTO | RouterOS SSH interface type'
    if observed:
        return 'ip-ip', 'ZBX-AUTO | encapsulation unverified (conflicting RouterOS types)'
    matches = {kind for port in (a,b) for prefix,kind in (
        ('l2tp','l2tp'), ('gre','gre'), ('wg','wireguard'), ('wireguard','wireguard')
    ) if port.name.lower().startswith(prefix)}
    if len(matches) == 1:
        return matches.pop(), 'ZBX-AUTO | inferred from interface name'
    return 'ip-ip', 'ZBX-AUTO | encapsulation unverified (IP-in-IP placeholder)'


def signature(obj, ends):
    return dict(updated=obj.last_updated.isoformat(), name=obj.name,
                ends=sorted([[e.pk,e.termination_type_id,e.termination_id,e.last_updated.isoformat()] for e in ends]))


def reconcile_tunnels(ports, subnet, disabled, blocked, health, state, counts, log):
    ct = ContentType.objects.get_for_model(Interface)
    wanted = {k for k in subnet if k not in disabled and all(tunnel(ports[i]) for i in k)
              and any(ports[i].device_id in health for i in k)
              and not blocked.intersection(ports[i].device_id for i in k)}
    ids = ports.keys()
    owned = Tunnel.objects.select_for_update().filter(pk__in=list(state))
    terms = {}
    occupied = set()
    for end in TunnelTermination.objects.select_for_update().filter(
            Q(tunnel_id__in=list(state)) | Q(termination_type=ct,termination_id__in=list(ids))):
        terms.setdefault(end.tunnel_id, []).append(end)
        if end.termination_type_id == ct.pk:
            occupied.add(end.termination_id)
    keep = {}
    for obj in owned:
        key = str(obj.pk)
        ends = terms.get(obj.pk,[])
        if len(ends) != 2 or signature(obj,ends) != state[key]:
            log.info('Leaving edited tunnel #%s under operator control', key)
            continue
        pair = tuple(sorted(e.termination_id for e in ends))
        if pair in wanted:
            kind, note = protocol(*(ports[i] for i in pair))
            if 'RouterOS SSH' in obj.description and 'RouterOS' not in note:
                kind,note = obj.encapsulation,obj.description
            if (obj.encapsulation,obj.description) != (kind,note):
                obj.encapsulation, obj.description = kind,note
                obj.full_clean()
                obj.save()
                log.info('Updated tunnel #%s to %s',key,kind)
            keep[key] = signature(obj,ends)
        elif pair not in subnet and all(i in ports and health.get(ports[i].device_id,{}).get('healthy')
                and health[ports[i].device_id].get('ip') for i in pair):
            log.info('Retiring managed tunnel #%s between interfaces %s',key,pair)
            obj.delete()
            occupied.difference_update(pair)
        else:
            keep[key] = state[key]
    for pair in sorted(wanted):
        if occupied.intersection(pair):
            continue
        a,b = (ports[i] for i in pair)
        kind,note = protocol(a,b)
        try:
            with transaction.atomic():
                obj = Tunnel(name=f'ZBX-AUTO-{a.pk}-{b.pk} {a.name} - {b.name}'[:100],
                             description=note, encapsulation=kind, status='active')
                obj.full_clean()
                obj.save()
                ends = []
                for p in (a,b):
                    end = TunnelTermination(tunnel=obj, role='peer', termination_type=ct, termination_id=p.pk)
                    end.full_clean()
                    end.save()
                    ends.append(end)
                keep[str(obj.pk)] = signature(obj,ends)
                occupied.update(pair)
                counts['tunnels'] = counts.get('tunnels',0)+1
                log.info('Created tunnel #%s between %s and %s (%s, %s)',obj.pk,a,b,kind,note)
        except Exception as exc:
            log.warning('Cannot create tunnel between %s and %s: %s',a,b,exc)
    return keep, occupied

"""Resolve topology in memory. Never infer an individual LAG member from a learned MAC."""
import re
from collections import defaultdict


def router_protocol(value):
    value = str(value or '').strip().lower()
    for prefixes,kind in (
        (('wireguard','wg'), 'wireguard'), (('l2tp',), 'l2tp'), (('gre',), 'gre'),
        (('ipip','ip-ip'), 'ip-ip'), (('ovpn','openvpn'), 'openvpn'), (('pptp',), 'pptp')):
        if value.startswith(prefixes):
            return kind


def tunnel(port):
    if getattr(port, 'router_type', ''):
        if router_protocol(port.router_type):
            return port.type in ('virtual','other') and not port.lag_id
        if port.router_type in ('ether','vlan','bond','bridge','wlan','wifi','loopback','vrrp'):
            return False
    if port.lag_id or port.type not in ('virtual','other'):
        return False
    if re.match(r'^(?:vrrp|vlan|vl\d|loopback|lo\d|bridge|br\d|bond|port-?channel|po\d)', port.name, re.I):
        return False
    return port.type == 'virtual' or bool(re.match(
        r'^(?:wg|wireguard|tunnel|tun|ovpn|openvpn|l2tp|pptp|sstp|gre|eoip|ipip|ipsec|vti|vxlan|vpn)',
        port.name, re.I))


def unique(edges):
    peers = defaultdict(set)
    for a, b in edges:
        peers[a].add(b)
        peers[b].add(a)
    return {pair for pair in edges if all(len(peers[p]) == 1 for p in pair)}


def endpoint(ports, idx):
    port = ports.get(idx)
    if port is None:
        return f'unknown interface #{idx}'
    device = getattr(port, '_trace_device', None) or f'device #{port.device_id}'
    return f'{device}/{port.name} (#{idx}, {port.type})'


def endpoints(ports, ids):
    return ', '.join(endpoint(ports,i) for i in sorted(ids)) or 'none'


def resolve(ports, owners, learned, clocks, neighbors, log, fdb_ports=None, *, max_skew):
    def parent(i):
        return ports[i].lag_id or i

    def key(a, b):
        return tuple(sorted((a, b)))

    def eligible(i):
        return i in ports and ports[i].type not in ('bridge', 'virtual') and not tunnel(ports[i])

    def shared(a, b):
        ends = {ports[a].device_id, ports[b].device_id}
        return next((mac for mac in learned.get(a,set()) & learned.get(b,set())
                     if not any(ports[i].device_id in ends for i in owners.get(mac, ()))), None)

    parents = {p.lag_id for p in ports.values() if p.lag_id}
    physical, aggregates = set(), set()
    debug = getattr(log, 'debug_enabled', False)
    for a, b in neighbors:
        if not eligible(a) or not eligible(b) or ports[a].device_id == ports[b].device_id:
            if debug:
                log.debug('Neighbor %s skipped: same device or ineligible endpoint', endpoints(ports,(a,b)))
            continue
        if a in parents or b in parents or 'lag' in (ports[a].type, ports[b].type):
            aggregates.add(key(parent(a), parent(b)))
        else:
            physical.add(key(a,b))
    result = {k: 'lldp' for k in unique(physical)}
    # Physical evidence reserves only the actual ports. Their LAG endpoints
    # remain available for independent aggregate discovery.
    occupied = {i for pair in physical for i in pair}
    for a, macs in learned.items():
        if not eligible(a) or a in occupied:
            if debug:
                log.debug('MAC matching skipped on %s: %s', endpoint(ports,a),
                          'member neighbor evidence takes priority' if a in occupied else 'no eligible parent trunk')
            continue
        for mac in macs:
            remote = {parent(i) for i in owners.get(mac, ()) if ports[i].device_id != ports[a].device_id}
            if len(remote) != 1:
                if debug:
                    reason = ('ambiguous remote owners' if remote else
                              'local owner only' if owners.get(mac) else 'no usable NetBox MAC owner')
                    log.debug('MAC %s on %s skipped: %s; candidates=%s',mac,endpoint(ports,a),reason,endpoints(ports,remote))
                continue
            b = next(iter(remote))
            reason = None
            if b in occupied:
                reason = 'member neighbor evidence takes priority'
            elif not eligible(b):
                reason = 'ineligible remote interface or unresolved parent'
            elif b not in learned:
                reason = 'no fresh MAC observations on peer'
            elif fdb_ports is not None and a not in fdb_ports and b not in fdb_ports:
                reason = 'ARP on both sides without forwarding table evidence'
            elif abs(clocks[a]-clocks[b]) > max_skew:
                reason = f'sample skew {abs(clocks[a]-clocks[b])}s exceeds {max_skew}s'
            elif common := shared(a,b):
                reason = f'shared third-party MAC {common}'
            if debug:
                log.debug('MAC %s on %s -> %s: %s', mac,endpoint(ports,a),endpoint(ports,b),
                          'skipped: ' + reason if reason else 'candidate accepted for uniqueness check')
            if not reason:
                aggregates.add(key(a,b))
    unambiguous = unique(aggregates)
    for pair in aggregates:
        if pair in unambiguous and not occupied.intersection(pair):
            result[pair] = 'lag' if any(i in parents or ports[i].type == 'lag' for i in pair) else 'fdb'
        elif debug:
            log.debug('Candidate %s skipped: %s', endpoints(ports,pair),
                      'multiple competing peers' if pair not in unambiguous else 'physical member evidence takes priority')
    return result

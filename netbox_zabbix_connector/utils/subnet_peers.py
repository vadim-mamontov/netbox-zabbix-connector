"""Identify unique point-to-point IPv4 peers in the same routing domain."""
from collections import defaultdict
from ipaddress import ip_interface


def free(port):
    return not any(getattr(port, key, None) for key in (
        'cable_id', 'wireless_link_id', '_path_id', 'mark_connected'))


def pairs(rows, ports):
    networks = defaultdict(list)
    for pk, vrf, address, port_id in rows:
        ip = ip_interface(str(address))
        if ip.version != 4 or ip.network.prefixlen != 30:
            continue
        if ip.ip in (ip.network.network_address, ip.network.broadcast_address):
            continue
        networks[vrf, ip.network].append((port_id, pk, ip.ip))
    matches = {}
    peers = defaultdict(set)
    for (_, network), entries in networks.items():
        if len(entries) != 2:
            continue
        (a, left, ip_a), (b, right, ip_b) = sorted(entries)
        if ip_a == ip_b or a not in ports or b not in ports:
            continue
        if ports[a].device_id == ports[b].device_id or not free(ports[a]) or not free(ports[b]):
            continue
        peers[a].add(b)
        peers[b].add(a)
        matches.setdefault((a, b), (left, right, str(network)))
    return {key: value for key, value in matches.items()
            if all(len(peers[port]) == 1 for port in key)}

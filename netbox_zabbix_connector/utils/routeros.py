"""Convert fresh RouterOS trapper values into additive inventory updates."""
from ipaddress import IPv4Interface

PREFIX = 'mikrotik.ssh.'
KEYS = tuple(PREFIX + t + '.json' for t in
             'bridges ports vlans hosts hosts1 hosts2 hosts3 hosts4 hosts5 hosts6 hosts7 bonds neighbors arp interfaces addresses hardware lacp'.split())
REVIEW = PREFIX + 'review.json'


def yes(value):
    return str(value).lower() in ('1', 'true', 'yes')


def names(value):
    if isinstance(value, list):
        return [str(i) for i in value if i]
    return [i.strip() for i in str(value or '').split(',') if i.strip()]


def memberships(tables):
    bridges = {r['name'] for r in tables.get('bridges', []) if r.get('name') and yes(r.get('vlan-filtering')) and not yes(r.get('disabled'))}
    ports = {(p.get('bridge'), p['interface']): p for p in tables.get('ports', [])
             if p.get('interface') and p.get('bridge') in bridges and not yes(p.get('disabled')) and not yes(p.get('inactive'))}
    seen = {}
    for row in tables.get('vlans', []):
        if yes(row.get('disabled')):
            continue
        vids = set()
        for spec in names(row.get('vlan-ids')):
            try:
                bounds = spec.split('-')
                lo, hi = int(bounds[0]), int(bounds[-1])
                if len(bounds) <= 2 and 1 <= lo <= hi <= 4094:
                    vids.update(range(lo, hi + 1))
            except ValueError:
                continue
        for tag in ('tagged', 'untagged'):
            for port in names(row.get('current-' + tag, row.get(tag))):
                key = row.get('bridge'), port
                if key in ports and vids:
                    seen.setdefault(key, {'tagged': set(), 'untagged': set()})[tag].update(vids)
    for key, data in seen.items():
        native = data['untagged']
        pvid = ports[key].get('pvid')
        if native & data['tagged'] or len(native) > 1 or (native and str(next(iter(native))) != str(pvid)):
            native = set()
        if native or data['tagged'] - data['untagged']:
            yield dict(interface=key[1], bridge_interface=key[0], tagged_vlans=sorted(data['tagged'] - data['untagged']),
                       untagged_vlan=next(iter(native), None), pvid=pvid, membership_complete=False)


def normalize(snapshots, inventory, log):
    raw = {k[len(PREFIX):-5]: snapshots.pop(k) for k in KEYS if k in snapshots}
    tables = {k: v['rows'] for k, v in raw.items()}
    first = raw.get('hosts', {})
    count = first.get('pages', 1)
    if type(count) is not int or not 1 <= count <= 8 or any(
            not first.get('batch') or raw.get('hosts'+str(i), {}).get('batch') != first['batch'] for i in range(1, count)):
        tables.pop('hosts', None)
        log.warning('Incomplete SSH bridge host pages ignored.')
    elif first:
        tables['hosts'] = first['rows'] + [r for i in range(1, count) for r in tables['hosts'+str(i)]]

    def add(key, rows):
        if rows and key not in snapshots:
            snapshots[key] = dict(rows=rows, coverage='ssh_observed', row_count=len(rows), schema_version=1)

    for r in tables.get('hardware', []):
        if r.get('model'):
            inventory.update(model=r['model'], vendor='MikroTik')
        if r.get('serial-number'):
            inventory['serialno_a'] = r['serial-number']
    add('std.snmp.inventory.interfaces.json', [
        dict(interface=r['name'], interface_mac=r.get('mac-address'), mtu=r.get('actual-mtu'),
             if_type={'bridge':209, 'bond':161, 'bonding':161, 'vlan':135, 'vrrp':53}.get(r.get('type')))
        for r in tables.get('interfaces', []) if r.get('name')])
    # Merge SSH relationships even when SNMP already supplied the interface table.
    vlan_rows = {r['name']: r for r in tables.get('interfaces',[]) if r.get('name') and r.get('parent_interface')}
    for row in snapshots.get('std.snmp.inventory.interfaces.json',{}).get('rows',[]):
        vlan = vlan_rows.get(row.get('interface'))
        if vlan:
            row.update(parent_interface=vlan['parent_interface'], vlan_id=vlan.get('vlan_id'))
    addresses = []
    for r in tables.get('addresses', []):
        if yes(r.get('disabled')) or yes(r.get('invalid')) or not r.get('interface'):
            continue
        try:
            ip = IPv4Interface(r.get('address', ''))
        except (TypeError, ValueError):
            continue
        addresses.append(dict(interface=r['interface'], ipv4=str(ip.ip), cidr=str(ip), prefix_length=ip.network.prefixlen))
    add('std.snmp.inventory.ipv4.json', addresses)
    if addresses and snapshots['std.snmp.inventory.ipv4.json'].get('coverage') == 'ssh_observed':
        snapshots['std.snmp.inventory.ipv4.json']['_clock'] = raw['addresses'].get('_clock', 0)
    bond_members = merge_bonds(snapshots, tables.get('bonds', []), log)
    add('mikrotik.inventory.bridge-vlans.json', list(memberships(tables)))
    add(REVIEW, [dict(r, evidence=t, _clock=raw[t].get('_clock', 0)) for t in ('hosts', 'neighbors', 'lacp', 'arp') for r in tables.get(t, [])])

    return bond_members


def merge_bonds(snapshots, bonds, log):
    # RouterOS knows configured slaves even when SNMP only identifies the LAG.
    claims = {}
    for bond in bonds:
        name = bond.get('name')
        if not name or yes(bond.get('disabled')):
            continue
        for member in names(bond.get('slaves')):
            if member != name:
                claims.setdefault(member, set()).add(name)
    members = {m:next(iter(parents)) for m,parents in claims.items() if len(parents)==1}
    for m in claims.keys() - members.keys():
        log.warning('Ignoring conflicting RouterOS bonding memberships for %s',m)
    if not members:
        return {}
    lag = snapshots.setdefault('std.snmp.inventory.lag.json',
        dict(rows=[],coverage='ssh_observed',schema_version=1))
    # Keep SNMP ifIndexes and aggregate identities. Replace only the rows for
    # members explicitly assigned by an unambiguous SSH snapshot.
    indices = {}
    for snap in (snapshots.get('std.snmp.inventory.interfaces.json',{}).get('rows',[]),
                 lag.get('aggregators',[])):
        for row in snap:
            if row.get('interface') and row.get('if_index'):
                indices[row['interface']] = row['if_index']
    kept = []
    for row in lag['rows']:
        member = row.get('member_interface')
        if member not in members:
            kept.append(row)
            continue
        if row.get('member_if_index'):
            indices.setdefault(member,row['member_if_index'])
        if row.get('aggregate_interface') == members[member] and row.get('aggregate_if_index'):
            indices.setdefault(members[member],row['aggregate_if_index'])
    for member,bond in members.items():
        kept.append(dict(status='attached',source='routeros_ssh',aggregate_interface=bond,
                         aggregate_if_index=indices.get(bond,bond),member_interface=member,
                         member_if_index=indices.get(member,member)))
        log.debug('SSH bond membership: %s -> %s',member,bond)
    lag.update(rows=kept,row_count=len(kept))
    return members

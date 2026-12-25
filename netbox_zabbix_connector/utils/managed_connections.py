"""Apply verified physical cables while protecting operator-owned endpoints."""
from collections import defaultdict
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone
from dcim.models import Cable, Interface, MACAddress, Device
from .connection_inventory import lldp_pairs, normalized_mac, port_name
from .routeros import REVIEW, yes
from .subnet_peers import free, pairs
from .topology import endpoint, endpoints, resolve, tunnel, unique


def trunk_index(ports, observations, names, log):
    # Only collapse a VLAN chain when it reaches one LAG on the same device.
    def lookup(dev, name):
        matches = names.get((dev,port_name(name)), ())
        return matches[0] if len(matches) == 1 else None

    tagged = defaultdict(set)
    for dev,tables in observations.items():
        for row in tables.get('_health',{}).get('memberships',[]):
            for vid in row.get('tagged_vlans') or ():
                tagged[dev,row.get('bridge_interface'),str(vid)].add(row.get('interface'))
    trunks = {}
    for idx,port in ports.items():
        dev = port.device_id
        meta = observations.get(dev,{}).get('_health',{})
        reported = meta.get('vlan_parents',{})
        current, visited, vid = port, set(), None
        chain = []
        while current and current.pk not in visited and current.device_id == dev:
            visited.add(current.pk)
            chain.append(current.name)
            if current.type == 'lag':
                trunks[idx] = current.pk
                if idx != current.pk and not port.lag_id:
                    log.debug('VLAN MAC mapping device %s VID=%s: %s',dev,vid,' -> '.join(chain))
                break
            if current.lag_id:
                current = ports.get(current.lag_id)
            elif current.name in reported:
                name,tag = reported[current.name]
                if tag not in (None,''):
                    vid = tag
                # A VRRP layer has a parent but no VLAN tag. Keep the outer
                # VLAN ID until the bridge filtering table resolves its trunk.
                while name in reported and name not in chain and (dev,port_name(name)) not in names:
                    chain.append(name)
                    name,tag = reported[name]
                    if tag not in (None,''):
                        vid = tag
                current = lookup(dev,name)
                if current is None and name not in chain and (dev,name,str(vid)) in tagged:
                    chain.append(name)
                    choices = tagged[dev,name,str(vid)]
                    current = lookup(dev,next(iter(choices))) if len(choices)==1 else None
            elif current.type == 'bridge' or getattr(current,'router_type','') == 'bridge':
                choices = tagged[dev,current.name,str(vid)]
                current = lookup(dev,next(iter(choices))) if len(choices)==1 else None
            elif getattr(current,'parent_id',None):
                current = ports.get(current.parent_id)
            else:
                break
        if getattr(log,'debug_enabled',False) and idx not in trunks and port.name in reported:
            parent, vlan = reported[port.name]
            log.debug('VLAN %s %s parent=%s: no unique LAG, checked interfaces=%s',
                      vlan,endpoint(ports,idx),parent,endpoints(ports,visited))
    by_vid = {}
    for (dev,bridge,vid),choices in tagged.items():
        if len(choices) != 1:
            log.debug('Skipping ambiguous VLAN %s on device %s bridge %s: %s tagged ports',
                      vid,dev,bridge,len(choices))
            continue
        target = lookup(dev,next(iter(choices)))
        if target and target.pk in trunks:
            by_vid[dev,bridge,vid] = trunks[target.pk]
        elif getattr(log,'debug_enabled',False):
            log.debug('VLAN %s device #%s bridge %s: tagged port %s missing, ambiguous or not a LAG',
                      vid,dev,bridge,next(iter(choices)))
    return trunks, by_vid


def lacp_identity(actor, key, partner, partner_key, *, allow_partial=False):
    def number(raw):
        if raw in ('',None):
            return None
        text = str(raw).strip().lower()
        return int(text, 16 if text.startswith('0x') else 10)
    try:
        local, remote = normalized_mac(actor), normalized_mac(partner)
        a, b = number(key), number(partner_key)
        if not remote or local == remote or any(n is not None and not 0 < n <= 65535 for n in (a,b)):
            return None
        if actor and not local:
            return None
        if (local,a,b).count(None) <= int(allow_partial):
            return local, a, remote, b
    except (TypeError, ValueError):
        pass
    return None


def reciprocal_lags(samples, ports, max_skew, log):
    # A system ID can represent a whole switch, and two routers can use the
    # same operational key. Only the complete reversed tuple identifies a pair.
    index = defaultdict(set)
    for idx, identities in samples.items():
        if len(identities) == 1:
            index[next(iter(identities))].add(idx)
        else:
            log.debug('LACP %s: inconsistent member reports, skipping',endpoint(ports,idx))
    pairs = set()
    for signature, local in index.items():
        remote = index.get(signature[2:] + signature[:2],set())
        if len(local) != 1 or len(remote) != 1:
            log.debug('LACP %s identity %s: no unique reciprocal match (%s)',endpoints(ports,local),signature,len(remote))
            continue
        a,b = next(iter(local)),next(iter(remote))
        clocks = samples[a][signature] + samples[b][signature[2:] + signature[:2]]
        if ports[a].device_id == ports[b].device_id or max(clocks)-min(clocks) > max_skew:
            log.debug('LACP %s skipped: same device or samples outside time difference limit',endpoints(ports,(a,b)))
            continue
        pairs.add(tuple(sorted((a,b))))
    return pairs


def complete_lacp(samples, partial, snmp, ports, owners, unavailable, max_skew, log):
    # Index every three-field projection of a full switch report. A key on
    # its own never identifies a router or a port-channel.
    options = defaultdict(set)
    for idx in snmp:
        if len(samples[idx]) != 1:
            continue
        signature = next(iter(samples[idx]))
        reverse = signature[2:] + signature[:2]
        for pos in (0,1,3):
            projection = reverse[:pos] + (None,) + reverse[pos+1:]
            options[projection].add((idx,reverse))
    for idx, reports in partial.items():
        if len(reports) != 1:
            log.debug('LACP %s: inconsistent partial member identities',endpoint(ports,idx))
            continue
        report, timestamps = next(iter(reports.items()))
        candidates = options.get(report,set())
        if len(candidates) != 1:
            log.debug('LACP %s partial identity %s: %s switch matches',endpoint(ports,idx),report,len(candidates))
            continue
        peer, full = next(iter(candidates))
        if ports[peer].device_id == ports[idx].device_id:
            continue
        if not report[0]:
            # Reject a switch-reported partner known to belong elsewhere.
            mac = full[0]
            if mac in unavailable or any(ports[i].device_id != ports[idx].device_id for i in owners.get(mac,())):
                log.debug('LACP %s: switch partner MAC %s has conflicting ownership',endpoint(ports,idx),mac)
                continue
        times = timestamps + samples[peer][full[2:] + full[:2]]
        if max(times)-min(times) > max_skew:
            continue
        samples[idx][full].extend(timestamps)
        log.debug('LACP %s partial identity %s completed by %s as %s',endpoint(ports,idx),report,endpoint(ports,peer),full)


def discover(ports, observations, log, *, max_age, max_skew):
    log.debug('Discovery thresholds: maximum snapshot age %ss, maximum MAC sample difference %ss',max_age,max_skew)
    debug = getattr(log, 'debug_enabled', False)
    now = int(timezone.now().timestamp())
    names = defaultdict(list)
    for p in ports.values():
        names[p.device_id, port_name(p.name)].append(p)
        if debug:
            p._trace_device = observations.get(p.device_id,{}).get('_health',{}).get('device_name')
    trunks, by_vid = trunk_index(ports, observations, names, log)
    owners, learned = defaultdict(set), defaultdict(set)
    arp = defaultdict(set)
    clocks, reports, neighbors = {}, {}, set()
    partners = []
    samples = defaultdict(lambda: defaultdict(list))
    partial = defaultdict(lambda: defaultdict(list))
    snmp, unavailable = set(), set()
    bond_ids = defaultdict(list)
    observed_members = set()
    for dev, tables in observations.items():
        meta = tables.get('_health',{})
        if debug:
            log.debug('Discovery device %s (#%s): tables=%s, healthy=%s',
                      meta.get('device_name') or '?',dev,', '.join(k for k in tables if k != '_health') or 'none',
                      meta.get('healthy'))
        for name in meta.get('lacp_bonds',[]):
            bond_ports = names[dev,port_name(name)]
            actor = normalized_mac(meta.get('bond_macs',{}).get(name))
            when = meta.get('bond_times',{}).get(name,0)
            member_time = meta.get('bond_members_clock',0)
            if (actor and len(bond_ports)==1 and bond_ports[0].type=='lag'
                    and 0 <= now-when <= max_age and 0 <= now-member_time <= max_age):
                bond_ids[actor].append((bond_ports[0].pk,when,member_time))
        lag_clock = meta.get('lag_clock',0)
        if 0 <= now-lag_clock <= max_age:
            for agg in meta.get('lacp_aggregates',[]):
                matches = names[dev,port_name(agg.get('interface'))]
                identity = lacp_identity(agg.get('actor_system'),agg.get('actor_key'),
                                         agg.get('partner_system'),agg.get('partner_key'))
                if identity and len(matches)==1 and matches[0].type=='lag':
                    samples[matches[0].pk][identity].append(lag_clock)
                    snmp.add(matches[0].pk)
                elif debug:
                    log.debug('LACP device #%s aggregate %s: incomplete system IDs/keys or unresolved interface',
                              dev,agg.get('interface'))
        for key, snap in tables.items():
            clock = snap.get('_clock', 0)
            if key == REVIEW:
                # Only explicit protocol and port names establish member-level adjacency.
                for r in snap['rows']:
                    when = r.get('_clock', 0)
                    if r.get('evidence') == 'lacp' and 0 <= now-when <= max_age:
                        matches = names[dev, port_name(r.get('port'))]
                        mac = normalized_mac(r.get('partner-sys-id'))
                        idx = matches[0].lag_id if len(matches)==1 else None
                        times = [when]
                        member_clock = meta.get('bond_members_clock',0)
                        if not idx and len(matches)==1 and 0 <= now-member_clock <= max_age:
                            parent = meta.get('bond_members',{}).get(matches[0].name)
                            choices = names.get((dev,port_name(parent)),()) if parent else ()
                            if len(choices)==1 and choices[0].type=='lag':
                                idx = choices[0].pk
                                times.append(member_clock)
                                log.debug('LACP SSH membership fallback: %s -> %s',
                                          endpoint(ports,matches[0].pk),endpoint(ports,idx))
                        if idx:
                            observed_members.add(idx)
                        if idx and mac:
                            bond = ports.get(idx)
                            if not bond or bond.type != 'lag':
                                continue
                            flags = [r.get(f) for f in ('flags','partner-flags') if r.get(f)]
                            if any('S' not in f or 'F' in f or 'E' in f for f in flags):
                                log.debug('LACP member %s skipped: not synchronized',endpoint(ports,matches[0].pk))
                                continue
                            partners.append((idx, mac))
                            actor = meta.get('bond_macs',{}).get(bond.name)
                            if actor:
                                bond_clock = meta.get('bond_times',{}).get(bond.name,0)
                                if not 0 <= now-bond_clock <= max_age:
                                    log.debug('LACP %s skipped: stale bond MAC',endpoint(ports,idx))
                                    continue
                                times.append(bond_clock)
                            identity = lacp_identity(actor,r.get('key'),mac,r.get('partner-key'),allow_partial=True)
                            if identity:
                                target = partial if None in identity else samples
                                target[idx][identity].extend(times)
                        elif debug:
                            log.debug('LACP device #%s member=%s partner=%s skipped: member matches=%s, missing LAG or invalid partner MAC',
                                      dev,r.get('port'),mac,len(matches))
                    if (r.get('evidence') != 'neighbors' or not r.get('interface-name')
                            or not 0 <= now-when <= max_age or not any(
                                proto in str(r.get('discovered-by','')).lower() for proto in ('lldp','cdp'))):
                        continue
                    entry = dict(local_interface=r.get('interface'), remote_system_name=r.get('identity'),
                                 remote_port_id=r['interface-name'], remote_chassis_mac=r.get('mac-address'))
                    for a,b in lldp_pairs(Device.objects.get(pk=dev), {'rows':[entry]}, log):
                        if a.pk in ports and b.pk in ports:
                            neighbors.add((a.pk,b.pk))
                            reports[a.pk] = when
            if '.lldp.' in key and 0 <= now-clock <= max_age:
                for a,b in lldp_pairs(Device.objects.get(pk=dev), snap, log):
                    if a.pk in ports and b.pk in ports:
                        neighbors.add((a.pk,b.pk))
                        reports[a.pk] = clock
                continue
            if key != REVIEW and '.fdb.' not in key:
                continue
            for r in snap['rows']:
                source = r.get('evidence') if key == REVIEW else key
                if key == REVIEW:
                    if source not in ('hosts','arp'):
                        continue
                    clock = r.get('_clock', 0)
                raw = r.get('mac') or r.get('mac-address')
                name = r.get('on-interface') or r.get('interface')
                vid = str(r.get('vid') or r.get('vlan_id') or r.get('vlan') or '')
                if debug:
                    parent, vlan = meta.get('vlan_parents',{}).get(name,(None,None))
                    trace = (f"{meta.get('device_name') or '?'} (#{dev}) source={source} port={name} "
                             f"VLAN={vid or vlan or 'unknown'} parent={parent or '-'} MAC={raw}")
                if key == REVIEW and (yes(r.get('local')) or yes(r.get('invalid'))):
                    if debug:
                        log.debug('%s skipped: local or invalid entry',trace)
                    continue
                if not 0 <= now-clock <= max_age:
                    if debug:
                        log.debug('%s skipped: sample age %.0fs outside 0–%ss',trace,now-clock,max_age)
                    continue
                mac = normalized_mac(raw)
                matches = names[dev, port_name(name)]
                if len(matches) != 1 or not mac or int(mac[:2],16) & 1:
                    if debug:
                        log.debug('%s skipped: %s',trace, f'{len(matches)} matching interfaces' if len(matches)!=1
                                  else 'invalid or multicast MAC')
                    continue
                port = matches[0]
                idx = by_vid.get((dev,port.name,vid), trunks.get(port.pk,port.lag_id or port.pk))
                is_lag = idx in ports and ports[idx].type == 'lag'
                if debug:
                    log.debug('%s -> %s %s; age=%.0fs',trace,'parent LAG' if is_lag else 'no LAG; effective port',
                              endpoint(ports,idx),now-clock)
                if key == REVIEW and source == 'arp':
                    if is_lag:
                        arp[idx].add((mac,clock))
                    elif debug:
                        log.debug('%s skipped: ARP requires a resolved LAG',trace)
                    continue
                learned[idx].add(mac)
                clocks[idx] = min(clocks.get(idx, clock), clock)
    # A routed MikroTik VLAN may have ARP instead of bridge host rows.
    # Allow it to corroborate a fresh FDB observation on the switch.
    fdb_ports = set(learned)
    for idx,entries in arp.items():
        if idx not in fdb_ports:
            learned[idx].update(m for m,_ in entries)
            clocks[idx] = min(t for _,t in entries)
        elif debug:
            log.debug('ARP on %s ignored: forwarding table already present',endpoint(ports,idx))
    if learned or partners:
        ct = ContentType.objects.get_for_model(Interface)
        seen = set().union(*learned.values()) | {m for _,m in partners}
        if partial:
            seen.update(identity[2] for i in snmp for identity in samples[i])
        for i,m in MACAddress.objects.filter(assigned_object_type=ct, mac_address__in=list(seen)).values_list(
                'assigned_object_id','mac_address'):
            mac = normalized_mac(m)
            if i in ports:
                owners[mac].add(trunks.get(i,i))
                if debug:
                    log.debug('MAC %s owner %s -> effective owner %s',mac,endpoint(ports,i),endpoint(ports,trunks.get(i,i)))
            else:
                unavailable.add(mac)
                if debug:
                    log.debug('MAC %s excluded: owner interface #%s outside successful inventory batch',mac,i)
        for mac in unavailable:
            owners.pop(mac,None)
    for local,mac in partners:
        remote = {ports[i].lag_id or i for i in owners[mac] if ports[i].device_id != ports[local].device_id}
        if len(remote) == 1 and ports[next(iter(remote))].type == 'lag':
            neighbors.add((local, next(iter(remote))))
        if debug:
            log.debug('LACP %s partner MAC %s -> %s: %s',endpoint(ports,local),mac,endpoints(ports,remote),
                      'unique LAG' if len(remote)==1 and ports[next(iter(remote))].type=='lag' else 'no unique remote LAG')
    log.debug('Topology: %s learned ports, %s resolved neighbor reports', len(learned), len(neighbors))
    edges = resolve(ports, owners, learned, clocks, neighbors, log, fdb_ports, max_skew=max_skew)
    # A switch may be the sole source of operational keys. Require a
    # one-to-one partner-system match to a fresh, enabled 802.3ad bond.
    switches = defaultdict(list)
    for idx in snmp:
        if len(samples[idx]) == 1:
            signature = next(iter(samples[idx]))
            switches[signature[2]].append((idx,signature))
    for actor,local_bonds in bond_ids.items():
        if len(local_bonds)!=1 or len(switches[actor])!=1:
            continue
        idx,when,member_time = local_bonds[0]
        peer,signature = switches[actor][0]
        if idx in observed_members or idx in samples or ports[idx].device_id == ports[peer].device_id:
            continue
        times = [when,member_time] + samples[peer][signature]
        if max(times)-min(times) <= max_skew:
            samples[idx][signature[2:] + signature[:2]].extend((when,member_time))
            log.debug('Switch partner system %s uniquely identifies SSH bond %s',actor,endpoint(ports,idx))
    if partial:
        complete_lacp(samples,partial,snmp,ports,owners,unavailable,max_skew,log)
    confirmed = reciprocal_lags(samples,ports,max_skew,log)
    if samples:
        matched = {i for pair in confirmed for i in pair}
        for pair in list(edges):
            if edges[pair] == 'lag' and (matched.intersection(pair) or all(i in samples for i in pair)):
                del edges[pair]
        for pair in confirmed:
            edges[pair] = 'lag'
            log.debug('Reciprocal LACP system IDs and keys confirmed %s',endpoints(ports,pair))
    return edges, {i:clocks[i] for i in fdb_ports}, reports


def reconcile(ports, observations, rows, disabled, blocked, log, counts, settings):
    max_skew = settings.mac_max_skew_minutes * 60
    state = settings.topology_state.get('cables', {})
    health = {d:t.get('_health', {}) for d,t in observations.items()}
    for p in ports.values():
        p.router_type = health.get(p.device_id,{}).get('router_types',{}).get(p.name,'')
    edges, clocks, reports = discover(
        {i:p for i,p in ports.items() if p.device_id in observations}, observations, log,
        max_age=settings.snapshot_max_age_minutes * 60, max_skew=max_skew)
    managed = {}
    keep = {}
    for cable in Cable.objects.select_for_update().filter(pk__in=list(state)):
        record = state[str(cable.pk)]
        a,b = record['ports']
        if a not in ports or b not in ports:
            keep[str(cable.pk)] = record
            continue
        if (record['updated'] == cable.last_updated.isoformat() and record['label'] == cable.label
                and all(i in ports and ports[i].cable_id == cable.pk for i in (a,b))):
            managed[a,b] = cable
    # SSH addresses are additive. A new non-empty list on the same tunnel
    # supersedes an older address still retained in NetBox.
    reported = defaultdict(set)
    for d,data in health.items():
        if data.get('healthy'):
            for name,ip in data.get('addresses',()):
                reported[d,name].add(ip)
    rows[:] = [row for row in rows if row[3] not in ports or not tunnel(ports[row[3]])
               or not (ips := reported.get((ports[row[3]].device_id, ports[row[3]].name)))
               or str(row[2]).split('/')[0] in ips]
    from .managed_tunnels import reconcile_tunnels
    tunnels, terminated = reconcile_tunnels(
        ports, pairs(rows,ports), disabled, blocked, health,
        settings.topology_state.get('tunnels',{}), counts, log)
    desired = {k:v for k,v in edges.items() if v != 'lag' and not terminated.intersection(k)}
    claimed = {i for pair in edges for i in pair}
    for k,cable in managed.items():
        pk = str(cable.pk)
        record = state[pk]
        source = record['source']
        devs = [ports[i].device_id for i in k]
        healthy = all(health.get(d,{}).get('healthy') for d in devs)
        if source == 'lldp':
            confirmed = any(i in reports for i in k) and k not in edges
        else:
            confirmed = all(i in clocks for i in k) and abs(clocks[k[0]]-clocks[k[1]]) <= max_skew and k not in edges
        if k not in edges and claimed.intersection(k):
            confirmed = True
        if k in desired or not healthy or not confirmed:
            keep[pk] = record
            continue
        log.info('Retiring managed cable %s (%s) between interfaces %s', pk, source, k)
        cable.delete()
        for i in k:
            ports[i].refresh_from_db()
    for k,source in desired.items():
        a,b = [ports[i] for i in k]
        if k in managed or not free(a) or not free(b):
            continue
        try:
            with transaction.atomic():
                cable = Cable(a_terminations=[a], b_terminations=[b], status='connected',
                              label=f'ZBX-AUTO:{source}:{a.pk}:{b.pk}')
                cable.full_clean()
                cable.save()
                cable.refresh_from_db()
                for p in (a,b):
                    p.refresh_from_db()
                    if p.cable_id != cable.pk:
                        raise ValueError('NetBox did not assign the expected termination')
                keep[str(cable.pk)] = dict(ports=list(k), label=cable.label, source=source,
                                           updated=cable.last_updated.isoformat())
                counts['created'] = counts.get('created',0) + 1
                log.info('Created managed %s cable #%s: %s to %s',source,cable.pk,a,b)
        except Exception as exc:
            for p in (a,b):
                p.refresh_from_db()
            log.warning('Cannot cable %s to %s: %s',a,b,exc)
    settings.topology_state = dict(cables=keep, tunnels=tunnels)
    settings.save(update_fields=['topology_state'])
    # A cable belongs to the members. Use its endpoints as independent
    # evidence of the parent relationship without consuming either LAG.
    members = defaultdict(list)
    for p in ports.values():
        if p.cable_id:
            members[p.cable_id].append(p)
    parents = set()
    wired = set()
    for ends in members.values():
        if len(ends) != 2 or not all(p.lag_id in ports for p in ends):
            continue
        pair = tuple(sorted(p.lag_id for p in ends))
        if ports[pair[0]].device_id == ports[pair[1]].device_id:
            continue
        if all(ports[i].type == 'lag' and ports[i].device_id in observations for i in pair):
            wired.add(pair)
            parents.update(pair)
    candidates = unique(wired) | {k for k,v in edges.items() if v == 'lag' and not parents.intersection(k)}
    lags = {k for k in candidates if all(free(ports[i]) for i in k)}
    if getattr(log,'debug_enabled',False):
        inferred = {k for k,v in edges.items() if v == 'lag'}
        for pair in wired | inferred:
            if pair not in candidates:
                reason = ('conflicting member cable peers' if pair in wired
                          else 'member cables point to another aggregate')
            elif pair not in lags:
                reason = 'occupied: ' + ', '.join(
                    f'{endpoint(ports,i)} {attr}' for i in pair
                    for attr in ('cable_id','wireless_link_id','_path_id','mark_connected')
                    if getattr(ports[i],attr,None))
            else:
                reason = 'member cable evidence' if pair in wired else 'neighbor or MAC evidence'
            log.debug('LAG candidate %s: %s', endpoints(ports,pair),reason)
    return lags, clocks, health

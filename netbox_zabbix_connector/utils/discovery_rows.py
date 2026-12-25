"""Match stored observations against current interface assignments."""


def latest_observations(jobs, links):
    """Keep one complete set per source, newest job first."""
    seen = set()
    for position, job in enumerate(jobs):
        current = set()
        for source_index, row in enumerate(job.data.get('discovered_connections', [])):
            key = (row['server'], row['device'])
            if key in seen or key not in links:
                continue
            if row.get('link_id') and row['link_id'] != links[key]:
                continue
            current.add(key)
            yield dict(row, source_job=job.pk, source_index=source_index, previous=position > 0, observed=job.completed)
        seen.update(current)


def available(rows, servers, devices, interfaces):
    for index, row in enumerate(rows):
        if row['server'] not in servers or row['device'] not in devices:
            continue
        if row['remote'] and row['remote'] not in devices:
            continue
        local = interfaces.get((row['device'], row['local']))
        peer = interfaces.get((row['remote'], row['peer']))
        if local and local.cable_id:
            continue
        # A MAC owner is a hint. Its cable may terminate on a third device.
        busy = bool(peer and peer.cable_id)
        if busy:
            peer = None
        yield dict(row, index=index, router=devices[row['device']], target=devices.get(row['remote']),
                   local_port=local, peer_port=peer, peer_busy=busy)

def action_key(row, physical):
    local = row['local_port']
    if not row['target'] and (row['previous'] or not local or not physical(local)):
        return None
    return f"{row['source_job']}-{row['source_index']}-{local.pk if local else 0}"


def filter_rows(rows, device='', owner='', known=False):
    return [row for row in rows
            if (not device or str(row['device']) == device)
            and (not owner or (row['remote'] and str(row['remote']) == owner))
            and (not known or row['remote'])]


def cable_initial(row):
    initial = {'device': row['remote']}
    for key, port in [('local_interface', row['local_port']), ('interface', row['peer_port'])]:
        if port and not port.cable_id:
            initial[key] = port.pk
    return initial

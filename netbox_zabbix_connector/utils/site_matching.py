"""Site suggestions for manual and automatic Zabbix inventory."""


def match_site(host, sites):
    """Return the unique longest visible slug contained in the technical hostname."""
    hostname = (host.get('host') or host.get('name') or '').casefold()
    best = None
    length = 0
    for pk, slug in sites:
        if not slug:
            continue
        key = slug.casefold()
        if len(key) < length or key not in hostname:
            continue
        best = pk if len(key) > length else None
        length = len(key)
    return best


def should_move(mode, current, default, matched):
    return bool(mode == 'link' and default and current == default and matched and matched != current)

def inventory_site(host, current, default, sites):
    """Return a replacement site only for a device still on the configured default."""
    if not default or current != default:
        return None
    matched = match_site(host, sites)
    return matched if should_move('link', current, default, matched) else None

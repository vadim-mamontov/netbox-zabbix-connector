"""Keep only applied selection filters in the current user's NetBox preferences."""
from urllib.parse import urlencode, parse_qsl

FIELDS = {
    'to': ('server', 'q', 'serial', 'site_id', 'role_id', 'status', 'linked'),
    'from': ('server', 'q', 'serial', 'hostgroups', 'unlinked_only', 'ip', 'tag', 'tag_value', 'kind'),
}


def stored_query(config, direction):
    value = config.get('netbox_zabbix_connector.filters.' + direction, '')
    pairs = [(k, v) for k, v in parse_qsl(value or '') if k in FIELDS[direction]]
    return urlencode(pairs)


def remember(config, direction, params):
    value = urlencode([(key, v) for key in FIELDS[direction] for v in params.getlist(key) if v])
    key = 'netbox_zabbix_connector.filters.' + direction
    if config.get(key, '') != value:
        config.set(key, value, commit=True)

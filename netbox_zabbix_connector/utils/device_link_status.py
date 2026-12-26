"""Live status of the linked Zabbix hosts on the device and edit tabs."""
from datetime import datetime, timezone
import logging
from urllib.parse import urlencode, urlsplit

from django.utils.translation import gettext_lazy as _
from netbox_zabbix_connector.utils import ZabbixConnection

logger = logging.getLogger(__name__)


def latest_pings(api, ids):
    results = {}
    try:
        rows = api.item.get(hostids=ids, search={'key_': 'icmpping'}, startSearch=True,
                            filter={'status': 0, 'state': 0},
                            output=['hostid', 'key_', 'lastclock', 'lastvalue'])
        for row in rows:
            key = row['key_']
            # Exclude loss, latency and checks with an explicit alternate target.
            if key not in ('icmpping', 'icmpping[]') and not key.startswith('icmpping[,'):
                continue
            stamp = int(row.get('lastclock') or 0)
            hostid = str(row['hostid'])
            value = str(row.get('lastvalue'))
            if stamp > 0 and value in ('0', '1'):
                when = datetime.fromtimestamp(stamp, timezone.utc)
                if hostid not in results or when > results[hostid]['when']:
                    results[hostid] = {'when': when, 'up': value == '1'}
    except Exception:
        logger.warning('Unable to retrieve ICMP results for linked hosts', exc_info=True)
    return results


def host_url(base, hostid):
    try:
        url = urlsplit(base)
        if url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password:
            return ''
        path = url.path.rstrip('/').removesuffix('/api_jsonrpc.php').removesuffix('/zabbix.php')
        query = urlencode({'action': 'latest.view', 'filter_set': 1, 'hostids[]': hostid})
        return url._replace(path=path + '/zabbix.php', query=query, fragment='').geturl()
    except ValueError:
        return ''


def check_link_hosts(link):
    if not link:
        return []
    children = list(link.dependent_hosts.all())
    links = [link, *children]
    for item in links:
        item.remote_url = host_url(link.zabbixserver.url, item.hostid)
        item.remote_interfaces = []
        item.remote_ping = None
        item.remote_status = _('Unable to verify')
    try:
        with ZabbixConnection(link.zabbixserver) as api:
            rows = api.host.get(hostids=[item.hostid for item in links], output=['hostid', 'status'],
                                selectInterfaces=['type', 'ip', 'dns', 'useip', 'available'])
            hosts = {str(row['hostid']): row for row in rows}
            pings = latest_pings(api, list(hosts)) if hosts else {}
    except Exception:
        logger.exception('Unable to verify linked Zabbix hosts')
        return children

    methods = {'1': _('Agent'), '2': 'SNMP', '3': 'IPMI', '4': 'JMX'}
    states = {'1': _('Available'), '2': _('Unavailable')}
    for item in links:
        host = hosts.get(str(item.hostid))
        if not host:
            item.remote_status = _('Missing (or not visible to API user)')
            continue
        item.remote_status = {'0': _('Monitored'), '1': _('Disabled')}.get(str(host.get('status')), _('Exists'))
        item.remote_ping = pings.get(str(item.hostid))
        for interface in host.get('interfaces', []):
            item.remote_interfaces.append({
                'method': methods.get(str(interface.get('type')), _('Other')),
                'ip': interface.get('ip'),
                'dns': interface.get('dns') if str(interface.get('useip')) == '0' else '',
                'availability': states.get(str(interface.get('available')), _('Unknown')),
            })
    return children

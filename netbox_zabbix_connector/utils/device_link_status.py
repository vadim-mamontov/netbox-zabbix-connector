from django.utils.translation import gettext_lazy as _
import logging
from netbox_zabbix_connector.utils import ZabbixConnection

logger = logging.getLogger(__name__)


def check_link_hosts(link):
    """Annotate links with current remote visibility, using one API request."""
    if not link:
        return []
    children = list(link.dependent_hosts.all())
    links = [link, *children]
    try:
        with ZabbixConnection(link.zabbixserver) as api:
            hosts = api.host.get(hostids=[item.hostid for item in links], output=['hostid'])
        existing = {str(host['hostid']) for host in hosts}
        for item in links:
            item.remote_status = _('Exists') if item.hostid in existing else _('Missing (or not visible to API user)')
    except Exception:
        logger.exception('Unable to verify linked Zabbix hosts')
        for item in links:
            item.remote_status = _('Unable to verify')
    return children

from django.utils.translation import gettext_lazy as _
from netbox_zabbix_connector.utils import get_zabbixassignments_for_request
from utilities.views import ViewTab

__all__ = ('ZabbixTabMixin',)


class ZabbixTabMixin:
    template_name = 'netbox_zabbix_connector/tabs/minimal.html'
    tab = ViewTab(label=_('Zabbix Connector'))

    def get_extra_context(self, request, instance):
        return get_zabbixassignments_for_request(instance, request)

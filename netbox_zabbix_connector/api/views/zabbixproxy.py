from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixProxySerializer
from netbox_zabbix_connector.filtersets import ZabbixProxyFilterSet
from netbox_zabbix_connector.models import ZabbixProxy

__all__ = ('ZabbixProxyViewSet',)


class ZabbixProxyViewSet(NetBoxModelViewSet):
    queryset = ZabbixProxy.objects.all()
    serializer_class = ZabbixProxySerializer
    filterset_class = ZabbixProxyFilterSet

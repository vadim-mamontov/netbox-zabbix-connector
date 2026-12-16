from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixProxyGroupSerializer
from netbox_zabbix_connector.filtersets import ZabbixProxyGroupFilterSet
from netbox_zabbix_connector.models import ZabbixProxyGroup

__all__ = ('ZabbixProxyGroupViewSet',)


class ZabbixProxyGroupViewSet(NetBoxModelViewSet):
    queryset = ZabbixProxyGroup.objects.all()
    serializer_class = ZabbixProxyGroupSerializer
    filterset_class = ZabbixProxyGroupFilterSet

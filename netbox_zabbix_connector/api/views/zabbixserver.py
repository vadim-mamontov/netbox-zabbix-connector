from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixServerSerializer
from netbox_zabbix_connector.filtersets import ZabbixServerFilterSet
from netbox_zabbix_connector.models import ZabbixServer

__all__ = ('ZabbixServerViewSet',)


class ZabbixServerViewSet(NetBoxModelViewSet):
    queryset = ZabbixServer.objects.all()
    serializer_class = ZabbixServerSerializer
    filterset_class = ZabbixServerFilterSet

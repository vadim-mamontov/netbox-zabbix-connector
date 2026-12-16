from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixHostInterfaceSerializer
from netbox_zabbix_connector.filtersets import ZabbixHostInterfaceFilterSet
from netbox_zabbix_connector.models import ZabbixHostInterface

__all__ = ('ZabbixHostInterfaceViewSet',)


class ZabbixHostInterfaceViewSet(NetBoxModelViewSet):
    queryset = ZabbixHostInterface.objects.all()
    serializer_class = ZabbixHostInterfaceSerializer
    filterset_class = ZabbixHostInterfaceFilterSet

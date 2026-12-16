from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixHostInventorySerializer
from netbox_zabbix_connector.filtersets import ZabbixHostInventoryFilterSet
from netbox_zabbix_connector.models import ZabbixHostInventory

__all__ = ('ZabbixHostInventoryViewSet',)


class ZabbixHostInventoryViewSet(NetBoxModelViewSet):
    queryset = ZabbixHostInventory.objects.all()
    serializer_class = ZabbixHostInventorySerializer
    filterset_class = ZabbixHostInventoryFilterSet

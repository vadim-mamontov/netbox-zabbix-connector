from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixMaintenanceSerializer
from netbox_zabbix_connector.filtersets import ZabbixMaintenanceFilterSet
from netbox_zabbix_connector.models import ZabbixMaintenance

__all__ = ('ZabbixMaintenanceViewSet',)


class ZabbixMaintenanceViewSet(NetBoxModelViewSet):
    queryset = ZabbixMaintenance.objects.all()
    serializer_class = ZabbixMaintenanceSerializer
    filterset_class = ZabbixMaintenanceFilterSet

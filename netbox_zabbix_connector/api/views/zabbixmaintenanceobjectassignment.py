from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixMaintenanceObjectAssignmentSerializer
from netbox_zabbix_connector.filtersets import ZabbixMaintenanceObjectAssignmentFilterSet
from netbox_zabbix_connector.models import ZabbixMaintenanceObjectAssignment

__all__ = ('ZabbixMaintenanceObjectAssignmentViewSet',)


class ZabbixMaintenanceObjectAssignmentViewSet(NetBoxModelViewSet):
    queryset = ZabbixMaintenanceObjectAssignment.objects.all()
    serializer_class = ZabbixMaintenanceObjectAssignmentSerializer
    filterset_class = ZabbixMaintenanceObjectAssignmentFilterSet

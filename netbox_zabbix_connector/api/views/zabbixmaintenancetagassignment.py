from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixMaintenanceTagAssignmentSerializer
from netbox_zabbix_connector.filtersets import ZabbixMaintenanceTagAssignmentFilterSet
from netbox_zabbix_connector.models import ZabbixMaintenanceTagAssignment

__all__ = ('ZabbixMaintenanceTagAssignmentViewSet',)


class ZabbixMaintenanceTagAssignmentViewSet(NetBoxModelViewSet):
    queryset = ZabbixMaintenanceTagAssignment.objects.all()
    serializer_class = ZabbixMaintenanceTagAssignmentSerializer
    filterset_class = ZabbixMaintenanceTagAssignmentFilterSet

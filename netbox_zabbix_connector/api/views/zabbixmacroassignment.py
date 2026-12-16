from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixMacroAssignmentSerializer
from netbox_zabbix_connector.filtersets import ZabbixMacroAssignmentFilterSet
from netbox_zabbix_connector.models import ZabbixMacroAssignment

__all__ = ('ZabbixMacroAssignmentViewSet',)


class ZabbixMacroAssignmentViewSet(NetBoxModelViewSet):
    queryset = ZabbixMacroAssignment.objects.all()
    serializer_class = ZabbixMacroAssignmentSerializer
    filterset_class = ZabbixMacroAssignmentFilterSet

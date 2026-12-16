from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixServerAssignmentSerializer
from netbox_zabbix_connector.filtersets import ZabbixServerAssignmentFilterSet
from netbox_zabbix_connector.models import ZabbixServerAssignment

__all__ = ('ZabbixServerAssignmentViewSet',)


class ZabbixServerAssignmentViewSet(NetBoxModelViewSet):
    queryset = ZabbixServerAssignment.objects.all()
    serializer_class = ZabbixServerAssignmentSerializer
    filterset_class = ZabbixServerAssignmentFilterSet

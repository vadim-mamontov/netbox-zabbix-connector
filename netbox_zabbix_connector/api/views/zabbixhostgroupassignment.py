from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixHostgroupAssignmentSerializer
from netbox_zabbix_connector.filtersets import ZabbixHostgroupAssignmentFilterSet
from netbox_zabbix_connector.models import ZabbixHostgroupAssignment

__all__ = ('ZabbixHostgroupAssignmentViewSet',)


class ZabbixHostgroupAssignmentViewSet(NetBoxModelViewSet):
    queryset = ZabbixHostgroupAssignment.objects.all()
    serializer_class = ZabbixHostgroupAssignmentSerializer
    filterset_class = ZabbixHostgroupAssignmentFilterSet

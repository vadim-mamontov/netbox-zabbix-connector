from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixConfigurationGroupAssignmentSerializer
from netbox_zabbix_connector.filtersets import ZabbixConfigurationGroupAssignmentFilterSet
from netbox_zabbix_connector.models import ZabbixConfigurationGroupAssignment

__all__ = ('ZabbixConfigurationGroupAssignmentViewSet',)


class ZabbixConfigurationGroupAssignmentViewSet(NetBoxModelViewSet):
    queryset = ZabbixConfigurationGroupAssignment.objects.all()
    serializer_class = ZabbixConfigurationGroupAssignmentSerializer
    filterset_class = ZabbixConfigurationGroupAssignmentFilterSet

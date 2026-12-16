from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixTemplateAssignmentSerializer
from netbox_zabbix_connector.filtersets import ZabbixTemplateAssignmentFilterSet
from netbox_zabbix_connector.models import ZabbixTemplateAssignment

__all__ = ('ZabbixTemplateAssignmentViewSet',)


class ZabbixTemplateAssignmentViewSet(NetBoxModelViewSet):
    queryset = ZabbixTemplateAssignment.objects.all()
    serializer_class = ZabbixTemplateAssignmentSerializer
    filterset_class = ZabbixTemplateAssignmentFilterSet

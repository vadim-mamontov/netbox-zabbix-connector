from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixTagAssignmentSerializer
from netbox_zabbix_connector.filtersets import ZabbixTagAssignmentFilterSet
from netbox_zabbix_connector.models import ZabbixTagAssignment

__all__ = ('ZabbixTagAssignmentViewSet',)


class ZabbixTagAssignmentViewSet(NetBoxModelViewSet):
    queryset = ZabbixTagAssignment.objects.all()
    serializer_class = ZabbixTagAssignmentSerializer
    filterset_class = ZabbixTagAssignmentFilterSet

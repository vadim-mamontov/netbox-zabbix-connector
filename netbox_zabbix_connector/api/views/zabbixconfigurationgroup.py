from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixConfigurationGroupSerializer
from netbox_zabbix_connector.filtersets import ZabbixConfigurationGroupFilterSet
from netbox_zabbix_connector.models import ZabbixConfigurationGroup

__all__ = ('ZabbixConfigurationGroupViewSet',)


class ZabbixConfigurationGroupViewSet(NetBoxModelViewSet):
    queryset = ZabbixConfigurationGroup.objects.all()
    serializer_class = ZabbixConfigurationGroupSerializer
    filterset_class = ZabbixConfigurationGroupFilterSet

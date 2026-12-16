from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixTemplateSerializer
from netbox_zabbix_connector.filtersets import ZabbixTemplateFilterSet
from netbox_zabbix_connector.models import ZabbixTemplate

__all__ = ('ZabbixTemplateViewSet',)


class ZabbixTemplateViewSet(NetBoxModelViewSet):
    queryset = ZabbixTemplate.objects.all()
    serializer_class = ZabbixTemplateSerializer
    filterset_class = ZabbixTemplateFilterSet

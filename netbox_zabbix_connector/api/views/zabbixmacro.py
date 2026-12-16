from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixMacroSerializer
from netbox_zabbix_connector.filtersets import ZabbixMacroFilterSet
from netbox_zabbix_connector.models import ZabbixMacro

__all__ = ('ZabbixMacroViewSet',)


class ZabbixMacroViewSet(NetBoxModelViewSet):
    queryset = ZabbixMacro.objects.all()
    serializer_class = ZabbixMacroSerializer
    filterset_class = ZabbixMacroFilterSet

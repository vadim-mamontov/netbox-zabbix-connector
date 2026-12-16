from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixTagSerializer
from netbox_zabbix_connector.filtersets import ZabbixTagFilterSet
from netbox_zabbix_connector.models import ZabbixTag

__all__ = ('ZabbixTagViewSet',)


class ZabbixTagViewSet(NetBoxModelViewSet):
    queryset = ZabbixTag.objects.all()
    serializer_class = ZabbixTagSerializer
    filterset_class = ZabbixTagFilterSet

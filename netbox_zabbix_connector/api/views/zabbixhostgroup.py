from netbox.api.viewsets import NetBoxModelViewSet

from netbox_zabbix_connector.api.serializers import ZabbixHostgroupSerializer
from netbox_zabbix_connector.filtersets import ZabbixHostgroupFilterSet
from netbox_zabbix_connector.models import ZabbixHostgroup

__all__ = ('ZabbixHostgroupViewSet',)


class ZabbixHostgroupViewSet(NetBoxModelViewSet):
    queryset = ZabbixHostgroup.objects.all()
    serializer_class = ZabbixHostgroupSerializer
    filterset_class = ZabbixHostgroupFilterSet

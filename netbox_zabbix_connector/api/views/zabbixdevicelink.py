from netbox.api.viewsets import NetBoxModelViewSet
from netbox_zabbix_connector.api.serializers import ZabbixDeviceLinkSerializer
from netbox_zabbix_connector.models import ZabbixDeviceLink

__all__ = ('ZabbixDeviceLinkViewSet',)


class ZabbixDeviceLinkViewSet(NetBoxModelViewSet):
    queryset = ZabbixDeviceLink.objects.select_related('device', 'zabbixserver', 'parent')
    serializer_class = ZabbixDeviceLinkSerializer
    http_method_names = ['get', 'head', 'options']

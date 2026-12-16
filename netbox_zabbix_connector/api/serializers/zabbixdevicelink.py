from rest_framework import serializers
from netbox.api.serializers import NetBoxModelSerializer
from netbox_zabbix_connector.models import ZabbixDeviceLink

__all__ = ('ZabbixDeviceLinkSerializer',)


class ZabbixDeviceLinkSerializer(NetBoxModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name='plugins-api:netbox_zabbix_connector-api:zabbixdevicelink-detail')

    class Meta:
        model = ZabbixDeviceLink
        fields = ('id', 'url', 'display', 'device', 'zabbixserver', 'hostid', 'host', 'name', 'parent', 'is_icmp', 'tags', 'custom_fields', 'created', 'last_updated')
        brief_fields = ('id', 'url', 'display', 'hostid', 'host', 'name')

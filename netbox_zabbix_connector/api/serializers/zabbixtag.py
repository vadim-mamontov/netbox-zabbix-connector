from rest_framework import serializers

from netbox.api.serializers import NetBoxModelSerializer

from netbox_zabbix_connector.models import ZabbixTag

__all__ = ('ZabbixTagSerializer',)


class ZabbixTagSerializer(NetBoxModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name='plugins-api:netbox_zabbix_connector-api:zabbixtag-detail')

    class Meta:
        model = ZabbixTag
        fields = (
            'url',
            'id',
            'display',
            'name',
            'description',
            'tag',
            'value',
        )
        brief_fields = (
            'url',
            'id',
            'display',
            'name',
            'tag',
        )

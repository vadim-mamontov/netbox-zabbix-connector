from rest_framework import serializers

from netbox.api.serializers import NetBoxModelSerializer

from netbox_zabbix_connector.api.serializers import SyncInfoSerializerMixin
from netbox_zabbix_connector.models import ZabbixServer

__all__ = ('ZabbixServerSerializer',)


class ZabbixServerSerializer(SyncInfoSerializerMixin, NetBoxModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name='plugins-api:netbox_zabbix_connector-api:zabbixserver-detail')
    zabbixurl = serializers.CharField(source='url', read_only=False)

    class Meta:
        model = ZabbixServer
        fields = (
            'url',
            'id',
            'display',
            'name',
            'description',
            'zabbixurl',
            'token',
            'validate_certs',
            'sync_enabled',
            'skip_version_check',
            'last_sync',
            'last_sync_state',
            'last_sync_message',
        )
        brief_fields = (
            'url',
            'id',
            'display',
            'name',
        )

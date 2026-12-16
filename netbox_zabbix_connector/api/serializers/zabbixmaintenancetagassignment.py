from rest_framework import serializers
from netbox.api.serializers import NetBoxModelSerializer

from netbox_zabbix_connector.models import ZabbixMaintenanceTagAssignment

__all__ = ('ZabbixMaintenanceTagAssignmentSerializer',)


class ZabbixMaintenanceTagAssignmentSerializer(NetBoxModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name='plugins-api:netbox_zabbix_connector-api:zabbixmaintenancetagassignment-detail')

    class Meta:
        model = ZabbixMaintenanceTagAssignment
        fields = (
            'url',
            'id',
            'display',
            'zabbixmaintenance',
            'zabbixtag',
            'operator',
            'value',
            'created',
            'last_updated',
        )
        brief_fields = ('url', 'id', 'display')

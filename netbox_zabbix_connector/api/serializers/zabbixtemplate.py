from rest_framework import serializers

from netbox.api.serializers import NetBoxModelSerializer

from netbox_zabbix_connector.api.serializers import ZabbixServerSerializer
from netbox_zabbix_connector.choices import HostInterfaceRequirementChoices
from netbox_zabbix_connector.models import ZabbixServer, ZabbixTemplate

__all__ = ('ZabbixTemplateSerializer',)


class ZabbixTemplateSerializer(NetBoxModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name='plugins-api:netbox_zabbix_connector-api:zabbixtemplate-detail')
    zabbixserver = ZabbixServerSerializer(nested=True)
    zabbixserver_id = serializers.PrimaryKeyRelatedField(queryset=ZabbixServer.objects.all(), source='zabbixserver', write_only=True, required=False)
    interface_requirements = serializers.ListField(child=serializers.ChoiceField(choices=HostInterfaceRequirementChoices.choices), required=False, allow_empty=True)

    class Meta:
        model = ZabbixTemplate
        fields = (
            'url',
            'id',
            'display',
            'name',
            'templateid',
            'zabbixserver',
            'zabbixserver_id',
            'interface_requirements',
        )
        brief_fields = ('url', 'id', 'display', 'name')

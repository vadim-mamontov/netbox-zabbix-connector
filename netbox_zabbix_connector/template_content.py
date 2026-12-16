from netbox.plugins import PluginTemplateExtension

from netbox_zabbix_connector.utils import get_maintenance_can_sync


class ZabbixServerButtonsExtension(PluginTemplateExtension):
    models = ['netbox_zabbix_connector.zabbixserver']

    def buttons(self):
        return self.render('netbox_zabbix_connector/buttons/synctemplate.html')


class ZabbixProxyButtonsExtension(PluginTemplateExtension):
    models = ['netbox_zabbix_connector.zabbixproxy']

    def buttons(self):
        return self.render('netbox_zabbix_connector/buttons/syncproxy.html')


class ZabbixProxyGroupButtonsExtension(PluginTemplateExtension):
    models = ['netbox_zabbix_connector.zabbixproxygroup']

    def buttons(self):
        return self.render('netbox_zabbix_connector/buttons/syncproxygroup.html')


class ZabbixMaintenanceButtonsExtension(PluginTemplateExtension):
    models = ['netbox_zabbix_connector.zabbixmaintenance']

    def buttons(self):
        obj = self.context.get('object')
        if not obj:
            return ''

        return self.render(
            'netbox_zabbix_connector/buttons/syncmaintenance.html',
            extra_context={
                'can_sync': get_maintenance_can_sync(obj),
            },
        )


class ZabbixConfigurationGroupButtonsExtension(PluginTemplateExtension):
    models = ['netbox_zabbix_connector.zabbixconfigurationgroup']

    def buttons(self):
        obj = self.context.get('object')
        if not obj:
            return ''

        return self.render(
            'netbox_zabbix_connector/buttons/syncconfigurationgroup.html',
            extra_context={
                'object': obj,
            },
        )


template_extensions = [
    ZabbixServerButtonsExtension,
    ZabbixProxyButtonsExtension,
    ZabbixProxyGroupButtonsExtension,
    ZabbixMaintenanceButtonsExtension,
    ZabbixConfigurationGroupButtonsExtension,
]

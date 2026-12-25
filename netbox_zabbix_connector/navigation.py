from django.utils.translation import gettext_lazy as _
from netbox.plugins import PluginMenu, PluginMenuButton, PluginMenuItem

items = (
    PluginMenuItem(
        link='plugins:netbox_zabbix_connector:zabbixserver_list',
        link_text=_('Servers'),
        permissions=['netbox_zabbix_connector.view_zabbixserver'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_zabbix_connector:zabbixserver_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
            ),
        ),
    ),
    PluginMenuItem(
        link='plugins:netbox_zabbix_connector:zabbixproxy_list',
        link_text=_('Proxies'),
        permissions=['netbox_zabbix_connector.view_zabbixproxy'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_zabbix_connector:zabbixproxy_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
            ),
        ),
    ),
    PluginMenuItem(
        link='plugins:netbox_zabbix_connector:zabbixproxygroup_list',
        link_text=_('Proxy Groups'),
        permissions=['netbox_zabbix_connector.view_zabbixproxygroup'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_zabbix_connector:zabbixproxygroup_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
            ),
        ),
    ),
    PluginMenuItem(
        link='plugins:netbox_zabbix_connector:zabbixtemplate_list',
        link_text=_('Templates'),
        permissions=['netbox_zabbix_connector.view_zabbixtemplate'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_zabbix_connector:zabbixtemplate_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
            ),
        ),
    ),
    PluginMenuItem(
        link='plugins:netbox_zabbix_connector:zabbixmacro_list',
        link_text=_('Macros'),
        permissions=['netbox_zabbix_connector.view_zabbixmacro'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_zabbix_connector:zabbixmacro_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
            ),
        ),
    ),
    PluginMenuItem(
        link='plugins:netbox_zabbix_connector:zabbixtag_list',
        link_text=_('Tags'),
        permissions=['netbox_zabbix_connector.view_zabbixtag'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_zabbix_connector:zabbixtag_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
            ),
        ),
    ),
    PluginMenuItem(
        link='plugins:netbox_zabbix_connector:zabbixhostgroup_list',
        link_text=_('Hostgroups'),
        permissions=['netbox_zabbix_connector.view_zabbixhostgroup'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_zabbix_connector:zabbixhostgroup_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
            ),
        ),
    ),
    PluginMenuItem(
        link='plugins:netbox_zabbix_connector:zabbixconfigurationgroup_list',
        link_text=_('Configuration groups'),
        permissions=['netbox_zabbix_connector.view_zabbixconfigurationgroup'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_zabbix_connector:zabbixconfigurationgroup_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
            ),
        ),
    ),
    PluginMenuItem(
        link='plugins:netbox_zabbix_connector:zabbixmaintenance_list',
        link_text=_('Maintenance'),
        permissions=['netbox_zabbix_connector.view_zabbixmaintenance'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_zabbix_connector:zabbixmaintenance_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
            ),
        ),
    ),
    PluginMenuItem(link='plugins:netbox_zabbix_connector:sync_to_zabbix', link_text=_('Sync to Zabbix'), permissions=['netbox_zabbix_connector.view_zabbixserver', 'dcim.view_device']),
    PluginMenuItem(link='plugins:netbox_zabbix_connector:sync_from_zabbix', link_text=_('Sync from Zabbix'), permissions=['netbox_zabbix_connector.view_zabbixserver', 'dcim.view_device']),
    PluginMenuItem(link='plugins:netbox_zabbix_connector:discovered_connections', link_text=_('Discovered Connections'), permissions=['netbox_zabbix_connector.view_zabbixserver', 'dcim.view_device']),
    PluginMenuItem(link='plugins:netbox_zabbix_connector:inventory_sync_settings', link_text=_('Inventory Sync Settings'), permissions=['netbox_zabbix_connector.view_zabbixserver']),
)
menu = PluginMenu(label=_('Zabbix Connector'), groups=((_('Zabbix Connector'), items),), icon_class='mdi mdi-monitor-multiple')

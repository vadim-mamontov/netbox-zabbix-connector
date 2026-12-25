from django.utils.translation import gettext_lazy as _
from django import forms

from netbox_zabbix_connector.models import ZabbixInventorySyncSettings
from netbox_zabbix_connector.settings import get_plugin_settings


class InventorySyncSettingsForm(forms.ModelForm):
    interval_minutes = forms.IntegerField(min_value=1, max_value=10080, label=_('Run interval (minutes)'), help_text=_('The scheduler checks once per minute; the shortest supported interval is 1 minute.'))

    snapshot_max_age_minutes = forms.IntegerField(
        min_value=1, max_value=1440, label=_('Maximum snapshot age (minutes)'),
        help_text=_('Applies to SSH inventory and connection discovery, including SNMP forwarding tables and LLDP.'))
    mac_max_skew_minutes = forms.IntegerField(
        min_value=0, max_value=1440, label=_('Maximum MAC sample time difference (minutes)'),
        help_text=_('Largest time difference allowed between the two ports’ MAC samples. Zero requires identical timestamps.'))

    class Meta:
        model = ZabbixInventorySyncSettings
        fields = ('enabled', 'log_level', 'interval_minutes', 'snapshot_max_age_minutes', 'mac_max_skew_minutes', 'default_site', 'default_device_type', 'default_role')
        labels = {'log_level': _('Inventory logging level'), 'enabled': _('Enable automatic synchronization'), 'default_site': _('Default import site'), 'default_device_type': _('Default import device type'), 'default_role': _('Default import role')}
        help_texts = {'default_site': _('Used when creating devices from Zabbix.'), 'default_device_type': _('Used when no unique existing device type matches Zabbix data.'), 'default_role': _('Used when no unique existing role matches Zabbix data.')}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['log_level'].widget.attrs['class'] = 'form-select'
        for name in ('default_site', 'default_device_type', 'default_role'):
            if user is not None:
                self.fields[name].queryset = self.fields[name].queryset.restrict(user, 'view')
            self.fields[name].widget.attrs['class'] = 'form-select'
        interval = get_plugin_settings().inventory_scheduler_interval_minutes
        self.fields['interval_minutes'].help_text = _('The scheduler checks every %(interval)s minute(s), as configured in inventory_scheduler_interval_minutes.') % {'interval': interval}

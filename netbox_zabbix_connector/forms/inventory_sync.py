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

    sync_dependent_icmp = forms.BooleanField(required=False, label=_('Sync dependent ICMP hosts'))
    sync_existing_icmp = forms.BooleanField(required=False, label=_('Sync existing dependent ICMP hosts'),
        help_text=_('Replace direct host groups and templates on all linked ICMP hosts, including newly matched hosts.'))
    icmp_groups = forms.MultipleChoiceField(required=False, label=_('Dependent ICMP host groups'),
        help_text=_('Groups and templates also apply to manually created dependent hosts.'))
    icmp_templates = forms.MultipleChoiceField(required=False, label=_('Dependent ICMP templates'))
    icmp_types = forms.MultipleChoiceField(required=False, label=_('Interface types for dependent ICMP hosts'),
        help_text=_('Tunnel protocols use RouterOS types, NetBox tunnels or interface name prefixes. Other choices match NetBox interface types.'))

    class Meta:
        model = ZabbixInventorySyncSettings
        fields = ('enabled', 'log_level', 'interval_minutes', 'snapshot_max_age_minutes', 'mac_max_skew_minutes', 'default_site', 'default_device_type', 'default_role', 'sync_dependent_icmp', 'sync_existing_icmp', 'icmp_groups', 'icmp_templates', 'icmp_types')
        labels = {'log_level': _('Inventory logging level'), 'enabled': _('Enable automatic synchronization'), 'default_site': _('Default import site'), 'default_device_type': _('Default import device type'), 'default_role': _('Default import role')}
        help_texts = {'default_site': _('Used when creating devices from Zabbix.'), 'default_device_type': _('Used when no unique existing device type matches Zabbix data.'), 'default_role': _('Used when no unique existing role matches Zabbix data.')}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['log_level'].widget.attrs['class'] = 'form-select'
        for name in ('default_site', 'default_device_type', 'default_role'):
            if user is not None:
                self.fields[name].queryset = self.fields[name].queryset.restrict(user, 'view')
            self.fields[name].widget.attrs['class'] = 'form-select'
        from dcim.models import Interface
        from netbox_zabbix_connector.models import ZabbixServer
        from netbox_zabbix_connector.utils.zabbixconnection import ZabbixConnection
        protocols = [('wireguard','WireGuard'), ('gre','GRE'), ('l2tp','L2TP'), ('ip-ip','IP-in-IP'),
                     ('openvpn','OpenVPN'), ('pptp','PPTP'), ('sstp','SSTP'), ('eoip','EoIP'), ('vxlan','VXLAN')]
        self.fields['icmp_types'].choices = protocols + [
            ('nb:' + key, label) for key,label in Interface._meta.get_field('type').flatchoices if key]
        self.icmp_errors = []
        self.can_manage = user is not None and user.has_perm('netbox_zabbix_connector.change_zabbixserver')
        groups, templates = [], []
        if self.can_manage:
            servers = ZabbixServer.objects.restrict(user, 'change')
            if ZabbixServer.objects.exclude(pk__in=servers.values('pk')).exists():
                self.can_manage = False
                servers = servers.none()
            for server in servers:
                try:
                    with ZabbixConnection(server) as api:
                        gs = api.hostgroup.get(output=['groupid','name'], sortfield='name')
                        ts = api.template.get(output=['templateid','name'], sortfield='name')
                    groups.extend((f"{server.pk}:{g['groupid']}", f"{server.name} / {g['name']}") for g in gs)
                    templates.extend((f"{server.pk}:{t['templateid']}", f"{server.name} / {t['name']}") for t in ts)
                except Exception:
                    self.icmp_errors.append(str(server.name))
        self.fields['icmp_groups'].choices = groups
        self.fields['icmp_templates'].choices = templates
        for name in ('icmp_types','icmp_groups','icmp_templates'):
            self.fields[name].widget.attrs['class'] = 'form-select'
        if not self.can_manage:
            for name in self.Meta.fields:
                if 'icmp' in name:
                    self.fields[name].disabled = True
                    self.fields[name].required = False
                    self.initial[name] = False if name.startswith('sync') else []
        interval = get_plugin_settings().inventory_scheduler_interval_minutes
        self.fields['interval_minutes'].help_text = _('The scheduler checks every %(interval)s minute(s), as configured in inventory_scheduler_interval_minutes.') % {'interval': interval}

    def clean(self):
        data = super().clean()
        if not self.can_manage:
            for name in self.Meta.fields:
                if 'icmp' in name:
                    data[name] = getattr(self.instance, name)
            return data
        if data.get('sync_dependent_icmp'):
            for name in ('icmp_groups', 'icmp_templates', 'icmp_types'):
                if not data.get(name):
                    self.add_error(name, _('Select at least one item.'))
        else:
            data['icmp_types'] = self.instance.icmp_types
            data['sync_existing_icmp'] = False
        if self.icmp_errors:
            # An unreachable server must not lose its saved assignments.
            if data.get('sync_dependent_icmp'):
                raise forms.ValidationError(_('Could not load Zabbix choices. Check the server connection before saving.'))
            for name in ('icmp_groups', 'icmp_templates'):
                available = {value for value, label in self.fields[name].choices}
                if name in data:
                    data[name].extend(v for v in getattr(self.instance, name) if v not in available)
        if {x.split(':')[0] for x in data.get('icmp_groups', [])} != {x.split(':')[0] for x in data.get('icmp_templates', [])}:
            raise forms.ValidationError(_('Select both groups and templates for each selected server.'))
        return data

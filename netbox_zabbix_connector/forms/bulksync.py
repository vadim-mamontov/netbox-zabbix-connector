from django.utils.translation import gettext_lazy as _
from django import forms
from dcim.models import DeviceRole, DeviceType, Site, Platform
from dcim.choices import DeviceStatusChoices


def style(form):
    for field in form.fields.values():
        field.widget.attrs['class'] = 'form-check-input' if isinstance(field.widget, forms.CheckboxInput) else 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'


class ToZabbixForm(forms.Form):
    mode = forms.ChoiceField(choices=[('link', _('Edit link to Zabbix')), ('create', _('Create a new Zabbix host'))], label=_('Mode'))
    hostid = forms.ChoiceField(label=_('Zabbix host'), required=False)
    host = forms.CharField(label=_('Hostname'), required=False, max_length=128)
    name = forms.CharField(label=_('Visible name'), required=False)
    ip = forms.ChoiceField(label=_('Interface IP'), required=False)
    interface_type = forms.ChoiceField(label=_('Agent type'), choices=[('1', _('Zabbix agent')), ('2', _('SNMP')), ('3', _('IPMI')), ('4', _('JMX'))], initial='1', required=False)
    hostgroups = forms.MultipleChoiceField(label=_('Host groups'), required=False)
    link_hostgroups = forms.MultipleChoiceField(label=_('Host groups to add'), required=False)
    update_templates = forms.BooleanField(required=False, label=_('Update host templates'))
    template_groups = forms.MultipleChoiceField(required=False, label=_('Template groups'))
    link_templates = forms.MultipleChoiceField(required=False, label=_('Templates to add'))
    templates = forms.MultipleChoiceField(required=False, label=_('Templates'))
    dependent_hostids = forms.MultipleChoiceField(label=_('Existing dependent ICMP hosts'), required=False)
    icmp_interfaces = forms.MultipleChoiceField(label=_('Create ICMP hosts for interfaces'), required=False)
    delete_removed_dependents = forms.BooleanField(label=_('Delete removed dependent hosts from Zabbix'), required=False)
    dns = forms.CharField(label=_('DNS name'), required=False)
    useip = forms.ChoiceField(label=_('Connect to'), choices=[('1', _('IP')), ('0', _('DNS'))], initial='1', required=False)
    agent_port = forms.CharField(label=_('Port'), required=False)
    snmp_version = forms.ChoiceField(label=_('SNMP version'), choices=[('1', _('SNMPv1')), ('2', _('SNMPv2')), ('3', _('SNMPv3'))], initial='2', required=False)
    snmp_bulk = forms.BooleanField(label=_('Use combined requests (bulk)'), initial=True, required=False)
    snmp_community = forms.CharField(label=_('SNMP community'), initial='{$SNMP_COMMUNITY}', required=False)
    snmp_max_repetitions = forms.IntegerField(label=_('Max repetition count'), min_value=1, initial=10, required=False)
    snmp_contextname = forms.CharField(label=_('Context name'), required=False)
    snmp_securityname = forms.CharField(label=_('Security name'), required=False)
    snmp_securitylevel = forms.ChoiceField(label=_('Security level'), choices=[('0', _('noAuthNoPriv')), ('1', _('authNoPriv')), ('2', _('authPriv'))], initial='0', required=False)
    snmp_authprotocol = forms.ChoiceField(label=_('Authentication protocol'), choices=list(enumerate(['MD5', 'SHA1', 'SHA224', 'SHA256', 'SHA384', 'SHA512'])), initial='0', required=False)
    snmp_authpassphrase = forms.CharField(label=_('Authentication passphrase'), required=False, widget=forms.PasswordInput)
    snmp_privprotocol = forms.ChoiceField(label=_('Privacy protocol'), choices=list(enumerate(['DES', 'AES128', 'AES192', 'AES256', 'AES192C', 'AES256C'])), initial='0', required=False)
    snmp_privpassphrase = forms.CharField(label=_('Privacy passphrase'), required=False, widget=forms.PasswordInput)
    ipmi_authtype = forms.ChoiceField(label=_('IPMI authentication'), choices=[('-1', _('Default')), ('0', _('None')), ('1', _('MD2')), ('2', _('MD5')), ('4', _('Straight')), ('5', _('OEM')), ('6', _('RMCP+'))], initial='-1', required=False)
    ipmi_privilege = forms.ChoiceField(label=_('IPMI privilege'), choices=list(enumerate(['Callback', 'User', 'Operator', 'Admin', 'OEM'], 1)), initial='2', required=False)
    ipmi_username = forms.CharField(label=_('IPMI username'), required=False)
    ipmi_password = forms.CharField(label=_('IPMI password'), required=False, widget=forms.PasswordInput)
    tls_connect = forms.ChoiceField(label=_('Connections to host'), choices=[('1', _('No encryption')), ('2', _('PSK')), ('4', _('Certificate'))], initial='1', required=False)
    tls_accept = forms.MultipleChoiceField(label=_('Connections from host'), choices=[('1', _('No encryption')), ('2', _('PSK')), ('4', _('Certificate'))], initial=['1'], required=False)
    tls_psk_identity = forms.CharField(label=_('PSK identity'), required=False)
    tls_psk = forms.CharField(label=_('PSK'), required=False, widget=forms.PasswordInput)
    tls_issuer = forms.CharField(label=_('Certificate issuer'), required=False)
    tls_subject = forms.CharField(label=_('Certificate subject'), required=False)

    def __init__(self, *args, hosts, groups, templates, interfaces, template_groups=(), **kwargs):
        super().__init__(*args, **kwargs)
        choices = [(host['hostid'], (host.get('name') or host['host']) + ' — ' + host['host']) for host in hosts]
        self.fields['hostid'].choices = [('', _('Select a host'))] + choices
        current_main = self.data.get(self.add_prefix('hostid')) if self.is_bound else self.initial.get('hostid')
        self.fields['dependent_hostids'].choices = [choice for choice in choices if choice[0] != current_main]
        self.fields['hostgroups'].choices = [(group['groupid'], group['name']) for group in groups]
        self.fields['link_hostgroups'].choices = self.fields['hostgroups'].choices
        self.fields['template_groups'].choices = template_groups
        self.fields['link_templates'].choices = [(t['templateid'], t['name']) for t in templates]
        self.fields['templates'].choices = [(template['templateid'], template['name']) for template in templates]
        self.fields['ip'].choices = [('', _('No IP / use DNS'))] + list(dict.fromkeys((address, address) for _, address, _ in interfaces))
        self.fields['icmp_interfaces'].choices = [(key, label) for key, _, label in interfaces] if interfaces and len(interfaces[0]) == 3 else []
        style(self)

    def clean(self):
        data = super().clean()
        if data.get('mode') == 'link':
            if not data.get('hostid'):
                self.add_error('hostid', _('Select a host.'))
            if data.get('hostid') in data.get('dependent_hostids', []):
                self.add_error('dependent_hostids', _('The main host cannot also be dependent.'))
        if data.get('mode') == 'create':
            for name in ('interface_type', 'useip'):
                if not data.get(name):
                    self.add_error(name, _('Choose a value for host creation.'))
            if not data.get('host'):
                self.add_error('host', _('Enter a hostname.'))
            if not data.get('hostgroups'):
                self.add_error('hostgroups', _('Choose at least one group.'))
            if not data.get('ip') and data.get('useip') != '0':
                self.add_error('ip', _('Select an IP or choose a DNS connection.'))
            if data.get('useip') == '0' and not data.get('dns'):
                self.add_error('dns', _('Enter a DNS name.'))
        return data


class FromZabbixForm(forms.Form):
    mode = forms.ChoiceField(choices=[('link', _('Link to an existing device')), ('dependent', _('Link as dependent ICMP host')), ('create', _('Create a new NetBox device'))], label=_('Mode'))
    target = forms.ChoiceField(label=_('NetBox device / parent host'), required=False)
    name = forms.CharField(label=_('Device name'), required=False, max_length=64)
    site = forms.ModelChoiceField(queryset=Site.objects.none(), required=False, label=_('Site'))
    role = forms.ModelChoiceField(queryset=DeviceRole.objects.none(), required=False, label=_('Role'))
    device_type = forms.ModelChoiceField(queryset=DeviceType.objects.none(), required=False, label=_('Device type'))
    status = forms.ChoiceField(choices=DeviceStatusChoices(), initial='active', required=False, label=_('Status'))
    serial = forms.CharField(label=_('Serial number'), required=False, max_length=50)
    platform = forms.ModelChoiceField(queryset=Platform.objects.none(), required=False, label=_('Platform'))
    description = forms.CharField(required=False, max_length=200, label=_('Description'))

    def __init__(self, *args, devices, parents, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.devices = devices
        self.fields['target'].choices = [('', _('Select a device'))] + [('device:' + str(device.pk), str(device)) for device in devices] + [('host:' + host['hostid'], _('Device imported from: ') + (host.get('name') or host['host'])) for host in parents]
        for name in ('site', 'role', 'device_type', 'platform'):
            self.fields[name].queryset = self.fields[name].queryset.model.objects.restrict(user, 'view').all()
        style(self)

    def clean(self):
        data = super().clean()
        if data.get('mode') == 'create':
            data['status'] = data.get('status') or 'active'
            for name in ('name', 'site', 'role', 'device_type'):
                if not data.get(name):
                    self.add_error(name, _('This field is required when creating a device.'))
        elif not data.get('target'):
            self.add_error('target', _('Select the target device or parent host.'))
        return data

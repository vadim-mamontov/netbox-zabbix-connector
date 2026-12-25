from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_http_methods
from dcim.models import Device, Interface
from utilities.forms.fields import DynamicModelChoiceField
from netbox_zabbix_connector.models import LogicalConnection, ZabbixInventorySyncSettings
from netbox_zabbix_connector.utils.manual_lag import set_lag


class LagForm(forms.Form):
    device = DynamicModelChoiceField(queryset=Device.objects.all(), label=_('Remote device'))
    interface = DynamicModelChoiceField(queryset=Interface.objects.all(), label=_('Remote LAG'),
                                        query_params={'device_id':'$device','type':'lag'})

    def __init__(self, user, local, *args, **kwargs):
        super().__init__(*args, **kwargs)
        devices = Device.objects.restrict(user,'view').exclude(pk=local.device_id)
        self.fields['device'].queryset = devices
        self.fields['interface'].queryset = Interface.objects.restrict(user,'view').filter(
            type='lag',device__in=devices)

    def clean(self):
        data = super().clean()
        if data.get('interface') and data['interface'].device_id != getattr(data.get('device'),'pk',None):
            raise ValidationError(_('Select an interface on the remote device.'))
        return data


@login_required
@require_http_methods(['GET','POST'])
def lag_view(request,pk):
    user = request.user
    local = get_object_or_404(Interface.objects.restrict(user,'change').filter(
        pk__in=Interface.objects.restrict(user,'view').values('pk'),
        device__in=Device.objects.restrict(user,'view')),pk=pk,type='lag')
    link = LogicalConnection.objects.active().visible_to(user).for_interfaces([pk]).first()
    peer = (link.interface_b if link.interface_a_id == pk else link.interface_a) if link else None
    disconnect = bool(link and (link.source == 'manual_lag' or request.GET.get('disconnect') == '1'))
    form = LagForm(user,local,request.POST if request.method == 'POST' else None,
                   initial={'device':peer.device_id,'interface':peer.pk} if peer else {})
    if request.method == 'POST' and form.is_valid():
        ZabbixInventorySyncSettings.load()
        try:
            remote = form.cleaned_data['interface'].pk
            if (request.POST.get('action') != ('disconnect' if disconnect else 'connect')
                    or (disconnect and remote != peer.pk)):
                raise ValidationError(_('This connection has changed. Reload the page.'))
            set_lag(user,pk,remote,disconnect)
        except ValidationError as exc:
            form.add_error(None,exc)
        else:
            return redirect(local.get_absolute_url())
    return render(request,'netbox_zabbix_connector/lag.html',dict(local=local,peer=peer,link=link,form=form,disconnect=disconnect))

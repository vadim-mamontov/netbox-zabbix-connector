from itertools import chain
from datetime import timedelta
from django.utils import timezone
from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from urllib.parse import urlencode
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View
from dcim.models import Cable, Device, Interface
from utilities.forms.fields import DynamicModelChoiceField
from netbox_zabbix_connector.models import ZabbixServer, ZabbixDeviceLink
from netbox_zabbix_connector.utils.connection_inventory import physical
from netbox_zabbix_connector.utils.discovery_rows import action_key, available, cable_initial, filter_rows, latest_observations


class CableForm(forms.Form):
    local_interface = forms.ModelChoiceField(queryset=Interface.objects.none(), label=_('Local interface'),
                                             widget=forms.Select(attrs={'class': 'form-select'}))
    device = DynamicModelChoiceField(queryset=Device.objects.all(), label=_('Remote device'))
    interface = DynamicModelChoiceField(queryset=Interface.objects.all(), label=_('Remote interface'),
                                        query_params={'device_id': '$device', 'cabled': 'false'})

    def __init__(self, user, row, *args, **kwargs):
        super().__init__(*args, **kwargs)
        local = row['local_port']
        ports = Interface.objects.restrict(user, 'view').filter(
            device_id=row['device'], cable__isnull=True)
        if local and physical(local):
            ports = ports.filter(pk=local.pk)
        else:
            choices = ~Q(type__in=('lag', 'virtual', 'bridge'))
            if local and local.type == 'lag':
                choices &= Q(lag_id=local.pk)
            if local:
                choices |= Q(pk=local.pk)
            ports = ports.filter(choices)
        self.fields['local_interface'].queryset = ports
        self.fields['device'].queryset = Device.objects.restrict(user, 'view').exclude(pk=row['device'])
        self.fields['interface'].queryset = Interface.objects.restrict(user, 'view').filter(cable__isnull=True)

    def clean(self):
        data = super().clean()
        local = data.get('local_interface')
        if local and not physical(local):
            self.add_error('local_interface', _('Select a physical port to terminate the cable.'))
        peer = data.get('interface')
        if peer and (peer.device != data.get('device') or not physical(peer)):
            self.add_error('interface', _('Choose a physical interface on the selected device.'))
        return data


class DiscoveryView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = ('netbox_zabbix_connector.view_zabbixserver', 'dcim.view_device')
    template = 'netbox_zabbix_connector/discovery.html'

    def get(self, request):
        from netbox_zabbix_connector.systemjobs.inventory_devices import InventoryConnectionsJob
        jobs = InventoryConnectionsJob.get_jobs().filter(
            completed__gte=timezone.now() - timedelta(days=1), data__has_key='discovered_connections'
        ).order_by('-completed', '-pk').only('data', 'completed')[:12]
        recent = jobs.iterator(chunk_size=1)
        job = next(recent, None)
        servers = set(ZabbixServer.objects.restrict(request.user, 'view').values_list('pk', flat=True))
        links = {(server, device): pk for server, device, pk in ZabbixDeviceLink.objects.filter(
            parent__isnull=True, zabbixserver_id__in=servers).values_list('zabbixserver_id', 'device_id', 'pk')}
        rows = list(latest_observations(chain([job], recent), links)) if job else []
        devices = Device.objects.restrict(request.user, 'view').in_bulk(
            {pk for row in rows for pk in (row['device'], row['remote']) if pk})
        ports = Interface.objects.restrict(request.user, 'view').filter(device_id__in=devices.keys()).only(
            'id', 'device', 'name', 'type', 'cable')
        interfaces = {(port.device_id, port.name): port for port in ports}
        visible = list(available(rows, servers, devices, interfaces))
        filters = {k: request.GET.get(k, '') for k in ('device', 'owner')}
        known = request.GET.get('known') == '1'
        options = {}
        for key, field in [('device', 'device'), ('owner', 'remote')]:
            ids = {r[field] for r in visible if r[field]}
            options[key] = sorted(((str(pk), devices[pk]) for pk in ids), key=lambda item: str(item[1]).casefold())
        visible = filter_rows(visible, known=known, **filters)
        params = {k: v for k, v in filters.items() if v}
        if known:
            params['known'] = '1'
        page = Paginator(visible, 100).get_page(request.GET.get('page'))
        return_url = request.path + '?' + urlencode(dict(params, page=page.number))
        can_add = request.user.has_perm('dcim.add_cable')
        selected = request.GET.get('connect')
        if selected is not None or request.method == 'POST':
            if not can_add:
                raise PermissionDenied
            row = next((r for r in visible if selected and action_key(r, physical) == selected), None)
            if not row:
                messages.warning(request, _('Observation changed or interface already cabled. Refresh the list.'))
                return redirect(return_url)
            return self.connect(request, row, return_url)
        if can_add:
            for row in page:
                row['connect'] = action_key(row, physical)
        return render(request, self.template, {'completed': job.completed if job else None, 'page': page,
            'options': options, 'filters': filters, 'known': known, 'query': urlencode(params)})

    post = get

    def connect(self, request, row, return_url):
        initial = cable_initial(row)
        form = CableForm(request.user, row, request.POST if request.method == 'POST' else None, initial=initial)
        if form.is_valid():
            local = form.cleaned_data['local_interface']
            peer = form.cleaned_data['interface']
            try:
                with transaction.atomic():
                    ids = {local.pk, peer.pk}
                    locked = {p.pk: p for p in Interface.objects.select_for_update().filter(pk__in=ids).order_by('pk')}
                    if len(locked) != len(ids) or any(p.cable_id for p in locked.values()):
                        raise ValidationError(_('An endpoint is already cabled or no longer exists.'))
                    for old in (local, peer):
                        port = locked[old.pk]
                        if not physical(port) or port.device_id != old.device_id or port.name != old.name:
                            raise ValidationError(_('An endpoint changed. Refresh the list.'))
                    cable = Cable(a_terminations=[locked[local.pk]], b_terminations=[locked[peer.pk]], status='connected')
                    cable.full_clean()
                    cable.save()
                    if not Cable.objects.restrict(request.user, 'add').filter(pk=cable.pk).exists():
                        raise PermissionDenied
            except ValidationError as exc:
                form.add_error(None, exc.messages)
            except IntegrityError:
                form.add_error(None, _('Unable to connect these ports. Check existing cables.'))
            else:
                messages.success(request, _('Cable created.'))
                return redirect(return_url)
        return render(request, 'netbox_zabbix_connector/discovery_cable.html', {'row': row, 'form': form, 'return_url': return_url})

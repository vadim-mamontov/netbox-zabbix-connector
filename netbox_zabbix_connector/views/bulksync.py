from django.utils.translation import gettext_lazy as _
import hashlib
import json
import logging
import secrets
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, render, redirect
from django.http import QueryDict
from netbox_zabbix_connector.utils.sync_filters import remember, stored_query
from django.views import View
from dcim.filtersets import DeviceFilterSet
from dcim.models import Device, Site, DeviceRole, DeviceType
from netbox_zabbix_connector.models import ZabbixServer, ZabbixDeviceLink, ZabbixInventorySyncSettings
from netbox_zabbix_connector.forms.bulksync import ToZabbixForm, FromZabbixForm
from netbox_zabbix_connector.utils.bulk_matching import discover, probable_hosts, probable_device, host_addresses, is_icmp, normalize, polling_type
from netbox_zabbix_connector.utils.bulk_actions import create_host, link_hosts, import_host

logger = logging.getLogger(__name__)
SALT = 'netbox-zabbix-connector.bulk'


def device_queryset(user):
    return Device.objects.restrict(user, 'view').select_related('site', 'role', 'device_type', 'primary_ip4', 'primary_ip6').prefetch_related('interfaces__ip_addresses').order_by('name', 'pk')


class BulkSyncView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = ('netbox_zabbix_connector.view_zabbixserver', 'dcim.view_device')
    direction = 'to'

    def get(self, request):
        if request.GET.get('reset') == '1':
            remember(request.user.config, self.direction, QueryDict())
            return redirect(request.path)
        if not request.GET:
            saved = stored_query(request.user.config, self.direction)
            if saved:
                server = QueryDict(saved).get('server')
                if not server or ZabbixServer.objects.restrict(request.user, 'view').filter(pk=server).exists():
                    return redirect(request.path + '?' + saved)
                remember(request.user.config, self.direction, QueryDict())
        return self.selection(request)

    def post(self, request):
        # Pack selected rows as JSON in the browser to avoid Django's field-count limit.
        if 'selected_json' in request.POST or 'rows_json' in request.POST:
            data = request.POST.copy()
            try:
                selected = json.loads(data.get('selected_json', '[]'))
                rows = json.loads(data.get('rows_json', '{}'))
                if not isinstance(selected, list) or not isinstance(rows, dict):
                    raise ValueError
                data.setlist('selected', [str(value) for value in selected])
                for key, values in rows.items():
                    if not key.startswith('row-') or not isinstance(values, list):
                        raise ValueError
                    data.setlist(key, [str(value) for value in values])
            except (ValueError, TypeError):
                raise PermissionDenied(_('Invalid batch data.'))
            request.POST = data
        if request.POST.get('stage') == 'apply':
            try:
                state = signing.loads(request.POST.get('selection_token', ''), salt=SALT, max_age=3600)
            except signing.BadSignature:
                messages.error(request, _('This selection expired or is invalid. Select the rows again.'))
                return self.selection(request)
            if state.get('user') != request.user.pk or state.get('direction') != self.direction:
                raise PermissionDenied
            return self.parameters(request, state, apply=True)
        return self.selection(request, proceed=True)

    def selection(self, request, proceed=False):
        servers = ZabbixServer.objects.restrict(request.user, 'view').all()
        server_id = request.POST.get('server') or request.GET.get('server')
        server = get_object_or_404(servers, pk=server_id) if server_id else servers.first()
        context = {'direction': self.direction, 'servers': servers, 'server': server, 'filters': request.GET, 'sites': Site.objects.restrict(request.user, 'view').all(), 'roles': DeviceRole.objects.restrict(request.user, 'view').all(), 'items': []}
        try:
            if self.direction == 'to':
                qs = device_queryset(request.user)
                parameters = request.GET.copy()
                for key in ('server', 'linked'):
                    parameters.pop(key, None)
                filtered = DeviceFilterSet(parameters, queryset=qs)
                if not filtered.is_valid():
                    raise ValueError(str(filtered.errors))
                qs = filtered.qs
                if request.GET.get('linked') == 'yes':
                    qs = qs.filter(zabbix_links__parent__isnull=True, zabbix_links__isnull=False)
                elif request.GET.get('linked') == 'no':
                    qs = qs.exclude(pk__in=ZabbixDeviceLink.objects.filter(parent__isnull=True).values('device_id'))
                context['items'] = [{'id': str(device.pk), 'name': device.name, 'detail': str(device.site) + ' / ' + str(device.role), 'serial': device.serial, 'ips': ', '.join(str(ip.address) for interface in device.interfaces.all() for ip in interface.ip_addresses.all()), 'icmp': False} for device in qs.distinct()]
            elif server:
                hosts, groups, unused_templates = discover(server)
                context['hostgroups'] = sorted(groups, key=lambda g: g['name'].casefold())
                selected_groups = set(request.GET.getlist('hostgroups'))
                context['selected_hostgroups'] = list(selected_groups)
                if not selected_groups.issubset({str(g['groupid']) for g in groups}):
                    raise ValueError(_('A selected host group is unavailable on this server. Clear the group selection and choose again.'))
                linked_hostids = set(ZabbixDeviceLink.objects.filter(zabbixserver=server).values_list('hostid', flat=True)) if request.GET.get('unlinked_only') == '1' else set()
                q = request.GET.get('q', '').casefold().strip()
                ip = request.GET.get('ip', '').strip()
                serial = request.GET.get('serial', '').casefold().strip()
                tag = request.GET.get('tag', '').strip()
                tag_value = request.GET.get('tag_value', '').strip()
                for host in hosts:
                    if str(host['hostid']) in linked_hostids:
                        continue
                    if selected_groups and not selected_groups.intersection(str(g['groupid']) for g in host.get('hostgroups', [])):
                        continue
                    inventory = host.get('inventory') or {}
                    if q and q not in (host['host'] + ' ' + host.get('name', '')).casefold():
                        continue
                    if ip and not any(ip in address for address in host_addresses(host)):
                        continue
                    if serial and not any(serial in str(inventory.get(key, '')).casefold() for key in ('serialno_a', 'serialno_b')):
                        continue
                    if tag and not any(item['tag'] == tag and (not tag_value or tag_value in item.get('value', '')) for item in host.get('tags', [])):
                        continue
                    if request.GET.get('kind') == 'icmp' and not is_icmp(host) or request.GET.get('kind') == 'main' and is_icmp(host):
                        continue
                    context['items'].append({'id': host['hostid'], 'name': host.get('name') or host['host'], 'detail': host['host'], 'serial': inventory.get('serialno_a') or inventory.get('serialno_b', ''), 'ips': ', '.join(sorted(host_addresses(host))), 'icmp': is_icmp(host), 'polling_type': polling_type(host)})
            if request.method == 'GET' and request.GET and server:
                remember(request.user.config, self.direction, request.GET)
            if proceed:
                if not server:
                    raise ValueError(_('Configure a Zabbix server first.'))
                available = {item['id'] for item in context['items']}
                selected = available if request.POST.get('select_all_filtered') else set(request.POST.getlist('selected'))
                if not selected or not selected.issubset(available):
                    raise ValueError(_('Select at least one row from the current filters.'))
                state = {'direction': self.direction, 'server': server.pk, 'ids': sorted(selected), 'user': request.user.pk, 'nonce': secrets.token_urlsafe(12)}
                return self.parameters(request, state)
        except Exception as exc:
            logger.exception('Bulk selection failed')
            context['error'] = str(exc)
        return render(request, 'netbox_zabbix_connector/bulk_selection.html', context)

    def parameters(self, request, state, apply=False):
        server = get_object_or_404(ZabbixServer.objects.restrict(request.user, 'view'), pk=state['server'])
        context = {'direction': self.direction, 'server': server, 'rows': [], 'selection_token': request.POST.get('selection_token') if apply else signing.dumps(state, salt=SALT, compress=True)}
        try:
            hosts, groups, templates = discover(server)
            if self.direction == 'to':
                from netbox_zabbix_connector.utils import ZabbixConnection
                from netbox_zabbix_connector.utils.template_groups import catalog
                with ZabbixConnection(server) as api:
                    choices, context['template_members'] = catalog(api, templates)
                context.update(template_groups=choices, templates=templates, hostgroups=sorted(groups, key=lambda g: g['name'].casefold()))
        except Exception as exc:
            messages.error(request, 'Unable to load Zabbix parameters: ' + str(exc))
            return self.selection(request)
        hosts_by_id = {host['hostid']: host for host in hosts}
        devices = list(device_queryset(request.user))
        devices_by_id = {str(device.pk): device for device in devices}
        existing = list(ZabbixDeviceLink.objects.filter(zabbixserver=server).select_related('device', 'parent'))
        links_by_device = {str(link.device_id): link for link in existing if link.parent_id is None}
        links_by_host = {link.hostid: link for link in existing}
        applied_key = 'bulk_applied_' + hashlib.sha256(context['selection_token'].encode()).hexdigest()[:24]
        completed = request.session.get(applied_key, {}) if apply else {}
        selected_ids = set(request.POST.getlist('selected')) if apply else set(state['ids'])
        if not selected_ids.issubset(set(state['ids'])):
            raise PermissionDenied
        sites = list(Site.objects.restrict(request.user, 'view').values_list('pk', 'slug')) if self.direction == 'from' else []
        import_settings = ZabbixInventorySyncSettings.load() if self.direction == 'from' else None
        parents = [hosts_by_id[pk] for pk in state['ids'] if pk in hosts_by_id and not is_icmp(hosts_by_id[pk])]
        if import_settings:
            context['default_site_targets'] = [
                'device:' + str(d.pk) for d in devices if d.site_id == import_settings.default_site_id
            ]
            site_names = dict(Site.objects.restrict(request.user, 'view').values_list('pk', 'name'))
        for pk in state['ids']:
            row = {'id': pk, 'checked': pk in selected_ids and pk not in completed, 'result': completed.get(pk, ''), 'error': '', 'reason': ''}
            if self.direction == 'to':
                device = devices_by_id.get(pk)
                if device is None:
                    row.update(label='Unavailable device ' + pk, error=_('The device is unavailable or access was removed.'), checked=False)
                    context['rows'].append(row)
                    continue
                row.update(label=str(device), device=device, source_ips=', '.join(str(ip.address) for interface in device.interfaces.all() for ip in interface.ip_addresses.all()), source_serial=device.serial)
                main, dependents, reason = probable_hosts(device, hosts)
                linked = links_by_device.get(pk)
                if linked:
                    main = hosts_by_id.get(linked.hostid)
                    dependents = [link.hostid for link in existing if link.parent_id == linked.pk and link.hostid in hosts_by_id]
                    reason = 'Existing permanent link' if main else 'Existing link points to a missing host'
                interfaces = [(str(interface.pk) + ':' + str(ip.pk), str(ip.address.ip), interface.name + ' — ' + str(ip.address.ip)) for interface in device.interfaces.all() for ip in interface.ip_addresses.all()]
                primary = str((device.primary_ip4 or device.primary_ip6).address.ip) if device.primary_ip4 or device.primary_ip6 else (interfaces[0][1] if interfaces else '')
                group_default = next((group['groupid'] for group in groups if group['name'] == 'Linux servers'), groups[0]['groupid'] if groups else '')
                template_default = next((template['templateid'] for template in templates if template['name'] == 'Linux by Zabbix agent'), '')
                initial = {'mode': 'link' if main else 'create', 'hostid': main['hostid'] if main else '', 'host': device.name, 'name': device.name, 'ip': primary, 'hostgroups': [group_default] if group_default else [], 'templates': [template_default] if template_default else [], 'dependent_hostids': dependents}
                form = ToZabbixForm(request.POST if apply and row['checked'] else None, prefix='row-' + pk, initial=initial, hosts=hosts, groups=groups, templates=templates, interfaces=interfaces, template_groups=choices)
                row['reason'] = reason or 'No probable match; create defaults are prefilled'
                row['essential'] = [form[name] for name in ('mode', 'hostid', 'host', 'ip', 'interface_type')]
                row['common'] = [form[name] for name in ('name', 'hostgroups', 'link_hostgroups', 'update_templates', 'template_groups', 'templates', 'link_templates', 'dependent_hostids', 'icmp_interfaces', 'delete_removed_dependents', 'dns', 'useip', 'agent_port')]
                row['agent'] = [(str(kind), [form[name] for name in names]) for kind, names in [('1', ['tls_connect', 'tls_accept', 'tls_psk_identity', 'tls_psk', 'tls_issuer', 'tls_subject']), ('2', [name for name in form.fields if name.startswith('snmp_')]), ('3', [name for name in form.fields if name.startswith('ipmi_')])]]
            else:
                host = hosts_by_id.get(pk)
                if host is None:
                    row.update(label='Unavailable host ' + pk, error=_('The Zabbix host is missing or inaccessible.'), checked=False)
                    context['rows'].append(row)
                    continue
                device, reason = probable_device(host, devices)
                linked = links_by_host.get(pk)
                if linked and str(linked.device_id) in devices_by_id:
                    device, reason = devices_by_id[str(linked.device_id)], 'Existing permanent link'
                inventory = host.get('inventory') or {}
                target = 'device:' + str(device.pk) if device else ''
                if not target and is_icmp(host):
                    parent = next((parent for parent in parents if normalize(host['host']).startswith(normalize(parent['host']) + '-')), None)
                    if parent:
                        target = 'host:' + parent['hostid']
                        reason = 'Device/interface name; parent selected in this batch'
                dependent = bool(linked.parent_id) if linked and str(linked.device_id) in devices_by_id else is_icmp(host)
                initial = {'mode': ('dependent' if dependent else 'link') if target else 'create', 'target': target, 'name': host.get('name') or host['host'], 'serial': inventory.get('serialno_a') or inventory.get('serialno_b', ''), 'site': device.site_id if device else None, 'role': device.role_id if device else None, 'device_type': device.device_type_id if device else None}
                form = FromZabbixForm(request.POST if apply and row['checked'] else None, prefix='row-' + pk, initial=initial, devices=devices, parents=[parent for parent in parents if parent['hostid'] != pk], user=request.user)
                from netbox_zabbix_connector.utils.import_defaults import suggest_defaults
                suggestions, suggestion_reasons = suggest_defaults(host, form, import_settings, sites=sites)
                if 'site matched Zabbix hostname' in suggestion_reasons:
                    matched = suggestions['site']
                    if import_settings.default_site_id and matched != import_settings.default_site_id:
                        row.update(matched_site_id=matched, matched_site=site_names.get(matched))
                if device:
                    # Linking retains the existing device. If switched to Create,
                    # prefill strong Zabbix matches instead of an unrelated matched device type.
                    suggestions = {key: value for key,value in suggestions.items() if key in ('site','device_type','role') and any(reason.startswith(key.replace('_',' ')+' matched') for reason in suggestion_reasons)}
                form.initial.update(suggestions)
                if suggestion_reasons:
                    reason = (reason + '; ' if reason else '') + '; '.join(suggestion_reasons)
                row.update(label=host.get('name') or host['host'], host=host, source_ips=', '.join(sorted(host_addresses(host))), source_serial=inventory.get('serialno_a') or inventory.get('serialno_b', ''), reason=reason or 'No probable match; review the prefilled device defaults')
                row['essential'] = [form[name] for name in ('mode', 'target', 'name')]
                row['common'] = [form[name] for name in ('site', 'role', 'device_type', 'status', 'serial', 'platform', 'description')]
            row['form'] = form
            context['rows'].append(row)
        if apply:
            if not selected_ids:
                messages.warning(request, _('No rows selected.'))
            targets = {}
            for pk, result in completed.items():
                if isinstance(result, dict) and result.get('device_id'):
                    targets[pk] = devices_by_id.get(str(result['device_id']))
            ordered = sorted(context['rows'], key=lambda row: row.get('form') is not None and row['form'].data.get(row['form'].add_prefix('mode')) == 'dependent')
            for row in ordered:
                if not row['checked'] or not row.get('form'):
                    continue
                form = row['form']
                if not form.is_valid():
                    row['error'] = _('Review the highlighted fields.')
                    continue
                try:
                    data = form.cleaned_data
                    if self.direction == 'to':
                        if data['mode'] == 'create':
                            create_host(request.user, row['device'], server, data)
                        else:
                            link_hosts(request.user, row['device'], server, data['hostid'], data['dependent_hostids'], data['delete_removed_dependents'], data['icmp_interfaces'], template_ids=data['link_templates'] if data['update_templates'] else [], hostgroup_ids=data['link_hostgroups'])
                        device = row['device']
                    else:
                        data['_device_queryset'] = device_queryset(request.user)
                        data['_matched_site_id'] = row.get('matched_site_id')
                        data['_default_site_id'] = import_settings.default_site_id
                        device = import_host(request.user, server, row['host'], data, targets)
                        targets[row['id']] = device
                    completed[row['id']] = {'message': 'Applied successfully', 'device_id': device.pk}
                    row.update(result=completed[row['id']], checked=False)
                except Exception as exc:
                    logger.exception('Bulk row %s failed', row['id'])
                    row['error'] = str(exc)
            request.session[applied_key] = completed
            # Keep only a small number of recent batch receipts in the session.
            keys = [key for key in request.session.keys() if key.startswith('bulk_applied_')]
            for key in keys[:-10]:
                del request.session[key]
        return render(request, 'netbox_zabbix_connector/bulk_parameters.html', context)


class SyncToZabbixView(BulkSyncView):
    direction = 'to'


class SyncFromZabbixView(BulkSyncView):
    direction = 'from'

from django.utils.translation import gettext_lazy as _
import logging
from netbox_zabbix_connector.utils.template_groups import catalog
import re

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views import View
from django.http import JsonResponse
from dcim.models import Device

from netbox_zabbix_connector.models import ZabbixDeviceLink, ZabbixServer
from netbox_zabbix_connector.utils import ZabbixConnection


logger = logging.getLogger(__name__)


def _api_hosts(server, query='', tag_name='', tag_value=''):
    params = {'output': ['hostid', 'host', 'name', 'available', 'snmp_available', 'ipmi_available', 'jmx_available'], 'selectTags': 'extend', 'selectInterfaces': ['type', 'main', 'useip', 'ip', 'dns', 'available'], 'limit': 100}
    if query:
        params['search'] = {'name': query, 'host': query}
        params['searchByAny'] = True
    if tag_name:
        params['tags'] = [{'tag': tag_name, 'value': tag_value, 'operator': 0}]
    with ZabbixConnection(server) as api:
        return api.host.get(**params)


def _api_reference_data(server):
    with ZabbixConnection(server) as api:
        groups = api.hostgroup.get(output=['groupid', 'name'])
        templates = api.template.get(output=['templateid', 'host', 'name'], selectTemplateGroups=['groupid', 'name'])
        choices, members = catalog(api, templates)
    return groups, templates, choices, members


def _status(value):
    return {'0': 'Unknown', '1': 'Available', '2': 'Unavailable'}.get(str(value), 'Unknown')


class ZabbixDeviceLinkView(LoginRequiredMixin, View):
    template_name = 'netbox_zabbix_connector/device_link.html'

    def _context(self, request, device):
        servers = ZabbixServer.objects.all()
        server_id = request.GET.get('server') or request.POST.get('server')
        server = ZabbixServer.objects.filter(pk=server_id).first() if server_id else servers.first()
        query = request.GET.get('q', request.POST.get('q', device.name)).strip()
        tag_name = (request.GET.get('tag') or request.POST.get('tag') or '').strip()
        tag_value = (request.GET.get('tag_value') or request.POST.get('tag_value') or '').strip()
        context = {
            'device': device,
            'object': device,
            'servers': servers,
            'selected_server': server,
            'query': query,
            'tag_name': tag_name,
            'tag_value': tag_value,
            'hosts': [],
            'hostgroups': [],
            'templates': [],
            'link': ZabbixDeviceLink.objects.filter(device=device, parent__isnull=True).first(),
            'interfaces': [],
            'error': None,
        }
        for interface in device.interfaces.prefetch_related('ip_addresses').all():
            for ip_address in interface.ip_addresses.all():
                address = str(ip_address.address).split('/')[0]
                context['interfaces'].append({'key': f'{interface.pk}:{ip_address.pk}', 'interface': interface, 'address': address, 'is_primary': ip_address.pk in {getattr(device.primary_ip4, 'pk', None), getattr(device.primary_ip6, 'pk', None)}})
        if server:
            try:
                context['hosts'] = _api_hosts(server, query, tag_name, tag_value)
                context['hostgroups'], context['templates'], context['template_groups'], context['template_members'] = _api_reference_data(server)
            except Exception as exc:
                logger.exception('Unable to query Zabbix server %s', server)
                context['error'] = str(exc)
        context['selection_mode'] = request.GET.get('mode', 'link' if context['hosts'] else 'create')
        from netbox_zabbix_connector.utils.device_link_status import check_link_hosts
        context['dependent_host_links'] = check_link_hosts(context['link'])
        context['icmp_choices'] = []
        context['icmp_selected_ids'] = []
        if server:
            children = context['dependent_host_links'] if context['link'] and context['link'].zabbixserver_id == server.pk else []
            context['icmp_selected_ids'] = [child.hostid for child in children]
            choices = {child.hostid: {'hostid': child.hostid, 'host': child.host, 'name': child.name} for child in children}
            choices.update({host['hostid']: host for host in context['hosts']})
            context['icmp_choices'] = list(choices.values())
            if context['link'] and context['link'].zabbixserver_id == server.pk:
                current = context['link']
                if not any(host['hostid'] == current.hostid for host in context['hosts']):
                    context['hosts'].insert(0, {'hostid': current.hostid, 'host': current.host, 'name': current.name})
                context['selection_mode'] = request.GET.get('mode', 'link')
            main_id = context['link'].hostid if context['link'] and context['link'].zabbixserver_id == server.pk else (context['hosts'][0]['hostid'] if context['hosts'] else '')
            context['icmp_choices'] = [host for host in context['icmp_choices'] if host['hostid'] != main_id]
        current = context['link']
        if current and server and current.zabbixserver_id == server.pk:
            try:
                with ZabbixConnection(server) as api:
                    rows = api.host.get(hostids=current.hostid, output=['hostid'], selectHostGroups=['groupid'], selectParentTemplates=['templateid'])
                if rows:
                    context['edit_group_ids'] = [str(g['groupid']) for g in rows[0].get('hostgroups', [])]
                    context['edit_template_ids'] = [str(t['templateid']) for t in rows[0].get('parentTemplates', [])]
                    context['can_edit_assignments'] = True
            except Exception:
                logger.exception('Unable to load host groups/templates for linked host')
                context['error'] = _('Unable to load the linked host groups and templates.')
        return context

    def get(self, request, pk):
        device = get_object_or_404(Device, pk=pk)
        if request.GET.get('host_search') == '1':
            server = get_object_or_404(ZabbixServer, pk=request.GET.get('server'))
            try:
                return JsonResponse({'hosts': _api_hosts(server, request.GET.get('q', '').strip(), request.GET.get('tag', '').strip(), request.GET.get('tag_value', '').strip())})
            except Exception:
                logger.exception('Unable to search Zabbix hosts')
                return JsonResponse({'error': _('Unable to search Zabbix hosts. Please try again.')}, status=502)
        return render(request, self.template_name, self._context(request, device))

    def post(self, request, pk):
        device = get_object_or_404(Device, pk=pk)
        action = request.POST.get('action')
        link = ZabbixDeviceLink.objects.filter(device=device, parent__isnull=True).first()
        if action == 'unlink' or action == 'remove':
            if not request.user.has_perm('netbox_zabbix_connector.delete_zabbixdevicelink'):
                return self._deny(request, device, 'You do not have permission to remove this link.')
            if not link:
                messages.warning(request, _('This device has no Zabbix host link.'))
            else:
                if action == 'remove':
                    try:
                        with ZabbixConnection(link.zabbixserver) as api:
                            hostids = [link.hostid, *link.dependent_hosts.values_list('hostid', flat=True)]
                            existing = api.host.get(hostids=hostids, output=['hostid'])
                            if existing:
                                api.host.delete(*(host['hostid'] for host in existing))
                    except Exception as exc:
                        logger.exception('Failed to remove Zabbix hosts for NetBox device %s', device)
                        messages.error(request, (_('Zabbix removal failed; the NetBox link was kept: %(value0)s') % {'value0': exc}))
                        return redirect(f'/dcim/devices/{device.pk}/zabbix/?link=1&server={link.zabbixserver_id}')
                link.delete()
                messages.success(request, 'The Zabbix link was removed.' if action == 'unlink' else 'The linked Zabbix hosts and NetBox links were removed.')
            return redirect(f'/dcim/devices/{device.pk}/zabbix/')

        server = get_object_or_404(ZabbixServer, pk=request.POST.get('server'))
        if action in {'link', 'modify'}:
            if not request.user.has_perm('netbox_zabbix_connector.add_zabbixdevicelink') and not request.user.has_perm('netbox_zabbix_connector.change_zabbixdevicelink'):
                return self._deny(request, device, 'You do not have permission to create or change Zabbix links.')
            hostid = request.POST.get('hostid', '').strip()
            try:
                from netbox_zabbix_connector.utils.bulk_actions import link_hosts
                selected_ips = request.POST.getlist('link_icmp_interfaces') if request.POST.get('create_link_icmp') else []
                update_groups = bool(request.POST.get('edit_assignments'))
                update_templates = bool(request.POST.get('update_templates'))
                current = bool(link and link.zabbixserver_id == server.pk and str(link.hostid) == hostid)
                selected = list(dict.fromkeys(request.POST.getlist('edit_templates'))) if update_templates else []
                previous_assignments = {}
                if update_groups or (current and update_templates):
                    if not request.user.has_perm('netbox_zabbix_connector.change_zabbixdevicelink'):
                        raise ValueError(_('You do not have permission to edit host assignments.'))
                    if not current:
                        raise ValueError(_('Save the new host link first, then reopen Edit link to change its groups or templates.'))
                    with ZabbixConnection(server) as api:
                        rows = api.host.get(hostids=hostid, output=['hostid'], selectHostGroups=['groupid'], selectParentTemplates=['templateid'])
                        if not rows:
                            raise ValueError(_('The linked Zabbix host is missing or inaccessible.'))
                        changes = {}
                        if update_groups:
                            groups = request.POST.getlist('edit_hostgroups')
                            if not groups:
                                raise ValueError(_('Choose at least one host group.'))
                            changes['groups'] = [{'groupid': g} for g in groups]
                            previous_assignments['groups'] = rows[0]['hostgroups']
                        if update_templates:
                            baseline = request.POST.get('template_baseline')
                            existing = {str(t['templateid']) for t in rows[0]['parentTemplates']}
                            if baseline is None or set(filter(None, baseline.split(','))) != existing:
                                raise ValueError(_('Host templates changed or could not be loaded. Refresh the form.'))
                            changes['templates'] = [{'templateid': t} for t in selected]
                            previous_assignments['templates'] = rows[0]['parentTemplates']
                        api.host.update(hostid=hostid, **changes)
                try:
                    main = link_hosts(request.user, device, server, hostid, request.POST.getlist('dependent_hostids'), bool(request.POST.get('delete_removed_dependents')), selected_ips, template_ids=[] if current else selected)
                except Exception:
                    if previous_assignments:
                        with ZabbixConnection(server) as api:
                            api.host.update(hostid=hostid, **previous_assignments)
                    raise
                messages.success(request, (_('Linked %(value0)s to Zabbix host %(value1)s.') % {'value0': device.name, 'value1': main.name or main.host}))
                return redirect(f'/dcim/devices/{device.pk}/zabbix/')
            except Exception as exc:
                logger.exception('Failed to create Zabbix link for device %s', device)
                messages.error(request, str(exc))

        if action == 'create_host':
            if not request.user.has_perm('netbox_zabbix_connector.add_zabbixdevicelink'):
                return self._deny(request, device, 'You do not have permission to create Zabbix hosts and links.')
            try:
                with ZabbixConnection(server) as api:
                    hostgroups = [{'groupid': value} for value in request.POST.getlist('hostgroups')]
                    template_ids = list(dict.fromkeys(request.POST.getlist('templates')))
                    if not hostgroups:
                        raise ValueError(_('Choose at least one Zabbix host group.'))
                    host_name = request.POST.get('host', '').strip() or slugify(device.name)
                    display_name = request.POST.get('name', '').strip() or device.name
                    from netbox_zabbix_connector.utils.host_creation import agent_settings
                    interfaces, agent_options = agent_settings(request.POST)
                    host_result = api.host.create(host=host_name, name=display_name, groups=hostgroups, templates=[{'templateid': value} for value in template_ids], interfaces=interfaces, **agent_options, tags=[{'tag': 'netbox_device_id', 'value': str(device.pk)}, {'tag': 'netbox_device_name', 'value': device.name}])
                    hostid = str(host_result['hostids'][0])
                    main_link = ZabbixDeviceLink.objects.create(device=device, zabbixserver=server, hostid=hostid, host=host_name, name=display_name)
                    if request.POST.get('create_icmp'):
                        selected = set(request.POST.getlist('icmp_interfaces'))
                        icmp_template = next((item for item in api.template.get(output=['templateid', 'host', 'name']) if item.get('host') == 'ICMP Ping' or item.get('name') == 'ICMP Ping'), None)
                        if selected and not icmp_template:
                            raise ValueError(_('The Zabbix server has no ICMP Ping template.'))
                        for interface in device.interfaces.prefetch_related('ip_addresses').all():
                            for ip_address in interface.ip_addresses.all():
                                key = f'{interface.pk}:{ip_address.pk}'
                                if key not in selected:
                                    continue
                                address = str(ip_address.address).split('/')[0]
                                icmp_host = re.sub(r'[^A-Za-z0-9_.-]+', '-', f'{host_name}-{interface.name}').strip('-')
                                child = api.host.create(host=icmp_host, name=f'{display_name} {interface.name}', groups=hostgroups, templates=[{'templateid': icmp_template['templateid']}], interfaces=[{'type': 1, 'main': 1, 'useip': 1, 'ip': address, 'dns': '', 'port': '10050'}], tags=[{'tag': 'netbox_device_id', 'value': str(device.pk)}, {'tag': 'netbox_host_type', 'value': 'dependent_icmp'}, {'tag': 'netbox_parent_hostid', 'value': hostid}])
                                ZabbixDeviceLink.objects.create(device=device, zabbixserver=server, hostid=str(child['hostids'][0]), host=icmp_host, name=f'{display_name} {interface.name}', parent=main_link, is_icmp=True)
                messages.success(request, (_('Created and linked Zabbix host %(value0)s.') % {'value0': display_name}))
                return redirect(f'/dcim/devices/{device.pk}/zabbix/')
            except Exception as exc:
                logger.exception('Failed to create Zabbix host for NetBox device %s', device)
                messages.error(request, str(exc))
        return redirect(f'/dcim/devices/{device.pk}/zabbix/?link=1&server={server.pk}')

    @staticmethod
    def _deny(request, device, message):
        messages.error(request, message)
        return redirect(f'/dcim/devices/{device.pk}/zabbix/?link=1')

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import TemplateView
from django_rq import get_queue


from netbox_zabbix_connector.models import ZabbixMaintenance, ZabbixProxy, ZabbixProxyGroup, ZabbixServer, ZabbixConfigurationGroup
from netbox_zabbix_connector.utils.cfggroup.resync_zabbixconfiggroupassignment import resync_zabbixconfigurationgroupassignment
from netbox_zabbix_connector.constants.assignment_type_to_field import OBJECT_TYPE_MODEL_MAP

__all__ = (
    'ZabbixSyncInfoModalView',
    'TriggerHostSyncJobView',
    'TriggerProxySyncJobView',
    'TriggerTemplateSyncJobView',
    'TriggerProxyGroupSyncJobView',
    'TriggerMaintenanceSyncJobView',
    'TriggerZabbicConfigurationgroupSyncJobView',
)


class ZabbixSyncInfoModalView(TemplateView):
    template_name = 'netbox_zabbix_connector/modals/sync_info.html'

    HOST_MESSAGE = _('This host is missing one or more of the following: Zabbix Server Assignment, Zabbix Host Interface, Zabbix Hostgroup. Please configure these before syncing.')

    MAINTENANCE_MESSAGE = _('This Maintenance object is missing one or more of the following: Time Period, Zabbix Host Group or Device/Virtual Device Context/Virtual Machine. Please configure these before syncing.')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        obj = self.kwargs.get('objtype') or getattr(self, 'objtype', None)
        if obj.lower() == 'zabbixmaintenance':
            message = self.MAINTENANCE_MESSAGE
        else:
            message = self.HOST_MESSAGE

        context['missing_requirements'] = message
        return context


class TriggerHostSyncJobView(View):
    def get(self, request, objtype, pk):
        model = OBJECT_TYPE_MODEL_MAP.get(objtype)
        if not model:
            raise Http404(_('Unsupported object type: %(objtype)s') % {'objtype': objtype})

        instance = get_object_or_404(model, pk=pk)
        messages.success(request, _('Sync job enqueued for %(name)s') % {'name': str(instance)})
        queue = get_queue('low')
        queue.enqueue_job(
            queue.create_job(
                func='netbox_zabbix_connector.worker.synchost',
                args=[instance],
                timeout=9000,
            )
        )

        target = request.headers.get('HX-Current-URL') or request.META.get('HTTP_REFERER') or instance.get_absolute_url()
        resp = HttpResponse(status=204)
        resp['HX-Redirect'] = target
        return resp


class TriggerProxyGroupSyncJobView(View):
    def get(self, request, pk):
        instance = get_object_or_404(ZabbixProxyGroup, pk=pk)
        queue = get_queue('low')
        queue.enqueue_job(
            queue.create_job(
                func='netbox_zabbix_connector.worker.syncproxygroup',
                args=[instance],
                timeout=9000,
            )
        )
        messages.success(request, _('Proxygroup sync job enqueued for %(name)s') % {'name': str(instance)})
        target = request.headers.get('HX-Current-URL') or request.META.get('HTTP_REFERER') or instance.get_absolute_url()
        resp = HttpResponse(status=204)
        resp['HX-Redirect'] = target
        return resp


class TriggerProxySyncJobView(View):
    def get(self, request, pk):
        instance = get_object_or_404(ZabbixProxy, pk=pk)
        queue = get_queue('low')
        queue.enqueue_job(
            queue.create_job(
                func='netbox_zabbix_connector.worker.syncproxy',
                args=[instance],
                timeout=9000,
            )
        )

        messages.success(request, _('Proxy sync job enqueued for %(name)s') % {'name': str(instance)})
        target = request.headers.get('HX-Current-URL') or request.META.get('HTTP_REFERER') or instance.get_absolute_url()
        resp = HttpResponse(status=204)
        resp['HX-Redirect'] = target
        return resp


class TriggerTemplateSyncJobView(View):
    def post(self, request, pk=None):
        if not request.user.has_perm('netbox_zabbix_connector.change_zabbixserver'):
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied
        if pk is not None:
            get_object_or_404(ZabbixServer, pk=pk)
        from netbox_zabbix_connector.systemjobs.sync_templates import SyncTemplatesJob
        job = SyncTemplatesJob.enqueue(server_pk=pk, force=True)
        messages.success(request, (_('Template import queued as NetBox job %(value0)s. Open Jobs to see results and errors.') % {'value0': job.pk}))
        return redirect('plugins:netbox_zabbix_connector:zabbixtemplate_list')


class TriggerMaintenanceSyncJobView(View):
    def get(self, request, pk):
        instance = get_object_or_404(ZabbixMaintenance, pk=pk)
        queue = get_queue('low')
        queue.enqueue_job(
            queue.create_job(
                func='netbox_zabbix_connector.worker.syncmaintenance',
                args=[instance],
                timeout=9000,
            )
        )

        messages.success(request, _('Maintenance window sync job enqueued for %(name)s') % {'name': str(instance)})
        target = request.headers.get('HX-Current-URL') or request.META.get('HTTP_REFERER') or instance.get_absolute_url()
        resp = HttpResponse(status=204)
        resp['HX-Redirect'] = target
        return resp


class TriggerZabbicConfigurationgroupSyncJobView(View):
    def get(self, request, pk):
        instance = get_object_or_404(ZabbixConfigurationGroup, pk=pk)

        for assignment in instance.zabbixconfigurationgroupassignment.all():
            resync_zabbixconfigurationgroupassignment(assignment)

        messages.success(request, _('Configuration Group sync triggered for %(name)s') % {'name': str(instance)})
        target = request.headers.get('HX-Current-URL') or request.META.get('HTTP_REFERER') or instance.get_absolute_url()
        resp = HttpResponse(status=204)
        resp['HX-Redirect'] = target
        return resp

from datetime import timedelta
import time
from django.db import transaction
from rq.job import Dependency
from core.models import Job
from core.choices import JobStatusChoices
import django_rq

from netbox.jobs import JobFailed
from django.utils import timezone
from netbox.jobs import JobRunner, system_job

from netbox_zabbix_connector.models import ZabbixDeviceLink, ZabbixInventorySyncSettings
from netbox_zabbix_connector.settings import get_plugin_settings


class InventoryJobLogger:
    """Format messages and periodically persist progress in native Job logs."""
    def __init__(self, logger, job=None):
        self.level = ZabbixInventorySyncSettings.load().log_level
        self.debug_enabled = self.level == 'debug'
        self.logger, self.job = logger, job
        self.last_saved = time.monotonic()

    def emit(self, level, message, args):
        levels = ('debug', 'info', 'warning', 'error')
        if levels.index(level) < levels.index(self.level):
            return
        if level == 'debug':
            level, message = 'info', '[DEBUG] ' + message
        getattr(self.logger, level)(message % args if args else message)
        if self.job is not None and (level == 'error' or time.monotonic() - self.last_saved >= 5):
            self.job.save(update_fields=['log_entries'])
            self.last_saved = time.monotonic()

    def debug(self, message, *args):
        self.emit('debug', message, args)

    def info(self, message, *args):
        self.emit('info', message, args)

    def warning(self, message, *args):
        self.emit('warning', message, args)

    def error(self, message, *args):
        self.emit('error', message, args)


@system_job(interval=get_plugin_settings().inventory_scheduler_interval_minutes)
class SyncLinkedInventoryJob(JobRunner):
    class Meta:
        name = 'Zabbix Sync Linked Device Inventory'

    def run(self, *args, **kwargs):
        from netbox_zabbix_connector.systemjobs.inventory_devices import DeviceInventoryJob, InventoryConnectionsJob
        self.logger = InventoryJobLogger(self.logger, self.job)
        config = get_plugin_settings()
        ZabbixInventorySyncSettings.load()
        with transaction.atomic():
            settings = ZabbixInventorySyncSettings.objects.select_for_update().get(pk=1)
            now = timezone.now()
            if not settings.enabled:
                self.logger.info('Inventory synchronization is disabled.')
                return
            if settings.last_run and now < settings.last_run + timedelta(minutes=settings.interval_minutes):
                self.logger.info('Not due. Next eligible run: %s', settings.last_run + timedelta(minutes=settings.interval_minutes))
                return
            # Keep batches from overlapping while topology is waiting/running.
            for active in InventoryConnectionsJob.get_jobs().filter(status__in=['pending','scheduled','running']):
                rq_job = django_rq.get_queue(active.queue_name or 'low').fetch_job(str(active.job_id))
                status = rq_job.get_status(refresh=True) if rq_job else None
                status = getattr(status, 'value', status)
                if status in ('queued','deferred','scheduled','started'):
                    self.logger.info('Batch still active: connection job %s (%s). Dispatch skipped.', active.pk, status)
                    return
                active.terminate(status=JobStatusChoices.STATUS_FAILED, error='Previous batch lost its RQ job or ended without updating NetBox status.')
            links = list(ZabbixDeviceLink.objects.filter(parent__isnull=True).select_related('device'))
            self.logger.info('Dispatching %s linked devices to independent low-queue jobs.', len(links))
            children = []
            for link in links:
                child = DeviceInventoryJob.enqueue(name=f'Zabbix Device Inventory: {link.device}', link_pk=link.pk, queue_name='low', job_timeout=config.inventory_device_timeout_seconds)
                child.data = {'device_id': link.device_id, 'link_pk': link.pk}
                child.save(update_fields=['data'])
                children.append(child)
                self.logger.info('Device %s: job %s, timeout=%s seconds', link.device, child.pk, config.inventory_device_timeout_seconds)
            if children:
                followup = InventoryConnectionsJob.enqueue(
                    inventory_job_ids=[child.pk for child in children], queue_name='low',
                    job_timeout=config.inventory_connections_timeout_seconds,
                    depends_on=Dependency(jobs=[str(child.job_id) for child in children], allow_failure=True),
                )
                self.job.data = {'inventory_job_ids': [child.pk for child in children], 'connections_job_id': followup.pk}
                self.job.save(update_fields=['data'])
                self.logger.info('Connection discovery job %s waits for all device jobs, including failures.', followup.pk)
            settings.last_run = now
            settings.save(update_fields=['last_run'])

"""Independent inventory workers and a dependent serial topology pass."""
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from core.models import Job
from netbox.jobs import JobRunner, JobFailed
from netbox_zabbix_connector.models import ZabbixDeviceLink
from netbox_zabbix_connector.utils.inventory_lock import device_inventory_lock
from netbox_zabbix_connector.utils.inventory_sync import sync_linked_device, _sync_device
from netbox_zabbix_connector.systemjobs.sync_linked_inventory import InventoryJobLogger


class DeviceInventoryJob(JobRunner):
    class Meta:
        name = 'Zabbix Device Inventory'

    def run(self, link_pk, **kwargs):
        log = InventoryJobLogger(self.logger, self.job)
        link = ZabbixDeviceLink.objects.filter(pk=link_pk, parent__isnull=True).select_related('device','zabbixserver').first()
        if link is None:
            log.warning('Link %s was removed before execution; skipped.', link_pk)
            return
        with device_inventory_lock(link.device_id) as acquired:
            if not acquired:
                log.warning('Device %s is already synchronizing; this job is skipped.', link.device)
                self.job.data = {'skipped': True, 'link_pk': link.pk}
                self.job.save(update_fields=['data'])
                return
            log.info('Starting inventory: device=%s, server=%s, hostid=%s', link.device, link.zabbixserver, link.hostid)
            stats = sync_linked_device(link, log=log, phase='inventory')
            topology = stats.pop('topology_snapshots', {})
            self.job.data = {'link_pk': link.pk, 'device_id': link.device_id, 'server_id': link.zabbixserver_id, 'hostid': link.hostid, 'topology': topology, 'stats': stats, 'inventory_complete': not bool(stats.get('failed_tables'))}
            self.job.save(update_fields=['data'])
            log.info('Inventory complete for %s: %s. Saved %s topology tables for the dependent connection job.', link.device, stats, len(topology))
            if stats.get('failed_tables'):
                raise JobFailed()


class InventoryConnectionsJob(JobRunner):
    class Meta:
        name = 'Zabbix Inventory Connection Discovery'

    def run(self, inventory_job_ids, **kwargs):
        log = InventoryJobLogger(self.logger, self.job)
        failures = created = 0
        for pk in inventory_job_ids:
            job = Job.objects.filter(pk=pk).first()
            data = job.data or {} if job else {}
            if not job or not data.get('inventory_complete') or data.get('skipped'):
                log.warning('Inventory job %s produced no usable snapshot; connection discovery skipped.', pk)
                continue
            if job.completed and job.completed < timezone.now() - timedelta(days=1):
                log.warning('Inventory job %s is older than 24 hours; snapshot skipped.', pk)
                continue
            link = ZabbixDeviceLink.objects.filter(pk=data['link_pk'], device_id=data['device_id'], zabbixserver_id=data['server_id'], hostid=data['hostid'], parent__isnull=True).select_related('device','zabbixserver').first()
            if link is None:
                log.warning('Link changed since job %s; old connection snapshot skipped.', pk)
                continue
            with device_inventory_lock(link.device_id) as acquired:
                if not acquired:
                    log.warning('Device %s is busy; connection discovery skipped for this run.', link.device)
                    continue
                for key,snapshot in sorted(data.get('topology',{}).items(), key=lambda pair: '.lldp.' not in pair[0]):
                    try:
                        with transaction.atomic():
                            current = ZabbixDeviceLink.objects.select_for_update().get(pk=link.pk)
                            stats = _sync_device(current, {}, {key:snapshot}, allow_delete=False, log=log, source=key)
                        created += stats['cables']
                        log.info('Connections for %s, table %s: %s', link.device, key, stats)
                    except Exception as exc:
                        failures += 1
                        log.error('Connections for %s, table %s failed (%s): %s; other devices continue.', link.device, key, type(exc).__name__, exc)
        self.job.data = {'inventory_job_ids': inventory_job_ids, 'cables_created': created, 'failed_tables': failures}
        self.job.save(update_fields=['data'])
        log.info('Connection discovery complete: cables created=%s, failed tables=%s', created, failures)
        if failures:
            raise JobFailed()

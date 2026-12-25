"""Independent inventory workers and a dependent serial topology pass."""
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from core.models import Job
from netbox.jobs import JobRunner, JobFailed
from netbox_zabbix_connector.models import ZabbixDeviceLink
from netbox_zabbix_connector.utils.inventory_lock import device_inventory_lock
from netbox_zabbix_connector.utils.inventory_sync import sync_linked_device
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
            log.info('Inventory complete for %s: %s. Saved %s topology tables for the dependent connection job.', link.device, stats, max(0, len(topology)-1))
            if stats.get('failed_tables'):
                raise JobFailed()


class InventoryConnectionsJob(JobRunner):
    class Meta:
        name = 'Zabbix Inventory Connection Discovery'

    def run(self, inventory_job_ids, **kwargs):
        log = InventoryJobLogger(self.logger, self.job)
        from netbox_zabbix_connector.utils.routeros import REVIEW
        from netbox_zabbix_connector.utils.ssh_review import candidates
        observations = {}
        discovered = []
        successful = set()
        failures = created = 0
        for pk in inventory_job_ids:
            job = Job.objects.filter(pk=pk).first()
            data = job.data or {} if job else {}
            if not data.get('inventory_complete') and REVIEW in data.get('topology', {}):
                # Unrelated inventory failures must not discard read-only SSH observations.
                data = dict(data, topology={REVIEW: data['topology'][REVIEW]})
                log.warning('Inventory job %s incomplete. Only SSH review observations will be processed.', pk)
            elif not job or not data.get('inventory_complete') or data.get('skipped'):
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
                before_failures = failures
                if REVIEW in data.get('topology', {}):
                    key, snapshot = REVIEW, data['topology'][REVIEW]
                    try:
                        with transaction.atomic():
                            current = ZabbixDeviceLink.objects.select_for_update().get(pk=link.pk)
                            rows = candidates(current, snapshot)
                            discovered.extend(rows)
                            log.info('SSH discovery on %s: %s observations for review.', current.device, len(rows))
                    except Exception as exc:
                        failures += 1
                        log.error('Connections for %s, table %s failed (%s): %s; other devices continue.', link.device, key, type(exc).__name__, exc)
                if data.get('inventory_complete') and failures == before_failures:
                    observations[link.device_id] = data.get('topology', {})
                    successful.add(link.device_id)
        from netbox_zabbix_connector.utils.logical_links import sync_logical_links
        counts = {}
        logical_created = logical_stale = 0
        try:
            logical_created, logical_stale = sync_logical_links(successful, log, observations, counts)
            created = counts.get('created', 0)
        except Exception as exc:
            failures += 1
            counts.clear()
            log.error('Topology reconciliation rolled back (%s): %s', type(exc).__name__, exc)
        self.job.data = {'logical_created': logical_created, 'logical_stale': logical_stale, 'discovered_connections': discovered, 'inventory_job_ids': inventory_job_ids, 'cables_created': created, 'tunnels_created': counts.get('tunnels',0), 'failed_tables': failures}
        self.job.save(update_fields=['data'])
        log.info('Connection discovery complete: cables created=%s, tunnels created=%s, failed tables=%s', created, counts.get('tunnels',0), failures)
        if failures:
            raise JobFailed()

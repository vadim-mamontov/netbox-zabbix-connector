from django_rq import get_queue

from netbox.jobs import JobRunner, system_job

from netbox_zabbix_connector.models import ZabbixServer
from netbox_zabbix_connector.settings import get_plugin_settings


def GetSyncInterval():
    pluginsettings = get_plugin_settings()
    return pluginsettings.backgroundsync.templates.interval


@system_job(interval=GetSyncInterval())
class SyncTemplatesJob(JobRunner):
    class Meta:
        name = 'Zabbix Sync Templates job'

    def run(self, *args, **kwargs):
        from netbox_zabbix_connector.jobs.synctemplates import SyncTemplatesJob as ImportTemplates
        from netbox.jobs import JobFailed
        servers = ZabbixServer.objects.all()
        if kwargs.get('server_pk'):
            servers = servers.filter(pk=kwargs['server_pk'])
        failed = 0
        for server in servers:
            if not kwargs.get('force') and not server.sync_enabled:
                self.logger.info(f'Skipped {server}: automatic synchronization is disabled.')
                continue
            self.logger.info(f'Importing templates from {server}')
            try:
                ImportTemplates(instance=server, force=kwargs.get('force', False), log=self.logger).run()
            except Exception as exc:
                self.logger.error(f'Template import failed for {server}: {exc}')
                failed += 1
        if failed:
            raise JobFailed()

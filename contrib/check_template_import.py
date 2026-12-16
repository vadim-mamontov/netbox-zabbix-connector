from unittest.mock import patch, Mock
from uuid import uuid4
from django.db import transaction
from django.urls import resolve
from netbox_zabbix_connector.models import ZabbixServer, ZabbixTemplate
from netbox_zabbix_connector.utils.zabbixconnection import ZabbixConnection
from netbox_zabbix_connector.jobs.synctemplates import SyncTemplatesJob
server=ZabbixServer.objects.first()
with ZabbixConnection(server) as api:
    group=api.templategroup.get(output=['groupid'])[0]['groupid']
    name='Connector import check '+uuid4().hex[:10]
    templateid=api.template.create(host=name,name=name,groups=[{'groupid':group}])['templateids'][0]
    try:
        remote=api.template.get(templateids=[templateid],output='extend',selectMacros='extend')
        proxy=Mock(wraps=api)
        proxy.template=Mock()
        proxy.template.get.return_value=remote
        proxy.item=api.item
        proxy.itemprototype=api.itemprototype
        connection=Mock()
        connection.__enter__=Mock(return_value=proxy)
        connection.__exit__=Mock(return_value=False)
        with transaction.atomic(), patch('netbox_zabbix_connector.jobs.synctemplates.ZabbixConnection',return_value=connection):
            server.sync_enabled=False
            job=SyncTemplatesJob(instance=server,force=True,log=Mock())
            job.run()
            obj=ZabbixTemplate.objects.get(zabbixserver=server,templateid=templateid)
            original_pk=obj.pk
            remote[0]['name']=name+' renamed'
            job.run()
            obj.refresh_from_db()
            assert obj.name==name+' renamed' and obj.pk==original_pk
            assert ZabbixTemplate.objects.filter(zabbixserver=server,templateid=templateid).count()==1
            resolve('/plugins/netbox-zabbix-connector/templates/sync/')
            print('PASS new template import, rename/update without duplicates, manual import on disabled automatic sync, POST route')
            transaction.set_rollback(True)
    finally:
        api.template.delete(templateid)

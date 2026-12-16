from uuid import uuid4
from unittest.mock import Mock,patch
from django.db import transaction,connections
from dcim.models import Device
from core.models import Job
from netbox.jobs import JobFailed
from netbox_zabbix_connector.models import ZabbixDeviceLink,ZabbixServer,ZabbixInventorySyncSettings
from netbox_zabbix_connector.utils.inventory_lock import device_inventory_lock
from netbox_zabbix_connector.systemjobs.inventory_devices import DeviceInventoryJob,InventoryConnectionsJob
from netbox_zabbix_connector.systemjobs.sync_linked_inventory import SyncLinkedInventoryJob
with transaction.atomic():
 sample=Device.objects.first();suffix=uuid4().hex[:7]
 device=Device.objects.create(name='parallel-check-'+suffix,site=sample.site,role=sample.role,device_type=sample.device_type)
 link=ZabbixDeviceLink.objects.create(device=device,zabbixserver=ZabbixServer.objects.first(),hostid='parallel-'+suffix,host='parallel-'+suffix)
 other=connections['default'].copy(alias='lock-check')
 connections['lock-check']=other
 try:
  with device_inventory_lock(device.pk) as first:
   assert first
   with patch('netbox_zabbix_connector.utils.inventory_lock.connection',other):
    with device_inventory_lock(device.pk) as second:assert not second
  with patch('netbox_zabbix_connector.utils.inventory_lock.connection',other):
   with device_inventory_lock(device.pk) as released:assert released
 finally:
  other.close()
  del connections['lock-check']
 def job(name):return Job.objects.create(name=name,job_id=uuid4(),queue_name='low')
 child=job(DeviceInventoryJob.name)
 topology={'std.snmp.inventory.lldp.json':{'rows':[{'local_port_id':'ether1'}]}}
 with patch('netbox_zabbix_connector.systemjobs.inventory_devices.sync_linked_device',return_value={'interfaces':2,'failed_tables':0,'topology_snapshots':topology}) as sync:
  DeviceInventoryJob(child).run(link.pk)
  assert sync.call_args.kwargs['phase']=='inventory'
 child.refresh_from_db();assert child.data['inventory_complete'] and child.data['topology']==topology
 failed=job(DeviceInventoryJob.name);failed.data={'inventory_complete':False};failed.save()
 follow=job(InventoryConnectionsJob.name)
 with patch('netbox_zabbix_connector.systemjobs.inventory_devices._sync_device',return_value={'cables':1}) as apply:
  InventoryConnectionsJob(follow).run([child.pk,failed.pk])
  assert apply.call_count==1 and apply.call_args.kwargs['allow_delete'] is False
 settings=ZabbixInventorySyncSettings.load();settings.enabled=True;settings.last_run=None;settings.save()
 scheduler=job(SyncLinkedInventoryJob.name)
 counter=[0]
 def enqueue(**kwargs):
  counter[0]+=1
  return Mock(pk=100000+counter[0],job_id=uuid4())
 with patch.object(DeviceInventoryJob,'enqueue',side_effect=enqueue) as children,patch.object(InventoryConnectionsJob,'get_jobs') as active,patch.object(InventoryConnectionsJob,'enqueue',return_value=Mock(pk=999999)) as dependent:
  active.return_value.filter.return_value=[]
  SyncLinkedInventoryJob(scheduler).run()
  assert children.call_count==ZabbixDeviceLink.objects.filter(parent__isnull=True).count()
  assert all(c.kwargs['queue_name']=='low' and c.kwargs['job_timeout']>0 for c in children.call_args_list)
  assert dependent.call_args.kwargs['depends_on'].allow_failure
 print('PASS independent device dispatch, failure-tolerant topology dependency, successful snapshot staging, failed-device exclusion, explicit timeouts and cross-connection lock release')
 transaction.set_rollback(True)


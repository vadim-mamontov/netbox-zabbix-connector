import time
from uuid import uuid4
from dcim.models import Device
from core.models import Job
from rq.job import Dependency
from netbox_zabbix_connector.models import ZabbixServer,ZabbixDeviceLink
from netbox_zabbix_connector.utils.zabbixconnection import ZabbixConnection
from netbox_zabbix_connector.systemjobs.inventory_devices import DeviceInventoryJob,InventoryConnectionsJob
sample=Device.objects.first();server=ZabbixServer.objects.first();prefix='parallel-live-'+uuid4().hex[:6]
devices=[];remote=[];jobs=[];finished=False
with ZabbixConnection(server) as api:
 try:
  group=api.hostgroup.get(output=['groupid'])[0]['groupid']
  for index in range(3):
   name=prefix+'-'+str(index)
   hostid=api.host.create(host=name,status=1 if index==2 else 0,groups=[{'groupid':group}],inventory_mode=1,inventory={'serialno_a':name})['hostids'][0]
   remote.append(hostid)
   device=Device.objects.create(name=name,site=sample.site,role=sample.role,device_type=sample.device_type);devices.append(device)
   link=ZabbixDeviceLink.objects.create(device=device,zabbixserver=server,hostid=hostid,host=name)
   jobs.append(DeviceInventoryJob.enqueue(name=f'Zabbix Device Inventory: {device}',link_pk=link.pk,queue_name='low',job_timeout=120))
  follow=InventoryConnectionsJob.enqueue(inventory_job_ids=[j.pk for j in jobs],queue_name='low',job_timeout=120,depends_on=Dependency(jobs=[str(j.job_id) for j in jobs],allow_failure=True))
  jobs.append(follow)
  deadline=time.monotonic()+180;last=None
  while time.monotonic()<deadline:
   states=list(Job.objects.filter(pk__in=[j.pk for j in jobs]).order_by('pk').values_list('pk','status'))
   if states!=last:print('LIVE_JOB_STATES',states,flush=True);last=states
   if all(state in ('completed','failed','errored') for _,state in states):finished=True;break
   time.sleep(1)
  assert finished,'Live jobs did not finish; fixtures retained for inspection'
  for device in devices[:2]:
   device.refresh_from_db();assert device.serial==device.name
  follow.refresh_from_db();assert follow.status=='completed'
  jobs[2].refresh_from_db();assert jobs[2].status in ('failed','errored')
  print('PASS real RQ dispatch with two worker replicas: two device inventories completed, one failed device isolated, dependent connection pass completed',flush=True)
 finally:
  if finished or not jobs:
   for j in jobs:
    current=Job.objects.filter(pk=j.pk).first()
    if current:current.delete()
   for d in devices:d.delete()
   if remote:api.host.delete(*remote)

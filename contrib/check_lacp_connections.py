from django.db import transaction
from uuid import uuid4
from dcim.models import Device,Interface,Cable,MACAddress
from netbox_zabbix_connector.models import ZabbixDeviceLink,ZabbixServer
from netbox_zabbix_connector.utils.inventory_sync import _sync_device
from netbox_zabbix_connector.utils.connection_inventory import mac_interfaces
with transaction.atomic():
 sample=Device.objects.first();server=ZabbixServer.objects.first();prefix='lacp-check-'+uuid4().hex[:6]
 def device(name):
  d=Device.objects.create(name=prefix+name,site=sample.site,role=sample.role,device_type=sample.device_type)
  link=ZabbixDeviceLink.objects.create(device=d,zabbixserver=server,hostid=prefix+name,host=prefix+name)
  return d,link
 sw,sl=device('-switch');r1,l1=device('-r1');r2,l2=device('-r2')
 ik='std.snmp.inventory.interfaces.json';lk='std.snmp.inventory.lag.json';nk='std.snmp.inventory.lldp.json'
 _sync_device(sl,{}, {ik:{'rows':[{'if_index':i,'interface':'GigabitEthernet1/0/'+str(i)} for i in range(1,5)]}},source=ik)
 for router,link,mac in [(r1,l1,'02:00:00:00:00:11'),(r2,l2,'02:00:00:00:00:22')]:
  _sync_device(link,{}, {ik:{'rows':[{'if_index':i,'interface':name,'interface_mac':mac} for i,name in [(1,'ether1'),(2,'ether2'),(3,'bond1')]]}},source=ik)
  _sync_device(link,{}, {lk:{'rows':[{'member_if_index':i,'member_interface':'ether'+str(i),'aggregate_if_index':3,'aggregate_interface':'bond1','status':'attached'} for i in [1,2]]}},source=lk)
  assert router.interfaces.get(name='ether1').primary_mac_address_id
  assert mac_interfaces(mac).filter(device=router).count()==3
 assert _sync_device(sl,{}, {'std.snmp.inventory.fdb.qbridge.json':{'rows':[{'interface':'GigabitEthernet1/0/1','mac':'02:00:00:00:00:11'}]}},source='std.snmp.inventory.fdb.qbridge.json')['cables']==0
 rows=[]
 for i in range(1,5):
  router=r1 if i<=2 else r2
  rows.append({'local_port_id':'Gi1/0/'+str(i),'remote_system_name':router.name,'remote_port_id':'ether'+str((i-1)%2+1)})
 assert _sync_device(sl,{}, {nk:{'rows':rows}},source=nk)['cables']==4
 assert _sync_device(sl,{}, {nk:{'rows':rows}},source=nk)['cables']==0
 assert sw.interfaces.exclude(cable__isnull=True).count()==4
 assert not r1.interfaces.get(name='bond1').cable_id
 assert r1.interfaces.get(name='ether1').lag_id
 print('PASS NetBox MAC persistence/lookup, shared MAC ambiguity, 2 routers x 2 LACP member cables via LLDP, repeat import idempotency, LAG membership preserved')
 transaction.set_rollback(True)

from uuid import uuid4
from unittest.mock import Mock
from django.db import transaction
from dcim.models import Device,Interface,Cable
from ipam.models import VLAN
from netbox_zabbix_connector.models import ZabbixDeviceLink,ZabbixServer
from netbox_zabbix_connector.utils.inventory_sync import _sync_device
from netbox_zabbix_connector.utils.connection_inventory import find_port
with transaction.atomic():
 sample=Device.objects.first();prefix='vlan-lldp-check-'+uuid4().hex[:6]
 def device(suffix):
  d=Device.objects.create(name=prefix+suffix,site=sample.site,role=sample.role,device_type=sample.device_type)
  link=ZabbixDeviceLink.objects.create(device=d,zabbixserver=ZabbixServer.objects.first(),hostid=prefix+suffix,host=prefix+suffix)
  return d,link
 router,rl=device('-r');switch,sl=device('-s')
 bridge=Interface.objects.create(device=router,name='bridge1',type='virtual')
 bond=Interface.objects.create(device=router,name='bond1',type='lag')
 members=[Interface.objects.create(device=router,name='ether'+str(n),type='other',lag=bond) for n in [1,2]]
 access=Interface.objects.create(device=router,name='ether3',type='other')
 for n in [1,2]:Interface.objects.create(device=switch,name='GigabitEthernet1/0/'+str(n),type='other')
 assert find_port(router,['bond1','bridge1/bond1/ether1']).pk==members[0].pk
 key='mikrotik.inventory.bridge-vlans.json'
 rows=[{'interface':'bond1','bridge_interface':'bridge1','tagged_vlans':[3010,3020],'untagged_vlan':None,'membership_complete':True},{'interface':'ether3','bridge_interface':'bridge1','tagged_vlans':[],'untagged_vlan':3010,'pvid':3010,'membership_complete':True}]
 _sync_device(rl,{}, {key:{'rows':rows}},source=key,log=Mock())
 bond.refresh_from_db();access.refresh_from_db()
 assert set(bond.tagged_vlans.values_list('vid',flat=True))=={3010,3020}
 assert access.untagged_vlan.vid==3010 and access.mode=='access' and bond.mode=='tagged'
 rows[0]['tagged_vlans']=[3010]
 _sync_device(rl,{}, {key:{'rows':rows}},source=key,log=Mock())
 assert set(bond.tagged_vlans.values_list('vid',flat=True))=={3010}
 lldp={'rows':[{'local_port_id':'Gi1/0/'+str(n),'remote_system_name':router.name+'.example.test','remote_port_id':'bond1','remote_port_description':'bridge1/bond1/ether'+str(n)} for n in [1,2]]}
 assert _sync_device(sl,{}, {'std.snmp.inventory.lldp.json':lldp},source='std.snmp.inventory.lldp.json',log=Mock())['cables']==2
 assert _sync_device(sl,{}, {'std.snmp.inventory.lldp.json':lldp},source='std.snmp.inventory.lldp.json',log=Mock())['cables']==0
 print('PASS bridge tagged/untagged VLAN import and reconciliation; RouterOS compound member LLDP, FQDN peer matching and two physical LACP member cables without duplicates')
 transaction.set_rollback(True)

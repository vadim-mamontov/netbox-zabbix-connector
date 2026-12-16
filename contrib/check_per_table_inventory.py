from unittest.mock import Mock, patch
from django.db import transaction
from dcim.models import Device,Interface,InventoryItem
from netbox_zabbix_connector.models import ZabbixDeviceLink,ZabbixServer
from netbox_zabbix_connector.utils.inventory_sync import _sync_device,sync_linked_device
with transaction.atomic():
 sample=Device.objects.first()
 d=Device.objects.create(name='per-table-reconciliation-check',site=sample.site,role=sample.role,device_type=sample.device_type)
 link=ZabbixDeviceLink.objects.create(device=d,zabbixserver=ZabbixServer.objects.first(),hostid='table-check',host='table-check')
 interface_key='std.snmp.inventory.interfaces.json'; hardware_key='std.snmp.inventory.hardware.json'
 def interfaces(rows):return {interface_key:{'rows':rows,'coverage':'observed_rows'}}
 _sync_device(link,{},interfaces([{'if_index':1,'interface':'old'},{'if_index':2,'interface':'keep'}]),True,source=interface_key)
 _sync_device(link,{}, {hardware_key:{'rows':[{'entity_class':'fan','entity_index':1,'name':'fan'}]}},True,source=hardware_key)
 _sync_device(link,{},interfaces([{'if_index':2,'interface':'keep'}]),True,source=interface_key)
 assert not Interface.objects.filter(device=d,name='old').exists()
 assert InventoryItem.objects.filter(device=d).exists()
 # Missing hardware collection must not prevent interface removal or lose hardware tracking.
 assert any(k.startswith('hardware:') for k in link.inventory_objects)
 # Shared ownership: the second source can retain an interface removed from the first.
 ip_key='cisco.inventory.ipv4.json'
 _sync_device(link,{}, {ip_key:{'rows':[{'if_index':2,'interface':'keep'}]}},True,source=ip_key)
 _sync_device(link,{},interfaces([{'if_index':3,'interface':'new'}]),True,source=interface_key)
 assert Interface.objects.filter(device=d,name='keep').exists()
 api=Mock();api.host.get.return_value=[{'hostid':'table-check','status':'0','interfaces':[{'available':'1'}]}]
 conn=Mock();conn.__enter__=Mock(return_value=api);conn.__exit__=Mock(return_value=False)
 snaps={'std.snmp.inventory.connectors.json':{'rows':[{'kind':'console_candidate','name':'console'}],'coverage':'candidates_observed'},'std.snmp.inventory.lag.json':{'rows':[{'aggregate_if_index':99,'member_if_index':2,'status':'attached'}],'coverage':'member_evidence_observed'}}
 import netbox_zabbix_connector.utils.inventory_sync as module
 real=module._sync_device
 def injected(*args,**kwargs):
  if kwargs.get('source')=='std.snmp.inventory.lag.json':raise ValueError('synthetic table failure')
  return real(*args,**kwargs)
 with patch.object(module,'ZabbixConnection',return_value=conn),patch.object(module,'_host_inventory',return_value={}),patch.object(module,'enrich_host_inventory',return_value={}),patch.object(module,'_api_snapshot',return_value=(snaps,[])),patch.object(module,'_sync_device',side_effect=injected):
  stats=sync_linked_device(link,log=Mock())
 assert stats['failed_tables']==1 and d.consoleports.filter(name='console').exists()
 print('PASS independent stale removal, absent-table preservation, shared ownership, healthy table commits despite another table failure')
 transaction.set_rollback(True)

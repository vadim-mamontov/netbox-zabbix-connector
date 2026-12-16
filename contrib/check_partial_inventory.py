import json
from unittest.mock import Mock
from django.db import transaction
from django.utils import timezone
from dcim.models import Device, Interface
from ipam.models import IPAddress
from netbox_zabbix_connector.models import ZabbixDeviceLink, ZabbixServer
from netbox_zabbix_connector.utils.inventory_sync import _sync_device, _api_snapshot
api=Mock()
def item(key,rows):
 return {'key_':key,'lastvalue':json.dumps({'schema_version':1,'rows':rows,'row_count':len(rows),'coverage':'observed_rows'}),'state':'0','status':'0','lastclock':str(int(timezone.now().timestamp())),'error':''}
api.item.get.return_value=[item('cisco.inventory.ipv4.json',[{'if_index':1,'interface':'Eth1','cidr':'192.0.2.238/32'}]),item('std.snmp.inventory.hardware.json',[]),item('std.snmp.inventory.connectors.json',[{'name':None,'interface':''}])]
snaps,issues=_api_snapshot(api,'test',log=Mock())
assert list(snaps)==['cisco.inventory.ipv4.json'] and not issues
with transaction.atomic():
 sample=Device.objects.first()
 d=Device.objects.create(name='connector-partial-json-check',site=sample.site,role=sample.role,device_type=sample.device_type)
 old=Interface.objects.create(device=d,name='Existing',type='other')
 assert not IPAddress.objects.filter(address__net_host='192.0.2.238').exists()
 ip=IPAddress(address='192.0.2.238/32',status='active',assigned_object=old);ip.save()
 link=ZabbixDeviceLink.objects.create(device=d,zabbixserver=ZabbixServer.objects.first(),hostid='partial-json-check',host='partial-json-check')
 stats=_sync_device(link,{'serialno_a':'updated-despite-conflict'},snaps,log=Mock())
 d.refresh_from_db();ip.refresh_from_db()
 assert stats['skipped_ips']==1 and d.serial=='updated-despite-conflict'
 assert ip.assigned_object==old and Interface.objects.filter(device=d,name='Eth1').exists()
 print('PASS single vendor JSON imports; missing, empty and null-only collections skipped; IP conflict preserved while other updates commit')
 transaction.set_rollback(True)

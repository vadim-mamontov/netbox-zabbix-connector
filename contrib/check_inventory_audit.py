from django.db import transaction
from django.contrib.contenttypes.models import ContentType
from dcim.models import Device,Interface
from core.models import ObjectChange
from netbox_zabbix_connector.models import ZabbixDeviceLink,ZabbixServer
from netbox_zabbix_connector.utils.inventory_sync import _sync_device
with transaction.atomic():
 sample=Device.objects.first()
 d=Device.objects.create(name='inventory-audit-check',site=sample.site,role=sample.role,device_type=sample.device_type)
 link=ZabbixDeviceLink.objects.create(device=d,zabbixserver=ZabbixServer.objects.first(),hostid='audit-check',host='audit-check')
 device_ct=ContentType.objects.get_for_model(Device)
 def changes():return ObjectChange.objects.filter(related_object_type=device_ct,related_object_id=d.pk,user_name='Zabbix inventory sync')
 source='std.snmp.inventory.interfaces.json'
 def rows(name):return {source:{'rows':[{'interface':name,'if_index':1,'mtu':1500}]}}
 _sync_device(link,{'serialno_a':'audit-serial'},rows('audit1'),source=source)
 entry=changes().get(action='create')
 assert entry.postchange_data and entry.prechange_data is None
 count=changes().count()
 _sync_device(link,{},rows('audit1'),source=source)
 assert changes().count()==count
 _sync_device(link,{},rows('audit-renamed'),source=source)
 entry=changes().get(action='update')
 assert entry.prechange_data['name']=='audit1' and entry.postchange_data['name']=='audit-renamed'
 _sync_device(link,{}, {source:{'rows':[]}},allow_delete=True,source=source)
 assert changes().filter(action='delete').exists()
 print('PASS native device Change Log: component create, update before/after, stale delete, unchanged run adds no records')
 transaction.set_rollback(True)

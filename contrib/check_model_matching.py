from uuid import uuid4
from django.db import transaction
from dcim.models import Manufacturer,DeviceType
from netbox_zabbix_connector.utils.import_defaults import match_device_type
with transaction.atomic():
 prefix='matching-check-'+uuid4().hex[:5]
 c=Manufacturer.objects.filter(name__iexact='Cisco').first() or Manufacturer.objects.create(name='Cisco',slug=prefix+'cisco')
 m=Manufacturer.objects.filter(name__iexact='MikroTik').first() or Manufacturer.objects.create(name='MikroTik',slug=prefix+'mikrotik')
 def dtype(vendor,model):return DeviceType.objects.filter(manufacturer=vendor,model=model).first() or DeviceType.objects.create(manufacturer=vendor,model=model,slug=prefix+str(DeviceType.objects.count()))
 cisco=dtype(c,'WS-C2960X-24TS-L');micro=dtype(m,'RB750Gr3');plus=dtype(m,'CRS326-24G-2S+');plain=dtype(m,'CRS326-24G-2S')
 cases=[({'inventory':{'vendor':'Cisco Systems, Inc.','hardware':'Cisco WS-C2960X-24TS-L'}},cisco),({'inventory':{'vendor':'MikroTik','hardware':'RouterBOARD 750Gr3'}},micro),({'inventory':{'vendor':'MikroTik','hardware':'MikroTik RouterBOARD 750Gr3'}},micro),({'inventory':{},'_vendor':'Cisco Systems Inc.','_system_description':'Cisco IOS Software, model WS-C2960X-24TS-L, Version 15.2'},cisco),({'inventory':{},'_model_values':['unrelated module', 'CRS326-24G-2S+'],'_vendor':'MikroTik'},plus)]
 for host,expected in cases:
  actual,reason=match_device_type(host,DeviceType.objects.filter(pk__in=[cisco.pk,micro.pk,plus.pk,plain.pk]).select_related('manufacturer'))
  assert actual and actual.pk==expected.pk,(host,reason)
 assert not match_device_type({'inventory':{'vendor':'MikroTik','hardware':'CRS326'}},[plus,plain])[0]
 print('PASS Cisco aliases, RouterBOARD/RB names, vendor-prefixed models, sysDescr product tokens, multiple model candidates and distinct + variants')
 transaction.set_rollback(True)

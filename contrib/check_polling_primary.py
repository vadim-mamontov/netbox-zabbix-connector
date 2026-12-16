from uuid import uuid4
from unittest.mock import Mock
from django.db import transaction
from dcim.models import Device,Interface
from ipam.models import IPAddress
from core.models import ObjectChange
from netbox_zabbix_connector.models import ZabbixDeviceLink,ZabbixServer
from netbox_zabbix_connector.utils.primary_ip import polling_primary
with transaction.atomic():
 sample=Device.objects.first();suffix=uuid4().hex[:6]
 d=Device.objects.create(name='polling-primary-'+suffix,site=sample.site,role=sample.role,device_type=sample.device_type)
 link=ZabbixDeviceLink.objects.create(device=d,zabbixserver=ZabbixServer.objects.first(),hostid='primary-'+suffix,host='primary-'+suffix)
 addresses=['198.51.100.247','198.51.100.248','198.51.100.249']
 assert not any(IPAddress.objects.filter(address__net_host=a).exists() for a in addresses)
 iface=Interface.objects.create(device=d,name='ether1',type='other')
 owned=IPAddress(address=addresses[0]+'/24',status='active',assigned_object=iface);owned.save()
 def endpoint(ip,kind='2'):return {'main':'1','type':kind,'useip':'1','ip':ip}
 assert polling_primary(link,[endpoint(addresses[1],'1'),endpoint(addresses[0])],Mock())==1
 d.refresh_from_db();assert d.primary_ip4_id==owned.pk and str(owned.address).endswith('/24')
 assert polling_primary(link,[endpoint(addresses[1])],Mock())==1
 count=ObjectChange.objects.count()
 assert polling_primary(link,[endpoint(addresses[1])],Mock())==0
 assert ObjectChange.objects.count()==count
 foreign=Device.objects.create(name='foreign-primary-'+suffix,site=sample.site,role=sample.role,device_type=sample.device_type)
 foreign_iface=Interface.objects.create(device=foreign,name='ether1',type='other')
 conflict=IPAddress(address=addresses[2]+'/32',status='active',assigned_object=foreign_iface);conflict.save()
 d.refresh_from_db();previous=d.primary_ip4_id
 assert polling_primary(link,[endpoint(addresses[2])],Mock())==0
 d.refresh_from_db();assert d.primary_ip4_id==previous
 conflict.refresh_from_db();assert conflict.assigned_object==foreign_iface
 assert polling_primary(link,[{'main':'1','type':'2','useip':'0','dns':'example.invalid','ip':addresses[0]}],Mock())==0
 print('PASS polling primary: SNMP preference, existing IP/interface reuse, management fallback, no-op audit, duplicate preservation and DNS skip')
 transaction.set_rollback(True)


from unittest.mock import patch
from django.test import RequestFactory
from django.contrib.auth import get_user_model
from django.db import transaction
from dcim.models import Device
from netbox_zabbix_connector.models import ZabbixServer,ZabbixDeviceLink
from netbox_zabbix_connector.views.bulksync import SyncFromZabbixView
from django.template.loader import render_to_string
with transaction.atomic():
 server=ZabbixServer.objects.first();sample=Device.objects.first();user=get_user_model().objects.filter(is_superuser=True).first()
 d=Device.objects.create(name='bulk-filter-check',site=sample.site,role=sample.role,device_type=sample.device_type)
 main=ZabbixDeviceLink.objects.create(device=d,zabbixserver=server,hostid='filter-linked',host='filter-linked')
 ZabbixDeviceLink.objects.create(device=d,zabbixserver=server,hostid='filter-dependent',host='filter-dependent',parent=main,is_icmp=True)
 def host(key,group):return {'hostid':key,'host':key,'hostgroups':[{'groupid':group}],'interfaces':[],'tags':[]}
 hosts=[host('filter-linked','1'),host('filter-dependent','2'),host('filter-free-one','1'),host('filter-free-two','2')]
 groups=[{'groupid':'1','name':'Routers'},{'groupid':'2','name':'Switches'}]
 def context(params):
  params={'server':server.pk,**params};request=RequestFactory().get('/',params);request.user=user
  with patch('netbox_zabbix_connector.views.bulksync.discover',return_value=(hosts,groups,[])),patch('netbox_zabbix_connector.views.bulksync.render',side_effect=lambda r,t,c:c):
   return SyncFromZabbixView().selection(request)
 ctx=context({'unlinked_only':'1','hostgroups':['1','2']})
 assert {i['id'] for i in ctx['items']}=={'filter-free-one','filter-free-two'}
 assert {i['id'] for i in context({'unlinked_only':'1','hostgroups':['2']})['items']}=={'filter-free-two'}
 assert len(context({})['items'])==4
 req=RequestFactory().get('/');req.user=user
 html=render_to_string('netbox_zabbix_connector/bulk_selection.html',ctx,request=req)
 assert 'Unlinked hosts only' in html and 'filter-hostgroups' in html
 print('PASS host-group union, unlinked main/dependent exclusion, combined filters, all-host default, rendered controls')
 transaction.set_rollback(True)


from unittest.mock import Mock
from django.db import transaction
from django.test import RequestFactory
from django.contrib.auth import get_user_model
from dcim.models import Device
from netbox_zabbix_connector.models import ZabbixServer, ZabbixDeviceLink
from netbox_zabbix_connector.utils.inventory_sync import enrich_host_inventory
from netbox_zabbix_connector.utils.zabbixconnection import ZabbixConnection
from netbox_zabbix_connector.views.zabbixdevicelink import ZabbixDeviceLinkView
api=Mock()
api.item.get.return_value=[{'key_':'system.descr','lastvalue':'RouterOS RB750 MikroTik','state':'0'}, {'key_':'system.hw.model','lastvalue':'RB750','state':'0'}]
result=enrich_host_inventory(api,'1',{'vendor':'1'})
assert result['vendor']=='MikroTik' and result['model']=='RB750'
api.item.get.return_value=[{'key_':'system.objectid','lastvalue':'1.3.6.1.4.1.14988.1','state':'0'}]
assert enrich_host_inventory(api,'1',{})['vendor']=='MikroTik'
print('PASS MikroTik vendor, numeric vendor and OID fallback')
server=ZabbixServer.objects.first()
with ZabbixConnection(server) as api:
    groups=api.hostgroup.get(output=['groupid'])
    template=next(t for t in api.template.get(output=['templateid','host']) if t['host']=='ICMP Ping')
    hostid=api.host.create(host='connector-edit-assignments-check', groups=[{'groupid':groups[0]['groupid']}])['hostids'][0]
    try:
        with transaction.atomic():
            sample=Device.objects.first()
            device=Device.objects.create(name='connector-edit-assignments-check',site=sample.site,role=sample.role,device_type=sample.device_type)
            ZabbixDeviceLink.objects.create(device=device,zabbixserver=server,hostid=hostid,host='connector-edit-assignments-check')
            request=RequestFactory().get('/',{'server':server.pk})
            request.user=get_user_model().objects.filter(is_superuser=True).first()
            context=ZabbixDeviceLinkView()._context(request,device)
            assert context['can_edit_assignments'] and groups[0]['groupid'] in context['edit_group_ids']
            api.host.update(hostid=hostid,groups=[{'groupid':groups[0]['groupid']}],templates=[{'templateid':template['templateid']}])
            context=ZabbixDeviceLinkView()._context(request,device)
            assert template['templateid'] in context['edit_template_ids']
            api.host.update(hostid=hostid,templates=[])
            assert not ZabbixDeviceLinkView()._context(request,device)['edit_template_ids']
            from django.template.loader import render_to_string
            assert 'edit-hostgroups' in render_to_string('netbox_zabbix_connector/device_link_form.html',context)
            transaction.set_rollback(True)
            print('PASS live Zabbix group/template preselection, linking/unlinking templates, rendered edit fields')
    finally:
        api.host.delete(hostid)

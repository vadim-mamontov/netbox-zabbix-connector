from unittest.mock import Mock
from django.db import transaction
from dcim.models import Device,Interface
from netbox_zabbix_connector.models import ZabbixDeviceLink,ZabbixServer
from netbox_zabbix_connector.utils.inventory_sync import interface_type,infer_vendor,enrich_host_inventory,_sync_device
for name in ['vlan100','Vlan20','GigabitEthernet0/1.30','wireguard1','wg0','ovpn-out1','l2tp-office','Tunnel0','bridge1']:
 assert interface_type(name,{})=='virtual',name
for name in ['Port-channel1','bonding1']:
 assert interface_type(name,{})=='lag',name
assert interface_type('custom-interface',{'if_type':135})=='virtual'
assert infer_vendor({'vendor':'Unknown','hardware':'CCR2004-16G-2S+'})=='MikroTik'
assert infer_vendor({'vendor':'1','hardware':'C9300-48P'})=='Cisco'
api=Mock();api.item.get.return_value=[{'key_':'system.hw.model[mtxrBoardName.0]','lastvalue':'RB5009UG+S+','state':'0'}]
assert enrich_host_inventory(api,'x',{})['vendor']=='MikroTik'
with transaction.atomic():
 sample=Device.objects.first()
 d=Device.objects.create(name='connector-type-mapping-check',site=sample.site,role=sample.role,device_type=sample.device_type)
 link=ZabbixDeviceLink.objects.create(device=d,zabbixserver=ZabbixServer.objects.first(),hostid='type-check',host='type-check')
 iface=Interface.objects.create(device=d,name='vlan100',type='other')
 _sync_device(link,{'vendor':'Unknown','hardware':'C9300-48P'},{'std.snmp.inventory.interfaces.json':{'rows':[{'if_index':1,'interface':'vlan100','description':'Customer VLAN','mtu':1500,'speed_mbps':1000,'admin_status':2,'duplex':'full'}]}})
 iface.refresh_from_db();d.refresh_from_db()
 assert iface.type=='virtual' and d.device_type.manufacturer.name=='Cisco'
 assert iface.description=='Customer VLAN' and iface.mtu==1500 and iface.speed==1000000 and iface.enabled is False and iface.duplex=='full'
 _sync_device(link,{}, {'std.snmp.inventory.interfaces.json':{'rows':[{'if_index':1,'interface':'vlan100'}]}})
 iface.refresh_from_db()
 assert iface.description=='Customer VLAN' and iface.mtu==1500
 print('PASS interface description, MTU, speed unit conversion, admin state, duplex and preservation of missing fields')
 print('PASS VLAN/VPN classification, reported ifType, manufacturer model fallback, parameterized MikroTik model, corrections to existing imported records')
 transaction.set_rollback(True)

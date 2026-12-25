"""Isolated Django integration test with simulated NetBox cable termination signals."""
import runpy
from pathlib import Path
globals().update(runpy.run_path(str(Path(__file__).with_name('check_logical_orm.py'))))
from django.utils import timezone
from netbox_zabbix_connector.utils.topology import resolve


class Settings(models.Model):
    snapshot_max_age_minutes = models.PositiveIntegerField(default=30)
    mac_max_skew_minutes = models.PositiveIntegerField(default=5)
    topology_state = models.JSONField(default=dict)
    class Meta:
        app_label = 'netbox_zabbix_connector'


class Cable(models.Model):
    last_updated = models.DateTimeField(auto_now=True)
    label = models.CharField(max_length=100)
    status = models.CharField(max_length=20)
    class Meta:
        app_label = 'dcim'

    def __init__(self,*args,**kwargs):
        self.ends = kwargs.pop('a_terminations',[]) + kwargs.pop('b_terminations',[])
        super().__init__(*args,**kwargs)

    def save(self,*args,**kwargs):
        super().save(*args,**kwargs)
        for p in self.ends:
            assert p.type == 'other'
            Interface.objects.filter(pk=p.pk).update(cable=self.pk)

    def delete(self):
        Interface.objects.filter(cable=self.pk).update(cable=None)
        return super().delete()


class Tunnel(models.Model):
    name = models.CharField(max_length=100,unique=True)
    status = models.CharField(max_length=20)
    encapsulation = models.CharField(max_length=50)
    description = models.CharField(max_length=200)
    last_updated = models.DateTimeField(auto_now=True)
    class Meta:
        app_label = 'dcim'


class TunnelTermination(models.Model):
    role = models.CharField(max_length=20)
    termination_id = models.IntegerField(unique=True)
    termination_type = models.ForeignKey(ContentType,on_delete=models.CASCADE)
    tunnel = models.ForeignKey(Tunnel,on_delete=models.CASCADE)
    last_updated = models.DateTimeField(auto_now=True)
    class Meta:
        app_label = 'dcim'


sys.modules['vpn.models'] = Obj(Tunnel=Tunnel,TunnelTermination=TunnelTermination)
with connection.schema_editor() as editor:
    for model in (Settings,Cable,Tunnel,TunnelTermination):
        editor.create_model(model)
Settings.objects.create(pk=1)
models_mod.ZabbixInventorySyncSettings=Settings
sys.modules['dcim.models'].Cable=Cable
sys.modules['dcim.models'].MACAddress=Mock()
sys.modules['netbox_zabbix_connector.utils.connection_inventory']=Obj(
    normalized_mac=lambda s:s,port_name=lambda s:s,lldp_pairs=Mock())
Interface.objects.filter(pk=1).update(type='virtual',name='wg-vpn-gw1')
Interface.objects.filter(pk=2).update(name='wg_branch_site-west26')
data={i:{'_health':{'healthy':True,'ip':1}} for i in (1,2)}
sync_logical_links({1,2},log,data)
assert Tunnel.objects.exists(),log.warning.call_args
assert Tunnel.objects.get().encapsulation=='wireguard'
assert TunnelTermination.objects.count()==2 and not Cable.objects.exists()
assert Interface.objects.get(pk=1).type=='virtual'
assert LogicalConnection.objects.active().count()==1000
from netbox_zabbix_connector.utils.managed_tunnels import protocol
for n,k in [('L2TP-office','l2tp'),('gre1','gre'),('WG_peer','wireguard'),('office','ip-ip')]:
    assert protocol(Obj(name=n),Obj(name='unknown'))[0]==k
data[1]['_health']['router_types']={'wg-vpn-gw1':'gre-tunnel'}
sync_logical_links({1,2},log,data)
assert Tunnel.objects.get().encapsulation=='gre'
assert TunnelTermination.objects.count()==2
IPAddress.objects.filter(assigned_object_id=1).update(status='reserved')
sync_logical_links({1},log,data)
assert Tunnel.objects.count()==1
sync_logical_links({1,2},log,data)
assert not Tunnel.objects.exists()
IPAddress.objects.filter(assigned_object_id=1).update(status='active')
sync_logical_links({1,2},log,data)
Tunnel.objects.update(name='operator')
IPAddress.objects.filter(assigned_object_id=1).update(status='reserved')
sync_logical_links({1,2},log,data)
assert Tunnel.objects.get().name=='operator'
a,b = [Interface.objects.create(device_id=i,type='lag',name='bond') for i in (1,2)]
x,y = [Interface.objects.create(device_id=p.device_id,lag_id=p.pk) for p in (a,b)]
ports={p.pk:p for p in (a,b,x,y)}
mac='02:00:00:00:00:01'
learned={a.pk:{mac},b.pk:{'other'}}
clocks={a.pk:1000,b.pk:1010}
log.debug_enabled = True
def trace():
    return '\n'.join(c.args[0] % c.args[1:] for c in log.debug.call_args_list)
def check(neighbors=()):
    return resolve(ports,{mac:{y.pk}},learned,clocks,neighbors,log,max_skew=300)
assert check()=={(a.pk,b.pk):'lag'}
assert check([(x.pk,y.pk)])=={(x.pk,y.pk):'lldp',(a.pk,b.pk):'lag'}
learned[a.pk].add('other')
assert not check()
assert 'shared third-party MAC other' in trace()
learned[a.pk].remove('other')
clocks[b.pk]=1500
assert not check()
assert 'sample skew 500s' in trace()
sys.modules['dcim.models'].MACAddress.objects.filter.return_value.values_list.return_value=[(y.pk,mac)]
for d,m in [(1,mac),(2,'02:00:00:00:00:02')]:
    data[d]['std.snmp.inventory.fdb.bridge.json']={'_clock':int(timezone.now().timestamp()),
                                                  'rows':[{'interface':'bond','mac':m}]}
key = 'std.snmp.inventory.fdb.bridge.json'
data[1][key]['_clock'] -= 2400
data[2][key]['_clock'] -= 1800
sync_logical_links({1,2},log,data)
assert not LogicalConnection.objects.active().filter(source='lag').exists()
Settings.objects.update(snapshot_max_age_minutes=60)
sync_logical_links({1,2},log,data)
assert not LogicalConnection.objects.active().filter(source='lag').exists()
Settings.objects.update(mac_max_skew_minutes=10)
sync_logical_links({1,2},log,data)
assert LogicalConnection.objects.active().visible_to(request.user).get(source='lag').interface_a_id==a.pk
Settings.objects.update(mac_max_skew_minutes=5)
sync_logical_links({1,2},log,data)
assert LogicalConnection.objects.active().filter(source='lag').exists()
Settings.objects.update(snapshot_max_age_minutes=30)
for d in (1,2):
    data[d][key]['_clock']=int(timezone.now().timestamp())
print('Custom age, skew boundary and stale-link protection passed.')
sys.modules['netbox_zabbix_connector.utils.connection_inventory'].lldp_pairs.return_value=[(x,y)]
data[1]['std.snmp.inventory.lldp.json']={'_clock':int(timezone.now().timestamp()),'rows':[{}]}
sync_logical_links({1,2},log,data)
assert LogicalConnection.objects.active().filter(source='lag').count()==1
assert Cable.objects.filter(label__startswith='ZBX-AUTO:lldp:').exists()
from netbox_zabbix_connector.utils.manual_lag import set_lag
from django.core.exceptions import ValidationError
set_lag(request.user,b.pk,a.pk,disconnect=True)
sync_logical_links({1,2},log,data)
assert not LogicalConnection.objects.active().for_interfaces([a.pk]).exists()
assert LogicalConnection.objects.get(interface_a_id=a.pk).status=='disabled'
assert 'rediscovery suppressed' in trace()
assert Cable.objects.get().label.startswith('ZBX-AUTO:lldp:')
z = Interface.objects.create(device_id=2,name='new')
neighbors = sys.modules['netbox_zabbix_connector.utils.connection_inventory'].lldp_pairs
neighbors.return_value=[(x,z)]
sync_logical_links({1,2},log,data)
assert Cable.objects.get().label==f'ZBX-AUTO:lldp:{x.pk}:{z.pk}'
Cable.objects.update(label='manual')
neighbors.return_value=[(x,y)]
sync_logical_links({1,2},log,data)
assert Cable.objects.get().label=='manual'
print('Tunnel creation, protection, retirement, MAC overlap, skew, LAG and physical promotion passed.')

set_lag(request.user,b.pk,a.pk)
sync_logical_links({1,2},log,data)
manual = LogicalConnection.objects.active().get(source='manual_lag')
assert manual.owner_id is None and manual.interface_a_id==a.pk
c=Interface.objects.create(device_id=2,type='lag',name='bundle')
try:
    set_lag(request.user,a.pk,c.pk)
    raise AssertionError('duplicate allowed')
except ValidationError:
    pass
set_lag(request.user,a.pk,b.pk,disconnect=True)
sync_logical_links({1,2},log,data)
assert not LogicalConnection.objects.active().for_interfaces([a.pk]).exists()
assert Cable.objects.get().label=='manual'
set_lag(request.user,a.pk,c.pk)
sync_logical_links({1,2},log,data)
assert LogicalConnection.objects.active().get(source='manual_lag').interface_b_id==c.pk
print('Manual LAG, endpoint reservation, disconnect, relink and member cable retention passed.')

from netbox_zabbix_connector.utils.managed_connections import discover, REVIEW
vlan = Interface.objects.create(device_id=1,name='office',type='virtual')
bridge = Interface.objects.create(device_id=1,name='bridge',type='bridge')
vlan.parent_id = a.pk
ports.update({vlan.pk:vlan,bridge.pk:bridge})
now = int(timezone.now().timestamp())
fdb = 'std.snmp.inventory.fdb.bridge.json'
sys.modules['dcim.models'].MACAddress.objects.filter.return_value.values_list.return_value=[(vlan.pk,mac)]
obs = {1:{REVIEW:{'rows':[{'evidence':'hosts','on-interface':'office','mac-address':'02:00:00:00:00:02','_clock':now}]}},
       2:{fdb:{'_clock':now,'rows':[{'interface':'bond','mac':mac}]}}}
def vlan_links():
    return discover(ports,obs,log,max_age=1800,max_skew=300)[0]
assert vlan_links()=={(a.pk,b.pk):'lag'}
vlan.parent_id = None
assert not vlan_links()
obs[1]['_health']={'vlan_parents':{'office':['bridge',42]},
                   'memberships':[dict(bridge_interface='bridge',interface='bond',tagged_vlans=[42])]}
assert vlan_links()=={(a.pk,b.pk):'lag'}
assert 'VLAN=42 parent=bridge MAC=02:00:00:00:00:02 -> parent LAG device #1/bond' in trace()
assert 'effective owner device #1/bond' in trace()
obs[1][REVIEW]['rows'][0].update({'on-interface':'bridge','vid':'42'})
assert vlan_links()=={(a.pk,b.pk):'lag'}
obs[1][REVIEW]['rows'][0]['on-interface']='office'
obs[1]['_health']['memberships'].append(dict(bridge_interface='bridge',interface='other',tagged_vlans=[42]))
assert not vlan_links()
obs[1]['_health']['vlan_parents']['office']=['bond',42]
obs[1][REVIEW]['rows'][0].update(evidence='arp',interface='office')
assert vlan_links()=={(a.pk,b.pk):'lag'}
obs[2]={REVIEW:{'rows':[{'evidence':'arp','interface':'bond','mac-address':mac,'_clock':now}]}}
assert not vlan_links()
print('Discovered LAG suppression, VLAN parent, bridge ambiguity and ARP corroboration passed.')

assert 'ARP on both sides' in trace()
assert 'Skipping ambiguous VLAN 42' in trace()
assert 'LAG result' in trace()
log.debug_enabled = False
log.debug.reset_mock()
assert not vlan_links()
assert 'MAC=' not in trace() and 'ARP on both sides' not in trace()
print('Debug MAC, VLAN, parent, owner, rejection and suppression checks passed.')

from types import SimpleNamespace as NS
def port(pk,dev,name,lag_id=None):
    return NS(pk=pk,device_id=dev,name=name,lag_id=lag_id,type='lag' if not lag_id else 'other')
ports={1:port(1,1,'LACP_VRRP'),2:port(2,1,'ether1',1),3:port(3,1,'ether2',1),
       4:port(4,2,'Po1'),5:port(5,2,'Po2')}
router='02:00:00:02:a3:02'
switch='02:00:00:00:01:00'
other='02:00:00:02:a2:6a'
now=int(timezone.now().timestamp())
rows=[{'evidence':'lacp','port':p,'partner-sys-id':switch,'key':'7','partner-key':'1',
       'flags':'A-GSCD--','partner-flags':'A-GSCD--','_clock':now} for p in ('ether1','ether2')]
aggs=[dict(interface='Po1',actor_system=switch,actor_key='0x1',partner_system=router,partner_key='0x7'),
      dict(interface='Po2',actor_system=switch,actor_key=2,partner_system=other,partner_key=7)]
obs={1:{REVIEW:{'rows':rows},'_health':{'bond_macs':{'LACP_VRRP':router},'bond_times':{'LACP_VRRP':now}}},
     2:{'_health':{'lacp_aggregates':aggs,'lag_clock':now}}}
sys.modules['dcim.models'].MACAddress.objects.filter.return_value.values_list.return_value=[]
assert vlan_links()=={(1,4):'lag'}
obs[2]['_health']['lag_clock']=now-400
assert not vlan_links()
obs[2]['_health']['lag_clock']=now
aggs[0]['partner_system']=other
assert not vlan_links()
aggs[0]['partner_system']=router
rows[1]['partner-key']='2'
assert not vlan_links()
print('Reciprocal LACP Po1/Po2 identity, skew, wrong system ID and inconsistent keys passed.')

# Routed VLAN on VRRP over a filtering bridge, with the bond as tagged trunk.
ports[6] = port(6,1,'vrrp1')
ports[6].type='virtual'
ports[7] = port(7,1,'bridge')
ports[7].type='bridge'
ports[8] = port(8,1,'office')
ports[8].type='virtual'
obs={1:{REVIEW:{'rows':[{'evidence':'arp','interface':'office','mac-address':mac,'_clock':now}]},
        '_health':{'vlan_parents':{'office':['vrrp1',42],'vrrp1':['bridge',None]},
                   'memberships':[dict(bridge_interface='bridge',interface='LACP_VRRP',tagged_vlans=[42])]}},
     2:{fdb:{'_clock':now,'rows':[{'interface':'Po1','mac':router}]}}}
sys.modules['dcim.models'].MACAddress.objects.filter.return_value.values_list.return_value=[(8,router)]
log.debug_enabled=True
assert vlan_links()=={(1,4):'lag'}
assert 'office -> vrrp1 -> bridge -> LACP_VRRP' in trace()
del ports[6]
assert vlan_links()=={(1,4):'lag'}
obs[1]['_health']['memberships'].append(dict(bridge_interface='bridge',interface='backup',tagged_vlans=[42]))
assert not vlan_links()
obs[1]['_health']['vlan_parents']['vrrp1']=['office',None]
assert not vlan_links()
print('VLAN over VRRP, missing intermediate interface, multi-trunk ambiguity and cycle checks passed.')

# Dual router test: both MikroTiks have the same bond name and key. Cisco reports
# separate groups. The four physical member lag_id values initially are null.
from netbox_zabbix_connector.utils.routeros import normalize
from copy import deepcopy
for dev in (169,170,171):
    Device.objects.create(pk=dev)
    ZabbixDeviceLink.objects.create(device_id=dev)
now=int(timezone.now().timestamp())
obs={171:{'_health':{'lacp_aggregates':aggs,'lag_clock':now,'healthy':True}}}
lags={}
merged_by_device={}
for group,dev in enumerate((169,170),1):
    lags[dev]=Interface.objects.create(device_id=dev,name='LACP_VRRP',type='lag')
    for member in ('ether1','ether2'):
        Interface.objects.create(device_id=dev,name=member)
    snap={'std.snmp.inventory.lag.json':{'rows':[{'member_interface':'ether1','member_if_index':1,
          'status':'membership_unknown'}],'aggregators':[{'interface':'LACP_VRRP','if_index':99}]},
          'mikrotik.ssh.bonds.json':{'rows':[{'name':'LACP_VRRP','slaves':'ether1,ether2','mode':'802.3ad'}]},
          'mikrotik.ssh.lacp.json':{'rows':[dict(r,**{'partner-key':str(group)}) for r in rows],'_clock':now}}
    mapping=normalize(snap,{},log)
    merged=merged_by_device[dev]=snap['std.snmp.inventory.lag.json']
    assert merged['row_count']==2 and merged['rows'][0]['member_if_index']==1
    assert all(r['aggregate_if_index']==99 for r in merged['rows'])
    obs[dev]={REVIEW:snap[REVIEW],'_health':{'healthy':True,'bond_members':mapping,'bond_members_clock':now}}
    lags[group]=Interface.objects.create(device_id=171,name='Po'+str(group),type='lag')
obs[169]['_health'].update(bond_macs={'LACP_VRRP':router},bond_times={'LACP_VRRP':now})
ports={i.pk:i for i in Interface.objects.filter(device_id__in=obs)}
def pair(dev,group):
    return tuple(sorted((lags[dev].pk,lags[group].pk)))
expected = {pair(169,1):'lag',pair(170,2):'lag'}
sys.modules['dcim.models'].MACAddress.objects.filter.return_value.values_list.return_value=[]
assert vlan_links()==expected
assert 'LACP SSH membership fallback' in trace() and 'completed by' in trace()
saved=deepcopy(obs)
obs[170]['_health']['bond_members_clock']=now-2000
assert pair(170,2) not in vlan_links()
obs=deepcopy(saved)
obs[170][REVIEW]['rows'][0]['partner-key']='1'
assert pair(170,2) not in vlan_links()
obs=deepcopy(saved)
obs[169].pop(REVIEW)
obs[169]['_health']['lacp_bonds']=['LACP_VRRP']
assert vlan_links()==expected
obs[171]['_health']['lacp_aggregates'][1]['partner_system']=router
assert pair(169,1) not in vlan_links()
obs=saved
sync_logical_links(set(obs),log,obs)
def active_pairs():
    return set(LogicalConnection.objects.active().for_interfaces([lags[169].pk,lags[170].pk]).values_list(
        'interface_a_id','interface_b_id'))
assert active_pairs()==set(expected)
set_lag(request.user,*pair(169,1),disconnect=True)
sync_logical_links(set(obs),log,obs)
assert active_pairs()=={pair(170,2)}
print('Dual router test: merged SSH/SNMP, missing lag_id, partial and switch-only LACP, conflicting evidence and disabled pair passed.')

for model in ('ConsolePort','InventoryItem','Manufacturer','Module','ModuleBay','ModuleType','PowerOutlet','PowerPort'):
    setattr(sys.modules['dcim.models'],model,Mock())
from netbox_zabbix_connector.utils.inventory_extended import sync_extended
from netbox_zabbix_connector.utils.inventory_reconcile import Reconciler
for dev,merged in merged_by_device.items():
    device=Device.objects.get(pk=dev)
    for attempt in range(2):
        rec=Reconciler(NS(inventory_objects={}),log,source='std.snmp.inventory.lag.json')
        result=sync_extended(device,{'std.snmp.inventory.lag.json':merged},rec)
        assert result['lag_members']==2
        assert Interface.objects.filter(device=device).count()==3
        assert Interface.objects.filter(device=device,lag=lags[dev],name__in=['ether1','ether2']).count()==2
print('All four RouterOS members persisted with correct lag_id on repeated import.')

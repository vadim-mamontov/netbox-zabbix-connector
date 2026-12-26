"""Run without NetBox or an external Zabbix server."""
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import Mock
from ipaddress import ip_interface
import sys
from contextlib import nullcontext

from types import ModuleType
sys.modules['fixture'] = ModuleType('fixture')
sys.modules['fixture'].__path__ = ([str(Path(__file__).resolve().parents[1]/'netbox_zabbix_connector/utils')])
from fixture.dependent_icmp import assignments, targets, reconcile

api, log, attach = Mock(), Mock(), Mock()
main = Obj(zabbixserver_id=1,hostid='1',device_id=1,device=Mock())
main.device.name = 'router'
def port(pk, name, *ips):
    return Obj(pk=pk,name=name,type='virtual',ip_addresses=Obj(all=lambda: [Obj(address=ip_interface(ip)) for ip in ips]))

main.device.interfaces.prefetch_related.return_value = [
    port(1,'wg-one','192.0.2.1'), port(2,'office','192.0.2.2'), port(3,'vpn','192.0.2.3'),
    port(4,'wg-hidden','192.0.2.4'), port(5,'vlan1','192.0.2.5'), port(6,'gre-empty')]
plans = targets(main,['wireguard','gre','l2tp'],{'office':'l2tp-out','wg-hidden':'vlan'},{3:'gre'},log)
assert plans == {'192.0.2.1':'router-wg-one','192.0.2.2':'router-office','192.0.2.3':'router-vpn'}
config = assignments(Obj(icmp_groups=['1:11','11:22'],icmp_templates=['1:33','11:44']),1)
assert config == {'groups':[{'groupid':'11'}],'templates':[{'templateid':'33'}]}
def hit(ip,key):
    return dict(ip='192.0.2.'+str(ip),hostid=str(key),useip='1')
def remote(key):
    return dict(hostid=str(key),host='host'+str(key),tags=[],hostgroups=[],parentTemplates=[])
api.hostinterface.get.return_value = [hit(1,1),hit(2,2)]
api.host.get.return_value = [remote(2),remote(4)]
api.host.create.return_value = {'hostids':['3']}
lock = Mock(side_effect=lambda resource: nullcontext(True))
def run(existing,update):
    return reconcile(api,main,config,plans,existing,update,attach,log,lock)
counts = run({'4'},False)
assert counts['icmp_created']==1 and counts['icmp_linked']==2 and not counts['icmp_errors']
assert api.host.create.call_args.kwargs['host']=='router-vpn'
assert api.host.update.call_count==1 and set(api.host.update.call_args.kwargs)=={'hostid','tags'}
tags = api.host.create.call_args.kwargs['tags']
api.hostinterface.get.return_value += [hit(3,3)]
api.host.get.return_value = [dict(remote(i),tags=tags) for i in [2,3,4]]
api.reset_mock()
attach.reset_mock()
assert run({'2','3','4'},False)['icmp_updated']==0
assert not attach.called and not api.host.create.called and not api.host.update.called
assert run({'2','3','4'},True)['icmp_updated']==3
assert api.host.update.call_args.kwargs==dict(hostid='4',**config)
for row in api.host.get.return_value:
    row.update(hostgroups=config['groups'],parentTemplates=config['templates'])
assert run({'2','3','4'},True)['icmp_updated']==0
api.hostinterface.get.return_value += [hit(2,5),hit(3,6)]
assert run(set(),False)['icmp_linked']==0 and not attach.called
api.hostinterface.get.return_value = []
plans = {'192.0.2.3':'router-vpn'}
lock.side_effect = lambda resource: nullcontext(False)
assert run(set(),False)['icmp_created']==0 and not api.host.create.called
lock.assert_called_with('netbox-zabbix-icmp:1:192.0.2.3')
lock.side_effect = lambda resource: nullcontext(True)
api.hostinterface.get.side_effect = [[], [hit(3,9)]]
assert run(set(),False)['icmp_created']==0 and not api.host.create.called
print('ICMP concurrent worker and recheck passed')
print('ICMP selection, ownership, create, link, repeat, replace and ambiguity passed')

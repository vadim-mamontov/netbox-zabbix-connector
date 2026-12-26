"""Exercise the Edit Link creation path without a running NetBox or Zabbix."""
from contextlib import nullcontext
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as Obj
from unittest.mock import Mock
from django.conf import settings

settings.configure(USE_I18N=False)
app = 'netbox_zabbix_connector'
root = Path(__file__).resolve().parents[1]/app
api = Mock()
for name, path in [(app,root),(app+'.utils',root/'utils')]:
    sys.modules[name] = ModuleType(name)
    sys.modules[name].__path__ = [str(path)]
sys.modules[app+'.utils'].ZabbixConnection = lambda server: nullcontext(api)
sys.modules['dcim.models'] = Obj(Device=Mock(), Interface=Mock())
sys.modules['ipam.models'] = Obj(IPAddress=Mock())
sys.modules[app+'.utils.host_creation'] = Obj(agent_settings=Mock())
policy = Obj(sync_dependent_icmp=False, icmp_groups=['1:5','2:6','1:7'], icmp_templates=['1:8','2:9','1:10'])
sys.modules[app+'.models'] = Obj(ZabbixDeviceLink=Mock(), ZabbixInventorySyncSettings=Obj(load=lambda:policy))
from netbox_zabbix_connector.utils.bulk_actions import create_dependent_icmp

main = Mock()
main.device.name = 'router'
main.hostid = '100'
main.dependent_hosts.filter.return_value.first.return_value = None
ip = Obj(pk=2,address=Obj(ip='192.0.2.1'))
port = Obj(pk=1,name='wg0',ip_addresses=Obj(all=lambda:[ip]))
main.device.interfaces.prefetch_related.return_value.all.return_value = [port]
api.host.get.return_value = []
api.host.create.return_value = {'hostids':['101']}
for server, groups, templates in [(1,['5','7'],['8','10']),(2,['6'],['9'])]:
    main.zabbixserver = Obj(pk=server,name='demo')
    assert create_dependent_icmp(Mock(),main,['1:2'],[]) == {'101'}
    data = api.host.create.call_args.kwargs
    assert data['groups'] == [dict(groupid=g) for g in groups]
    assert data['templates'] == [dict(templateid=t) for t in templates]
    assert data['interfaces'][0]['ip']=='192.0.2.1'
assert not api.template.get.called
policy.icmp_templates = []
try:
    create_dependent_icmp(Mock(),main,['1:2'],[])
except ValueError as exc:
    assert 'demo' in str(exc) and 'Inventory Sync Settings' in str(exc)
else:
    raise AssertionError('Missing template configuration was accepted')
api.host.get.return_value = [dict(host='router-wg0',hostid='101')]
assert create_dependent_icmp(Mock(),main,['1:2'],[],{'101'}) == {'101'}
assert api.host.create.call_count==2
print('Edit link: custom assignments, server isolation, disabled scheduler, missing settings and reuse passed')

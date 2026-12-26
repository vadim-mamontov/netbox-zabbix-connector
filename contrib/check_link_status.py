import sys
import runpy
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import Mock

import django
from django.conf import settings
from django.template import Context, Engine

settings.configure(USE_I18N=False, USE_TZ=True, TIME_ZONE='UTC', SECRET_KEY='test')
django.setup()
root = Path(__file__).resolve().parents[1]/'netbox_zabbix_connector'
api = Mock()
sys.modules['netbox_zabbix_connector.utils'] = Obj(ZabbixConnection=lambda server: nullcontext(api))
check = runpy.run_path(str(root/'utils/device_link_status.py'))['check_link_hosts']
child = Obj(hostid='2',name='Branch & office',host='branch')
missing = Obj(hostid='3',name='',host='backup')
main = Obj(hostid='1', zabbixserver=Obj(url='https://monitor:8080/zabbix/api_jsonrpc.php?ignored=1'), dependent_hosts=Obj(all=lambda:[child,missing]))
api.host.get.return_value = [
    dict(hostid='1', status='0', interfaces=[dict(ip='192.0.2.1',type='2',available='1',useip='1')]),
    dict(hostid='2', status='1', interfaces=[dict(ip='2001:db8::1',type='1',available='0',useip='0',dns='example.test')])]
api.item.get.return_value = [
    dict(hostid='1',key_='icmpping',lastclock='100',lastvalue='1'),
    dict(hostid='1',key_='icmpping[other]',lastclock='200',lastvalue='0'),
    dict(hostid='2',key_='icmpping[,3]',lastclock='200',lastvalue='0')]
assert check(main)==[child,missing]
template = Engine(dirs=[str(root/'templates')], libraries={'i18n':'django.templatetags.i18n'}).get_template('netbox_zabbix_connector/linked_host_status.html')
def render(item):
    return template.render(Context({'item':item}))
assert all(x in render(main) for x in ('192.0.2.1','Monitored','Reachable','SNMP','Available'))
assert all(x in render(child) for x in ('2001:db8::1','example.test','Disabled','Unreachable','Unknown'))
assert 'Missing' in render(missing)
assert api.host.get.call_count==api.item.get.call_count==1
table = template.engine.get_template('netbox_zabbix_connector/dependent_hosts_table.html')
html = table.render(Context({'children':[child, missing]}))
assert html.count('scope="col"') == 4 and html.count('scope="row"') == 2
assert 'https://monitor:8080/zabbix/zabbix.php?action=latest.view&amp;filter_set=1&amp;hostids%5B%5D=2' in html
assert 'Branch &amp; office' in html and 'backup' in html and '2001:db8::1' in html
assert 'Unreachable' in html and 'Missing' in html and 'ignored' not in html
import logging
logging.disable(logging.CRITICAL)
api.item.get.side_effect=PermissionError()
check(main)
assert '192.0.2.1' in render(main) and 'Reachable' not in render(main)
api.host.get.side_effect=ConnectionError()
check(main)
assert 'Unable to verify' in render(main) and '192.0.2.1' not in render(main)
print('Linked host details, standard ping checks, missing hosts and API failure rendering passed')

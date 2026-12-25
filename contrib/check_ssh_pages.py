"""Exercise the actual snapshot reader with Zabbix responses in arbitrary order."""
import json
import runpy
from datetime import datetime as timezone
from pathlib import Path
from unittest.mock import Mock

root = Path(__file__).resolve().parents[1]/'netbox_zabbix_connector/utils'
router = runpy.run_path(str(root/'routeros.py'))
SNAPSHOT_KEYS = KEYS = router['KEYS']
logger = Mock()
code = (root/'inventory_sync.py').read_text(encoding='utf8')
exec(code[code.index('def _snapshot('):code.index('def _host_inventory(')])
api = Mock()
now = int(timezone.now().timestamp())


def item(key, pages=1, batch='current', clock=now, error=None):
    value = dict(pages=pages,batch=batch,rows=[{'mac-address':'02:00:00:00:00:01'}],error=error)
    return dict(key_=f'mikrotik.ssh.{key}.json',status='0',state='0',lastclock=clock,lastvalue=json.dumps(value))


def read(*items,minutes=30):
    api.item.get.return_value = items
    snapshots,issues = _api_snapshot(api,1,max_age_minutes=minutes)
    router['normalize'](snapshots,{},logger)
    return snapshots.get(router['REVIEW'],{}).get('rows',[]),issues


unused = [item('hosts'+str(i),clock=0) for i in range(1,8)]
rows,issues = read(*unused,item('hosts'))
assert len(rows)==1 and not issues and not logger.warning.called
rows,issues = read(item('hosts1',2),*unused[1:],item('hosts',2))
assert len(rows)==2 and not issues
for partial in ([],[item('hosts1',2,clock=0)],[item('hosts1',2,batch='old')]):
    rows,issues = read(*partial,item('hosts',2))
    assert not rows and len(issues)==1 and 'hosts1.json' in issues[0],issues
rows,issues = read(*unused,item('hosts'),item('lacp',error='LACP unavailable: monitor timeout'))
assert len(rows)==1 and len(issues)==1 and 'monitor timeout' in issues[0]
print('Unused, required, missing, stale and mismatched host pages and independent LACP warnings passed.')

old = item('hosts',clock=now-2400)
assert not read(old)[0]
assert read(old,minutes=60)[0]
assert '15 minutes' in read(old,minutes=15)[1][0]
print('Configurable SSH snapshot age passed.')

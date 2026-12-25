from pathlib import Path
import json
import runpy
import unittest
from unittest.mock import patch, Mock
import collector as c

root = Path(__file__).resolve().parents[1]
module = runpy.run_path(str(root/'netbox_zabbix_connector/utils/routeros.py'))
cfg = json.loads((root/'collector/config.example.json').read_text())
host = cfg['hosts'][0]


class TestSSH(unittest.TestCase):
    def test_template(self):
        keys = [s.strip()[5:] for s in (root/'zabbix_templates/mikrotik-ssh-trapper.yaml').read_text().splitlines() if s.strip().startswith('key: ')]
        self.assertCountEqual(keys, module['KEYS'])
        self.assertEqual(len(keys), len(c.TABLES)+8)

    def test_transport(self):
        with patch('subprocess.run', return_value=Mock(stdout='{"name":"ether1","secret":"hidden"}\nNBX_END\n', returncode=0)) as run:
            rows = c.read(host, cfg, 'interfaces')
            self.assertEqual(rows, [{'name':'ether1'}])
            self.assertIn('StrictHostKeyChecking=yes', run.call_args.args[0])
            c.send(cfg, host, 'interfaces', rows)
            self.assertIn('mikrotik.ssh.interfaces.json', run.call_args.args[0])
            run.return_value.returncode = 2
            self.assertRaises(ValueError, c.send, cfg, host, 'interfaces', rows)
            run.return_value.stdout = '{}'
            self.assertRaises(ValueError, c.read, host, cfg, 'hosts')

    def test_vlan_parent(self):
        payload = ('{"name":"office","type":"vlan"}\nNBX_VLANS\n'
                   '{"name":"office","interface":"bond1","vlan-id":42,"comment":"private"}\nNBX_END\n')
        with patch('subprocess.run',return_value=Mock(stdout=payload)) as run:
            rows = c.read(host,cfg,'interfaces')
            self.assertIn('/interface vlan print as-value',run.call_args.args[0][-1])
            self.assertEqual(rows,[dict(name='office',type='vlan',parent_interface='bond1',vlan_id=42)])
            snapshots={'mikrotik.ssh.interfaces.json':{'rows':rows},
                       'std.snmp.inventory.interfaces.json':{'rows':[{'interface':'office'}]}}
            module['normalize'](snapshots,{},Mock())
            self.assertEqual(snapshots['std.snmp.inventory.interfaces.json']['rows'][0]['parent_interface'],'bond1')

    def test_vrrp_interface(self):
        payload = ('{"name":"vrrp1","type":"vrrp"}\n{"name":"office","type":"vlan"}\nNBX_VLANS\n'
                   '{"name":"office","interface":"vrrp1","vlan-id":42}\n'
                   '{"name":"vrrp1","interface":"br"}\nNBX_END\n')
        with patch('subprocess.run',return_value=Mock(stdout=payload)) as run:
            rows = c.read(host,cfg,'interfaces')
            self.assertIn('/interface vrrp get $i interface',run.call_args.args[0][-1])
            self.assertEqual(rows[0]['parent_interface'],'br')
            self.assertEqual(rows[1]['parent_interface'],'vrrp1')
            self.assertEqual(rows[1]['vlan_id'],42)

    def test_password(self):
        import tempfile
        config = json.loads((root/'collector/config.password.example.json').read_text())
        with tempfile.TemporaryDirectory() as folder, patch('subprocess.run', return_value=Mock(stdout='NBX_END\n')) as run:
            config['known_hosts'] = str(Path(folder)/'known_hosts')
            c.read(dict(host, user='routeruser'), config, 'ports')
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[:4], ['sshpass','-f',config['password_file'],'ssh'])
            self.assertIn('routeruser', cmd)
            self.assertIn('StrictHostKeyChecking=accept-new', cmd)
            self.assertTrue(Path(config['known_hosts']).exists())
            c.read(dict(host, identity='/key'),config,'ports')
            self.assertEqual(run.call_args.args[0][0],'ssh')
            self.assertRaises(ValueError,c.read,dict(host,host_key_policy='no'),config,'ports')

    def test_auth_failure_stops_router(self):
        with patch('subprocess.run', side_effect=c.subprocess.CalledProcessError(5, 'sshpass')) as run:
            with self.assertLogs(level='ERROR'):
                self.assertTrue(c.poll(cfg,host,False))
            self.assertEqual(run.call_count,1)

    def test_discovery(self):
        config = json.loads((root/'collector/config.discovery.example.json').read_text())
        config['overrides'] = {'one': {'port': 2222}}
        agent = dict(type='1', main='1', useip='1', ip='192.0.2.5')
        snmp = dict(agent, type='2', ip='192.0.2.6')
        rows = [dict(host='one', status='0', interfaces=[agent,snmp]),
                dict(host='disabled', status='1', interfaces=[snmp]),
                dict(host='none', status='0', interfaces=[]),
                dict(host='outside', status='0', interfaces=[dict(agent,ip='10.0.0.1')])]
        with patch.object(c, 'api', side_effect=[[{'templateid':'77'}], rows]) as api:
            with self.assertLogs(level='WARNING'):
                hosts, skipped = c.discover(config)
            self.assertEqual(hosts, [dict(host='one', address='192.0.2.6', port=2222)])
            self.assertEqual(skipped, 2)
            self.assertEqual(api.call_args_list[0].args[2]['filter']['host'], [c.TEMPLATE])
            self.assertEqual(api.call_args.args[2]['templateids'], ['77'])
            self.assertEqual(api.call_args.args[2]['filter'], {'status':0})

    def test_discovery_empty(self):
        with patch.object(c, 'api', side_effect=[[{'templateid':'77'}], []]):
            self.assertEqual(c.discover({'discovery':{},'hosts':[host]}), ([],0))
        with patch.object(c, 'api', return_value=[]):
            self.assertRaises(RuntimeError,c.discover,{'discovery':{}})

    def test_discovery_errors(self):
        for bad in ('192.0.2.0/24', ['192.0.2.4/24'], ['invalid']):
            with self.assertRaisesRegex(RuntimeError, 'allowed_networks'):
                c.discover({'discovery': {'allowed_networks': bad}})
        for url in ('http://example.org/api_jsonrpc.php', 'https://example.org:wrong/api_jsonrpc.php'):
            with self.assertRaisesRegex(RuntimeError, 'discovery.url'):
                c.api({'url':url},'template.get',{})
        with patch('builtins.open', unittest.mock.mock_open(read_data='private token')):
            with self.assertRaisesRegex(RuntimeError,'token_file') as err:
                c.api({'url':'https://example.org/api_jsonrpc.php','token_file':'file'},'template.get',{})
            self.assertNotIn('private token',str(err.exception))

    def test_http_discovery(self):
        settings = dict(url='http://example.org:8080/zabbix/api_jsonrpc.php', token_file='file')
        with patch('builtins.open', unittest.mock.mock_open(read_data='dummy')) as token, patch('http.client.HTTPConnection') as http:
            for flag in (False, 'true', 1):
                with self.assertRaisesRegex(RuntimeError, 'allow_http'):
                    c.api(dict(settings, allow_http=flag), 'host.get', {})
            token.assert_not_called()
            http.assert_not_called()
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"result":[]}'
            with self.assertLogs(level='WARNING'):
                self.assertEqual(c.api(dict(settings,allow_http=True),'host.get',{}),[])
            http.assert_called_once_with('example.org',8080,timeout=20)
            self.assertEqual(http.return_value.request.call_args.args[1],'/zabbix/api_jsonrpc.php')

    def test_management_ip(self):
        agent = dict(type=1,main=1,useip=1,ip='2001:db8::1')
        self.assertEqual(str(c.management_ip([agent])),agent['ip'])
        self.assertRaises(ValueError,c.management_ip,[dict(agent,useip=0)])
        self.assertRaises(ValueError,c.management_ip,[agent,dict(agent,ip='192.0.2.12')])

    def test_monitor(self):
        output = ('Flags: A - active, P - partner\nAP port=ether2 key=9 flags="A-GSCD--"\n'
                  ' partner-sys-id=00:11:22:33:44:55 partner-key=1000\n'
                  'AP port="ether 3" key=9 flags="A-GSCD--"\nNBX_END\n')
        with patch('subprocess.run', return_value=Mock(stdout=output)) as run:
            rows = c.read(host, cfg, 'lacp')
            self.assertEqual([r['port'] for r in rows], ['ether2','ether 3'])
            self.assertEqual(rows[0]['partner-key'], '1000')
            self.assertNotIn('as-value', run.call_args.args[0][-1])
            run.return_value.stdout = 'syntax error (line 1 column 5)'
            self.assertRaisesRegex(ValueError,'syntax error',c.read,host,cfg,'lacp')

    def test_legacy_bond(self):
        sample = b'AP port=ether2 key=9 partner-sys-id=00:11:22:33:44:55\n'
        timeout = c.subprocess.TimeoutExpired('ssh',10,output=sample*2+b'port=ether2 key=9 partner-sys-id=00:')
        with patch('subprocess.run',side_effect=timeout) as run:
            rows = c.read(host,cfg,'lacp',legacy_bond='bond "1"')
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['partner-sys-id'],'00:11:22:33:44:55')
            self.assertNotIn('once',run.call_args.args[0][-1])
            self.assertLessEqual(run.call_args.kwargs['timeout'],10)

    def test_routeros_once_rejection(self):
        def fake_read(host, config, table, **kwargs):
            if table=='bonds':
                return [{'mode':'802.3ad','name':'bond1'}]
            if table!='lacp':
                return []
            if kwargs.get('legacy_bond')=='bond1':
                return [{'port':'ether2','partner-sys-id':'00:11:22:33:44:55'}]
            col = 167 if kwargs.get('named_bond') else 162
            raise ValueError(f'expected end of command (line 1 column {col})')
        with patch.object(c,'read',side_effect=fake_read), patch.object(c,'send') as send:
            with self.assertLogs(level='INFO'):
                self.assertFalse(c.poll(cfg,host,False))
            self.assertEqual(send.call_args.args[-1]['rows'][0]['port'],'ether2')

    def test_named_bond_retry(self):
        def fake_read(host, config, table, **kwargs):
            if table == 'lacp':
                if not kwargs.get('named_bond'):
                    raise ValueError('monitor-slaves did not complete')
                return [{'port':'ether2','key':'9'}]
            return [{'mode':'802.3ad'}] if table == 'bonds' else []
        with patch.object(c,'read',side_effect=fake_read), patch.object(c,'send') as send:
            with self.assertLogs(level='INFO'):
                self.assertFalse(c.poll(cfg,host,False))
            self.assertEqual(send.call_args.args[-1]['rows'][0]['port'],'ether2')

    def test_optional_monitor(self):
        def fake_read(host, config, table, **kwargs):
            if table == 'lacp':
                raise ValueError('unsupported monitor')
            return [{'mode':'802.3ad'}] if table == 'bonds' else []
        with patch.object(c,'read',side_effect=fake_read), patch.object(c,'send') as send:
            with self.assertLogs(level='WARNING'):
                self.assertFalse(c.poll(cfg,host,False))
            self.assertEqual(send.call_args.args[-1]['rows'], [])
            self.assertIn('unsupported monitor',send.call_args.args[-1]['error'])
            send.side_effect = ValueError('rejected')
            with self.assertLogs(level='WARNING'):
                self.assertTrue(c.poll(cfg,host,False))

    def test_vlan(self):
        data = dict(bridges=[{'name':'br','vlan-filtering':'yes'}],
                    ports=[dict(interface='bond',bridge='br',pvid='20')],
                    vlans=[{'bridge':'br','current-tagged':['bond','br'],'vlan-ids':'10-12'},
                           {'bridge':'br','current-untagged':'bond','vlan-ids':20}])
        rows = list(module['memberships'](data))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['tagged_vlans'],[10,11,12])
        self.assertEqual(rows[0]['untagged_vlan'],20)
        self.assertFalse(rows[0]['membership_complete'])
        data['bridges'] = []
        self.assertFalse(list(module['memberships'](data)))

    def test_pages(self):
        rows = [{'on-interface':'bond','vid':i} for i in range(3000)]
        values = {c.PREFIX+k+'.json':v for k,v in c.parts('hosts',rows)}
        partial = dict(values)
        del partial['mikrotik.ssh.hosts1.json']
        module['normalize'](partial,{},Mock())
        self.assertFalse(partial)
        module['normalize'](values,{},Mock())
        self.assertEqual(len(values[module['REVIEW']]['rows']),3000)
        self.assertFalse(any('.fdb.' in k for k in values))

    def test_inventory(self):
        raw = {'bonds':[dict(name='bond',slaves=['a','b'])], 'addresses':[dict(interface='bond',address='10.0.0.1/24')]}
        values = {c.PREFIX+k+'.json':v for t,r in raw.items() for k,v in c.parts(t,r)}
        module['normalize'](values,{},Mock())
        self.assertEqual(values['std.snmp.inventory.lag.json']['row_count'],2)
        self.assertEqual(values['std.snmp.inventory.ipv4.json']['rows'][0]['prefix_length'],24)


if __name__ == '__main__':
    unittest.main()

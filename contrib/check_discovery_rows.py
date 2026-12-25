"""Offline tests for the live port filter."""
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest

available = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'netbox_zabbix_connector/utils/discovery_rows.py'))['available']


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(server=1, device=2, local='a', remote=3, peer='b')]
        self.ports = {(2, 'a'): SimpleNamespace(cable_id=None), (3, 'b'): SimpleNamespace(cable_id=None)}

    def visible(self):
        return list(available(self.rows, {1}, {2:'router',3:'switch'}, self.ports))

    def test_mac_only_action(self):
        key = available.__globals__['action_key']
        for local in (None, SimpleNamespace(type='lag',pk=7), SimpleNamespace(type='physical',pk=9)):
            for previous in (False,True):
                row = dict(self.visible()[0], local_port=local, previous=previous, source_job=10,
                           source_index=2, hint='', remote_port='')
                self.assertTrue(key(row,lambda p:p.type=='physical'))
        row.update(target=None,local_port=None)
        self.assertIsNone(key(row,lambda p:False))

    def test_filters(self):
        select = available.__globals__['filter_rows']
        a = self.rows[0]
        b = dict(a, remote=None)
        c = dict(a, device=4)
        rows = [a,b,c]
        self.assertEqual(select(rows),rows)
        self.assertEqual(select(rows, device='2'),[a,b])
        self.assertEqual(select(rows, owner='3'),[a,c])
        self.assertEqual(select(rows, known=True),[a,c])
        self.assertEqual(select(rows, '2','3',True),[a])
        self.assertFalse(select(rows, owner='5'))

    def test_logical_initial(self):
        initial = available.__globals__['cable_initial']
        row = dict(remote=3, local_port=SimpleNamespace(pk=10,type='lag',cable_id=None),
                   peer_port=SimpleNamespace(pk=11,type='virtual',cable_id=None))
        self.assertEqual(initial(row),dict(device=3,local_interface=10,interface=11))
        row['peer_port'].cable_id = 4
        self.assertNotIn('interface',initial(row))

    def test_live_cable(self):
        self.ports[2,'a'].cable_id = 10
        self.assertFalse(self.visible())
        self.ports[2,'a'].cable_id = None
        self.assertEqual(len(self.visible()), 1)

    def test_unrelated_peer_cable(self):
        self.ports[3,'b'].cable_id = 20
        row = self.visible()[0]
        self.assertTrue(row['peer_busy'])
        self.assertIsNone(row['peer_port'])

    def test_missing_device_in_latest(self):
        latest = available.__globals__['latest_observations']
        def job(*rows):
            return SimpleNamespace(pk=10, data={'discovered_connections': rows}, completed=1)
        a = self.rows[0]
        b = dict(a, device=4)
        jobs = [job(b),job(a,a,b),job(a)]
        rows = list(latest(jobs, {(1,2):1,(1,4):2}))
        self.assertEqual([r['previous'] for r in rows],[False,True,True])
        self.assertFalse(list(latest(jobs, {})))

    def test_unresolved(self):
        self.rows[0].update(remote=None, peer='')
        self.assertIsNone(self.visible()[0]['peer_port'])
        self.ports[2,'a'].cable_id = 1
        self.assertFalse(self.visible())

    def test_access(self):
        self.assertFalse(list(available(self.rows, set(), {2:'a',3:'b'}, self.ports)))
        self.assertFalse(list(available(self.rows, {1}, {2:'a'}, self.ports)))


if __name__ == '__main__':
    unittest.main()

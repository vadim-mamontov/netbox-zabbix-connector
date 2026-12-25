from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
import runpy

pairs = runpy.run_path(str(Path(__file__).resolve().parents[1]/'netbox_zabbix_connector/utils/subnet_peers.py'))['pairs']


class PeerTests(TestCase):
    def setUp(self):
        self.ports = {k: SimpleNamespace(device_id=k) for k in (1,2,3,4)}
        self.rows = [(11,None,'192.0.2.5/30',2),(12,None,'192.0.2.6/30',1)]

    def test_pair_order(self):
        for rows in (self.rows,self.rows[::-1]):
            self.assertEqual(pairs(rows,self.ports),{(1,2):(12,11,'192.0.2.4/30')})

    def test_busy(self):
        for field in ('mark_connected','cable_id','wireless_link_id','_path_id'):
            setattr(self.ports[2],field,1)
            self.assertFalse(pairs(self.rows,self.ports))
            delattr(self.ports[2],field)

    def test_duplicate(self):
        self.assertFalse(pairs(self.rows+[(13,None,'192.0.2.5/30',3)],self.ports))

    def test_vrf(self):
        self.assertFalse(pairs([self.rows[0],(13,1,'192.0.2.6/30',3)],self.ports))
        self.assertEqual(len(pairs(self.rows+[(13,1,'192.0.2.5/30',3),(14,1,'192.0.2.6/30',4)],self.ports)),2)

    def test_same_device(self):
        self.ports[2].device_id=1
        self.assertFalse(pairs(self.rows,self.ports))

    def test_invalid_peers(self):
        for address in ('192.0.2.4/30','192.0.2.7/30','192.0.2.6/31','192.0.2.6/24','192.0.2.5/30','192.0.2.9/30','2001:db8::2/30'):
            self.assertFalse(pairs([self.rows[0],(13,None,address,3)],self.ports))

    def test_multiple_peers(self):
        self.assertFalse(pairs(self.rows+[(13,None,'192.0.2.9/30',1),(14,None,'192.0.2.10/30',3)],self.ports))


if __name__ == '__main__':
    main()

from pathlib import Path
import runpy
from unittest.mock import Mock
import unittest
from urllib.parse import parse_qs

root = Path(__file__).resolve().parents[1] / 'netbox_zabbix_connector/utils'
prefs = runpy.run_path(str(root/'sync_filters.py'))
add = runpy.run_path(str(root/'template_groups.py'))['add_host_groups']


class Settings(dict):
    def getlist(self, key):
        return self.get(key, [])

    def set(self, key, value, commit=False):
        assert commit
        self[key] = value


class Checks(unittest.TestCase):
    def test_memory(self):
        a, b = Settings(), Settings()
        params = Settings(server=['1'], hostgroups=['4','6'], unlinked_only=['1'], q=['a + b'], selected=['5'])
        prefs['remember'](a, 'from', params)
        prefs['remember'](a, 'to', Settings(site_id=['8'], linked=['no']))
        self.assertEqual(prefs['stored_query'](b,'from'), '')
        self.assertEqual(parse_qs(prefs['stored_query'](a,'from')), {k:v for k,v in params.items() if k!='selected'})
        prefs['remember'](a, 'from', Settings())
        self.assertEqual(prefs['stored_query'](a,'from'), '')
        self.assertEqual(parse_qs(prefs['stored_query'](a,'to')), {'site_id':['8'],'linked':['no']})

    def test_group_add(self):
        api = Mock()
        api.host.get.return_value = [{'hostgroups':[{'groupid':'1'},{'groupid':'8'}]}]
        self.assertEqual(add(api,'4',['1','2','2']),['2'])
        api.host.massadd.assert_called_once_with(hosts=[{'hostid':'4'}],groups=[{'groupid':'2'}])
        self.assertEqual(add(api,'4',['1']),[])
        self.assertEqual(add(api,'4',[]),[])
        self.assertEqual(api.host.massadd.call_count,1)

    def test_missing(self):
        api = Mock()
        api.host.get.return_value = []
        self.assertRaises(ValueError,add,api,'4',['1'])
        api.host.massadd.assert_not_called()


if __name__ == '__main__':
    unittest.main()

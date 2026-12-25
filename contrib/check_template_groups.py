from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock

helpers = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'netbox_zabbix_connector/utils/template_groups.py'))
catalog = helpers['catalog']
add = helpers['add_missing']


class TemplateGroups(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.template.get.return_value = [
            {'templateid': '3', 'templategroups': [{'groupid':'1','name':'Z'}]},
            {'templateid': '4', 'templategroups': [{'groupid':'1','name':'Z'}, {'groupid':'2','name':'A'}]},
            {'templateid': '5', 'templategroups': [{'groupid':'2','name':'A'}]},
        ]
        self.api.host.get.return_value = [{'parentTemplates':[{'templateid':3},{'templateid':'9'}]}]

    def test_empty_group(self):
        self.api.templategroup.get.return_value = [{'groupid':'99','name':'New'}]
        choices, members = catalog(self.api,self.api.template.get.return_value)
        self.assertEqual(choices,[('2','A'),('99','New'),('1','Z')])
        self.assertEqual(members,{'1':['3','4'],'2':['4','5']})

    def test_only_final_selection(self):
        self.assertEqual(add(self.api,'10',['4','4','3']),['4'])
        self.api.host.massadd.assert_called_once_with(hosts=[{'hostid':'10'}],templates=[{'templateid':'4'}])
        self.api.template.get.assert_not_called()

    def test_no_change(self):
        self.assertEqual(add(self.api,'10',['3']),[])
        self.api.host.massadd.assert_not_called()

    def test_missing_host(self):
        self.api.host.get.return_value = []
        self.assertRaises(ValueError,add,self.api,'10',['4'])
        self.api.host.massadd.assert_not_called()

    def test_no_selection(self):
        self.assertEqual(add(self.api,'10',[]),[])
        self.assertFalse(self.api.mock_calls)


if __name__ == '__main__':
    unittest.main()

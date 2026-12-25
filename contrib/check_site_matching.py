from pathlib import Path
import runpy
import unittest

match_site = runpy.run_path(str(Path(__file__).resolve().parents[1]/'netbox_zabbix_connector/utils/site_matching.py'))['match_site']


class SiteTests(unittest.TestCase):
    def test_substring(self):
        self.assertEqual(match_site({'host':'r0-SITE-west26.example'}, [(1,'site-west26')]), 1)

    def test_longest(self):
        for sites in [[(1,'site'),(2,'site-west26')], [(2,'site-west26'),(1,'site')]]:
            self.assertEqual(match_site({'host':'r1-site-west26'},sites),2)

    def test_ambiguous(self):
        self.assertIsNone(match_site({'host':'lon-nyc'}, [(1,'lon'),(2,'nyc')]))

    def test_no_match(self):
        self.assertIsNone(match_site({'host':'router'}, [(1,''),(2,'nyc')]))
        self.assertIsNone(match_site({}, [(1,'lon')]))

    def test_existing_device(self):
        move = match_site.__globals__['should_move']
        self.assertTrue(move('link',1,1,2))
        self.assertFalse(move('link',3,1,2))
        self.assertFalse(move('link',1,1,None))
        self.assertFalse(move('link',1,1,1))
        self.assertFalse(move('link',1,None,2))
        self.assertFalse(move('dependent',1,1,2))

    def test_automatic_inventory(self):
        choose = match_site.__globals__['inventory_site']
        sites = [(1,'default'), (2,'site'), (3,'site-west26')]
        host = {'host':'R1-SITE-WEST26', 'name':'default'}
        self.assertEqual(choose(host, 1, 1, sites), 3)
        self.assertIsNone(choose(host, 2, 1, sites))
        self.assertIsNone(choose(host, 3, 1, sites))
        self.assertIsNone(choose(host, 1, None, sites))
        self.assertIsNone(choose({'host':'default'}, 1, 1, sites))
        self.assertIsNone(choose({'host':'unknown'}, 1, 1, sites))
        self.assertIsNone(choose({'host':'lon-nyc'}, 1, 1, [(2,'lon'),(3,'nyc')]))

    def test_technical_priority(self):
        self.assertEqual(match_site({'host':'lon-r1','name':'nyc-r1'},[(1,'lon'),(2,'nyc')]),1)


if __name__ == '__main__':
    unittest.main()

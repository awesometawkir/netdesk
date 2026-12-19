import tempfile
import unittest
from pathlib import Path

import netdesk_commands as cmd
import netdesk_db as db
import netdesk_presets as pr
import netdesk_serial as ser
import netdesk_store as store


class CatalogAndDbTests(unittest.TestCase):
    def test_huawei_and_cisco_extra_presets(self):
        for plat in ('huawei', 'cisco_ios', 'cisco_nxos', 'cisco_xr'):
            for key in ('health_check', 'optical', 'static_routes', 'diagnostics', 'saved_config', 'redundancy'):
                self.assertIn(key, pr.PRESETS[plat], f'{plat} missing {key}')
                self.assertTrue(pr.PRESETS[plat][key])

    def test_serial_optical_routing_health_presets(self):
        for plat in ('huawei', 'cisco_ios', 'cisco_nxos'):
            for key in ('serial_optical', 'serial_routing_full', 'serial_health'):
                cmds = pr.get_serial_commands(plat, key)
                self.assertTrue(cmds, f'{plat} missing {key}')

    def test_structured_catalog_covers_optical_and_routing(self):
        for plat in ('huawei', 'cisco_ios', 'cisco_nxos'):
            tree = cmd.structured_catalog(plat)
            self.assertIn('Configuration', tree)
            self.assertIn('System & Health', tree)
            self.assertIn('Interfaces & Optical', tree)
            self.assertIn('Optical Transceivers (SFP/DOM)', tree['Interfaces & Optical'])
            self.assertIn('Routing', tree)
            self.assertIn('OSPF', tree['Routing'])
            self.assertIn('BGP', tree['Routing'])

    def test_dictionary_crud_and_autocomplete_ranking(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'dict.json'
            entry = store.save_dictionary_entry({
                'alias': 'my-opt',
                'command': 'display optical-module brief',
                'platform': 'huawei',
                'category': 'Interfaces & Optical',
                'subcategory': 'Optical Transceivers',
                'description': 'Quick optics check',
            }, path=path)
            all_entries = store.list_dictionary(path=path)
            self.assertTrue(any(e['id'] == entry['id'] for e in all_entries))
            matches = cmd.suggestions('my-opt', platform='huawei', dictionary=all_entries)
            self.assertEqual(matches[0], 'display optical-module brief')
            with self.assertRaises(ValueError):
                store.delete_dictionary_entry('bdict-hw-opt', path=path)
            self.assertTrue(store.delete_dictionary_entry(entry['id'], path=path))

    def test_db_ddl_has_both_schemas_and_graceful_fallback(self):
        self.assertIn('CREATE SCHEMA IF NOT EXISTS netdesk', db.SCHEMA_DDL)
        self.assertIn('CREATE SCHEMA IF NOT EXISTS aether_terminal', db.SCHEMA_DDL)
        self.assertIn('netdesk.command_packs', db.SCHEMA_DDL)
        self.assertIn('netdesk.custom_dictionary', db.SCHEMA_DDL)
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / 'db.json'
            st = db.db_status(cfg_path)
            self.assertEqual(st['mode'], 'local')
            self.assertFalse(st['connected'])
            db.save_db_config(True, 'postgresql://invalid@127.0.0.1:1/none', cfg_path)
            st2 = db.db_status(cfg_path)
            self.assertEqual(st2['mode'], 'local-fallback')
            self.assertFalse(st2['connected'])

    def test_serial_accepts_custom_commands(self):
        jobs = ser.validate_jobs([{
            'port': '/dev/ttyUSB0',
            'baud': 9600,
            'platform': 'huawei',
            'preset': 'custom',
            'commands': ['display transceiver verbose', 'display ip routing-table protocol static'],
        }])
        self.assertEqual(jobs[0]['commands'], ['display transceiver verbose', 'display ip routing-table protocol static'])


if __name__ == '__main__':
    unittest.main()

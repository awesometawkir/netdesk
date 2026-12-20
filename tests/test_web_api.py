import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

import netdesk as n
import netdesk_store as store
import netdesk_web as web


class _FakeRequest:
    def __init__(self, payload: dict):
        self._payload = payload

    async def json(self):
        return self._payload


class StoreTests(unittest.TestCase):
    def test_command_packs_crud_and_builtin_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'packs.json'
            initial = store.list_packs(path)
            self.assertTrue(any(p['builtin'] for p in initial))
            saved = store.save_pack({
                'name': 'Lab Check',
                'platform': 'huawei',
                'category': 'Lab',
                'commands': 'display version\n# comment\ndisplay alarm active',
            }, path=path)
            self.assertEqual(saved['commands'], ['display version', 'display alarm active'])
            self.assertFalse(saved['builtin'])
            with self.assertRaises(ValueError):
                store.save_pack({'name': 'Empty Strict', 'platform': 'huawei', 'commands': []}, path=path)
            with self.assertRaises(ValueError):
                store.delete_pack('builtin-huawei-dc-audit', path=path)
            self.assertTrue(store.delete_pack(saved['id'], path=path))

    def test_empty_manual_command_group_and_append_remove(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'packs.json'
            grp = store.save_pack({
                'name': 'Cross-Vendor Audit',
                'platform': 'all',
                'commands': [],
                'allow_empty': True,
            }, path=path)
            self.assertEqual(grp['platform'], 'all')
            self.assertEqual(grp['commands'], [])
            loaded = [p for p in store.list_packs(path) if p['id'] == grp['id']]
            self.assertEqual(len(loaded), 1)

            updated = store.append_command_to_pack(grp['id'], 'show version', path=path)
            self.assertEqual(updated['commands'], ['show version'])
            # Deduplication check
            updated = store.append_command_to_pack(grp['id'], 'show version', path=path)
            self.assertEqual(updated['commands'], ['show version'])
            updated = store.append_command_to_pack(grp['id'], 'display version', path=path)
            self.assertEqual(updated['commands'], ['show version', 'display version'])

            with self.assertRaises(ValueError):
                store.append_command_to_pack('builtin-huawei-dc-audit', 'display clock', path=path)
            with self.assertRaises(ValueError):
                store.append_command_to_pack(grp['id'], 'bad\nline', path=path)

            after_rm = store.remove_command_from_pack(grp['id'], 'show version', path=path)
            self.assertEqual(after_rm['commands'], ['display version'])

    def test_preset_group_additions_across_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'preset-additions.json'
            additions = store.add_preset_command('huawei', 'quick', 'display clock', path=path)
            self.assertEqual(additions['huawei']['quick'], ['display clock'])
            # Duplicate ignored
            additions = store.add_preset_command('huawei', 'quick', 'display clock', path=path)
            self.assertEqual(additions['huawei']['quick'], ['display clock'])

            additions = store.add_preset_command('juniper_junos', 'bgp', 'show bgp summary', path=path)
            additions = store.add_preset_command('fortinet', 'routing', 'get router info bgp summary', path=path)
            additions = store.add_preset_command('all', 'config', 'show clock', path=path)
            self.assertIn('juniper_junos', additions)
            self.assertIn('fortinet', additions)
            self.assertEqual(additions['all']['config'], ['show clock'])

            with self.assertRaises(ValueError):
                store.add_preset_command('nonexistent_vendor', 'quick', 'show version', path=path)
            with self.assertRaises(ValueError):
                store.add_preset_command('huawei', 'bad key!', 'display version', path=path)

            cleaned = store.remove_preset_command('juniper_junos', 'bgp', 'show bgp summary', path=path)
            self.assertNotIn('juniper_junos', cleaned)

    def test_command_group_api_handlers(self):
        with tempfile.TemporaryDirectory() as tmp:
            packs_path = Path(tmp) / 'packs.json'
            adds_path = Path(tmp) / 'preset-additions.json'
            with (
                patch.object(store, 'PACKS_PATH', packs_path),
                patch.object(store, 'PRESET_ADDITIONS_PATH', adds_path),
                patch.object(store.db, 'list_packs_db', return_value=None),
                patch.object(store.db, 'upsert_pack_db', return_value=False),
                patch.object(store.db, 'delete_pack_db', return_value=False),
            ):
                created = asyncio.run(web.api_save_pack(_FakeRequest({
                    'name': 'My Juniper Group',
                    'platform': 'juniper_junos',
                    'commands': [],
                    'allow_empty': True,
                })))
                self.assertTrue(created['ok'])
                gid = created['pack']['id']

                appended = asyncio.run(web.api_append_pack_command(gid, _FakeRequest({'command': 'show chassis alarms'})))
                self.assertEqual(appended['pack']['commands'], ['show chassis alarms'])

                with self.assertRaises(HTTPException):
                    asyncio.run(web.api_append_pack_command('builtin-huawei-dc-audit', _FakeRequest({'command': 'x'})))

                preset_res = asyncio.run(web.api_add_preset_command(_FakeRequest({
                    'platform': 'arista_eos',
                    'preset': 'health_check',
                    'command': 'show environment all',
                })))
                self.assertEqual(preset_res['preset_additions']['arista_eos']['health_check'], ['show environment all'])

                boot = asyncio.run(web.bootstrap())
                self.assertIn('preset_additions', boot)
                self.assertEqual(boot['preset_additions']['arista_eos']['health_check'], ['show environment all'])

                rm_preset = asyncio.run(web.api_remove_preset_command('arista_eos', 'health_check', 'show environment all'))
                self.assertEqual(rm_preset['preset_additions'], {})

                rm_cmd = asyncio.run(web.api_remove_pack_command(gid, 'show chassis alarms'))
                self.assertEqual(rm_cmd['pack']['commands'], [])

    def test_hotplug_settings_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'hp.json'
            saved = store.save_hotplug_settings({
                'mode': 'ask',
                'default_baud': 115200,
                'baud_by_port': {'/dev/ttyUSB0': 9600},
                'notify': False,
                'log': True,
            }, path=path)
            self.assertEqual(saved['mode'], 'ask')
            self.assertEqual(saved['default_baud'], 115200)
            self.assertEqual(store.load_hotplug_settings(path)['baud_by_port'], {'/dev/ttyUSB0': 9600})
            with self.assertRaises(ValueError):
                store.save_hotplug_settings({'mode': 'invalid'}, path=path)
            with self.assertRaises(ValueError):
                store.save_hotplug_settings({'default_baud': 50}, path=path)

    def test_vault_never_returns_passwords(self):
        v = web.CredentialVault()
        v.set('Core', 'netadmin', 'super-secret-password')
        public = v.list_public()
        self.assertEqual(public, [{'name': 'Core', 'username': 'netadmin'}])
        self.assertNotIn('super-secret-password', str(public))
        v.clear()
        self.assertEqual(v.list_public(), [])

    def test_auth_token_guard(self):
        self.assertFalse(web._check_token(''))
        self.assertFalse(web._check_token('wrong'))
        self.assertTrue(web._check_token(web.APP_TOKEN))

    def test_ssh_target_validation_rejects_injection(self):
        from netdesk_pty import _validate_ssh_target
        self.assertEqual(_validate_ssh_target('192.0.2.1', 'admin', 22), ('192.0.2.1', 'admin', 22))
        self.assertEqual(_validate_ssh_target('core-sw-01.local', 'net_ops', 2222), ('core-sw-01.local', 'net_ops', 2222))
        for bad_host in ('-oProxyCommand=id', '192.0.2.1;rm', 'host with spaces', ''):
            with self.subTest(host=bad_host), self.assertRaises(ValueError):
                _validate_ssh_target(bad_host)


if __name__ == '__main__':
    unittest.main()

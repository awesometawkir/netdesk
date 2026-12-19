import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import netdesk as n
import netdesk_store as store
import netdesk_web as web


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
                store.delete_pack('builtin-huawei-dc-audit', path=path)
            self.assertTrue(store.delete_pack(saved['id'], path=path))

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

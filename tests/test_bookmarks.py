import asyncio
import json
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import netdesk_bookmarks as bm
import netdesk_pty as npty
import netdesk_web as nw


class _FakeRequest:
    def __init__(self, body=None):
        self._body = body or {}

    async def json(self):
        return self._body


class BookmarkVaultTests(unittest.TestCase):
    def test_encrypted_crud_redaction_and_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / 'bookmarks.json'
            kp = Path(tmp) / '.vault.key'

            saved = bm.save_bookmark({
                'name': 'Customer Core SW',
                'category': 'Customer A',
                'subcategory': 'Core Switches',
                'host': '10.20.30.1',
                'port': 2222,
                'platform': 'huawei',
                'username': 'netops',
                'password': 'SuperSecret!Password#99',
                'notes': 'Primary DC rack 4',
            }, store_path=sp, key_path=kp)

            self.assertEqual(stat.S_IMODE(kp.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(sp.stat().st_mode), 0o600)
            self.assertTrue(saved['has_password'])
            self.assertNotIn('password', saved)
            self.assertNotIn('password_enc', saved)

            raw_text = sp.read_text(encoding='utf-8')
            self.assertNotIn('SuperSecret!Password#99', raw_text)
            raw_obj = json.loads(raw_text)
            self.assertTrue(raw_obj[0]['password_enc'].startswith('gAAAA'))

            listed = bm.list_bookmarks(store_path=sp)
            self.assertEqual(len(listed), 1)
            self.assertTrue(listed[0]['has_password'])
            self.assertNotIn('password', listed[0])
            self.assertNotIn('password_enc', listed[0])

            edited = bm.save_bookmark({
                'id': saved['id'],
                'name': 'Customer Core SW-01',
                'category': 'Customer A',
                'subcategory': 'Core Switches',
                'host': '10.20.30.1',
                'port': 2222,
                'platform': 'huawei',
                'username': 'netops',
                'notes': 'Updated note',
            }, store_path=sp, key_path=kp)
            self.assertTrue(edited['has_password'])
            secret = bm.get_bookmark_with_secret(saved['id'], store_path=sp, key_path=kp)
            self.assertEqual(secret['password'], 'SuperSecret!Password#99')

            cleared = bm.save_bookmark({
                'id': saved['id'],
                'name': 'Customer Core SW-01',
                'category': 'Customer A',
                'subcategory': 'Core Switches',
                'host': '10.20.30.1',
                'port': 2222,
                'platform': 'huawei',
                'username': 'netops',
                'clear_password': True,
            }, store_path=sp, key_path=kp)
            self.assertFalse(cleared['has_password'])

            self.assertTrue(bm.delete_bookmark(saved['id'], store_path=sp))
            self.assertFalse(bm.delete_bookmark(saved['id'], store_path=sp))
            self.assertEqual(bm.list_bookmarks(store_path=sp), [])

    def test_validation_rejects_bad_host_or_user(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / 'bookmarks.json'
            kp = Path(tmp) / '.vault.key'
            with self.assertRaises(ValueError):
                bm.save_bookmark({'name': 'Bad', 'host': '-oProxyCommand=id'}, store_path=sp, key_path=kp)
            with self.assertRaises(ValueError):
                bm.save_bookmark({'name': 'Bad2', 'host': '10.0.0.1', 'username': 'bad user'}, store_path=sp, key_path=kp)

    def test_pty_auto_password_triggers_once(self):
        sess = object.__new__(npty.SshConsoleSession)
        sess._pending_password = 'MyOneShotPassword'
        sess._pw_deadline = time.monotonic() + 15.0
        sess._pw_tail = ''
        writes = []
        sess.write = lambda data: writes.append(data)

        sess._maybe_inject_password('user@10.0.0.1\r\n')
        self.assertEqual(writes, [])
        sess._maybe_inject_password("\x1b[32muser@10.0.0.1's password: \x1b[0m")
        self.assertEqual(writes, ['MyOneShotPassword\n'])
        self.assertIsNone(sess._pending_password)
        sess._maybe_inject_password('Password: ')
        self.assertEqual(writes, ['MyOneShotPassword\n'])

    def test_web_api_bookmarks_connect_and_load_to_vault(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / 'bookmarks.json'
            kp = Path(tmp) / '.vault.key'
            orig_bp, orig_kp = bm.BOOKMARKS_PATH, bm.KEY_PATH
            try:
                bm.BOOKMARKS_PATH = sp
                bm.KEY_PATH = kp
                nw.vault.clear()

                created = asyncio.run(nw.api_create_bookmark(_FakeRequest({
                    'name': 'Edge-RTR-01',
                    'category': 'Lab Site',
                    'subcategory': 'Routers',
                    'host': '192.0.2.10',
                    'port': 22,
                    'platform': 'cisco_ios',
                    'username': 'cisco',
                    'password': 'VaultOnlyPassword!',
                })))
                self.assertTrue(created['ok'])
                bid = created['bookmark']['id']
                self.assertNotIn('VaultOnlyPassword!', json.dumps(created))

                fake_sess = mock.MagicMock()
                fake_sess.to_summary.return_value = {'id': 'c-test', 'kind': 'ssh', 'title': 'Edge-RTR-01'}
                with mock.patch.object(nw.console_manager, 'create_ssh', return_value=fake_sess) as m_create:
                    cr = asyncio.run(nw.api_connect_bookmark(bid, _FakeRequest({'log': True})))
                    self.assertTrue(cr['ok'])
                    self.assertEqual(m_create.call_args.kwargs['auto_password'], 'VaultOnlyPassword!')
                    self.assertTrue(m_create.call_args.kwargs['log_enabled'])

                lr = asyncio.run(nw.api_bookmarks_load_to_vault(_FakeRequest({'ids': [bid]})))
                self.assertTrue(lr['ok'])
                self.assertEqual(lr['loaded_credentials'], 1)
                self.assertNotIn('VaultOnlyPassword!', json.dumps(lr))
                self.assertEqual(lr['jobs'][0]['host'], '192.0.2.10')

                dr = asyncio.run(nw.api_delete_bookmark(bid))
                self.assertTrue(dr['ok'])
            finally:
                bm.BOOKMARKS_PATH = orig_bp
                bm.KEY_PATH = orig_kp
                nw.vault.clear()

    def test_ssh_groups_bulk_ip_set_and_move(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / 'bookmarks.json'
            gp = Path(tmp) / 'groups.json'
            kp = Path(tmp) / '.vault.key'

            groups = bm.create_group('Customer A', groups_path=gp, store_path=sp)
            self.assertIn('Customer A', groups)
            self.assertEqual(bm.expand_ip_targets('10.10.1.1-3, 10.10.1.9'), ['10.10.1.1', '10.10.1.2', '10.10.1.3', '10.10.1.9'])

            # Shared login IP set
            added = bm.save_bulk_bookmarks({
                'mode': 'shared', 'category': 'Customer A', 'platform': 'huawei',
                'targets': '10.10.1.1-3', 'username': 'netops', 'password': 'SharedBulkPassword!',
                'name_prefix': 'SW',
            }, store_path=sp, key_path=kp, groups_path=gp)
            self.assertEqual(len(added), 3)
            self.assertNotIn('SharedBulkPassword!', sp.read_text(encoding='utf-8'))

            # Per-device different passwords
            diff = bm.save_bulk_bookmarks({
                'mode': 'lines', 'category': 'Customer B', 'platform': 'cisco_ios',
                'lines': 'Core-R1, 192.0.2.1, admin1, PassOne!\n192.0.2.2, admin2, PassTwo!',
            }, store_path=sp, key_path=kp, groups_path=gp)
            self.assertEqual(len(diff), 2)
            self.assertNotIn('PassOne!', sp.read_text(encoding='utf-8'))
            self.assertNotIn('PassTwo!', sp.read_text(encoding='utf-8'))
            self.assertEqual(bm.get_bookmark_with_secret(diff[0]['id'], store_path=sp, key_path=kp)['password'], 'PassOne!')
            self.assertEqual(bm.get_bookmark_with_secret(diff[1]['id'], store_path=sp, key_path=kp)['password'], 'PassTwo!')

            moved = bm.move_bookmark_to_group(diff[0]['id'], 'Customer A', store_path=sp, groups_path=gp)
            self.assertEqual(moved['category'], 'Customer A')

            bm.rename_group('Customer A', 'Bank Core', groups_path=gp, store_path=sp)
            self.assertIn('Bank Core', bm.list_groups(groups_path=gp, store_path=sp))
            bm.delete_group('Bank Core', delete_devices=False, groups_path=gp, store_path=sp)
            self.assertNotIn('Bank Core', bm.list_groups(groups_path=gp, store_path=sp))
            self.assertTrue(any(b['category'] == 'General' for b in bm.list_bookmarks(store_path=sp)))


if __name__ == '__main__':
    unittest.main()

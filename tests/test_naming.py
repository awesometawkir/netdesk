import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import netdesk as n
import netdesk_naming as nm
import netdesk_presets as pr


class NamingTests(unittest.TestCase):
    def test_extract_hostname_across_vendors(self):
        samples = [
            ('huawei', '#\nsysname DC-Firewall-USG6650E-02\n#', 'DC-Firewall-USG6650E-02'),
            ('cisco_ios', '!\nhostname CORE-SW-01\n!', 'CORE-SW-01'),
            ('fortinet', 'config system global\n    set hostname "FGT-DC-01"\nend', 'FGT-DC-01'),
            ('juniper_junos', 'set system host-name MX-EDGE-01\n', 'MX-EDGE-01'),
            ('vyos', "set system host-name 'vyos-lab-01'\n", 'vyos-lab-01'),
            ('paloalto_panos', 'hostname: PA-5220-DC\nmodel: PA-5220', 'PA-5220-DC'),
            ('mikrotik_routeros', '/system identity set name="MKT-RTR-01"\n', 'MKT-RTR-01'),
        ]
        for platform, text, expected in samples:
            with self.subTest(platform=platform):
                self.assertEqual(nm.extract_hostname_from_text(text, platform=platform), expected)

    def test_extract_hostname_from_prompts(self):
        prompts = [
            ('<DC-SW-01>', 'DC-SW-01'),
            ('[CORE-RTR-02]', 'CORE-RTR-02'),
            ('CORE-SW-01(config)#', 'CORE-SW-01'),
            ('FGT-DC-01 (root) #', 'FGT-DC-01'),
            ('[admin@EDGE-MKT] >', 'EDGE-MKT'),
            ('RP/0/RSP0/CPU0:XR-CORE-01#', 'XR-CORE-01'),
            ('netops@JUNOS-PE1>', 'JUNOS-PE1'),
            ('Username:', None),
            ('Password:', None),
        ]
        for prompt, expected in prompts:
            with self.subTest(prompt=prompt):
                self.assertEqual(nm.extract_hostname_from_prompt(prompt), expected)

    def test_sanitize_prevents_traversal(self):
        self.assertEqual(nm.sanitize_hostname('../../etc/passwd'), 'etc_passwd')
        self.assertEqual(nm.sanitize_hostname('...'), 'device')
        self.assertEqual(nm.sanitize_hostname(''), 'device')

    def test_make_run_dir_and_collision_handling(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            dt = datetime(2026, 12, 19, 20, 5, 10)
            r1 = nm.make_run_dir(base, 'DC Firewalls', dt=dt)
            r2 = nm.make_run_dir(base, 'DC Firewalls', dt=dt)
            self.assertNotEqual(r1, r2)
            self.assertTrue((r1 / 'configs').is_dir())
            self.assertTrue((r1 / 'devices').is_dir())
            self.assertEqual(r1.parent.name, '2026-12-19')
            self.assertTrue(r1.name.startswith('20-05-10_DC-Firewalls'))

    def test_run_collection_organizes_and_renames_by_hostname(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            conn = Mock()
            conn.find_prompt.return_value = '<DC-FW-02>'
            conn.send_command.return_value = '#\nsysname DC-FW-02\n#'
            dev = {'name': '192.0.2.12', 'ip': '192.0.2.12', 'device_type': 'huawei', 'port': 22}
            with patch.object(n, 'ConnectHandler', return_value=conn):
                run_dir, manifest = n.run_collection([dev], 'config', None, 'u', 'p', runs_dir=root, run_name='FW-Backup')
            res = manifest['results'][0]
            self.assertEqual(res['detected_hostname'], 'DC-FW-02')
            self.assertTrue(res['folder'].startswith('devices/DC-FW-02_'))
            self.assertTrue(res['flat_config'].startswith('configs/DC-FW-02_'))
            self.assertTrue((run_dir / res['flat_config']).is_file())
            self.assertTrue((run_dir / res['folder'] / res['commands'][0]['file']).name.startswith('DC-FW-02_'))

    def test_rename_log_with_hostname(self):
        with tempfile.TemporaryDirectory() as tmp:
            lf = Path(tmp) / '2026-12-19_20-00-00_ttyUSB0.log'
            lf.write_text('booting...\n<LAB-SW-07>display version\nHuawei VRP\n<LAB-SW-07>')
            renamed = nm.rename_log_with_hostname(lf)
            self.assertTrue(renamed.name.startswith('LAB-SW-07_'))
            self.assertTrue(renamed.is_file())
            self.assertFalse(lf.exists())

    def test_discover_summaries_includes_legacy_and_dated_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = root / '20261210-160838-batch'
            legacy.mkdir()
            (legacy / 'summary.json').write_text('{"version":1}\n')
            dated = nm.make_run_dir(root, 'Audit')
            (dated / 'summary.json').write_text('{"version":1}\n')
            found = nm.discover_summaries(root)
            self.assertEqual(len(found), 2)

    def test_serial_presets_cover_all_platforms(self):
        for platform in pr.PLATFORMS:
            for preset in pr.SERIAL_SCENARIOS:
                cmds = pr.get_serial_commands(platform, preset)
                self.assertTrue(cmds, f'Missing {platform}/{preset}')


if __name__ == '__main__':
    unittest.main()

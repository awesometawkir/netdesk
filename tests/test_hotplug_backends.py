import json
import unittest
from unittest.mock import Mock

import netdesk_serial_hotplug as hotplug


class FakePromptProc:
    def __init__(self, payload: dict | None = None):
        self._payload = payload
        self._done = False
        self.terminated = False
        self.stdout = self

    def finish(self, payload: dict):
        self._payload = payload
        self._done = True

    def poll(self):
        return 0 if self._done else None

    def read(self):
        return json.dumps(self._payload) + '\n' if self._payload is not None else ''

    def terminate(self):
        self.terminated = True


class FakeBackend:
    def __init__(self, name: str):
        self.name = name
        self.opened = []
        self.closed = []
        self.counter = 0

    def panes(self):
        return []

    def open(self, port, baud, panes=None, label='', log_dir=None):
        self.counter += 1
        pid = f'{self.name}-{self.counter}'
        self.opened.append({'id': pid, 'port': port, 'baud': baud, 'label': label, 'log_dir': log_dir})
        return pid

    def close(self, pane_id):
        self.closed.append(pane_id)


class AskRouterTests(unittest.TestCase):
    def setUp(self):
        self.netdesk = FakeBackend('netdesk')
        self.aether = FakeBackend('aether')
        self.prompts = {}

        def launch(port, label, baud):
            proc = FakePromptProc()
            self.prompts[port] = proc
            return proc

        self.ctl = hotplug.AskRouterController(
            self.netdesk,
            self.aether,
            settings={'mode': 'ask', 'default_baud': 9600, 'log': True, 'notify': False},
            prompt_launcher=launch,
        )

    def test_ask_option_a_routes_to_netdesk_with_logging(self):
        self.ctl.sync({'/dev/ttyUSB0': {'description': 'FTDI USB'}})
        self.assertIn('/dev/ttyUSB0', self.prompts)
        self.assertEqual(self.netdesk.opened, [])
        self.prompts['/dev/ttyUSB0'].finish({'action': 'netdesk', 'baud': 115200})
        self.ctl.sync({'/dev/ttyUSB0': {'description': 'FTDI USB'}})
        self.assertEqual(len(self.netdesk.opened), 1)
        self.assertEqual(self.netdesk.opened[0]['baud'], 115200)
        self.assertIsNotNone(self.netdesk.opened[0]['log_dir'])
        self.assertEqual(self.aether.opened, [])
        # Unplug closes the right backend tab
        self.ctl.sync({})
        self.assertEqual(self.netdesk.closed, ['netdesk-1'])

    def test_ask_option_b_routes_to_aether_without_logging(self):
        self.ctl.sync({'/dev/ttyUSB1': {'description': 'CP2102'}})
        self.prompts['/dev/ttyUSB1'].finish({'action': 'aether', 'baud': 9600})
        self.ctl.sync({'/dev/ttyUSB1': {'description': 'CP2102'}})
        self.assertEqual(len(self.aether.opened), 1)
        self.assertIsNone(self.aether.opened[0]['log_dir'])
        self.assertEqual(self.netdesk.opened, [])
        self.ctl.sync({})
        self.assertEqual(self.aether.closed, ['aether-1'])

    def test_ask_ignore_waits_until_replug(self):
        self.ctl.sync({'/dev/ttyUSB2': {}})
        self.prompts['/dev/ttyUSB2'].finish({'action': 'ignore', 'baud': 9600})
        self.ctl.sync({'/dev/ttyUSB2': {}})
        self.assertEqual(self.netdesk.opened, [])
        self.assertEqual(self.aether.opened, [])
        # Still ignored on next poll
        self.ctl.sync({'/dev/ttyUSB2': {}})
        self.assertEqual(len(self.prompts), 1)
        # Replug triggers fresh prompt
        self.ctl.sync({})
        self.ctl.sync({'/dev/ttyUSB2': {}})
        self.assertEqual(self.netdesk.opened, [])

    def test_unplug_while_prompt_open_terminates_prompt(self):
        self.ctl.sync({'/dev/ttyUSB3': {}})
        proc = self.prompts['/dev/ttyUSB3']
        self.ctl.sync({})
        self.assertTrue(proc.terminated)

    def test_direct_netdesk_and_aether_modes(self):
        self.ctl.settings = {'mode': 'netdesk', 'default_baud': 9600, 'log': True}
        self.ctl.sync({'/dev/ttyUSB0': {}})
        self.assertEqual(len(self.netdesk.opened), 1)
        self.ctl.settings = {'mode': 'aether', 'default_baud': 115200, 'log': True}
        self.ctl.sync({'/dev/ttyUSB0': {}, '/dev/ttyUSB1': {}})
        self.assertEqual(len(self.aether.opened), 1)
        self.assertEqual(self.aether.opened[0]['baud'], 115200)


if __name__ == '__main__':
    unittest.main()

"""Linux desktop hotplug watcher for USB serial adapters.

Supports four modes configured in ~/.config/netdesk/serial-hotplug.json:
  mode: "ask" (default) — pops up a window asking:
                          Log & Serial Menu -> NetDesk Studio (Option A)
                          Console Only (No Log) -> Aether Terminal (Option B)
  mode: "netdesk"       — always open in NetDesk Studio (new tab if already open)
  mode: "aether"        — always open raw console in Aether Terminal (new tab if already open)
  mode: "wezterm"       — legacy dedicated WezTerm window

Settings reload automatically on file change:
  mode           "ask"
  default_baud   9600
  baud_by_port   {"<USB serial number> | <vid:pid> | /dev/ttyUSB0": 115200}
  notify         true
  log            true
  log_dir        <NetDesk data>/logs/serial/sessions
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from serial.tools import list_ports

LOG = logging.getLogger('netdesk-serial-hotplug')
ROOT = Path(__file__).resolve().parent
SERVICE = 'netdesk-serial-hotplug.service'
SETTINGS_PATH = Path.home() / '.config/netdesk/serial-hotplug.json'
DEFAULT_SETTINGS = {
    'mode': 'ask',
    'default_baud': 9600,
    'baud_by_port': {},
    'notify': True,
    'log': True,
}

NETDESK_HOST = os.environ.get('NETDESK_WEB_HOST', '127.0.0.1')
NETDESK_PORT = int(os.environ.get('NETDESK_WEB_PORT', '47840'))
NETDESK_URL = f'http://{NETDESK_HOST}:{NETDESK_PORT}'
NETDESK_TOKEN_FILE = Path(f'/tmp/netdesk-web-{os.getuid()}/token')

AETHER_HOST = os.environ.get('STUDY_TERMINAL_HOST', '127.0.0.1')
AETHER_PORT = int(os.environ.get('STUDY_TERMINAL_PORT', '47830'))
AETHER_URL = f'http://{AETHER_HOST}:{AETHER_PORT}'


def detect_usb_ports():
    found = {}
    for p in list_ports.comports():
        if p.vid is None and not Path(p.device).name.startswith(('ttyUSB', 'ttyACM')):
            continue
        found[p.device] = {
            'description': '' if (p.description or 'n/a') == 'n/a' else p.description,
            'serial': p.serial_number or '',
            'vid_pid': f'{p.vid:04x}:{p.pid:04x}' if p.vid is not None and p.pid is not None else '',
        }
    return found


def split_target(panes):
    pane = max(panes, key=lambda p: p['size']['cols'] * p['size']['rows'])
    direction = '--right' if pane['size']['cols'] >= pane['size']['rows'] * 2.8 else '--bottom'
    return pane['pane_id'], direction


def default_log_dir():
    try:
        from netdesk_paths import data_root
        return data_root() / 'logs' / 'serial' / 'sessions'
    except ImportError:
        return ROOT / 'logs' / 'serial' / 'sessions'


def _http_json(url: str, method: str = 'GET', payload: dict | None = None, headers: dict | None = None, timeout: float = 5.0) -> dict:
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    req_headers = dict(headers or {})
    if data is not None:
        req_headers.setdefault('Content-Type', 'application/json')
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _raise_window(wm_class: str) -> bool:
    if shutil.which('wmctrl') and os.environ.get('DISPLAY'):
        try:
            res = subprocess.run(['wmctrl', '-lx'], capture_output=True, text=True, timeout=3)
            if wm_class.lower() in (res.stdout or '').lower():
                subprocess.run(['wmctrl', '-x', '-a', wm_class], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    return False


class SettingsFile:
    """Reloads the JSON settings whenever the file changes; keeps the last good copy."""

    def __init__(self, path):
        self.path = Path(path)
        self.stamp = None
        self.data = dict(DEFAULT_SETTINGS)

    def get(self):
        try:
            stamp = self.path.stat().st_mtime_ns
        except FileNotFoundError:
            stamp = None
        if stamp != self.stamp:
            self.stamp = stamp
            try:
                loaded = json.loads(self.path.read_text()) if stamp else {}
                if not isinstance(loaded, dict):
                    raise ValueError('settings must be a JSON object')
                self.data = {**DEFAULT_SETTINGS, **loaded}
                LOG.info('Settings loaded from %s', self.path)
            except (OSError, ValueError) as error:
                LOG.error('Ignoring invalid settings %s: %s', self.path, error)
        return self.data


class WezTerm:
    """Drives one private WezTerm GUI process through its own socket only (legacy backend)."""

    def __init__(self, config, window_class='NetDeskSerial'):
        self.config, self.window_class = str(config), window_class
        self.env = os.environ.copy()
        self.env.pop('WEZTERM_UNIX_SOCKET', None)
        self.env.pop('WEZTERM_PANE', None)
        self.process = None
        runtime = os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
        self.socket_dir = Path(runtime) / 'wezterm'

    def socket(self):
        if self.process is None or self.process.poll() is not None:
            self.process = None
            return None
        path = self.socket_dir / f'gui-sock-{self.process.pid}'
        return path if path.exists() else None

    def cli(self, *args):
        socket = self.socket()
        if socket is None:
            raise RuntimeError('The serial console window is not running.')
        env = dict(self.env, WEZTERM_UNIX_SOCKET=str(socket))
        return subprocess.run(['wezterm', '--config-file', self.config, 'cli', '--no-auto-start', *map(str, args)],
                              env=env, capture_output=True, text=True, timeout=5, check=True).stdout

    def panes(self):
        if self.socket() is None:
            return []
        try:
            return json.loads(self.cli('list', '--format', 'json'))
        except (subprocess.CalledProcessError, RuntimeError, ValueError):
            return []

    def raise_window(self):
        _raise_window(self.window_class)

    def open(self, port, baud, panes, label='', log_dir=None):
        command = [sys.executable, str(ROOT / 'netdesk_serial_terminal.py'), '--port', port, '--baud', str(baud)]
        if label:
            command += ['--label', label]
        if log_dir:
            command += ['--log-dir', str(log_dir)]
        if panes and self.socket():
            target, direction = split_target(panes)
            pane_id = int(self.cli('split-pane', '--pane-id', target, direction, '--percent', '50', '--', *command).strip())
        else:
            if self.process and self.process.poll() is None:
                self.process.terminate()
            self.process = subprocess.Popen(['wezterm', '--config-file', self.config, 'start',
                                             '--always-new-process', '--class', self.window_class, '--', *command],
                                            env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                found = self.panes()
                if found:
                    pane_id = found[0]['pane_id']
                    break
                time.sleep(.2)
            else:
                raise RuntimeError('WezTerm did not create the serial window.')
        self.cli('set-window-title', '--pane-id', pane_id, 'USB Serial Consoles')
        self.cli('activate-pane', '--pane-id', pane_id)
        self.raise_window()
        return pane_id

    def close(self, pane_id):
        self.cli('kill-pane', '--pane-id', pane_id)


class NetDeskWebBackend:
    """Opens serial tabs (with logging & pre-built menu) inside NetDesk Web Studio."""

    def __init__(self, launcher: Path | None = None, base_url: str = NETDESK_URL, token_file: Path = NETDESK_TOKEN_FILE):
        self.launcher = launcher or (ROOT / 'netdesk-gui')
        self.base_url = base_url
        self.token_file = token_file

    def _token(self) -> str:
        return self.token_file.read_text(encoding='utf-8').strip()

    def _ensure_server(self) -> bool:
        try:
            _http_json(f'{self.base_url}/api/health', timeout=0.8)
            return True
        except Exception:
            pass
        subprocess.run([str(self.launcher), '--server-only'], capture_output=True, text=True, timeout=12)
        for _ in range(30):
            try:
                _http_json(f'{self.base_url}/api/health', timeout=0.6)
                return True
            except Exception:
                time.sleep(0.15)
        return False

    def panes(self):
        try:
            if not self.token_file.is_file():
                return []
            res = _http_json(f'{self.base_url}/api/consoles', headers={'X-NetDesk-Token': self._token()}, timeout=1.5)
            return [{'pane_id': c['id'], 'port': c.get('port', ''), 'size': {'cols': 120, 'rows': 34}}
                    for c in res.get('consoles', []) if c.get('kind') == 'serial' and c.get('alive')]
        except Exception:
            return []

    def open(self, port, baud, panes=None, label='', log_dir=None):
        if not self._ensure_server():
            raise RuntimeError('NetDesk Web Studio server failed to start.')
        payload = {
            'port': port,
            'baud': int(baud),
            'label': label or '',
            'log': log_dir is not None,
        }
        if log_dir:
            payload['log_dir'] = str(log_dir)
        res = _http_json(
            f'{self.base_url}/api/consoles/serial',
            method='POST',
            payload=payload,
            headers={'X-NetDesk-Token': self._token()},
            timeout=5,
        )
        cid = res['console']['id']
        if not _raise_window('netdesk-studio'):
            subprocess.Popen([str(self.launcher), '--tab=consoles'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return cid

    def close(self, pane_id):
        try:
            _http_json(
                f'{self.base_url}/api/consoles/{pane_id}',
                method='DELETE',
                headers={'X-NetDesk-Token': self._token()},
                timeout=3,
            )
        except Exception:
            pass


class AetherBackend:
    """Opens raw serial console tabs (NO log) inside Aether Terminal."""

    def __init__(self, launcher: Path | None = None, base_url: str = AETHER_URL):
        found = shutil.which('aether-terminal')
        self.launcher = launcher or (Path(found) if found else (Path.home() / '.local/bin/aether-terminal'))
        self.base_url = base_url

    def _ensure_server(self) -> bool:
        try:
            _http_json(f'{self.base_url}/api/health', timeout=0.8)
            return True
        except Exception:
            pass
        if not self.launcher.exists():
            raise RuntimeError('Aether Terminal launcher not found.')
        subprocess.run([str(self.launcher), '--server-only'], capture_output=True, text=True, timeout=12)
        for _ in range(30):
            try:
                _http_json(f'{self.base_url}/api/health', timeout=0.6)
                return True
            except Exception:
                time.sleep(0.15)
        return False

    def panes(self):
        try:
            res = _http_json(f'{self.base_url}/api/sessions', timeout=1.5)
            return [{'pane_id': s['id'], 'title': s.get('title', ''), 'size': {'cols': 120, 'rows': 34}}
                    for s in res.get('sessions', []) if s.get('alive')]
        except Exception:
            return []

    def open(self, port, baud, panes=None, label='', log_dir=None):
        if not self._ensure_server():
            raise RuntimeError('Aether Terminal server failed to start.')
        py = sys.executable
        script = str(ROOT / 'netdesk_serial_terminal.py')
        parts = [shlex_quote(py), shlex_quote(script), '--port', shlex_quote(port), '--baud', str(int(baud)), '--no-log']
        if label:
            parts += ['--label', shlex_quote(label)]
        title = f'Serial · {Path(port).name} · {baud}'
        cmd = ' '.join(parts)
        res = _http_json(
            f'{self.base_url}/api/sessions',
            method='POST',
            payload={'title': title, 'initial_cmd': cmd},
            timeout=5,
        )
        sid = res['session']['id']
        if not _raise_window('aether-terminal'):
            subprocess.Popen([str(self.launcher)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return sid

    def close(self, pane_id):
        try:
            _http_json(f'{self.base_url}/api/sessions/{pane_id}', method='DELETE', timeout=3)
        except Exception:
            pass


def shlex_quote(value: str) -> str:
    import shlex
    return shlex.quote(str(value))


class AskRouterController:
    """Non-blocking USB hotplug controller supporting 'ask' popup, 'netdesk', 'aether', or 'wezterm'."""

    def __init__(self, netdesk_backend, aether_backend, wezterm_backend=None, settings=None, notify=None, prompt_launcher=None):
        self.netdesk = netdesk_backend
        self.aether = aether_backend
        self.wezterm = wezterm_backend
        self.settings = settings or {}
        self.notify = notify
        self.prompt_launcher = prompt_launcher or self._default_prompt_launcher
        # port -> (backend_name, pane_id)
        self.owned = {}
        # port -> subprocess handle (for non-blocking ask dialog)
        self.pending_prompts = {}
        self.dismissed = set()

    def _default_prompt_launcher(self, port: str, label: str, baud: int):
        return subprocess.Popen(
            [sys.executable, str(ROOT / 'netdesk_serial_prompt.py'), '--port', port, '--label', label, '--baud', str(baud)],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )

    def _backend(self, name: str):
        if name == 'netdesk':
            return self.netdesk
        if name == 'aether':
            return self.aether
        if name == 'wezterm' and self.wezterm is not None:
            return self.wezterm
        return self.netdesk

    def baud(self, port, info=None):
        info = info or {}
        table = self.settings.get('baud_by_port') or {}
        for key in (info.get('serial'), port, info.get('vid_pid')):
            if key and key in table:
                value = table[key]
                break
        else:
            value = self.settings.get('default_baud', 9600)
        baud = int(value)
        if not 300 <= baud <= 4000000:
            raise ValueError('Baud rate must be between 300 and 4000000.')
        return baud

    def log_dir(self):
        if not self.settings.get('log', True):
            return None
        return Path(self.settings.get('log_dir') or default_log_dir()).expanduser()

    def tell(self, summary, body=''):
        if self.notify and self.settings.get('notify', True):
            try:
                self.notify(summary, body)
            except (OSError, subprocess.SubprocessError):
                pass

    def _harvest_prompts(self, ports: dict):
        for port, proc in list(self.pending_prompts.items()):
            if port not in ports:
                proc.terminate()
                self.pending_prompts.pop(port, None)
                continue
            if proc.poll() is None:
                continue
            self.pending_prompts.pop(port, None)
            raw = (proc.stdout.read() if proc.stdout else '').strip()
            try:
                choice = json.loads(raw.splitlines()[-1]) if raw else {}
            except (ValueError, IndexError):
                choice = {'action': 'ignore'}
            action = choice.get('action', 'ignore')
            info = ports[port]
            baud = int(choice.get('baud') or self.baud(port, info))
            if action == 'netdesk':
                pane_id = self.netdesk.open(port, baud, [], label=info.get('description', ''), log_dir=self.log_dir())
                self.owned[port] = ('netdesk', pane_id)
                self.tell('Serial console opened (NetDesk)', f'{port} · {baud} baud · logging on')
            elif action == 'aether':
                pane_id = self.aether.open(port, baud, [], label=info.get('description', ''), log_dir=None)
                self.owned[port] = ('aether', pane_id)
                self.tell('Serial console opened (Aether)', f'{port} · {baud} baud · no log')
            else:
                self.dismissed.add(port)

    def sync(self, ports):
        ports = dict(ports) if isinstance(ports, dict) else {p: {} for p in ports}
        self.dismissed.intersection_update(ports)
        self._harvest_prompts(ports)

        # Close tabs for unplugged adapters
        for port, (bname, pane_id) in list(self.owned.items()):
            if port not in ports:
                try:
                    self._backend(bname).close(pane_id)
                except Exception:
                    LOG.exception('Failed to close %s pane %s', bname, pane_id)
                del self.owned[port]
                self.tell('Serial adapter removed', port)

        mode = str(self.settings.get('mode') or 'ask').lower()
        for port in sorted(ports.keys() - self.owned.keys() - self.pending_prompts.keys() - self.dismissed):
            info = ports[port]
            baud = self.baud(port, info)
            label = info.get('description', '')
            if mode == 'ask':
                self.pending_prompts[port] = self.prompt_launcher(port, label, baud)
                LOG.info('Prompting user for %s (%s) at %s baud', port, label or 'adapter', baud)
            elif mode == 'netdesk':
                pane_id = self.netdesk.open(port, baud, [], label=label, log_dir=self.log_dir())
                self.owned[port] = ('netdesk', pane_id)
                self.tell('Serial console opened (NetDesk)', f'{port} · {baud} baud')
            elif mode == 'aether':
                pane_id = self.aether.open(port, baud, [], label=label, log_dir=None)
                self.owned[port] = ('aether', pane_id)
                self.tell('Serial console opened (Aether)', f'{port} · {baud} baud')
            elif mode == 'wezterm' and self.wezterm is not None:
                live = self.wezterm.panes()
                pane_id = self.wezterm.open(port, baud, live, label=label, log_dir=self.log_dir())
                self.owned[port] = ('wezterm', pane_id)
                self.tell('Serial console opened (WezTerm)', f'{port} · {baud} baud')

    def shutdown(self):
        for proc in self.pending_prompts.values():
            try:
                proc.terminate()
            except Exception:
                pass
        self.pending_prompts.clear()
        for port, (bname, pane_id) in list(self.owned.items()):
            try:
                self._backend(bname).close(pane_id)
            except Exception:
                pass
        self.owned.clear()


def desktop_notify(summary, body=''):
    if shutil.which('notify-send'):
        subprocess.run(['notify-send', '--app-name=NetDesk', '--icon=utilities-terminal', summary, body],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)


class Controller:
    """Keeps one pane per USB serial adapter inside a single backend (preserved for compatibility & tests)."""

    def __init__(self, backend, settings=None, notify=None):
        self.backend = backend
        self.settings = settings or {}
        self.notify = notify
        self.panes = {}
        self.dismissed = set()

    def reset(self):
        for pane in self.backend.panes():
            try:
                self.backend.close(pane['pane_id'])
            except (subprocess.SubprocessError, RuntimeError):
                LOG.exception('Could not close stale pane %s', pane['pane_id'])
        self.panes.clear()
        self.dismissed.clear()

    def baud(self, port, info=None):
        info = info or {}
        table = self.settings.get('baud_by_port') or {}
        for key in (info.get('serial'), port, info.get('vid_pid')):
            if key and key in table:
                value = table[key]
                break
        else:
            value = self.settings.get('default_baud', 9600)
        baud = int(value)
        if not 300 <= baud <= 4000000:
            raise ValueError('Baud rate must be between 300 and 4000000.')
        return baud

    def log_dir(self):
        if not self.settings.get('log', True):
            return None
        return Path(self.settings.get('log_dir') or default_log_dir()).expanduser()

    def tell(self, summary, body=''):
        if self.notify and self.settings.get('notify', True):
            try:
                self.notify(summary, body)
            except (OSError, subprocess.SubprocessError):
                pass

    def sync(self, ports):
        ports = dict(ports) if isinstance(ports, dict) else {p: {} for p in ports}
        live_ids = {p['pane_id'] for p in self.backend.panes()}
        self.dismissed.intersection_update(ports)
        for port, pane_id in list(self.panes.items()):
            if port not in ports:
                if pane_id in live_ids:
                    self.backend.close(pane_id)
                del self.panes[port]
                self.tell('Serial adapter removed', port)
            elif pane_id not in live_ids:
                self.dismissed.add(port)
                del self.panes[port]
        for port in sorted(ports.keys() - self.panes.keys() - self.dismissed):
            info = ports[port]
            baud = self.baud(port, info)
            owned_ids = set(self.panes.values())
            owned = [p for p in self.backend.panes() if p['pane_id'] in owned_ids]
            label = info.get('description', '')
            self.panes[port] = self.backend.open(port, baud, owned, label=label, log_dir=self.log_dir())
            LOG.info('Opened %s (%s) at %s baud in pane %s', port, label or 'unknown adapter', baud, self.panes[port])
            self.tell('Serial console opened', f'{port} · {baud} baud' + (f'\n{label}' if label else ''))

    def shutdown(self):
        live_ids = {p['pane_id'] for p in self.backend.panes()}
        for pane_id in self.panes.values():
            if pane_id in live_ids:
                try:
                    self.backend.close(pane_id)
                except (subprocess.SubprocessError, RuntimeError):
                    LOG.exception('Could not close serial pane %s', pane_id)
        self.panes.clear()


# Service control, used by NetDesk UI -----------------------------------------

def _systemctl(*args):
    return subprocess.run(['systemctl', '--user', *args], capture_output=True, text=True, timeout=10)


def service_supported():
    return sys.platform.startswith('linux') and bool(shutil.which('systemctl'))


def service_active():
    if not service_supported():
        return False
    try:
        return _systemctl('is-active', '--quiet', SERVICE).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def set_service(enabled):
    unit = Path.home() / '.config/systemd/user' / SERVICE
    installer = ROOT / 'install-serial-hotplug.sh'
    try:
        if enabled and not unit.exists():
            if not installer.exists():
                return False, 'Run install-serial-hotplug.sh from the NetDesk source folder first.'
            result = subprocess.run([str(installer)], capture_output=True, text=True, timeout=60)
        else:
            result = _systemctl('enable' if enabled else 'disable', '--now', SERVICE)
    except (OSError, subprocess.SubprocessError) as error:
        return False, str(error)
    if result.returncode != 0:
        return False, (result.stderr or result.stdout).strip() or 'systemctl failed'
    return True, 'Automatic USB consoles ' + ('on.' if enabled else 'off.')


def ensure_settings_file(path=SETTINGS_PATH):
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**DEFAULT_SETTINGS, 'log_dir': str(default_log_dir())}, indent=2) + '\n')
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--settings', type=Path, default=SETTINGS_PATH)
    parser.add_argument('--wezterm-config', type=Path, default=Path.home() / '.config/netdesk/serial-wezterm.lua')
    args = parser.parse_args()
    if not args.wezterm_config.exists():
        args.wezterm_config = ROOT / 'packaging/linux/serial-wezterm.lua'
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    settings = SettingsFile(args.settings)
    wez = WezTerm(args.wezterm_config) if shutil.which('wezterm') else None
    controller = AskRouterController(
        NetDeskWebBackend(),
        AetherBackend(),
        wezterm_backend=wez,
        settings=settings.get(),
        notify=desktop_notify,
    )
    stopped = False

    def stop(*_):
        nonlocal stopped
        stopped = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    LOG.info('Watching USB serial adapters; mode=%s default baud=%s',
             controller.settings.get('mode', 'ask'), controller.settings.get('default_baud', 9600))
    try:
        while not stopped:
            controller.settings = settings.get()
            try:
                controller.sync(detect_usb_ports())
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                LOG.exception('Hotplug scan failed; retrying')
            time.sleep(1)
    finally:
        controller.shutdown()


if __name__ == '__main__':
    main()

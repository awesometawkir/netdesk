"""Interactive SSH (PTY) and Serial (pyserial + PortLease) console sessions for NetDesk Web Studio."""
from __future__ import annotations

import asyncio
import codecs
import fcntl
import ipaddress
import os
import re
import signal
import struct
import subprocess
import termios
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any

import serial

import netdesk as n
from netdesk_naming import (
    detect_real_hostname,
    file_timestamp,
    rename_log_with_hostname,
    sanitize_hostname,
    unique_path,
)
from netdesk_serial_ownership import PortLease

HOST_RE = re.compile(r'^[A-Za-z0-9._:@-]+$')
USER_RE = re.compile(r'^[A-Za-z0-9._-]+$')
_PW_PROMPT_RE = re.compile(r'(?:password|passcode)\s*:\s*$', re.IGNORECASE)
_ANSI_STRIP_RE = re.compile(r'\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]')


def _validate_ssh_target(host: str, user: str = '', port: int = 22) -> tuple[str, str, int]:
    host = host.strip()
    if not host or host.startswith('-') or any(c.isspace() for c in host):
        raise ValueError('Enter a valid IP address or SSH hostname.')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if not HOST_RE.fullmatch(host):
            raise ValueError('Hostname contains invalid characters.')
    user = user.strip()
    if user and (user.startswith('-') or not USER_RE.fullmatch(user)):
        raise ValueError('Enter a valid SSH username.')
    port = int(port or 22)
    if not 1 <= port <= 65535:
        raise ValueError('SSH port must be between 1 and 65535.')
    return host, user, port


class SshConsoleSession:
    """Real Linux PTY running interactive SSH (or bash for local shell), bridged to xterm.js."""

    kind = 'ssh'
    MAX_BUFFER_BYTES = 512 * 1024

    def __init__(
        self,
        session_id: str,
        loop: asyncio.AbstractEventLoop,
        host: str = '',
        user: str = '',
        port: int = 22,
        title: str | None = None,
        log_enabled: bool = False,
        log_dir: Path | None = None,
        cols: int = 120,
        rows: int = 34,
        local_shell: bool = False,
        auto_password: str | None = None,
    ) -> None:
        self.id = session_id
        self.loop = loop
        self.cols = max(20, min(500, int(cols or 120)))
        self.rows = max(5, min(200, int(rows or 34)))
        self.local_shell = local_shell
        self.host = host
        self.user = user
        self.port = int(port or 22)
        self.created_at = n.stamp()
        # One-shot in-memory password injection (never logged or returned).
        self._pending_password: str | None = auto_password if (auto_password and not local_shell) else None
        self._pw_deadline: float = time.monotonic() + 20.0 if self._pending_password else 0.0
        self._pw_tail: str = ''

        if local_shell:
            shell = os.environ.get('SHELL') or '/bin/bash'
            if not os.path.isfile(shell):
                shell = '/bin/bash'
            argv = [shell, '-l']
            self.title = title or 'Local Shell'
        else:
            host, user, port = _validate_ssh_target(host, user, port)
            self.host, self.user, self.port = host, user, port
            argv = [
                'ssh',
                '-o', 'ConnectTimeout=10',
                '-o', 'ServerAliveInterval=15',
                '-o', 'ServerAliveCountMax=3',
                '-o', f'NumberOfPasswordPrompts={1 if auto_password else 2}',
            ]
            if port != 22:
                argv += ['-p', str(port)]
            if user:
                argv += ['-l', user]
            argv.append(host)
            default_title = f'{user}@{host}' if user else host
            self.title = title or default_title

        self.log_dir = Path(log_dir or (n.ROOT / 'logs' / 'ssh-sessions'))
        self.log_enabled = bool(log_enabled)
        self._log_file = None
        self.log_path: Path | None = None
        self.detected_hostname: str | None = None
        self._tail_buf = ''
        if self.log_enabled:
            self._open_log()

        master_fd, slave_fd = os.openpty()
        self.master_fd = master_fd
        self._set_winsize_fd(slave_fd, self.cols, self.rows)

        env = os.environ.copy()
        env['TERM'] = 'xterm-256color'
        env['COLORTERM'] = 'truecolor'
        env.setdefault('LANG', 'en_US.UTF-8')

        def _child_setup() -> None:
            os.setsid()
            fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)

        self.proc = subprocess.Popen(
            argv,
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            cwd=str(Path.home()),
            env=env,
            preexec_fn=_child_setup,
            close_fds=True,
        )
        os.close(slave_fd)
        os.set_blocking(self.master_fd, False)

        self._decoder = codecs.getincrementaldecoder('utf-8')('replace')
        self._history: deque[str] = deque()
        self._history_len = 0
        self._write_buf = bytearray()
        self._writer_registered = False
        self._clients: set[asyncio.Queue[str | None]] = set()
        self._closed = False
        self.loop.add_reader(self.master_fd, self._on_master_readable)

    @staticmethod
    def _set_winsize_fd(fd: int, cols: int, rows: int) -> None:
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))

    def _open_log(self) -> None:
        if self._log_file:
            return
        try:
            day_dir = self.log_dir / time.strftime('%Y-%m-%d')
            day_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            target_label = sanitize_hostname(self.host or 'shell')
            path = unique_path(day_dir / f'{file_timestamp()}_{target_label}.log')
            self._log_file = path.open('ab')
            self.log_path = path
            self.log_enabled = True
        except OSError:
            self.log_enabled = False

    def _close_log(self) -> None:
        if self._log_file:
            try:
                self._log_file.close()
            except OSError:
                pass
            self._log_file = None
        if self.log_path and self.log_path.is_file():
            self.log_path = rename_log_with_hostname(self.log_path)

    def _append_history(self, text: str) -> None:
        self._history.append(text)
        self._history_len += len(text.encode('utf-8', errors='ignore'))
        while self._history_len > self.MAX_BUFFER_BYTES and len(self._history) > 1:
            old = self._history.popleft()
            self._history_len -= len(old.encode('utf-8', errors='ignore'))

    def _inspect_hostname(self, text: str) -> None:
        self._tail_buf = (self._tail_buf + text)[-4096:]
        found = detect_real_hostname(prompt=self._tail_buf.splitlines()[-1] if self._tail_buf else None)
        if found and found.lower() != self.host.lower():
            self.detected_hostname = found

    def _on_master_readable(self) -> None:
        if self._closed:
            return
        try:
            chunk = os.read(self.master_fd, 65536)
        except BlockingIOError:
            return
        except OSError:
            chunk = b''
        if not chunk:
            self._handle_eof()
            return
        if self._log_file:
            try:
                self._log_file.write(chunk)
                self._log_file.flush()
            except OSError:
                self._close_log()
        text = self._decoder.decode(chunk, final=False)
        if text:
            self._maybe_inject_password(text)
            self._inspect_hostname(text)
            self._append_history(text)
            for q in list(self._clients):
                try:
                    q.put_nowait(text)
                except asyncio.QueueFull:
                    pass

    def _maybe_inject_password(self, text: str) -> None:
        if not self._pending_password:
            return
        if time.monotonic() >= self._pw_deadline:
            self._pending_password = None
            self._pw_tail = ''
            return
        cleaned = _ANSI_STRIP_RE.sub('', text)
        self._pw_tail = (self._pw_tail + cleaned)[-512:]
        if _PW_PROMPT_RE.search(self._pw_tail):
            pw = self._pending_password
            self._pending_password = None
            self._pw_tail = ''
            self.write(f'{pw}\n')

    def _on_master_writable(self) -> None:
        if self._closed:
            return
        while self._write_buf:
            try:
                written = os.write(self.master_fd, self._write_buf[:4096])
                del self._write_buf[:written]
            except BlockingIOError:
                return
            except OSError:
                self._handle_eof()
                return
        if self._writer_registered:
            try:
                self.loop.remove_writer(self.master_fd)
            except Exception:
                pass
            self._writer_registered = False

    def _handle_eof(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.loop.remove_reader(self.master_fd)
        except Exception:
            pass
        if self._writer_registered:
            try:
                self.loop.remove_writer(self.master_fd)
            except Exception:
                pass
            self._writer_registered = False
        self._write_buf.clear()
        self._pending_password = None
        self._pw_tail = ''
        try:
            os.close(self.master_fd)
        except OSError:
            pass
        self._close_log()
        for q in list(self._clients):
            try:
                q.put_nowait(None)
            except asyncio.QueueFull:
                pass

    @property
    def alive(self) -> bool:
        return not self._closed and self.proc.poll() is None

    def attach_client(self) -> tuple[str, asyncio.Queue[str | None]]:
        q: asyncio.Queue[str | None] = asyncio.Queue(maxsize=2048)
        self._clients.add(q)
        return ''.join(self._history), q

    def detach_client(self, q: asyncio.Queue[str | None]) -> None:
        self._clients.discard(q)

    def write(self, data: str) -> None:
        if self._closed or not data:
            return
        self._write_buf.extend(data.encode('utf-8', errors='replace'))
        self._on_master_writable()
        if self._write_buf and not self._closed and not self._writer_registered:
            try:
                self.loop.add_writer(self.master_fd, self._on_master_writable)
                self._writer_registered = True
            except Exception:
                pass

    def resize(self, cols: int, rows: int) -> None:
        if self._closed:
            return
        self.cols = max(20, min(500, int(cols or 120)))
        self.rows = max(5, min(200, int(rows or 34)))
        try:
            self._set_winsize_fd(self.master_fd, self.cols, self.rows)
            if self.proc.poll() is None:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGWINCH)
        except (OSError, ProcessLookupError):
            pass

    def toggle_log(self, enabled: bool | None = None) -> bool:
        want = (not self.log_enabled) if enabled is None else bool(enabled)
        if want and not self._log_file:
            self._open_log()
        elif not want and self._log_file:
            self.log_enabled = False
            self._close_log()
        return self.log_enabled

    def export_buffer(self) -> str:
        return ''.join(self._history)

    def terminate(self) -> None:
        if not self._closed:
            self._handle_eof()
        if self.proc.poll() is None:
            try:
                pgid = os.getpgid(self.proc.pid)
                os.killpg(pgid, signal.SIGTERM)
                os.killpg(pgid, signal.SIGHUP)
            except (OSError, ProcessLookupError):
                pass
            try:
                self.proc.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
                except (OSError, ProcessLookupError):
                    pass
                self.proc.poll()

    def exit_code(self) -> int | None:
        return self.proc.poll()

    def to_summary(self) -> dict[str, Any]:
        return {
            'id': self.id,
            'kind': 'local' if self.local_shell else 'ssh',
            'title': self.title,
            'host': self.host,
            'user': self.user,
            'port': self.port if not self.local_shell else '',
            'cols': self.cols,
            'rows': self.rows,
            'alive': self.alive,
            'logging': bool(self._log_file),
            'log_file': str(self.log_path) if self.log_path else '',
            'detected_hostname': self.detected_hostname or '',
            'attached_clients': len(self._clients),
            'created_at': self.created_at,
        }


class SerialConsoleSession:
    """Interactive pyserial session with PortLease cooperation, live logging & hostname detection."""

    kind = 'serial'
    MAX_BUFFER_BYTES = 512 * 1024

    def __init__(
        self,
        session_id: str,
        loop: asyncio.AbstractEventLoop,
        port: str,
        baud: int = 9600,
        label: str = '',
        title: str | None = None,
        log_enabled: bool = True,
        log_dir: Path | None = None,
    ) -> None:
        port = str(port).strip()
        if (not port.startswith('/dev/') and not re.fullmatch(r'COM[1-9][0-9]*', port, re.IGNORECASE)) or any(c in port for c in '\r\n\x00'):
            raise ValueError('Choose a valid serial device under /dev/ or COM port.')
        baud = int(baud or 9600)
        if not 300 <= baud <= 4000000:
            raise ValueError('Baud rate must be between 300 and 4000000.')

        self.id = session_id
        self.loop = loop
        self.port = port
        self.baud = baud
        self.label = label
        self.title = title or f'{Path(port).name} · {baud}'
        self.created_at = n.stamp()
        self.log_dir = Path(log_dir or (n.ROOT / 'logs' / 'serial' / 'sessions'))
        self.log_enabled = bool(log_enabled)
        self._log_file = None
        self.log_path: Path | None = None
        self.detected_hostname: str | None = None
        self.paused = False
        self.status_note = 'Connecting…'
        self._manual_pause = False

        self.lease = PortLease(port, priority=False)
        self.conn: serial.Serial | None = None
        self._decoder = codecs.getincrementaldecoder('utf-8')('replace')
        self._history: deque[str] = deque()
        self._history_len = 0
        self._tail_buf = ''
        self._clients: set[asyncio.Queue[str | None]] = set()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._closed = False
        self._write_queue: deque[bytes] = deque()

        if self.log_enabled:
            self._open_log()

        self._thread = threading.Thread(target=self._run, name=f'netdesk-serial-{session_id}', daemon=True)
        self._thread.start()

    def _broadcast(self, text: str) -> None:
        if not text:
            return
        self._history.append(text)
        self._history_len += len(text.encode('utf-8', errors='ignore'))
        while self._history_len > self.MAX_BUFFER_BYTES and len(self._history) > 1:
            old = self._history.popleft()
            self._history_len -= len(old.encode('utf-8', errors='ignore'))

        def _deliver() -> None:
            for q in list(self._clients):
                try:
                    q.put_nowait(text)
                except asyncio.QueueFull:
                    pass

        try:
            self.loop.call_soon_threadsafe(_deliver)
        except RuntimeError:
            pass

    def _open_log(self) -> None:
        if self._log_file:
            return
        try:
            day_dir = self.log_dir / time.strftime('%Y-%m-%d')
            day_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            path = unique_path(day_dir / f'{file_timestamp()}_{n.slug(Path(self.port).name)}.log')
            self._log_file = path.open('ab')
            self.log_path = path
            self.log_enabled = True
        except OSError:
            self.log_enabled = False

    def _close_log(self) -> None:
        with self._lock:
            if self._log_file:
                try:
                    self._log_file.close()
                except OSError:
                    pass
                self._log_file = None
        if self.log_path and self.log_path.is_file():
            renamed = rename_log_with_hostname(self.log_path)
            if renamed != self.log_path:
                self._broadcast(f'\r\n\x1b[90m[NetDesk] Log auto-renamed: {renamed.name}\x1b[0m\r\n')
            self.log_path = renamed

    def _notice(self, text: str) -> None:
        if text != self.status_note:
            self.status_note = text
            self._broadcast(f'\r\n\x1b[36m[NetDesk Serial]\x1b[0m {text}\r\n')

    def _disconnect_port(self) -> None:
        with self._lock:
            if self.conn is not None:
                try:
                    self.conn.close()
                except Exception:
                    pass
                self.conn = None
        try:
            self.lease.release()
        except Exception:
            pass

    def _connect_port(self) -> None:
        try:
            self.lease.acquire()
            conn = serial.Serial(
                port=self.port,
                baudrate=self.baud,
                bytesize=8,
                parity='N',
                stopbits=1,
                timeout=0.05,
                write_timeout=1,
                xonxoff=False,
                rtscts=False,
                dsrdtr=False,
                exclusive=True,
            )
            with self._lock:
                self.conn = conn
            self.paused = False
            self._notice(f'Connected to {self.port} at {self.baud} baud (8N1). Press Enter for device prompt.')
        except (OSError, serial.SerialException, TimeoutError) as error:
            self._disconnect_port()
            self._notice(f'Waiting for {self.port}: {error}')

    def _inspect_hostname(self, text: str) -> None:
        self._tail_buf = (self._tail_buf + text)[-8192:]
        lines = self._tail_buf.splitlines()
        if not lines:
            return
        found = detect_real_hostname(prompt=lines[-1], outputs=[self._tail_buf])
        if found and found != self.detected_hostname:
            self.detected_hostname = found

    def _run(self) -> None:
        banner = f'{self.label + " · " if self.label else ""}{self.port} · {self.baud} baud · 8N1\r\n'
        self._broadcast(banner)
        try:
            while not self._stop.is_set():
                if not os.path.exists(self.port) and not re.fullmatch(r'COM[1-9][0-9]*', self.port, re.IGNORECASE):
                    self._notice(f'Device unplugged ({self.port}).')
                    break
                if self._manual_pause or self.lease.requested():
                    if self.conn is not None:
                        self._disconnect_port()
                    self.paused = True
                    self._notice('Paused while NetDesk collects from this port — will resume automatically.')
                    time.sleep(0.2)
                    continue
                if self.conn is None:
                    self._connect_port()
                    if self.conn is None:
                        time.sleep(0.5)
                        continue
                # Flush queued writes
                while True:
                    with self._lock:
                        if not self._write_queue or self.conn is None:
                            break
                        payload = self._write_queue.popleft()
                        conn = self.conn
                    try:
                        conn.write(payload)
                    except (OSError, serial.SerialException) as error:
                        self._notice(f'Write error: {error}')
                        self._disconnect_port()
                        break
                with self._lock:
                    conn = self.conn
                if conn is None:
                    continue
                try:
                    waiting = conn.in_waiting
                    data = conn.read(max(1, min(waiting or 1, 16384)))
                except (OSError, serial.SerialException) as error:
                    self._notice(f'Connection ended: {type(error).__name__}')
                    self._disconnect_port()
                    time.sleep(0.4)
                    continue
                if data:
                    with self._lock:
                        lf = self._log_file
                    if lf:
                        try:
                            lf.write(data)
                            lf.flush()
                        except OSError:
                            self._close_log()
                    text = self._decoder.decode(data, final=False)
                    if text:
                        self._inspect_hostname(text)
                        self._broadcast(text)
        finally:
            self._disconnect_port()
            self._close_log()
            self._closed = True

            def _notify_exit() -> None:
                for q in list(self._clients):
                    try:
                        q.put_nowait(None)
                    except asyncio.QueueFull:
                        pass

            try:
                self.loop.call_soon_threadsafe(_notify_exit)
            except RuntimeError:
                pass

    @property
    def alive(self) -> bool:
        return not self._closed and self._thread.is_alive()

    def attach_client(self) -> tuple[str, asyncio.Queue[str | None]]:
        q: asyncio.Queue[str | None] = asyncio.Queue(maxsize=2048)
        self._clients.add(q)
        return ''.join(self._history), q

    def detach_client(self, q: asyncio.Queue[str | None]) -> None:
        self._clients.discard(q)

    def write(self, data: str) -> None:
        if self._closed or not data:
            return
        with self._lock:
            self._write_queue.append(data.encode('utf-8', errors='replace'))

    def resize(self, cols: int, rows: int) -> None:
        return

    def set_baud(self, baud: int) -> int:
        baud = int(baud)
        if not 300 <= baud <= 4000000:
            raise ValueError('Baud rate must be between 300 and 4000000.')
        self.baud = baud
        with self._lock:
            if self.conn is not None:
                try:
                    self.conn.baudrate = baud
                except Exception:
                    pass
        if self.title.startswith(Path(self.port).name + ' · '):
            self.title = f'{Path(self.port).name} · {baud}'
        self._notice(f'Baud changed to {baud}.')
        return baud

    def send_break(self) -> None:
        with self._lock:
            if self.conn is not None:
                self.conn.send_break(0.3)
        self._notice('Break signal sent.')

    def toggle_log(self, enabled: bool | None = None) -> bool:
        want = (not self.log_enabled) if enabled is None else bool(enabled)
        if want and not self._log_file:
            self._open_log()
            if self.log_path:
                self._notice(f'Logging device output to {self.log_path}')
        elif not want and self._log_file:
            self.log_enabled = False
            self._close_log()
            self._notice('Logging paused.')
        return bool(self._log_file)

    def pause_for_collection(self, timeout: float = 5.0) -> None:
        self._manual_pause = True
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.conn is None:
                break
            time.sleep(0.05)

    def resume_after_collection(self) -> None:
        self._manual_pause = False

    def export_buffer(self) -> str:
        return ''.join(self._history)

    def terminate(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1.5)
        self._disconnect_port()
        self._close_log()

    def exit_code(self) -> int | None:
        return 0 if self._closed else None

    def to_summary(self) -> dict[str, Any]:
        return {
            'id': self.id,
            'kind': 'serial',
            'title': self.title,
            'port': self.port,
            'baud': self.baud,
            'label': self.label,
            'alive': self.alive,
            'paused': self.paused,
            'logging': bool(self._log_file),
            'log_file': str(self.log_path) if self.log_path else '',
            'detected_hostname': self.detected_hostname or '',
            'attached_clients': len(self._clients),
            'created_at': self.created_at,
        }


class ConsoleManager:
    """Registry of active SSH, local shell, and serial console sessions."""

    def __init__(self) -> None:
        self.sessions: dict[str, SshConsoleSession | SerialConsoleSession] = {}

    def create_ssh(
        self,
        host: str = '',
        user: str = '',
        port: int = 22,
        title: str | None = None,
        log_enabled: bool = False,
        cols: int = 120,
        rows: int = 34,
        local_shell: bool = False,
        auto_password: str | None = None,
    ) -> SshConsoleSession:
        sid = f'c-{uuid.uuid4().hex[:8]}'
        sess = SshConsoleSession(
            session_id=sid,
            loop=asyncio.get_running_loop(),
            host=host,
            user=user,
            port=port,
            title=title,
            log_enabled=log_enabled,
            cols=cols,
            rows=rows,
            local_shell=local_shell,
            auto_password=auto_password,
        )
        self.sessions[sid] = sess
        return sess

    def create_serial(
        self,
        port: str,
        baud: int = 9600,
        label: str = '',
        title: str | None = None,
        log_enabled: bool = True,
        log_dir: Path | None = None,
    ) -> SerialConsoleSession:
        sid = f's-{uuid.uuid4().hex[:8]}'
        sess = SerialConsoleSession(
            session_id=sid,
            loop=asyncio.get_running_loop(),
            port=port,
            baud=baud,
            label=label,
            title=title,
            log_enabled=log_enabled,
            log_dir=log_dir,
        )
        self.sessions[sid] = sess
        return sess

    def get(self, sid: str) -> SshConsoleSession | SerialConsoleSession | None:
        return self.sessions.get(sid)

    def list_sessions(self) -> list[dict[str, Any]]:
        return [s.to_summary() for s in self.sessions.values()]

    def find_serial_by_port(self, port: str) -> SerialConsoleSession | None:
        target = os.path.realpath(port)
        for sess in self.sessions.values():
            if isinstance(sess, SerialConsoleSession) and sess.alive:
                if os.path.realpath(sess.port) == target:
                    return sess
        return None

    def delete(self, sid: str) -> bool:
        sess = self.sessions.pop(sid, None)
        if not sess:
            return False
        sess.terminate()
        return True

    def shutdown_all(self) -> None:
        for sid in list(self.sessions.keys()):
            self.delete(sid)

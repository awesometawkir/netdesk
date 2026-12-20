#!/usr/bin/env python3
"""NetDesk Web Studio: FastAPI + Uvicorn + WebSocket backend (loopback-only, token-protected)."""
from __future__ import annotations

import asyncio
import io
import json
import mimetypes
import os
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import uuid
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

import netdesk as n
import netdesk_batch as batch
import netdesk_bookmarks as bookmarks
import netdesk_commands as cmd_help
import netdesk_db as netdesk_db
import netdesk_serial as serial_engine
import netdesk_serial_hotplug as hotplug
import netdesk_store as store
from netdesk_naming import discover_summaries, file_timestamp
from netdesk_presets import (
    PLATFORMS,
    PRESETS,
    SCENARIOS,
    SERIAL_PRESETS,
    SERIAL_SCENARIOS,
    available_presets,
    available_serial_presets,
    get_commands,
    get_serial_commands,
)
from netdesk_pty import ConsoleManager

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / 'web' / 'static'
STATE_DIR = Path(f'/tmp/netdesk-web-{os.getuid()}')
PID_FILE = STATE_DIR / 'server.pid'
TOKEN_FILE = STATE_DIR / 'token'
HOST = os.environ.get('NETDESK_WEB_HOST', '127.0.0.1')
PORT = int(os.environ.get('NETDESK_WEB_PORT', '47840'))
TOKEN_COOKIE = 'netdesk_token'


def _load_or_create_token() -> str:
    env_tok = os.environ.get('NETDESK_WEB_TOKEN')
    if env_tok:
        return env_tok
    return secrets.token_hex(32)


def _write_private(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(content)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _parse_ssh_config() -> list[dict[str, str]]:
    cfg_path = Path.home() / '.ssh' / 'config'
    if not cfg_path.is_file():
        return []
    hosts: list[dict[str, str]] = []
    seen: set[str] = set()
    current: list[dict[str, str]] = []
    try:
        lines = cfg_path.read_text(encoding='utf-8', errors='ignore').splitlines()
    except OSError:
        return []

    def _flush() -> None:
        for entry in current:
            alias = entry['alias']
            if alias not in seen:
                seen.add(alias)
                hosts.append(entry)

    for raw in lines:
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        parts = line.replace('=', ' ', 1).split(None, 1)
        if len(parts) < 2:
            continue
        key, val = parts[0].lower(), parts[1].strip()
        if key == 'host':
            _flush()
            current = []
            for alias in val.split():
                if '*' in alias or '?' in alias or alias.startswith('!'):
                    continue
                current.append({'alias': alias, 'hostname': '', 'user': '', 'port': ''})
        elif current:
            if key == 'hostname':
                for e in current:
                    e['hostname'] = val
            elif key == 'user':
                for e in current:
                    e['user'] = val
            elif key == 'port':
                for e in current:
                    e['port'] = val
    _flush()
    return hosts[:60]


class CredentialVault:
    """In-memory runtime credential store. Never persisted to disk or returned to clients."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[str, tuple[str, str]] = {}

    def set(self, group: str, username: str, password: str) -> None:
        group = group.strip()
        username = username.strip()
        if not group:
            raise ValueError('Login group name is required.')
        if not username or not password:
            raise ValueError('Both username and password are required.')
        with self._lock:
            self._data[group] = (username, password)

    def delete(self, group: str) -> bool:
        with self._lock:
            return self._data.pop(group, None) is not None

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def snapshot(self, groups: list[str] | set[str]) -> dict[str, tuple[str, str]]:
        with self._lock:
            return {g: self._data[g] for g in groups if g in self._data}

    def list_public(self) -> list[dict[str, str]]:
        with self._lock:
            return [{'name': g, 'username': u} for g, (u, _p) in self._data.items()]


class RunRecord:
    def __init__(self, run_id: str, kind: str, label: str, jobs: list[dict[str, Any]], loop: asyncio.AbstractEventLoop) -> None:
        self.id = run_id
        self.kind = kind  # 'ssh' | 'serial'
        self.label = label
        self.jobs = jobs
        self.loop = loop
        self.status = 'running'
        self.started = n.stamp()
        self.finished: str | None = None
        self.run_dir: str = ''
        self.total = len(jobs)
        self.done = 0
        self.ok = 0
        self.failed = 0
        self.error = ''
        self.stop_event = threading.Event()
        self.cancel_events: dict[str, threading.Event] = {
            (j.get('id') or j.get('port')): threading.Event() for j in jobs
        }
        self.progress: dict[str, dict[str, Any]] = {}
        self.results: dict[str, dict[str, Any]] = {}
        self.activity: list[str] = []
        self._subscribers: set[asyncio.Queue[dict[str, Any] | None]] = set()
        self._lock = threading.Lock()
        self.thread: threading.Thread | None = None

    def push_activity(self, text: str) -> None:
        with self._lock:
            self.activity.append(f'[{n.stamp()[11:19]}] {text}')
            if len(self.activity) > 1000:
                self.activity = self.activity[-800:]

    def broadcast(self, event: dict[str, Any]) -> None:
        def _send() -> None:
            for q in list(self._subscribers):
                try:
                    q.put_nowait(event)
                except asyncio.QueueFull:
                    pass

        try:
            self.loop.call_soon_threadsafe(_send)
        except RuntimeError:
            pass

    def subscribe(self) -> asyncio.Queue[dict[str, Any] | None]:
        q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=1024)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any] | None]) -> None:
        self._subscribers.discard(q)

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            return {
                'id': self.id,
                'kind': self.kind,
                'label': self.label,
                'status': self.status,
                'started': self.started,
                'finished': self.finished,
                'run_dir': self.run_dir,
                'total': self.total,
                'done': self.done,
                'ok': self.ok,
                'failed': self.failed,
                'error': self.error,
                'jobs': self.jobs,
                'progress': dict(self.progress),
                'results': dict(self.results),
                'activity': list(self.activity[-200:]),
            }


class RunManager:
    """Manages independent SSH & Serial collection runs across UI reloads without restarts."""

    def __init__(self) -> None:
        self._runs: dict[str, RunRecord] = {}
        self._lock = threading.Lock()

    def list_runs(self) -> list[dict[str, Any]]:
        with self._lock:
            ordered = sorted(self._runs.values(), key=lambda r: r.started, reverse=True)
        return [r.to_dict() for r in ordered[:30]]

    def get(self, run_id: str) -> RunRecord | None:
        with self._lock:
            return self._runs.get(run_id)

    def start_ssh(
        self,
        jobs: list[dict[str, Any]],
        vault_map: dict[str, tuple[str, str]],
        workers: int = 4,
        timeout: int = 1200,
        diagnostic_timeout: int = 7200,
        idle_timeout: int = 180,
        strict: bool = False,
        run_name: str = '',
    ) -> RunRecord:
        jobs = batch.validate_jobs(jobs)
        batch.validate_credentials(jobs, vault_map)
        run_id = f'ssh-{uuid.uuid4().hex[:10]}'
        scenarios = list(dict.fromkeys(j['scenario'] for j in jobs))
        label = run_name.strip() or (scenarios[0] if len(scenarios) == 1 else f'{len(jobs)} SSH devices')
        rec = RunRecord(run_id, 'ssh', label, jobs, asyncio.get_running_loop())
        rec.push_activity(f'Starting SSH collection: {len(jobs)} device(s), up to {workers} parallel.')
        with self._lock:
            self._runs[run_id] = rec

        local_vault = dict(vault_map)

        def on_event(ev: dict[str, Any]) -> None:
            etype = ev.get('type')
            if etype == 'run':
                rec.run_dir = ev['path']
                rec.push_activity(f'Output folder: {ev["path"]}')
            elif etype == 'progress':
                jid = ev['id']
                with rec._lock:
                    rec.progress[jid] = {'status': ev['status'], 'detail': ev.get('detail', '')}
                if ev.get('detail'):
                    rec.push_activity(f'{jid[:6]}: {ev["detail"]}')
            elif etype == 'result':
                res = ev['result']
                jid = res['job_id']
                with rec._lock:
                    rec.results[jid] = res
                    rec.progress[jid] = {'status': res['status'], 'detail': res.get('error', '')}
                    rec.done = ev['done']
                    rec.ok = sum(1 for r in rec.results.values() if r.get('status') == 'ok')
                    rec.failed = sum(1 for r in rec.results.values() if r.get('status') != 'ok')
                host_label = res.get('detected_hostname') or res['device']['ip']
                rec.push_activity(f'{host_label} ({res["device"]["ip"]}): {res["status"]}' + (f' — {res["error"]}' if res.get('error') else ''))
            rec.broadcast({'type': 'event', 'event': ev, 'run': rec.to_dict()})

        def worker() -> None:
            try:
                path, summary = batch.run_batch(
                    jobs,
                    local_vault,
                    workers=workers,
                    timeout=timeout,
                    diagnostic_timeout=diagnostic_timeout,
                    strict=strict,
                    stop=rec.stop_event,
                    on_event=on_event,
                    idle_timeout=idle_timeout,
                    cancel=rec.cancel_events,
                    run_name=run_name or None,
                )
                with rec._lock:
                    rec.run_dir = str(path)
                    rec.status = summary.get('status', 'complete')
                    rec.finished = n.stamp()
                    rec.ok = sum(1 for r in summary.get('results', []) if r.get('status') == 'ok')
                    rec.failed = sum(1 for r in summary.get('results', []) if r.get('status') != 'ok')
                    rec.done = len(summary.get('results', []))
                rec.push_activity(f'Finished ({rec.status}): {rec.ok}/{rec.total} OK.')
            except Exception as error:
                with rec._lock:
                    rec.status = 'failed'
                    rec.error = f'{type(error).__name__}: {error}'
                    rec.finished = n.stamp()
                rec.push_activity(f'Collection error: {rec.error}')
            finally:
                local_vault.clear()
                netdesk_db.record_run_db(rec.to_dict())
                rec.broadcast({'type': 'done', 'run': rec.to_dict()})

        rec.thread = threading.Thread(target=worker, name=f'netdesk-web-{run_id}', daemon=True)
        rec.thread.start()
        return rec

    def start_serial(
        self,
        jobs: list[dict[str, Any]],
        credentials: dict[str, tuple[str, str]],
        login_timeout: int = 30,
        timeout: int = 1200,
        diagnostic_timeout: int = 7200,
        reserved_ports: list[str] = (),
        run_name: str = '',
        resume_console: Any = None,
    ) -> RunRecord:
        jobs = serial_engine.validate_jobs(jobs, reserved_ports)
        run_id = f'ser-{uuid.uuid4().hex[:10]}'
        presets = list(dict.fromkeys(j.get('preset', 'serial') for j in jobs))
        label = run_name.strip() or (presets[0] if len(presets) == 1 else f'{len(jobs)} serial ports')
        rec = RunRecord(run_id, 'serial', label, jobs, asyncio.get_running_loop())
        rec.push_activity(f'Starting serial collection: {len(jobs)} port(s).')
        with self._lock:
            self._runs[run_id] = rec

        local_creds = {k: tuple(v) for k, v in credentials.items()}

        def on_event(ev: dict[str, Any]) -> None:
            etype = ev.get('type')
            if etype == 'run':
                rec.run_dir = ev['path']
                rec.push_activity(f'Output folder: {ev["path"]}')
            elif etype == 'progress':
                port = ev['port']
                with rec._lock:
                    rec.progress[port] = {'status': 'running', 'detail': ev['status']}
                rec.push_activity(f'{port}: {ev["status"]}')
            elif etype == 'result':
                res = ev['result']
                port = res['port']
                with rec._lock:
                    rec.results[port] = res
                    rec.progress[port] = {'status': res['status'], 'detail': res.get('error', '')}
                    rec.done = ev['done']
                    rec.ok = sum(1 for r in rec.results.values() if r.get('status') == 'ok')
                    rec.failed = sum(1 for r in rec.results.values() if r.get('status') != 'ok')
                host_label = res.get('detected_hostname') or port
                rec.push_activity(f'{host_label} ({port}): {res["status"]}' + (f' — {res["error"]}' if res.get('error') else ''))
            rec.broadcast({'type': 'event', 'event': ev, 'run': rec.to_dict()})

        def worker() -> None:
            try:
                path, summary = serial_engine.run_serial_batch(
                    jobs,
                    local_creds,
                    stop=rec.stop_event,
                    on_event=on_event,
                    login_timeout=login_timeout,
                    timeout=timeout,
                    diagnostic_timeout=diagnostic_timeout,
                    reserved_ports=reserved_ports,
                    run_name=run_name or None,
                )
                with rec._lock:
                    rec.run_dir = str(path)
                    rec.status = summary.get('status', 'complete')
                    rec.finished = n.stamp()
                    rec.ok = sum(1 for r in summary.get('results', []) if r.get('status') == 'ok')
                    rec.failed = sum(1 for r in summary.get('results', []) if r.get('status') != 'ok')
                    rec.done = len(summary.get('results', []))
                rec.push_activity(f'Finished ({rec.status}): {rec.ok}/{rec.total} OK.')
            except Exception as error:
                with rec._lock:
                    rec.status = 'failed'
                    rec.error = f'{type(error).__name__}: {error}'
                    rec.finished = n.stamp()
                rec.push_activity(f'Serial collection error: {rec.error}')
            finally:
                local_creds.clear()
                if resume_console is not None:
                    try:
                        resume_console.resume_after_collection()
                    except Exception:
                        pass
                netdesk_db.record_run_db(rec.to_dict())
                rec.broadcast({'type': 'done', 'run': rec.to_dict()})

        rec.thread = threading.Thread(target=worker, name=f'netdesk-web-{run_id}', daemon=True)
        rec.thread.start()
        return rec

    def stop_run(self, run_id: str) -> bool:
        rec = self.get(run_id)
        if not rec:
            return False
        rec.stop_event.set()
        rec.push_activity('Stop requested — closing active sessions and preserving partial logs.')
        rec.broadcast({'type': 'event', 'event': {'type': 'stopping'}, 'run': rec.to_dict()})
        return True

    def cancel_job(self, run_id: str, job_id: str) -> bool:
        rec = self.get(run_id)
        if not rec:
            return False
        ev = rec.cancel_events.get(job_id)
        if not ev:
            return False
        ev.set()
        rec.push_activity(f'Stopping target: {job_id}')
        return True

    def shutdown_all(self) -> None:
        with self._lock:
            for rec in self._runs.values():
                rec.stop_event.set()


# Runtime singletons
APP_TOKEN = _load_or_create_token()
vault = CredentialVault()
console_manager = ConsoleManager()
run_manager = RunManager()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _write_private(PID_FILE, str(os.getpid()))
    _write_private(TOKEN_FILE, APP_TOKEN)
    try:
        yield
    finally:
        run_manager.shutdown_all()
        console_manager.shutdown_all()
        vault.clear()
        for f in (PID_FILE, TOKEN_FILE):
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass


app = FastAPI(title='NetDesk Web Studio', lifespan=lifespan)


def _check_token(candidate: str | None) -> bool:
    if not candidate:
        return False
    return secrets.compare_digest(candidate, APP_TOKEN)


def require_auth(request: Request) -> None:
    tok = (
        request.cookies.get(TOKEN_COOKIE)
        or request.headers.get('x-netdesk-token')
        or request.query_params.get('token')
    )
    if not _check_token(tok):
        raise HTTPException(status_code=401, detail='Unauthorized')


def _allowed_log_roots() -> list[Path]:
    roots = [
        n.ROOT / 'logs',
        Path.home() / 'serial-logs',
    ]
    custom_dir = store.load_hotplug_settings().get('log_dir')
    if custom_dir:
        roots.append(Path(custom_dir).expanduser())
    out = []
    for r in roots:
        try:
            out.append(r.resolve())
        except OSError:
            continue
    return out


def _resolve_safe_log_path(raw: str) -> Path:
    if not raw:
        raise HTTPException(status_code=400, detail='Path required')
    target = Path(raw).expanduser().resolve()
    roots = _allowed_log_roots()
    if not any(target == r or r in target.parents for r in roots):
        raise HTTPException(status_code=403, detail='Path is outside allowed log folders')
    if not target.exists():
        raise HTTPException(status_code=404, detail='Path not found')
    return target


# Static & Root ---------------------------------------------------------------

@app.get('/')
async def index() -> FileResponse:
    index_path = STATIC_DIR / 'index.html'
    if not index_path.is_file():
        return FileResponse(APP_DIR / 'assets' / 'netdesk.svg')
    resp = FileResponse(
        index_path,
        media_type='text/html; charset=utf-8',
        headers={'Cache-Control': 'no-store, no-cache, must-revalidate'},
    )
    resp.set_cookie(
        key=TOKEN_COOKIE,
        value=APP_TOKEN,
        httponly=True,
        samesite='strict',
        path='/',
    )
    return resp


@app.get('/static/{rel_path:path}')
async def serve_static(rel_path: str) -> Response:
    target = (STATIC_DIR / rel_path).resolve()
    if STATIC_DIR.resolve() not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail='Not found')
    suffix = target.suffix.lower()
    if suffix == '.woff2':
        return Response(target.read_bytes(), media_type='font/woff2', headers={'Cache-Control': 'public, max-age=86400'})
    ctype, _ = mimetypes.guess_type(str(target))
    return FileResponse(target, media_type=ctype or 'application/octet-stream', headers={'Cache-Control': 'no-store'})


# Health & Bootstrap ----------------------------------------------------------

@app.get('/api/health')
async def health() -> dict[str, Any]:
    return {
        'ok': True,
        'pid': os.getpid(),
        'port': PORT,
        'consoles': len(console_manager.sessions),
        'runs': len(run_manager.list_runs()),
    }


@app.get('/api/bootstrap', dependencies=[Depends(require_auth)])
async def bootstrap() -> dict[str, Any]:
    return {
        'ok': True,
        'data_root': str(n.ROOT),
        'platforms': PLATFORMS,
        'scenarios': SCENARIOS,
        'presets': PRESETS,
        'serial_scenarios': SERIAL_SCENARIOS,
        'serial_presets': SERIAL_PRESETS,
        'categories': cmd_help.CATEGORIES,
        'catalog': {p: cmd_help.structured_catalog(p) for p in ('huawei', 'cisco_ios', 'cisco_nxos')},
        'packs': store.list_packs(),
        'preset_additions': store.list_preset_additions(),
        'dictionary': store.list_dictionary(),
        'storage': netdesk_db.db_status(),
        'vault': vault.list_public(),
        'hotplug': store.load_hotplug_settings(),
        'hotplug_active': hotplug.service_active(),
        'hotplug_supported': hotplug.service_supported(),
        'runs': run_manager.list_runs(),
        'consoles': console_manager.list_sessions(),
        'ssh_config': _parse_ssh_config(),
        'bookmarks': bookmarks.list_bookmarks(),
        'bookmark_categories': bookmarks.list_categories(),
        'ssh_groups': bookmarks.list_groups(),
    }


# Targets & Command Discovery -------------------------------------------------

class ParseTargetsReq(BaseModel):
    text: str


@app.post('/api/targets/parse', dependencies=[Depends(require_auth)])
async def api_parse_targets(req: ParseTargetsReq) -> dict[str, Any]:
    try:
        targets = n.parse_targets(req.text)
        return {'ok': True, 'targets': targets, 'count': len(targets)}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


class SuggestReq(BaseModel):
    text: str
    platform: str = 'huawei'


@app.post('/api/commands/suggest', dependencies=[Depends(require_auth)])
async def api_suggest_commands(req: SuggestReq) -> dict[str, Any]:
    platform = req.platform if req.platform in PRESETS else 'huawei'
    text = req.text.strip()
    dictionary = store.list_dictionary()
    catalog = cmd_help.command_catalog(platform)
    dict_by_cmd = {e['command']: e for e in dictionary if e.get('platform', 'all') in ('all', '', platform)}
    if not text:
        items = list(catalog.items())[:24]
        return {'ok': True, 'suggestions': [{'command': c, 'category': cat, 'desc': desc, 'alias': dict_by_cmd.get(c, {}).get('alias', '')} for c, (cat, desc) in items]}
    matches = cmd_help.suggestions(text, platform, dictionary=dictionary)
    return {
        'ok': True,
        'suggestions': [
            {
                'command': m,
                'category': (dict_by_cmd[m]['category'] + ' · ' + dict_by_cmd[m]['subcategory']) if m in dict_by_cmd else catalog.get(m, ('Custom', ''))[0],
                'desc': dict_by_cmd[m].get('description', '') if m in dict_by_cmd else catalog.get(m, ('Custom', ''))[1],
                'alias': dict_by_cmd[m]['alias'] if m in dict_by_cmd else '',
            }
            for m in matches[:18]
        ],
    }


@app.get('/api/catalog', dependencies=[Depends(require_auth)])
async def api_get_catalog(platform: str = Query(default='huawei')) -> dict[str, Any]:
    plat = platform if platform in PRESETS else 'huawei'
    return {'ok': True, 'platform': plat, 'catalog': cmd_help.structured_catalog(plat)}


# Custom Dictionary -----------------------------------------------------------

@app.get('/api/dictionary', dependencies=[Depends(require_auth)])
async def api_list_dictionary() -> dict[str, Any]:
    return {'ok': True, 'dictionary': store.list_dictionary()}


@app.post('/api/dictionary', dependencies=[Depends(require_auth)])
async def api_save_dictionary(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        entry = store.save_dictionary_entry(payload)
        return {'ok': True, 'entry': entry, 'dictionary': store.list_dictionary()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.put('/api/dictionary/{entry_id}', dependencies=[Depends(require_auth)])
async def api_update_dictionary(entry_id: str, request: Request) -> dict[str, Any]:
    payload = await request.json()
    payload['id'] = entry_id
    try:
        entry = store.save_dictionary_entry(payload)
        return {'ok': True, 'entry': entry, 'dictionary': store.list_dictionary()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete('/api/dictionary/{entry_id}', dependencies=[Depends(require_auth)])
async def api_delete_dictionary(entry_id: str) -> dict[str, Any]:
    try:
        ok = store.delete_dictionary_entry(entry_id)
        return {'ok': ok, 'dictionary': store.list_dictionary()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


# Storage (Local JSON vs Shared PostgreSQL schema: netdesk) -------------------

@app.get('/api/storage/config', dependencies=[Depends(require_auth)])
async def api_get_storage() -> dict[str, Any]:
    cfg = netdesk_db.load_db_config()
    return {
        'ok': True,
        'status': netdesk_db.db_status(),
        'enabled': cfg['enabled'],
        'dsn_configured': bool(cfg['dsn']),
        'schema': netdesk_db.SCHEMA_NAME,
    }


@app.put('/api/storage/config', dependencies=[Depends(require_auth)])
async def api_put_storage(request: Request) -> dict[str, Any]:
    payload = await request.json()
    enabled = bool(payload.get('enabled', False))
    dsn = str(payload.get('dsn') or '').strip()
    if enabled and not dsn:
        dsn = netdesk_db.load_db_config().get('dsn', '')
    status = netdesk_db.save_db_config(enabled, dsn)
    return {'ok': True, 'status': status}


# Command Packs ---------------------------------------------------------------

@app.get('/api/command-packs', dependencies=[Depends(require_auth)])
async def api_list_packs() -> dict[str, Any]:
    return {'ok': True, 'packs': store.list_packs()}


@app.post('/api/command-packs', dependencies=[Depends(require_auth)])
async def api_save_pack(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        pack = store.save_pack(payload)
        return {'ok': True, 'pack': pack, 'packs': store.list_packs()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.put('/api/command-packs/{pack_id}', dependencies=[Depends(require_auth)])
async def api_update_pack(pack_id: str, request: Request) -> dict[str, Any]:
    payload = await request.json()
    payload['id'] = pack_id
    try:
        pack = store.save_pack(payload)
        return {'ok': True, 'pack': pack, 'packs': store.list_packs()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete('/api/command-packs/{pack_id}', dependencies=[Depends(require_auth)])
async def api_delete_pack(pack_id: str) -> dict[str, Any]:
    try:
        ok = store.delete_pack(pack_id)
        return {'ok': ok, 'packs': store.list_packs()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post('/api/command-packs/{pack_id}/commands', dependencies=[Depends(require_auth)])
async def api_append_pack_command(pack_id: str, request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        pack = store.append_command_to_pack(pack_id, payload.get('command', ''))
        return {'ok': True, 'pack': pack, 'packs': store.list_packs()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete('/api/command-packs/{pack_id}/commands', dependencies=[Depends(require_auth)])
async def api_remove_pack_command(pack_id: str, command: str = Query(...)) -> dict[str, Any]:
    try:
        pack = store.remove_command_from_pack(pack_id, command)
        return {'ok': True, 'pack': pack, 'packs': store.list_packs()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


# Built-in Preset Group Extensions --------------------------------------------

@app.post('/api/preset-groups/commands', dependencies=[Depends(require_auth)])
async def api_add_preset_command(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        additions = store.add_preset_command(
            payload.get('platform', ''),
            payload.get('preset', ''),
            payload.get('command', ''),
        )
        return {'ok': True, 'preset_additions': additions}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete('/api/preset-groups/commands', dependencies=[Depends(require_auth)])
async def api_remove_preset_command(
    platform: str = Query(...),
    preset: str = Query(...),
    command: str = Query(...),
) -> dict[str, Any]:
    try:
        additions = store.remove_preset_command(platform, preset, command)
        return {'ok': True, 'preset_additions': additions}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


# Inventories & Plans ---------------------------------------------------------

@app.get('/api/inventories', dependencies=[Depends(require_auth)])
async def api_list_inventories() -> dict[str, Any]:
    return {'ok': True, 'inventories': store.list_inventories()}


@app.post('/api/inventories', dependencies=[Depends(require_auth)])
async def api_save_inventory(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        saved = store.save_inventory_group(str(payload.get('name') or 'group'), payload.get('devices') or [])
        return {'ok': True, 'inventory': saved, 'inventories': store.list_inventories()}
    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete('/api/inventories/{name}', dependencies=[Depends(require_auth)])
async def api_delete_inventory(name: str) -> dict[str, Any]:
    try:
        ok = store.delete_inventory_group(name)
        return {'ok': ok, 'inventories': store.list_inventories()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.get('/api/plans', dependencies=[Depends(require_auth)])
async def api_list_plans() -> dict[str, Any]:
    return {'ok': True, 'plans': store.list_plans()}


@app.post('/api/plans', dependencies=[Depends(require_auth)])
async def api_save_plan(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        saved = store.save_plan_file(str(payload.get('name') or 'plan'), payload.get('jobs') or [])
        return {'ok': True, 'plan': saved, 'plans': store.list_plans()}
    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete('/api/plans/{name}', dependencies=[Depends(require_auth)])
async def api_delete_plan(name: str) -> dict[str, Any]:
    try:
        ok = store.delete_plan_file(name)
        return {'ok': ok, 'plans': store.list_plans()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


# In-Memory Credential Vault (NO passwords ever returned) ---------------------

@app.get('/api/vault', dependencies=[Depends(require_auth)])
async def api_list_vault() -> dict[str, Any]:
    return {'ok': True, 'vault': vault.list_public()}


@app.post('/api/vault', dependencies=[Depends(require_auth)])
async def api_set_vault(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        vault.set(str(payload.get('name') or ''), str(payload.get('username') or ''), str(payload.get('password') or ''))
        return {'ok': True, 'vault': vault.list_public()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete('/api/vault/{name}', dependencies=[Depends(require_auth)])
async def api_delete_vault(name: str) -> dict[str, Any]:
    vault.delete(name)
    return {'ok': True, 'vault': vault.list_public()}


@app.post('/api/vault/clear', dependencies=[Depends(require_auth)])
async def api_clear_vault() -> dict[str, Any]:
    vault.clear()
    return {'ok': True, 'vault': []}


# Collection Runs (SSH & Serial) ----------------------------------------------

@app.get('/api/runs', dependencies=[Depends(require_auth)])
async def api_list_runs() -> dict[str, Any]:
    return {'ok': True, 'runs': run_manager.list_runs()}


@app.get('/api/runs/{run_id}', dependencies=[Depends(require_auth)])
async def api_get_run(run_id: str) -> dict[str, Any]:
    rec = run_manager.get(run_id)
    if not rec:
        raise HTTPException(status_code=404, detail='Run not found')
    return {'ok': True, 'run': rec.to_dict()}


@app.post('/api/ssh/runs', dependencies=[Depends(require_auth)])
async def api_start_ssh_run(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        raw_jobs = payload.get('jobs') or []
        jobs = batch.validate_jobs(raw_jobs)
        inline_creds = payload.get('credentials') or {}
        if isinstance(inline_creds, dict):
            for grp, pair in inline_creds.items():
                if isinstance(pair, dict) and pair.get('username') and pair.get('password'):
                    vault.set(grp, pair['username'], pair['password'])
                elif isinstance(pair, (list, tuple)) and len(pair) == 2 and pair[0] and pair[1]:
                    vault.set(grp, str(pair[0]), str(pair[1]))
        needed = {j['credential_group'] for j in jobs}
        vault_map = vault.snapshot(needed)
        rec = run_manager.start_ssh(
            jobs,
            vault_map,
            workers=int(payload.get('workers') or 4),
            timeout=int(payload.get('timeout') or 1200),
            diagnostic_timeout=int(payload.get('diagnostic_timeout') or 7200),
            idle_timeout=int(payload.get('idle_timeout', 180)),
            strict=bool(payload.get('strict_host_keys', False)),
            run_name=str(payload.get('run_name') or ''),
        )
        return {'ok': True, 'run': rec.to_dict(), 'vault': vault.list_public()}
    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post('/api/serial/runs', dependencies=[Depends(require_auth)])
async def api_start_serial_run(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        raw_jobs = payload.get('jobs') or []
        raw_creds = payload.get('credentials') or {}
        creds: dict[str, tuple[str, str]] = {}
        for port, pair in raw_creds.items():
            if isinstance(pair, dict):
                creds[port] = (str(pair.get('username') or ''), str(pair.get('password') or ''))
            elif isinstance(pair, (list, tuple)) and len(pair) == 2:
                creds[port] = (str(pair[0] or ''), str(pair[1] or ''))
        # Check open interactive serial consoles; pause matching ports automatically if requested.
        reserved = [
            s.port for s in console_manager.sessions.values()
            if getattr(s, 'kind', '') == 'serial' and s.alive and not getattr(s, 'paused', False)
        ]
        if payload.get('auto_pause_consoles', True):
            reserved = []
            for j in raw_jobs:
                sess = console_manager.find_serial_by_port(j.get('port', ''))
                if sess:
                    sess.pause_for_collection(timeout=3.0)
        rec = run_manager.start_serial(
            raw_jobs,
            creds,
            login_timeout=int(payload.get('login_timeout') or 30),
            timeout=int(payload.get('timeout') or 1200),
            diagnostic_timeout=int(payload.get('diagnostic_timeout') or 7200),
            reserved_ports=reserved,
            run_name=str(payload.get('run_name') or ''),
        )
        return {'ok': True, 'run': rec.to_dict()}
    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post('/api/serial/console-collect/{cid}', dependencies=[Depends(require_auth)])
async def api_console_collect(cid: str, request: Request) -> dict[str, Any]:
    sess = console_manager.get(cid)
    if not sess or getattr(sess, 'kind', '') != 'serial':
        raise HTTPException(status_code=404, detail='Serial console not found')
    payload = await request.json()
    try:
        platform = str(payload.get('platform') or 'huawei')
        preset = str(payload.get('preset') or 'serial_audit')
        custom = payload.get('commands')
        commands = custom if isinstance(custom, list) and custom else get_serial_commands(platform, preset)
        username = str(payload.get('username') or '')
        password = str(payload.get('password') or '')
        job = {
            'port': sess.port,
            'baud': int(payload.get('baud') or sess.baud),
            'platform': platform,
            'preset': preset,
            'commands': commands,
        }
        sess.pause_for_collection(timeout=5.0)
        rec = run_manager.start_serial(
            [job],
            {sess.port: (username, password)},
            login_timeout=int(payload.get('login_timeout') or 30),
            timeout=int(payload.get('timeout') or 1200),
            diagnostic_timeout=int(payload.get('diagnostic_timeout') or 7200),
            run_name=str(payload.get('run_name') or f'{Path(sess.port).name}-{preset}'),
            resume_console=sess,
        )
        return {'ok': True, 'run': rec.to_dict()}
    except (ValueError, KeyError, TypeError) as error:
        sess.resume_after_collection()
        raise HTTPException(status_code=400, detail=str(error))


@app.post('/api/runs/{run_id}/stop', dependencies=[Depends(require_auth)])
async def api_stop_run(run_id: str) -> dict[str, Any]:
    if not run_manager.stop_run(run_id):
        raise HTTPException(status_code=404, detail='Run not found')
    return {'ok': True}


@app.post('/api/runs/{run_id}/cancel/{job_id}', dependencies=[Depends(require_auth)])
async def api_cancel_job(run_id: str, job_id: str) -> dict[str, Any]:
    if not run_manager.cancel_job(run_id, job_id):
        raise HTTPException(status_code=404, detail='Job not found')
    return {'ok': True}


@app.websocket('/ws/runs/{run_id}')
async def ws_run(websocket: WebSocket, run_id: str) -> None:
    tok = websocket.cookies.get(TOKEN_COOKIE) or websocket.query_params.get('token')
    if not _check_token(tok):
        await websocket.close(code=4401)
        return
    rec = run_manager.get(run_id)
    if not rec:
        await websocket.close(code=4404)
        return
    await websocket.accept()
    q = rec.subscribe()
    try:
        await websocket.send_text(json.dumps({'type': 'snapshot', 'run': rec.to_dict()}))
        while True:
            msg = await q.get()
            if msg is None:
                break
            await websocket.send_text(json.dumps(msg))
    except WebSocketDisconnect:
        pass
    finally:
        rec.unsubscribe(q)


# Serial Ports & SSH Config ---------------------------------------------------

@app.get('/api/serial/ports', dependencies=[Depends(require_auth)])
async def api_serial_ports() -> dict[str, Any]:
    ports = []
    settings = store.load_hotplug_settings()
    baud_map = settings.get('baud_by_port') or {}
    default_baud = int(settings.get('default_baud', 9600))
    for p in n.detected_ports():
        vid_pid = f'{p.vid:04x}:{p.pid:04x}' if p.vid is not None and p.pid is not None else ''
        suggested_baud = default_baud
        for key in (p.serial_number or '', p.device, vid_pid):
            if key and key in baud_map:
                suggested_baud = int(baud_map[key])
                break
        active = console_manager.find_serial_by_port(p.device)
        ports.append({
            'device': p.device,
            'name': Path(p.device).name,
            'description': '' if (p.description or 'n/a') == 'n/a' else p.description,
            'manufacturer': p.manufacturer or '',
            'serial': p.serial_number or '',
            'vid_pid': vid_pid,
            'accessible': os.access(p.device, os.R_OK | os.W_OK),
            'suggested_baud': suggested_baud,
            'active_console_id': active.id if active else '',
        })
    return {'ok': True, 'ports': ports}


@app.get('/api/ssh-config', dependencies=[Depends(require_auth)])
async def api_ssh_config() -> dict[str, Any]:
    return {'ok': True, 'hosts': _parse_ssh_config()}


# Live Consoles (SSH / Local / Serial) ----------------------------------------

@app.get('/api/consoles', dependencies=[Depends(require_auth)])
async def api_list_consoles() -> dict[str, Any]:
    return {'ok': True, 'consoles': console_manager.list_sessions()}


@app.post('/api/consoles/ssh', dependencies=[Depends(require_auth)])
async def api_create_ssh_console(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        sess = console_manager.create_ssh(
            host=str(payload.get('host') or ''),
            user=str(payload.get('user') or ''),
            port=int(payload.get('port') or 22),
            title=payload.get('title') or None,
            log_enabled=bool(payload.get('log', False)),
            cols=int(payload.get('cols') or 120),
            rows=int(payload.get('rows') or 34),
            local_shell=bool(payload.get('local_shell', False)),
        )
        return {'ok': True, 'console': sess.to_summary()}
    except (ValueError, OSError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post('/api/consoles/serial', dependencies=[Depends(require_auth)])
async def api_create_serial_console(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        port = str(payload.get('port') or '').strip()
        if not payload.get('allow_duplicate'):
            existing = console_manager.find_serial_by_port(port)
            if existing:
                return {'ok': True, 'console': existing.to_summary(), 'reused': True}
        settings = store.load_hotplug_settings()
        log_dir = Path(payload.get('log_dir') or settings.get('log_dir') or store.default_serial_log_dir()).expanduser()
        sess = console_manager.create_serial(
            port=port,
            baud=int(payload.get('baud') or settings.get('default_baud', 9600)),
            label=str(payload.get('label') or ''),
            title=payload.get('title') or None,
            log_enabled=bool(payload.get('log', True)),
            log_dir=log_dir,
        )
        return {'ok': True, 'console': sess.to_summary(), 'reused': False}
    except (ValueError, OSError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.patch('/api/consoles/{cid}', dependencies=[Depends(require_auth)])
async def api_rename_console(cid: str, request: Request) -> dict[str, Any]:
    sess = console_manager.get(cid)
    if not sess:
        raise HTTPException(status_code=404, detail='Console not found')
    payload = await request.json()
    title = str(payload.get('title') or '').strip()[:60]
    if title:
        sess.title = title
    return {'ok': True, 'console': sess.to_summary()}


@app.post('/api/consoles/{cid}/action', dependencies=[Depends(require_auth)])
async def api_console_action(cid: str, request: Request) -> dict[str, Any]:
    sess = console_manager.get(cid)
    if not sess:
        raise HTTPException(status_code=404, detail='Console not found')
    payload = await request.json()
    action = str(payload.get('action') or '')
    try:
        if action == 'toggle_log':
            enabled = payload.get('enabled')
            sess.toggle_log(enabled if enabled is not None else None)
        elif action == 'set_baud' and hasattr(sess, 'set_baud'):
            sess.set_baud(int(payload.get('baud') or 9600))
        elif action == 'send_break' and hasattr(sess, 'send_break'):
            sess.send_break()
        elif action == 'write':
            sess.write(str(payload.get('data') or ''))
        elif action == 'export':
            return {'ok': True, 'text': sess.export_buffer(), 'console': sess.to_summary()}
        else:
            raise HTTPException(status_code=400, detail=f'Unsupported action: {action}')
        return {'ok': True, 'console': sess.to_summary()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete('/api/consoles/{cid}', dependencies=[Depends(require_auth)])
async def api_delete_console(cid: str) -> dict[str, Any]:
    ok = console_manager.delete(cid)
    return {'ok': ok}


# Shared Encrypted SSH Bookmark Manager ---------------------------------------

@app.get('/api/bookmarks', dependencies=[Depends(require_auth)])
async def api_list_bookmarks() -> dict[str, Any]:
    return {
        'ok': True,
        'bookmarks': bookmarks.list_bookmarks(),
        'categories': bookmarks.list_categories(),
        'groups': bookmarks.list_groups(),
    }


@app.get('/api/ssh-groups', dependencies=[Depends(require_auth)])
async def api_list_ssh_groups() -> dict[str, Any]:
    return {
        'ok': True,
        'groups': bookmarks.list_groups(),
        'bookmarks': bookmarks.list_bookmarks(),
    }


@app.post('/api/ssh-groups', dependencies=[Depends(require_auth)])
async def api_create_ssh_group(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        groups = bookmarks.create_group(str(payload.get('name') or ''))
        return {'ok': True, 'groups': groups, 'bookmarks': bookmarks.list_bookmarks()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.put('/api/ssh-groups', dependencies=[Depends(require_auth)])
async def api_rename_ssh_group(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        groups = bookmarks.rename_group(str(payload.get('old_name') or ''), str(payload.get('new_name') or ''))
        return {'ok': True, 'groups': groups, 'bookmarks': bookmarks.list_bookmarks()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete('/api/ssh-groups/{name}', dependencies=[Depends(require_auth)])
async def api_delete_ssh_group(name: str, delete_devices: bool = Query(default=False)) -> dict[str, Any]:
    try:
        groups = bookmarks.delete_group(name, delete_devices=delete_devices)
        return {'ok': True, 'groups': groups, 'bookmarks': bookmarks.list_bookmarks()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post('/api/bookmarks/bulk', dependencies=[Depends(require_auth)])
async def api_bulk_bookmarks(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        saved = bookmarks.save_bulk_bookmarks(payload)
        return {
            'ok': True,
            'added': len(saved),
            'groups': bookmarks.list_groups(),
            'bookmarks': bookmarks.list_bookmarks(),
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.patch('/api/bookmarks/{bid}/group', dependencies=[Depends(require_auth)])
async def api_move_bookmark_group(bid: str, request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        moved = bookmarks.move_bookmark_to_group(bid, str(payload.get('category') or ''))
        if not moved:
            raise HTTPException(status_code=404, detail='Bookmark not found')
        return {
            'ok': True,
            'bookmark': moved,
            'groups': bookmarks.list_groups(),
            'bookmarks': bookmarks.list_bookmarks(),
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post('/api/bookmarks', dependencies=[Depends(require_auth)])
async def api_create_bookmark(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        saved = bookmarks.save_bookmark(payload)
        return {
            'ok': True,
            'bookmark': saved,
            'bookmarks': bookmarks.list_bookmarks(),
            'categories': bookmarks.list_categories(),
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.put('/api/bookmarks/{bid}', dependencies=[Depends(require_auth)])
async def api_update_bookmark(bid: str, request: Request) -> dict[str, Any]:
    payload = await request.json()
    payload['id'] = bid
    try:
        saved = bookmarks.save_bookmark(payload)
        return {
            'ok': True,
            'bookmark': saved,
            'bookmarks': bookmarks.list_bookmarks(),
            'categories': bookmarks.list_categories(),
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete('/api/bookmarks/{bid}', dependencies=[Depends(require_auth)])
async def api_delete_bookmark(bid: str) -> dict[str, Any]:
    ok = bookmarks.delete_bookmark(bid)
    if not ok:
        raise HTTPException(status_code=404, detail='Bookmark not found')
    return {
        'ok': True,
        'bookmarks': bookmarks.list_bookmarks(),
        'categories': bookmarks.list_categories(),
    }


@app.post('/api/bookmarks/{bid}/connect', dependencies=[Depends(require_auth)])
async def api_connect_bookmark(bid: str, request: Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    bm = bookmarks.get_bookmark_with_secret(bid)
    if not bm:
        raise HTTPException(status_code=404, detail='Bookmark not found')
    secret = bm.pop('password', '') or None
    try:
        sess = console_manager.create_ssh(
            host=bm['host'],
            user=bm['username'],
            port=int(bm['port'] or 22),
            title=bm['name'],
            log_enabled=bool(payload.get('log', False)),
            cols=int(payload.get('cols') or 120),
            rows=int(payload.get('rows') or 34),
            auto_password=secret,
        )
        return {'ok': True, 'console': sess.to_summary(), 'bookmark': bm}
    except (ValueError, OSError) as error:
        raise HTTPException(status_code=400, detail=str(error))
    finally:
        secret = None


@app.post('/api/bookmarks/load-to-vault', dependencies=[Depends(require_auth)])
async def api_bookmarks_load_to_vault(request: Request) -> dict[str, Any]:
    """Load selected bookmarks (or a whole Category/Subcategory) into runtime CredentialVault."""
    payload = await request.json()
    ids = set(payload.get('ids') or [])
    cat_filter = str(payload.get('category') or '').strip()
    sub_filter = str(payload.get('subcategory') or '').strip()

    all_bms = bookmarks.list_bookmarks()
    selected = []
    for item in all_bms:
        if ids:
            if item['id'] in ids:
                selected.append(item)
        elif cat_filter:
            if item['category'] == cat_filter and (not sub_filter or sub_filter == 'All' or item['subcategory'] == sub_filter):
                selected.append(item)

    if not selected:
        raise HTTPException(status_code=400, detail='No matching bookmarks selected.')

    jobs: list[dict[str, Any]] = []
    loaded_creds = 0
    for pub in selected:
        full = bookmarks.get_bookmark_with_secret(pub['id'])
        if not full:
            continue
        pw = full.pop('password', '')
        cred_group = f"bm:{full['name'][:24]} ({full['host']})"
        has_cred = False
        if full['username'] and pw:
            vault.set(cred_group, full['username'], pw)
            has_cred = True
            loaded_creds += 1
        jobs.append({
            'id': f"bm-{full['id']}",
            'name': full['name'],
            'host': full['host'],
            'port': int(full['port'] or 22),
            'platform': full['platform'] if full['platform'] in PRESETS else 'huawei',
            'username': full['username'],
            'credential_group': cred_group if has_cred else 'default',
            'category': full['category'],
            'subcategory': full['subcategory'],
            'has_password': has_cred,
        })
        pw = ''

    return {
        'ok': True,
        'jobs': jobs,
        'loaded_credentials': loaded_creds,
        'vault': vault.list_public(),
    }


@app.websocket('/ws/console/{cid}')
async def ws_console(websocket: WebSocket, cid: str) -> None:
    tok = websocket.cookies.get(TOKEN_COOKIE) or websocket.query_params.get('token')
    if not _check_token(tok):
        await websocket.close(code=4401)
        return
    sess = console_manager.get(cid)
    if not sess:
        await websocket.close(code=4404)
        return
    await websocket.accept()
    snapshot, queue = sess.attach_client()

    async def _send() -> None:
        if snapshot:
            await websocket.send_text(json.dumps({'type': 'output', 'data': snapshot}))
        while True:
            chunk = await queue.get()
            if chunk is None:
                await websocket.send_text(json.dumps({'type': 'exit', 'code': sess.exit_code()}))
                break
            await websocket.send_text(json.dumps({'type': 'output', 'data': chunk}))

    async def _recv() -> None:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            mtype = msg.get('type')
            if mtype == 'input':
                sess.write(msg.get('data') or '')
            elif mtype == 'resize':
                sess.resize(int(msg.get('cols') or 120), int(msg.get('rows') or 34))

    sender = asyncio.create_task(_send())
    receiver = asyncio.create_task(_recv())
    try:
        done, pending = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        for t in done:
            exc = t.exception()
            if exc and not isinstance(exc, WebSocketDisconnect):
                raise exc
    except WebSocketDisconnect:
        pass
    finally:
        sess.detach_client(queue)


# History, Diff, ZIP & File Browser -------------------------------------------

@app.get('/api/history', dependencies=[Depends(require_auth)])
async def api_history() -> dict[str, Any]:
    runs: list[dict[str, Any]] = []
    sources = [
        ('ssh', n.RUNS),
        ('serial', n.ROOT / 'logs' / 'serial' / 'collections'),
        ('serial', n.ROOT / 'logs' / 'serial-batches'),
    ]
    seen_dirs: set[str] = set()
    for kind, base in sources:
        for summary_path in discover_summaries(base):
            rdir = str(summary_path.parent)
            if rdir in seen_dirs:
                continue
            seen_dirs.add(rdir)
            try:
                data = n.read_summary(summary_path)
                results = data.get('results') or []
                total = len(data.get('devices') or data.get('jobs') or results)
                ok = sum(1 for r in results if r.get('status') == 'ok')
                hostnames = [r.get('detected_hostname') for r in results if r.get('detected_hostname')]
                has_configs = (summary_path.parent / 'configs').is_dir() and any((summary_path.parent / 'configs').iterdir())
                runs.append({
                    'kind': data.get('transport') or kind,
                    'path': rdir,
                    'name': summary_path.parent.name,
                    'date': summary_path.parent.parent.name if summary_path.parent.parent != base else data.get('started', '')[:10],
                    'run_name': data.get('run_name') or data.get('preset') or summary_path.parent.name,
                    'status': data.get('status', 'unknown'),
                    'started': data.get('started', ''),
                    'finished': data.get('finished', ''),
                    'ok': ok,
                    'total': total,
                    'has_configs': has_configs,
                    'hostnames': hostnames[:8],
                    'mtime': summary_path.stat().st_mtime,
                })
            except (OSError, ValueError, KeyError):
                continue
    runs.sort(key=lambda r: r['mtime'], reverse=True)

    # Also list raw interactive serial / SSH session logs
    session_logs: list[dict[str, Any]] = []
    for log_kind, folder in [
        ('serial-session', n.ROOT / 'logs' / 'serial' / 'sessions'),
        ('serial-session', n.ROOT / 'logs' / 'serial' / 'auto'),
        ('serial-session', n.ROOT / 'logs' / 'serial'),
        ('serial-session', Path.home() / 'serial-logs'),
        ('ssh-session', n.ROOT / 'logs' / 'ssh-sessions'),
    ]:
        if not folder.exists():
            continue
        patterns = ('*.log', '*/*.log')
        seen_files: set[Path] = set()
        for pat in patterns:
            for lf in folder.glob(pat):
                try:
                    resolved = lf.resolve()
                    if resolved in seen_files or not lf.is_file():
                        continue
                    # Avoid double-counting files inside collections/
                    if 'collections' in lf.parts:
                        continue
                    seen_files.add(resolved)
                    st = lf.stat()
                    session_logs.append({
                        'kind': log_kind,
                        'name': lf.name,
                        'path': str(resolved),
                        'size': st.st_size,
                        'mtime': st.st_mtime,
                        'folder': lf.parent.name,
                    })
                except OSError:
                    continue
    # Deduplicate by resolved path
    dedup_logs = {x['path']: x for x in session_logs}
    sorted_logs = sorted(dedup_logs.values(), key=lambda x: x['mtime'], reverse=True)[:150]
    return {'ok': True, 'runs': runs[:150], 'session_logs': sorted_logs}


def _build_tree(folder: Path, max_depth: int = 3, depth: int = 0) -> list[dict[str, Any]]:
    if depth >= max_depth or not folder.is_dir():
        return []
    items = []
    try:
        entries = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError:
        return []
    for entry in entries:
        if entry.is_dir():
            items.append({
                'name': entry.name,
                'path': str(entry),
                'type': 'dir',
                'children': _build_tree(entry, max_depth, depth + 1),
            })
        elif entry.is_file():
            try:
                size = entry.stat().st_size
            except OSError:
                size = 0
            items.append({
                'name': entry.name,
                'path': str(entry),
                'type': 'file',
                'size': size,
            })
    return items


@app.get('/api/history/tree', dependencies=[Depends(require_auth)])
async def api_history_tree(path: str = Query(...)) -> dict[str, Any]:
    target = _resolve_safe_log_path(path)
    summary = None
    summary_file = target / 'summary.json'
    if summary_file.is_file():
        try:
            summary = n.read_summary(summary_file)
        except (OSError, ValueError):
            summary = None
    return {'ok': True, 'path': str(target), 'tree': _build_tree(target), 'summary': summary}


@app.get('/api/history/file', dependencies=[Depends(require_auth)])
async def api_history_file(path: str = Query(...)) -> dict[str, Any]:
    target = _resolve_safe_log_path(path)
    if not target.is_file():
        raise HTTPException(status_code=400, detail='Not a file')
    limit = 512 * 1024
    with target.open('rb') as stream:
        raw = stream.read(limit + 1)
    truncated = len(raw) > limit
    return {
        'ok': True,
        'path': str(target),
        'name': target.name,
        'size': target.stat().st_size,
        'truncated': truncated,
        'content': raw[:limit].decode('utf-8', errors='replace'),
    }


@app.post('/api/history/diff', dependencies=[Depends(require_auth)])
async def api_history_diff(request: Request) -> dict[str, Any]:
    payload = await request.json()
    older = _resolve_safe_log_path(str(payload.get('older') or ''))
    newer = _resolve_safe_log_path(str(payload.get('newer') or ''))
    try:
        if older.is_file() and newer.is_file():
            import difflib
            diff = ''.join(difflib.unified_diff(
                older.read_text(encoding='utf-8', errors='replace').splitlines(True),
                newer.read_text(encoding='utf-8', errors='replace').splitlines(True),
                fromfile=older.name,
                tofile=newer.name,
            )) or 'No differences found.'
        else:
            diff = n.compare_runs(older, newer)
        return {'ok': True, 'diff': diff}
    except (ValueError, KeyError, OSError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.get('/api/history/zip', dependencies=[Depends(require_auth)])
async def api_history_zip(path: str = Query(...), configs_only: bool = Query(default=False)) -> StreamingResponse:
    target = _resolve_safe_log_path(path)
    source = (target / 'configs') if (configs_only and (target / 'configs').is_dir()) else target
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for file in sorted(source.rglob('*')):
            if file.is_file():
                zf.write(file, arcname=str(file.relative_to(source)))
    buf.seek(0)
    suffix = '_configs' if configs_only else ''
    zip_name = f'{target.name}{suffix}_{file_timestamp()}.zip'
    return StreamingResponse(
        buf,
        media_type='application/zip',
        headers={'Content-Disposition': f'attachment; filename="{zip_name}"'},
    )


@app.post('/api/history/open', dependencies=[Depends(require_auth)])
async def api_history_open(request: Request) -> dict[str, Any]:
    payload = await request.json()
    raw = str(payload.get('path') or '')
    if raw == '__DATA_ROOT__':
        target = n.ROOT
    elif raw == '__LOGS_ROOT__':
        target = n.ROOT / 'logs'
        target.mkdir(parents=True, exist_ok=True)
    else:
        target = _resolve_safe_log_path(raw)
    opener = target if target.is_dir() else target.parent
    if shutil.which('xdg-open'):
        subprocess.Popen(['xdg-open', str(opener)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {'ok': True, 'opened': str(opener)}
    return {'ok': False, 'detail': 'xdg-open not available', 'opened': str(opener)}


# Doctor & Hotplug Control ----------------------------------------------------

@app.get('/api/doctor', dependencies=[Depends(require_auth)])
async def api_doctor() -> dict[str, Any]:
    groups = []
    try:
        out = subprocess.run(['id', '-nG'], capture_output=True, text=True, timeout=3)
        groups = out.stdout.split()
    except (OSError, subprocess.SubprocessError):
        pass
    import netmiko
    return {
        'ok': True,
        'data_root': str(n.ROOT),
        'python': sys.executable,
        'netmiko': getattr(netmiko, '__version__', 'installed'),
        'ssh': shutil.which('ssh') or '',
        'picocom': shutil.which('picocom') or '',
        'wezterm': shutil.which('wezterm') or '',
        'wmctrl': shutil.which('wmctrl') or '',
        'dialout': 'dialout' in groups,
        'groups': groups,
        'hotplug_supported': hotplug.service_supported(),
        'hotplug_active': hotplug.service_active(),
        'hotplug_settings': store.load_hotplug_settings(),
        'inventories_count': len(list(n.GROUPS.glob('*.csv'))) if n.GROUPS.exists() else 0,
        'usb_ports_count': len(n.detected_ports()),
    }


@app.get('/api/hotplug/settings', dependencies=[Depends(require_auth)])
async def api_get_hotplug_settings() -> dict[str, Any]:
    return {
        'ok': True,
        'settings': store.load_hotplug_settings(),
        'active': hotplug.service_active(),
        'supported': hotplug.service_supported(),
    }


@app.put('/api/hotplug/settings', dependencies=[Depends(require_auth)])
async def api_put_hotplug_settings(request: Request) -> dict[str, Any]:
    payload = await request.json()
    try:
        settings = store.save_hotplug_settings(payload)
        return {'ok': True, 'settings': settings}
    except (ValueError, TypeError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post('/api/hotplug/service', dependencies=[Depends(require_auth)])
async def api_hotplug_service(request: Request) -> dict[str, Any]:
    payload = await request.json()
    action = str(payload.get('action') or '')
    if action == 'enable':
        ok, msg = hotplug.set_service(True)
    elif action == 'disable':
        ok, msg = hotplug.set_service(False)
    elif action == 'restart':
        try:
            r = subprocess.run(['systemctl', '--user', 'restart', hotplug.SERVICE], capture_output=True, text=True, timeout=10)
            ok = r.returncode == 0
            msg = 'Hotplug service restarted.' if ok else (r.stderr or r.stdout).strip()
        except (OSError, subprocess.SubprocessError) as error:
            ok, msg = False, str(error)
    else:
        raise HTTPException(status_code=400, detail='Action must be enable, disable, or restart.')
    return {'ok': ok, 'message': msg, 'active': hotplug.service_active()}


def main() -> None:
    os.umask(0o077)
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    uvicorn.run(
        app,
        host=HOST,
        port=PORT,
        log_level='info' if os.environ.get('NETDESK_WEB_DEBUG') else 'warning',
        ws='websockets',
    )


if __name__ == '__main__':
    main()

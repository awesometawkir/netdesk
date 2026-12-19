"""Shared encrypted customer/device SSH bookmark vault for NetDesk & Aether Terminal.

Stores bookmarks in ${XDG_CONFIG_HOME:-$HOME/.config}/netops-suite/bookmarks.json (mode 0600)
with passwords encrypted via Fernet using a machine-local key at .vault.key (mode 0600).
Optionally syncs to PostgreSQL schema `netops_suite.bookmarks` when shared DB config is enabled.

Security invariants:
- Plaintext passwords are NEVER written to JSON, PostgreSQL, logs, or returned by list/get APIs.
- Public bookmark dicts expose `has_password: bool` only.
- `get_bookmark_with_secret(bid)` is strictly for in-memory PTY auto-login or CredentialVault load.
"""
from __future__ import annotations

import ipaddress
import json
import os
import pwd
import re
import time
import uuid
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

HOST_RE = re.compile(r'^[A-Za-z0-9._:@-]+$')
USER_RE = re.compile(r'^[A-Za-z0-9._-]+$')

SUPPORTED_PLATFORMS = (
    'huawei',
    'cisco_ios',
    'cisco_nxos',
    'cisco_asa',
    'juniper',
    'fortinet',
    'mikrotik',
    'linux',
    'generic',
)

SCHEMA_DDL = """
CREATE SCHEMA IF NOT EXISTS netops_suite;
CREATE TABLE IF NOT EXISTS netops_suite.bookmarks (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General',
    subcategory TEXT NOT NULL DEFAULT 'Default',
    host TEXT NOT NULL,
    port INTEGER NOT NULL DEFAULT 22,
    platform TEXT NOT NULL DEFAULT 'huawei',
    username TEXT NOT NULL DEFAULT '',
    password_enc TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _resolve_user_home() -> Path:
    sudo_user = os.environ.get('SUDO_USER')
    if sudo_user and sudo_user != 'root':
        try:
            return Path(pwd.getpwnam(sudo_user).pw_dir)
        except KeyError:
            pass
    return Path.home()


def _default_suite_dir() -> Path:
    xdg = os.environ.get('XDG_CONFIG_HOME')
    base = Path(xdg) if xdg else (_resolve_user_home() / '.config')
    return base / 'netops-suite'


SUITE_DIR = _default_suite_dir()
BOOKMARKS_PATH = SUITE_DIR / 'bookmarks.json'
KEY_PATH = SUITE_DIR / '.vault.key'
DB_CONFIG_PATH = SUITE_DIR / 'db.json'


def _stamp() -> str:
    return time.strftime('%Y-%m-%d %H:%M:%S')


def _atomic_write_private(path: Path, raw_bytes: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(f'.{path.name}.{uuid.uuid4().hex}.tmp')
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw_bytes)
        os.chmod(tmp, 0o600)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _get_or_create_fernet(key_path: Path | None = None) -> Fernet:
    kp = Path(key_path or KEY_PATH)
    if kp.is_file():
        key = kp.read_bytes().strip()
        try:
            os.chmod(kp, 0o600)
        except OSError:
            pass
        return Fernet(key)
    key = Fernet.generate_key()
    _atomic_write_private(kp, key + b'\n')
    return Fernet(key)


def _encrypt_secret(secret: str, key_path: Path | None = None) -> str:
    if not secret:
        return ''
    return _get_or_create_fernet(key_path).encrypt(secret.encode('utf-8')).decode('ascii')


def _decrypt_secret(token: str, key_path: Path | None = None) -> str:
    if not token:
        return ''
    kp = Path(key_path or KEY_PATH)
    if not kp.is_file():
        return ''
    try:
        return _get_or_create_fernet(kp).decrypt(token.encode('ascii')).decode('utf-8')
    except (InvalidToken, ValueError, OSError):
        return ''


def validate_ssh_target(host: str, username: str = '', port: int = 22) -> tuple[str, str, int]:
    host = str(host or '').strip()
    if not host or host.startswith('-') or any(c.isspace() for c in host):
        raise ValueError('Enter a valid IP address or SSH hostname.')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if not HOST_RE.fullmatch(host):
            raise ValueError('Hostname contains invalid characters.')
    username = str(username or '').strip()
    if username and (username.startswith('-') or any(c.isspace() for c in username) or not USER_RE.fullmatch(username)):
        raise ValueError('Enter a valid SSH username.')
    try:
        port_num = int(port if port not in ('', None) else 22)
    except (TypeError, ValueError):
        raise ValueError('SSH port must be between 1 and 65535.')
    if not 1 <= port_num <= 65535:
        raise ValueError('SSH port must be between 1 and 65535.')
    return host, username, port_num


def _sanitize(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        'id': str(entry.get('id') or ''),
        'name': str(entry.get('name') or ''),
        'category': str(entry.get('category') or 'General'),
        'subcategory': str(entry.get('subcategory') or 'Default'),
        'host': str(entry.get('host') or ''),
        'port': int(entry.get('port') or 22),
        'platform': str(entry.get('platform') or 'huawei'),
        'username': str(entry.get('username') or ''),
        'has_password': bool(entry.get('password_enc')),
        'notes': str(entry.get('notes') or ''),
        'created_at': str(entry.get('created_at') or ''),
        'updated_at': str(entry.get('updated_at') or ''),
    }


def _load_db_config(db_cfg_path: Path | None = None) -> dict[str, Any]:
    env_dsn = os.environ.get('NETOPS_DB_URL') or os.environ.get('NETDESK_DB_URL') or os.environ.get('AETHER_DB_URL')
    if env_dsn:
        return {'enabled': True, 'dsn': env_dsn}
    cfg = Path(db_cfg_path or DB_CONFIG_PATH)
    if not cfg.is_file():
        return {'enabled': False, 'dsn': ''}
    try:
        raw = json.loads(cfg.read_text(encoding='utf-8'))
        if isinstance(raw, dict):
            return {'enabled': bool(raw.get('enabled', False)), 'dsn': str(raw.get('dsn') or '').strip()}
    except (OSError, ValueError):
        pass
    return {'enabled': False, 'dsn': ''}


def _connect_db(db_cfg_path: Path | None = None):
    cfg = _load_db_config(db_cfg_path)
    if not cfg['enabled'] or not cfg['dsn']:
        return None
    mod = None
    for name in ('psycopg', 'psycopg2'):
        try:
            mod = __import__(name)
            break
        except ImportError:
            continue
    if mod is None:
        return None
    try:
        return mod.connect(cfg['dsn'], connect_timeout=3)
    except Exception:
        return None


def _read_raw_json(store_path: Path) -> list[dict[str, Any]]:
    if not store_path.is_file():
        return []
    try:
        data = json.loads(store_path.read_text(encoding='utf-8'))
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
    except (OSError, ValueError):
        pass
    return []


def _write_raw_json(store_path: Path, items: list[dict[str, Any]]) -> None:
    payload = (json.dumps(items, indent=2) + '\n').encode('utf-8')
    _atomic_write_private(store_path, payload)


def _sync_read_db(db_cfg_path: Path | None = None) -> list[dict[str, Any]] | None:
    conn = _connect_db(db_cfg_path)
    if conn is None:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA_DDL)
                cur.execute(
                    """
                    SELECT id, name, category, subcategory, host, port, platform,
                           username, password_enc, notes, created_at, updated_at
                    FROM netops_suite.bookmarks
                    ORDER BY lower(category), lower(subcategory), lower(name)
                    """
                )
                rows = cur.fetchall()
        cols = ('id', 'name', 'category', 'subcategory', 'host', 'port', 'platform',
                'username', 'password_enc', 'notes', 'created_at', 'updated_at')
        return [dict(zip(cols, row)) for row in rows]
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _sync_upsert_db(record: dict[str, Any], db_cfg_path: Path | None = None) -> None:
    conn = _connect_db(db_cfg_path)
    if conn is None:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA_DDL)
                cur.execute(
                    """
                    INSERT INTO netops_suite.bookmarks
                        (id, name, category, subcategory, host, port, platform,
                         username, password_enc, notes, created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        name = EXCLUDED.name,
                        category = EXCLUDED.category,
                        subcategory = EXCLUDED.subcategory,
                        host = EXCLUDED.host,
                        port = EXCLUDED.port,
                        platform = EXCLUDED.platform,
                        username = EXCLUDED.username,
                        password_enc = EXCLUDED.password_enc,
                        notes = EXCLUDED.notes,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (
                        record['id'], record['name'], record['category'], record['subcategory'],
                        record['host'], record['port'], record['platform'], record['username'],
                        record['password_enc'], record['notes'], record['created_at'], record['updated_at'],
                    ),
                )
    except Exception:
        pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _sync_delete_db(bid: str, db_cfg_path: Path | None = None) -> None:
    conn = _connect_db(db_cfg_path)
    if conn is None:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA_DDL)
                cur.execute('DELETE FROM netops_suite.bookmarks WHERE id = %s', (bid,))
    except Exception:
        pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _load_all_raw(store_path: Path | None = None, db_cfg_path: Path | None = None) -> list[dict[str, Any]]:
    sp = Path(store_path or BOOKMARKS_PATH)
    items = _read_raw_json(sp) if store_path is not None else (_sync_read_db(db_cfg_path) if _load_db_config(db_cfg_path)['enabled'] else None)
    if items is None:
        items = _read_raw_json(sp)
    items.sort(key=lambda x: (str(x.get('category', '')).lower(), str(x.get('subcategory', '')).lower(), str(x.get('name', '')).lower()))
    return items


def list_bookmarks(store_path: Path | None = None, db_cfg_path: Path | None = None) -> list[dict[str, Any]]:
    return [_sanitize(item) for item in _load_all_raw(store_path, db_cfg_path)]


def list_categories(store_path: Path | None = None, db_cfg_path: Path | None = None) -> list[dict[str, Any]]:
    buckets: dict[str, set[str]] = {}
    for bm in _load_all_raw(store_path, db_cfg_path):
        cat = str(bm.get('category') or 'General')
        sub = str(bm.get('subcategory') or 'Default')
        buckets.setdefault(cat, set()).add(sub)
    return [{'category': cat, 'subcategories': sorted(subs)} for cat, subs in sorted(buckets.items(), key=lambda kv: kv[0].lower())]


def save_bookmark(
    payload: dict[str, Any],
    store_path: Path | None = None,
    key_path: Path | None = None,
    db_cfg_path: Path | None = None,
) -> dict[str, Any]:
    sp = Path(store_path or BOOKMARKS_PATH)
    name = str(payload.get('name') or '').strip()[:80]
    if not name:
        raise ValueError('Device name is required.')
    host, username, port = validate_ssh_target(
        payload.get('host', ''),
        payload.get('username', ''),
        payload.get('port', 22),
    )
    category = str(payload.get('category') or 'General').strip()[:48] or 'General'
    subcategory = str(payload.get('subcategory') or 'Default').strip()[:48] or 'Default'
    platform = str(payload.get('platform') or 'huawei').strip().lower()
    if platform not in SUPPORTED_PLATFORMS:
        platform = 'generic'
    notes = str(payload.get('notes') or '').strip()[:240]

    bid = str(payload.get('id') or '').strip()
    items = _read_raw_json(sp)
    if not items and store_path is None:
        db_items = _sync_read_db(db_cfg_path)
        if db_items:
            items = db_items

    existing = next((x for x in items if x.get('id') == bid), None) if bid else None
    now = _stamp()
    password_raw = payload.get('password')
    clear_pw = bool(payload.get('clear_password', False))

    if clear_pw:
        password_enc = ''
    elif password_raw not in (None, ''):
        password_enc = _encrypt_secret(str(password_raw), key_path=key_path)
    elif existing is not None:
        password_enc = str(existing.get('password_enc') or '')
    else:
        password_enc = ''

    record = {
        'id': existing['id'] if existing else (bid or uuid.uuid4().hex[:12]),
        'name': name,
        'category': category,
        'subcategory': subcategory,
        'host': host,
        'port': port,
        'platform': platform,
        'username': username,
        'password_enc': password_enc,
        'notes': notes,
        'created_at': str(existing.get('created_at') or now) if existing else now,
        'updated_at': now,
    }

    updated = [x for x in items if x.get('id') != record['id']]
    updated.append(record)
    updated.sort(key=lambda x: (x['category'].lower(), x['subcategory'].lower(), x['name'].lower()))
    _write_raw_json(sp, updated)
    if store_path is None:
        _sync_upsert_db(record, db_cfg_path=db_cfg_path)
    return _sanitize(record)


def delete_bookmark(
    bid: str,
    store_path: Path | None = None,
    db_cfg_path: Path | None = None,
) -> bool:
    sp = Path(store_path or BOOKMARKS_PATH)
    items = _read_raw_json(sp)
    if not items and store_path is None:
        db_items = _sync_read_db(db_cfg_path)
        if db_items:
            items = db_items
    kept = [x for x in items if x.get('id') != bid]
    if len(kept) == len(items):
        return False
    _write_raw_json(sp, kept)
    if store_path is None:
        _sync_delete_db(bid, db_cfg_path=db_cfg_path)
    return True


def get_bookmark_with_secret(
    bid: str,
    store_path: Path | None = None,
    key_path: Path | None = None,
    db_cfg_path: Path | None = None,
) -> dict[str, Any] | None:
    """Internal-only lookup that decrypts password strictly in memory."""
    for item in _load_all_raw(store_path=store_path, db_cfg_path=db_cfg_path):
        if item.get('id') == bid:
            out = _sanitize(item)
            out['password'] = _decrypt_secret(str(item.get('password_enc') or ''), key_path=key_path)
            return out
    return None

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
GROUPS_PATH = SUITE_DIR / 'groups.json'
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


# Named SSH Groups & Bulk IP/Password Management ------------------------------

def _read_groups_json(groups_path: Path) -> list[str]:
    if not groups_path.is_file():
        return []
    try:
        raw = json.loads(groups_path.read_text(encoding='utf-8'))
        if isinstance(raw, list):
            return [str(x).strip() for x in raw if str(x).strip()]
    except (OSError, ValueError):
        pass
    return []


def _write_groups_json(groups_path: Path, names: list[str]) -> None:
    dedup: dict[str, str] = {}
    for n in names:
        clean = str(n or '').strip()[:48]
        if clean and clean.lower() not in dedup:
            dedup[clean.lower()] = clean
    ordered = sorted(dedup.values(), key=lambda s: s.lower())
    _atomic_write_private(groups_path, (json.dumps(ordered, indent=2) + '\n').encode('utf-8'))


def list_groups(
    groups_path: Path | None = None,
    store_path: Path | None = None,
    db_cfg_path: Path | None = None,
) -> list[str]:
    gp = Path(groups_path or GROUPS_PATH)
    dedup: dict[str, str] = {}
    for name in _read_groups_json(gp):
        dedup[name.lower()] = name
    for item in _load_all_raw(store_path=store_path, db_cfg_path=db_cfg_path):
        cat = str(item.get('category') or 'General').strip()
        if cat and cat.lower() not in dedup:
            dedup[cat.lower()] = cat
    return sorted(dedup.values(), key=lambda s: s.lower())


def create_group(
    name: str,
    groups_path: Path | None = None,
    store_path: Path | None = None,
) -> list[str]:
    clean = str(name or '').strip()[:48]
    if not clean:
        raise ValueError('Group name is required.')
    gp = Path(groups_path or GROUPS_PATH)
    names = _read_groups_json(gp)
    if all(n.lower() != clean.lower() for n in names):
        names.append(clean)
        _write_groups_json(gp, names)
    return list_groups(groups_path=gp, store_path=store_path)


def rename_group(
    old_name: str,
    new_name: str,
    groups_path: Path | None = None,
    store_path: Path | None = None,
    db_cfg_path: Path | None = None,
) -> list[str]:
    old_c = str(old_name or '').strip()
    new_c = str(new_name or '').strip()[:48]
    if not old_c or not new_c:
        raise ValueError('Both current and new group names are required.')
    gp = Path(groups_path or GROUPS_PATH)
    sp = Path(store_path or BOOKMARKS_PATH)
    names = [new_c if n.lower() == old_c.lower() else n for n in _read_groups_json(gp)]
    if all(n.lower() != new_c.lower() for n in names):
        names.append(new_c)
    _write_groups_json(gp, names)

    items = _read_raw_json(sp)
    changed = False
    for it in items:
        if str(it.get('category') or '').lower() == old_c.lower():
            it['category'] = new_c
            it['updated_at'] = _stamp()
            changed = True
            if store_path is None:
                _sync_upsert_db(it, db_cfg_path=db_cfg_path)
    if changed:
        _write_raw_json(sp, items)
    return list_groups(groups_path=gp, store_path=sp if store_path is not None else None)


def delete_group(
    name: str,
    delete_devices: bool = False,
    groups_path: Path | None = None,
    store_path: Path | None = None,
    db_cfg_path: Path | None = None,
) -> list[str]:
    target = str(name or '').strip()
    if not target:
        raise ValueError('Group name is required.')
    gp = Path(groups_path or GROUPS_PATH)
    sp = Path(store_path or BOOKMARKS_PATH)
    names = [n for n in _read_groups_json(gp) if n.lower() != target.lower()]
    _write_groups_json(gp, names)

    items = _read_raw_json(sp)
    if delete_devices:
        kept = []
        for it in items:
            if str(it.get('category') or '').lower() == target.lower():
                if store_path is None:
                    _sync_delete_db(str(it.get('id') or ''), db_cfg_path=db_cfg_path)
            else:
                kept.append(it)
        _write_raw_json(sp, kept)
    else:
        changed = False
        for it in items:
            if str(it.get('category') or '').lower() == target.lower():
                it['category'] = 'General'
                it['updated_at'] = _stamp()
                changed = True
                if store_path is None:
                    _sync_upsert_db(it, db_cfg_path=db_cfg_path)
        if changed:
            _write_raw_json(sp, items)
    return list_groups(groups_path=gp, store_path=sp if store_path is not None else None)


def move_bookmark_to_group(
    bid: str,
    group_name: str,
    store_path: Path | None = None,
    groups_path: Path | None = None,
    db_cfg_path: Path | None = None,
) -> dict[str, Any] | None:
    clean_grp = str(group_name or '').strip()[:48]
    if not clean_grp:
        raise ValueError('Target group name is required.')
    sp = Path(store_path or BOOKMARKS_PATH)
    items = _read_raw_json(sp)
    found = None
    for it in items:
        if it.get('id') == bid:
            it['category'] = clean_grp
            it['updated_at'] = _stamp()
            found = it
            break
    if found is None:
        return None
    _write_raw_json(sp, items)
    if store_path is None:
        _sync_upsert_db(found, db_cfg_path=db_cfg_path)
    create_group(clean_grp, groups_path=groups_path, store_path=store_path)
    return _sanitize(found)


def expand_ip_targets(text: str, max_count: int = 256) -> list[str]:
    """Expand comma/newline-separated IPs, last-octet ranges (10.0.0.1-5), CIDRs, or hostnames."""
    out: list[str] = []
    seen: set[str] = set()

    def _add(val: str) -> None:
        v = val.strip()
        if not v or v in seen:
            return
        if len(out) >= max_count:
            raise ValueError(f'Too many targets in one bulk add (max {max_count}).')
        seen.add(v)
        out.append(v)

    for raw_tok in re.split(r'[\s,;]+', str(text or '').strip()):
        tok = raw_tok.strip()
        if not tok:
            continue
        if '/' in tok:
            try:
                net = ipaddress.ip_network(tok, strict=False)
                if net.num_addresses > max_count + 2:
                    raise ValueError(f'CIDR {tok} expands to too many hosts (max {max_count}).')
                hosts = list(net.hosts()) or [net.network_address]
                for h in hosts:
                    _add(str(h))
                continue
            except ValueError as err:
                if 'max ' in str(err):
                    raise
        m = re.fullmatch(r'(\d{1,3}\.\d{1,3}\.\d{1,3}\.)(\d{1,3})-(\d{1,3})', tok)
        if m:
            prefix, a_s, b_s = m.group(1), int(m.group(2)), int(m.group(3))
            if not (0 <= a_s <= 255 and 0 <= b_s <= 255 and a_s <= b_s):
                raise ValueError(f'Invalid IP range: {tok}')
            for last in range(a_s, b_s + 1):
                _add(f'{prefix}{last}')
            continue
        host, _u, _p = validate_ssh_target(tok, '', 22)
        _add(host)
    return out


def save_bulk_bookmarks(
    payload: dict[str, Any],
    store_path: Path | None = None,
    key_path: Path | None = None,
    groups_path: Path | None = None,
    db_cfg_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Save either an IP set with a shared login OR per-device CSV lines (unique logins)."""
    category = str(payload.get('category') or 'General').strip()[:48] or 'General'
    subcategory = str(payload.get('subcategory') or 'Default').strip()[:48] or 'Default'
    platform = str(payload.get('platform') or 'huawei').strip().lower()
    if platform not in SUPPORTED_PLATFORMS:
        platform = 'generic'
    default_port = int(payload.get('port') or 22)
    notes = str(payload.get('notes') or '').strip()[:240]
    mode = str(payload.get('mode') or 'shared').strip().lower()

    create_group(category, groups_path=groups_path, store_path=store_path)
    saved: list[dict[str, Any]] = []

    if mode == 'lines':
        raw_lines = str(payload.get('lines') or '').splitlines()
        for ln in raw_lines:
            s = ln.strip()
            if not s or s.startswith('#'):
                continue
            parts = [p.strip() for p in s.split(',')]
            if len(parts) == 3:
                ip, user, pw = parts
                name, port = ip, default_port
            elif len(parts) == 4:
                name, ip, user, pw = parts
                port = default_port
            elif len(parts) >= 5:
                name, ip, port_s, user, pw = parts[:5]
                port = int(port_s or default_port)
            else:
                raise ValueError(f'Invalid line "{s}". Use: ip,user,pass OR name,ip,user,pass')
            saved.append(save_bookmark({
                'name': name or ip,
                'category': category,
                'subcategory': subcategory,
                'host': ip,
                'port': port,
                'platform': platform,
                'username': user,
                'password': pw,
                'notes': notes,
            }, store_path=store_path, key_path=key_path, db_cfg_path=db_cfg_path))
    else:
        targets = expand_ip_targets(str(payload.get('targets') or ''))
        if not targets:
            raise ValueError('Enter at least one IP address, range (10.0.0.1-5), or hostname.')
        user = str(payload.get('username') or '').strip()
        pw = str(payload.get('password') or '')
        name_prefix = str(payload.get('name_prefix') or '').strip()
        for ip in targets:
            dev_name = f'{name_prefix}-{ip}' if name_prefix else ip
            saved.append(save_bookmark({
                'name': dev_name[:80],
                'category': category,
                'subcategory': subcategory,
                'host': ip,
                'port': default_port,
                'platform': platform,
                'username': user,
                'password': pw,
                'notes': notes,
            }, store_path=store_path, key_path=key_path, db_cfg_path=db_cfg_path))
    if not saved:
        raise ValueError('No devices were added.')
    return saved

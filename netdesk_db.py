"""Optional shared PostgreSQL backend for NetDesk (schema: `netdesk`).

Reads shared configuration from ${XDG_CONFIG_HOME:-$HOME/.config}/netops-suite/db.json
or NETDESK_DB_URL / NETOPS_DB_URL env vars. Gracefully falls back to portable local
JSON storage whenever PostgreSQL is disabled, missing drivers, or unreachable.

NOTE: Credentials (device SSH/serial passwords) are NEVER stored in PostgreSQL.
"""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any

CONFIG_DIR = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'netops-suite'
DB_CONFIG_PATH = CONFIG_DIR / 'db.json'
SCHEMA_NAME = 'netdesk'

SCHEMA_DDL = """
CREATE SCHEMA IF NOT EXISTS netdesk;
CREATE SCHEMA IF NOT EXISTS aether_terminal;

CREATE TABLE IF NOT EXISTS netdesk.command_packs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    platform TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'Custom',
    subcategory TEXT NOT NULL DEFAULT 'General',
    scope TEXT NOT NULL DEFAULT 'both',
    description TEXT NOT NULL DEFAULT '',
    commands JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS netdesk.custom_dictionary (
    id TEXT PRIMARY KEY,
    alias TEXT NOT NULL,
    command TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT 'huawei',
    category TEXT NOT NULL DEFAULT 'Custom',
    subcategory TEXT NOT NULL DEFAULT 'General',
    description TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS netdesk.run_index (
    run_id TEXT PRIMARY KEY,
    transport TEXT NOT NULL,
    run_name TEXT NOT NULL,
    run_dir TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    total INT NOT NULL DEFAULT 0,
    ok_count INT NOT NULL DEFAULT 0,
    failed_count INT NOT NULL DEFAULT 0,
    hostnames JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE TABLE IF NOT EXISTS netdesk.settings (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


def _import_driver():
    """Lazy-import psycopg (v3) or psycopg2 so zero-DB installs never fail."""
    try:
        import psycopg  # type: ignore
        return ('psycopg', psycopg)
    except ImportError:
        pass
    try:
        import psycopg2  # type: ignore
        import psycopg2.extras  # type: ignore
        return ('psycopg2', psycopg2)
    except ImportError:
        return (None, None)


def load_db_config(path: Path = DB_CONFIG_PATH) -> dict[str, Any]:
    env_dsn = os.environ.get('NETDESK_DB_URL') or os.environ.get('NETOPS_DB_URL')
    if env_dsn:
        return {'enabled': True, 'dsn': env_dsn, 'schema': SCHEMA_NAME, 'source': 'env'}
    if not path.is_file():
        return {'enabled': False, 'dsn': '', 'schema': SCHEMA_NAME, 'source': 'default'}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            return {
                'enabled': bool(data.get('enabled', False)),
                'dsn': str(data.get('dsn') or '').strip(),
                'schema': SCHEMA_NAME,
                'source': str(path),
            }
    except (OSError, ValueError):
        pass
    return {'enabled': False, 'dsn': '', 'schema': SCHEMA_NAME, 'source': 'invalid'}


def save_db_config(enabled: bool, dsn: str, path: Path = DB_CONFIG_PATH) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = {'enabled': bool(enabled), 'dsn': str(dsn or '').strip()}
    tmp = path.with_name(f'.{path.name}.{uuid.uuid4().hex}.tmp')
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(payload, stream, indent=2)
            stream.write('\n')
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return db_status(path)


def _connect(dsn: str | None = None, path: Path = DB_CONFIG_PATH):
    cfg = load_db_config(path)
    target_dsn = dsn if dsn is not None else cfg['dsn']
    if not target_dsn:
        return (None, None, 'No PostgreSQL DSN configured')
    driver_name, mod = _import_driver()
    if not mod:
        return (None, None, 'Install psycopg[binary] to enable PostgreSQL')
    try:
        conn = mod.connect(target_dsn, connect_timeout=3)
        return (driver_name, conn, '')
    except Exception as error:
        return (None, None, str(error).splitlines()[0][:200])


def ensure_schema(dsn: str | None = None, path: Path = DB_CONFIG_PATH) -> tuple[bool, str]:
    driver_name, conn, err = _connect(dsn, path)
    if not conn:
        return False, err
    try:
        with conn:
            with conn.cursor() as cur:
                for stmt in SCHEMA_DDL.split(';'):
                    s = stmt.strip()
                    if s:
                        cur.execute(s)
        return True, 'Schemas ready (netdesk & aether_terminal).'
    except Exception as error:
        return False, str(error).splitlines()[0][:200]
    finally:
        try:
            conn.close()
        except Exception:
            pass


def db_status(path: Path = DB_CONFIG_PATH) -> dict[str, Any]:
    cfg = load_db_config(path)
    driver_name, _ = _import_driver()
    if not cfg['enabled']:
        return {
            'mode': 'local',
            'enabled': False,
            'connected': False,
            'driver': driver_name or '',
            'schema': SCHEMA_NAME,
            'config_path': str(path),
            'detail': 'Using portable local JSON storage.',
        }
    ok, msg = ensure_schema(cfg['dsn'], path)
    return {
        'mode': 'postgresql' if ok else 'local-fallback',
        'enabled': True,
        'connected': ok,
        'driver': driver_name or '',
        'schema': SCHEMA_NAME,
        'config_path': str(path),
        'detail': msg,
    }


def _active_conn(path: Path = DB_CONFIG_PATH):
    cfg = load_db_config(path)
    if not cfg['enabled'] or not cfg['dsn']:
        return (None, None)
    driver_name, conn, _ = _connect(cfg['dsn'], path)
    return (driver_name, conn) if conn else (None, None)


def list_packs_db() -> list[dict[str, Any]] | None:
    _, conn = _active_conn()
    if not conn:
        return None
    try:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT id, name, platform, category, subcategory, scope, description, commands '
                'FROM netdesk.command_packs ORDER BY name ASC'
            )
            rows = cur.fetchall()
        return [
            {
                'id': r[0], 'name': r[1], 'platform': r[2], 'category': r[3],
                'subcategory': r[4], 'scope': r[5], 'description': r[6],
                'commands': r[7] if isinstance(r[7], list) else json.loads(r[7] or '[]'),
                'builtin': False,
            }
            for r in rows
        ]
    except Exception:
        return None
    finally:
        conn.close()


def upsert_pack_db(record: dict[str, Any]) -> bool:
    _, conn = _active_conn()
    if not conn:
        return False
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    '''
                    INSERT INTO netdesk.command_packs
                        (id, name, platform, category, subcategory, scope, description, commands, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, NOW())
                    ON CONFLICT (id) DO UPDATE SET
                        name=EXCLUDED.name, platform=EXCLUDED.platform, category=EXCLUDED.category,
                        subcategory=EXCLUDED.subcategory, scope=EXCLUDED.scope,
                        description=EXCLUDED.description, commands=EXCLUDED.commands, updated_at=NOW()
                    ''',
                    (
                        record['id'], record['name'], record['platform'], record.get('category', 'Custom'),
                        record.get('subcategory', 'General'), record.get('scope', 'both'),
                        record.get('description', ''), json.dumps(record['commands']),
                    ),
                )
        return True
    except Exception:
        return False
    finally:
        conn.close()


def delete_pack_db(pack_id: str) -> bool:
    _, conn = _active_conn()
    if not conn:
        return False
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute('DELETE FROM netdesk.command_packs WHERE id = %s', (pack_id,))
        return True
    except Exception:
        return False
    finally:
        conn.close()


def list_dict_db() -> list[dict[str, Any]] | None:
    _, conn = _active_conn()
    if not conn:
        return None
    try:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT id, alias, command, platform, category, subcategory, description '
                'FROM netdesk.custom_dictionary ORDER BY category, subcategory, alias'
            )
            rows = cur.fetchall()
        return [
            {
                'id': r[0], 'alias': r[1], 'command': r[2], 'platform': r[3],
                'category': r[4], 'subcategory': r[5], 'description': r[6], 'builtin': False,
            }
            for r in rows
        ]
    except Exception:
        return None
    finally:
        conn.close()


def upsert_dict_db(entry: dict[str, Any]) -> bool:
    _, conn = _active_conn()
    if not conn:
        return False
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    '''
                    INSERT INTO netdesk.custom_dictionary
                        (id, alias, command, platform, category, subcategory, description, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                    ON CONFLICT (id) DO UPDATE SET
                        alias=EXCLUDED.alias, command=EXCLUDED.command, platform=EXCLUDED.platform,
                        category=EXCLUDED.category, subcategory=EXCLUDED.subcategory,
                        description=EXCLUDED.description, updated_at=NOW()
                    ''',
                    (
                        entry['id'], entry['alias'], entry['command'], entry.get('platform', 'huawei'),
                        entry.get('category', 'Custom'), entry.get('subcategory', 'General'),
                        entry.get('description', ''),
                    ),
                )
        return True
    except Exception:
        return False
    finally:
        conn.close()


def delete_dict_db(entry_id: str) -> bool:
    _, conn = _active_conn()
    if not conn:
        return False
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute('DELETE FROM netdesk.custom_dictionary WHERE id = %s', (entry_id,))
        return True
    except Exception:
        return False
    finally:
        conn.close()


def record_run_db(run_dict: dict[str, Any]) -> bool:
    """Save non-secret run metadata (never credentials) to netdesk.run_index."""
    _, conn = _active_conn()
    if not conn:
        return False
    try:
        results = run_dict.get('results') or {}
        hostnames = sorted({
            str(r.get('detected_hostname')) for r in results.values()
            if isinstance(r, dict) and r.get('detected_hostname')
        })
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    '''
                    INSERT INTO netdesk.run_index
                        (run_id, transport, run_name, run_dir, status, started_at, finished_at, total, ok_count, failed_count, hostnames)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (run_id) DO UPDATE SET
                        status=EXCLUDED.status, finished_at=EXCLUDED.finished_at,
                        ok_count=EXCLUDED.ok_count, failed_count=EXCLUDED.failed_count,
                        hostnames=EXCLUDED.hostnames
                    ''',
                    (
                        run_dict['id'], run_dict['kind'], run_dict.get('label', ''),
                        run_dict.get('run_dir', ''), run_dict.get('status', ''),
                        run_dict.get('started', ''), run_dict.get('finished') or '',
                        int(run_dict.get('total') or 0), int(run_dict.get('ok') or 0),
                        int(run_dict.get('failed') or 0), json.dumps(hostnames),
                    ),
                )
        return True
    except Exception:
        return False
    finally:
        conn.close()

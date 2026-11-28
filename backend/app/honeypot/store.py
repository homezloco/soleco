"""
SQLite capture store for honeypot events.

Each trap hit is appended to data/honeypot.db. Source IPs are stored as
a salted SHA-256 hash, never in the clear. Every write is wrapped so a
store failure can never break the request path (fail-safe: log and
continue).
"""

import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
from typing import Any, Dict, Optional

logger = logging.getLogger("app.honeypot.store")

# Separate database file from the API cache — honeypot captures are
# evidence, not cache, and shouldn't ride the cache schema.
DB_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
    "data",
    "honeypot.db",
)

_lock = threading.Lock()
_local = threading.local()

# Salt for IP hashing. An env-provided salt keeps hashes stable across
# restarts for correlation; without one we fall back to a per-process
# random salt (hashes still correlate within a run).
_SALT = os.getenv("HONEYPOT_IP_SALT") or hashlib.sha256(os.urandom(32)).hexdigest()

_MAX_BODY_SAMPLE = 4096
_MAX_META_CHARS = 4096


def _conn() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
        conn = sqlite3.connect(DB_FILE, timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS honeypot_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                ip_hash TEXT NOT NULL,
                method TEXT NOT NULL,
                path TEXT NOT NULL,
                surface TEXT NOT NULL,
                action TEXT NOT NULL,
                status INTEGER,
                session TEXT,
                username TEXT,
                body_sample TEXT,
                meta TEXT
            )"""
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_honeypot_events_ts ON honeypot_events(ts)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_honeypot_events_ip ON honeypot_events(ip_hash)"
        )
        conn.commit()
        _local.conn = conn
    return conn


def hash_ip(ip: str) -> str:
    """Salted, truncated SHA-256 of a source IP — correlation without raw IPs."""
    return hashlib.sha256(f"{_SALT}:{ip}".encode()).hexdigest()[:32]


def _clip(value: Any, limit: int) -> Optional[str]:
    if value is None:
        return None
    s = value if isinstance(value, str) else json.dumps(value, default=str)
    return s[:limit]


def record_event(
    *,
    ip: str,
    method: str,
    path: str,
    surface: str,
    action: str,
    status: int = 200,
    session: Optional[str] = None,
    username: Optional[str] = None,
    body: Any = None,
    meta: Any = None,
) -> None:
    """
    Append one honeypot event. Never raises — a broken trap store is
    worse than a lost event.
    """
    try:
        with _lock:
            conn = _conn()
            conn.execute(
                """INSERT INTO honeypot_events
                   (ts, ip_hash, method, path, surface, action, status,
                    session, username, body_sample, meta)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    time.time(),
                    hash_ip(ip or "unknown"),
                    (method or "")[:10],
                    (path or "")[:512],
                    surface,
                    action,
                    int(status),
                    session,
                    _clip(username, 256),
                    _clip(body, _MAX_BODY_SAMPLE),
                    _clip(meta, _MAX_META_CHARS),
                ),
            )
            conn.commit()
    except Exception as e:  # fail-safe: never propagate
        logger.warning(f"Honeypot event write failed: {e}")

    # Fire-and-forget mirror to the rootwatch federation endpoint. The raw
    # observed ``ip`` goes out as-is — rootwatch hashes centrally (unlike
    # this store, which hashes locally). Detached task/thread, own timeout,
    # errors swallowed inside: a rootwatch outage can never break or delay
    # the trap. No-op unless HONEYPOT_FORWARD_* is set.
    try:
        from .forward import build_event, schedule

        schedule(
            build_event(
                ip=ip, method=method, path=path, surface=surface,
                action=action, status=int(status), body=body, meta=meta,
            )
        )
    except Exception:
        pass

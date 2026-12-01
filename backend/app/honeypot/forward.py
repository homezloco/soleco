"""
Fire-and-forget forwarder — mirrors honeypot events to the rootwatch
federation endpoint (``POST {base}/api/v1/external-honeypot/events``).

Disabled unless ``HONEYPOT_FORWARD_URL`` and ``HONEYPOT_FORWARD_TOKEN``
are set. A rootwatch outage can never break or delay the trap: every send
is a detached asyncio task (daemon-thread fallback when no loop is
running) with its own timeout, no retries, and all errors are swallowed.
The local SQLite store remains the source of truth; the raw observed IP
is sent as-is — rootwatch hashes it centrally.
"""

import asyncio
import logging
import os
import threading
import time
from typing import Any, Dict, Optional, Tuple

import httpx

logger = logging.getLogger("app.honeypot.forward")

SOURCE_APP = "soleco"
ENDPOINT_PATH = "/api/v1/external-honeypot/events"

_ACTIONS = {"view", "login", "upload", "submit", "download", "bait", "scan"}

_tasks = set()


def _config() -> Optional[Tuple[str, str, float]]:
    """(endpoint, token, timeout_s) when forwarding is configured, else None."""
    base = (os.getenv("HONEYPOT_FORWARD_URL") or "").strip().rstrip("/")
    token = (os.getenv("HONEYPOT_FORWARD_TOKEN") or "").strip()
    if not base or not token:
        return None
    try:
        timeout_ms = int(os.getenv("HONEYPOT_FORWARD_TIMEOUT_MS") or "3000")
    except ValueError:
        timeout_ms = 3000
    return base + ENDPOINT_PATH, token, max(timeout_ms, 100) / 1000.0


def build_event(
    *,
    ip: str,
    method: str,
    path: str,
    surface: str,
    action: str,
    status: int,
    body: Any,
    meta: Any,
) -> Dict[str, Any]:
    """Project a captured trap event onto the federation event schema."""
    try:
        body_out = (body if isinstance(body, str) else _json(body))[:8192] if body is not None else None
    except Exception:
        body_out = None
    try:
        meta_out = meta if meta is None or isinstance(meta, dict) else _json_parse(meta)
    except Exception:
        meta_out = None

    event: Dict[str, Any] = {
        "sourceApp": SOURCE_APP,
        "ip": ip or None,
        "method": (method or "")[:16] or None,
        "path": (path or "")[:1024],
        "surface": (surface or "")[:64] or None,
        "action": action if action in _ACTIONS else "scan",
        "status": int(status) if isinstance(status, int) and 100 <= int(status) <= 599 else 500,
        "body": body_out,
        "meta": meta_out,
        "ts": int(time.time() * 1000),
    }
    return {k: v for k, v in event.items() if v is not None}


def _json(value: Any) -> str:
    import json

    return json.dumps(value, default=str)


def _json_parse(value: Any) -> Any:
    import json

    if isinstance(value, str):
        return json.loads(value)
    return json.loads(json.dumps(value, default=str))


def schedule(event: Dict[str, Any]) -> None:
    """Detach a POST for ``event``. No-op when unconfigured. Never raises,
    never blocks the caller — safe on the trap hot path."""
    try:
        cfg = _config()
        if cfg is None:
            return
        try:
            task = asyncio.get_running_loop().create_task(_send(cfg, event))
            _tasks.add(task)
            task.add_done_callback(_tasks.discard)
        except RuntimeError:
            # No running loop — daemon thread still gets the event out
            # without blocking.
            threading.Thread(
                target=lambda: asyncio.run(_send(cfg, event)),
                daemon=True,
            ).start()
    except Exception:
        pass


def _new_client(timeout: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=timeout)


async def _send(cfg: Tuple[str, str, float], event: Dict[str, Any]) -> None:
    url, token, timeout = cfg
    try:
        async with _new_client(timeout) as client:
            await client.post(
                url,
                json=event,
                headers={"Authorization": f"Bearer {token}"},
            )
    except Exception as exc:
        logger.debug(f"honeypot forward failed: {exc}")

"""
Unit tests for the rootwatch honeypot forwarder — a no-op unless
HONEYPOT_FORWARD_URL/TOKEN are set, and when configured it fires a
detached POST with the federation event shape. Transport is stubbed via
httpx.MockTransport; failures must never propagate.
"""

import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import httpx

from app.honeypot import forward


def _enable(monkeypatch, url="https://rootwatch.example", token="rw_testtoken"):
    monkeypatch.setenv("HONEYPOT_FORWARD_URL", url or "")
    monkeypatch.setenv("HONEYPOT_FORWARD_TOKEN", token or "")
    monkeypatch.delenv("HONEYPOT_FORWARD_TIMEOUT_MS", raising=False)


def _mock_client(handler):
    return lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(handler), timeout=timeout
    )


def test_schedule_noop_without_env(monkeypatch):
    monkeypatch.delenv("HONEYPOT_FORWARD_URL", raising=False)
    monkeypatch.delenv("HONEYPOT_FORWARD_TOKEN", raising=False)
    made = []
    monkeypatch.setattr(forward, "_new_client", lambda timeout: made.append(timeout))
    forward.schedule({"sourceApp": "soleco", "ip": "1.2.3.4", "path": "/.env"})
    time.sleep(0.05)
    assert made == []


def test_url_and_token_both_required(monkeypatch):
    _enable(monkeypatch, token="")
    assert forward._config() is None
    _enable(monkeypatch, url="")
    assert forward._config() is None


def test_send_posts_event_shape(monkeypatch):
    _enable(monkeypatch, url="https://rootwatch.example/")  # trailing slash tolerated
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["json"] = json.loads(request.content)
        return httpx.Response(200, json={"data": {"accepted": 1}})

    monkeypatch.setattr(forward, "_new_client", _mock_client(handler))
    cfg = forward._config()
    asyncio.run(
        forward._send(
            cfg,
            {"sourceApp": "soleco", "ip": "1.2.3.4", "path": "/.env", "action": "bait"},
        )
    )

    assert captured["url"] == "https://rootwatch.example/api/v1/external-honeypot/events"
    assert captured["auth"] == "Bearer rw_testtoken"
    assert captured["json"]["sourceApp"] == "soleco"
    assert captured["json"]["ip"] == "1.2.3.4"


def test_send_failure_swallowed(monkeypatch):
    _enable(monkeypatch)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("rootwatch down")

    monkeypatch.setattr(forward, "_new_client", _mock_client(handler))
    asyncio.run(forward._send(forward._config(), {"sourceApp": "soleco"}))
    # no exception propagates


def test_schedule_detaches_without_blocking(monkeypatch):
    """schedule() off-loop falls back to a daemon thread — still gets out."""
    _enable(monkeypatch)
    sent = []

    async def fake_send(cfg, event):
        sent.append(event)

    monkeypatch.setattr(forward, "_send", fake_send)
    forward.schedule({"sourceApp": "soleco", "ip": "1.2.3.4", "path": "/.env"})
    for _ in range(100):
        if sent:
            break
        time.sleep(0.02)
    assert sent and sent[0]["sourceApp"] == "soleco"


def test_build_event_schema_and_action_mapping():
    event = forward.build_event(
        ip="9.9.9.9", method="GET", path="/.env", surface="secrets",
        action="not-an-action", status=200, body=None, meta=None,
    )
    assert event["sourceApp"] == "soleco"
    assert event["ip"] == "9.9.9.9"  # raw observed IP — rootwatch hashes centrally
    assert event["path"] == "/.env"
    assert event["action"] == "scan"  # unknown action → enum default
    assert event["status"] == 200
    assert isinstance(event["ts"], int)

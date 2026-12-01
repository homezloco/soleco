"""
Honeypot middleware — explicit trap-path matcher + dispatch.

Port of the RootWatch Express honeypot (server/routes/honeypot.ts) to
Starlette/FastAPI middleware. Mounted outermost so bait paths are
claimed before routing; unmatched paths pass straight through.

HARD invariants:
  - Only paths in the explicit matcher are claimed — no prefix wildcards
    that could shadow a real route added later.
  - Nothing executes, reads real data, or authenticates for real.
    "Log in" always succeeds; submitted credentials are recorded to the
    trap store and never reflected in a response.
  - Any internal failure falls through to the real handlers — the trap
    must never 500 the app.
"""

import hashlib
import logging
import re
import secrets
import time
from typing import Dict, Optional, Tuple
from urllib.parse import unquote

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp

from . import HONEYPOT_ENABLED, pages
from .store import hash_ip, record_event

logger = logging.getLogger("app.honeypot")

# ---------------------------------------------------------------------------
# Per-IP-hash request budget for trap paths. Bounds DB writes against a
# scripted flood. Keyed on the salted hash so the store never holds raw IPs.
# ---------------------------------------------------------------------------

_TRAP_LIMIT = 120          # requests
_TRAP_WINDOW = 300         # seconds
_trap_counts: Dict[str, Tuple[int, float]] = {}
_TRAP_MAX_KEYS = 50_000


def _trap_allowed(ip_hash: str) -> bool:
    now = time.time()
    count, start = _trap_counts.get(ip_hash, (0, now))
    if now - start > _TRAP_WINDOW:
        count, start = 0, now
    if count >= _TRAP_LIMIT:
        return False
    _trap_counts[ip_hash] = (count + 1, start)
    if len(_trap_counts) > _TRAP_MAX_KEYS:
        for k in [k for k, (_, t) in _trap_counts.items() if now - t > _TRAP_WINDOW]:
            _trap_counts.pop(k, None)
    return True


# ---------------------------------------------------------------------------
# Path matcher — explicit bait paths only.
# ---------------------------------------------------------------------------

# (surface, kind) — kind selects the bait file inside the "secrets" surface
TrapMatch = Tuple[str, Optional[str]]


def _safe_decode(p: str) -> str:
    try:
        return unquote(p)
    except Exception:
        return p


def match_honeypot_path(raw_path: str) -> Optional[TrapMatch]:
    """
    Path -> trap surface, or None to let the request fall through.

    Checks the raw path AND up to two percent-decoded forms — scanners
    request /%2eenv and /%252eenv-style encodings to bypass naive filters.
    """
    candidates = [raw_path]
    cur = raw_path
    for _ in range(2):
        nxt = _safe_decode(cur)
        if nxt == cur:
            break
        candidates.append(nxt)
        cur = nxt
    for path in candidates:
        m = _match_decoded(path)
        if m:
            return m
    return None


def _match_decoded(path: str) -> Optional[TrapMatch]:
    # Collapse leading slashes — /%2f%2eenv decodes to //.env
    p = re.sub(r"^/+", "/", path).lower()

    # --- secrets / files (bait content, no login flow) ---
    if (
        re.match(r"^/\.env(\.|~|$)", p)
        or p in ("/env", "/_environment", "/env.bak", "/env.old")
        or re.match(r"^/[\w.-]+\.env$", p)
    ):
        return ("secrets", "env")
    if p in ("/.git/config", "/.git/head"):
        return ("secrets", "git")
    if "phpinfo" in p or p.startswith("/_profiler"):
        return ("secrets", "phpinfo")
    if p in ("/error_log", "/error.log") or p.endswith("/error_log"):
        return ("secrets", "error_log")
    if re.match(r"^/wp-config\.(txt|php\.(bak|old|save|orig|swp)|php~|zip|tar|gz)", p) \
            or p == "/wp-config-sample.php":
        return ("secrets", "wp_config_src")
    if p == "/actuator" or p.startswith("/actuator/"):
        return ("secrets", "actuator")
    if p.startswith("/_cat/"):
        return ("secrets", "es_cat")
    if p.startswith("/solr/"):
        return ("secrets", "solr")
    if p == "/.npmrc":
        return ("secrets", "npmrc")
    if p in ("/pip.conf", "/.pypirc"):
        return ("secrets", "pipconf")
    if re.match(r"^/(backup|dump|db|database)[-_\w]*\.sql(\.gz)?$", p):
        return ("secrets", "backup_sql")
    if re.match(
        r"^/(backup|dump|db_backup|database|credentials|secrets|server-status"
        r"|server-info|shell|console_jmx|\.ds_store|id_rsa|\.ssh|\.aws|\.docker"
        r"|_ignition|_debugbar|telescope|horizon|vendor/"
        r"|service-account\.json|service_account\.json|serviceaccountkey\.json"
        r"|firebase-adminsdk\.json|firebase-service-account\.json|\.firebaserc"
        r"|key\.json|key\.pem|server\.key|\.gcloud/|\.claude|\.cursor|\.codex/"
        r"|\.gemini/|\.windsurfrules|\.continue/|\.amp/|mcp\.json|\.anthropic/"
        r"|\.config/openai|\.circleci/|\.travis\.yml|\.drone\.yml"
        r"|bitbucket-pipelines\.yml|azure-pipelines\.yml|buildspec\.yml"
        r"|buildspec\.yaml|jenkinsfile|terraform\.tfstate|\.netlify/"
        r"|netlify\.toml|vercel\.json|\.vercel/|fly\.toml|railway\.toml"
        r"|wrangler\.toml|serverless\.yml|elmah\.axd|trace\.axd|v1/secret/data"
        r"|nacos/|litellm/|flowise/)",
        p,
    ):
        return ("secrets", "secrets_403")

    # --- wordpress ---
    if p == "/xmlrpc.php" or re.match(r"^/[\w-]+/xmlrpc\.php$", p):
        return ("wordpress", None)
    # Subdirectory WP installs — /blog/, /site/, /new/... prefixes
    if re.match(
        r"^/(blog|site|web|new|old|test|wp|cms|demo|shop)/"
        r"(wp-(login|admin|content|includes|json)|xmlrpc\.php|wp-[a-z-]+\.php"
        r"|readme\.html|license\.txt)",
        p,
    ):
        return ("wordpress", None)
    if p in ("/wp-login.php", "/wp-login") or p.startswith("/wordpress/wp-login"):
        return ("wordpress", None)
    if p == "/wp-admin" or p.startswith("/wp-admin/") or p.startswith("/wordpress/wp-admin"):
        return ("wordpress", None)
    if p.startswith("/wp-json") or p.startswith("/wordpress/wp-json"):
        return ("wordpress", None)
    if (
        p.startswith("/wp-content")
        or p.startswith("/wp-includes")
        or re.match(r"^/wp-[a-z-]+\.php", p)
        or p in ("/readme.html", "/license.txt")
        or p.startswith("/wordpress/")
    ):
        return ("wordpress", None)

    # --- phpMyAdmin family → generic admin login theatre ---
    if (
        p == "/phpmyadmin"
        or p.startswith(("/phpmyadmin/", "/pma", "/myadmin", "/adminer",
                          "/dbadmin", "/sqladmin", "/websql"))
    ):
        return ("admin", None)

    # --- generic admin console ---
    # NOTE: this app has no /admin route — but the bait paths below are
    # still named probes, never the bare /admin path or a wildcard.
    if (
        p == "/administrator"
        or p.startswith("/administrator/")
        or p in ("/admin/config", "/admin/setup", "/admin/login", "/debug",
                  "/uploads", "/jmx-console", "/hudson", "/console",
                  "/hnap1", "/login.cgi", "/script")
        or p.startswith(("/uploads/", "/manager/", "/boaform", "/cgi-bin/",
                          "/vendor/phpunit", "/jmx-console/", "/hudson/",
                          "/dana-", "/owa/", "/ecp/", "/remote/",
                          "/global-protect/", "/vpn", "/sslvpn",
                          "/zabbix", "/nagios", "/jenkins", "/docker/",
                          "/portainer"))
        or re.search(r"/(install|setup)\.php$", p)
    ):
        return ("admin", None)

    return None


def _wp_path_class(path: str) -> str:
    if re.search(r"(^|/)xmlrpc\.php$", path):
        return "xmlrpc"
    if re.search(r"(^|/)wp-json(/|$)", path):
        return "wp-json"
    if re.search(r"(^|/)wp-login(\.php)?$", path):
        return "wp-login"
    if re.search(r"(^|/)wp-admin(/|$)", path):
        return "wp-admin"
    return "generic"


# ---------------------------------------------------------------------------
# Response helpers
# ---------------------------------------------------------------------------

def _html(content: str, status: int = 200, php: bool = True) -> Response:
    resp = HTMLResponse(content, status_code=status)
    if php:
        resp.headers["X-Powered-By"] = "PHP/8.2.15"
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _text(content: str, status: int = 200, media_type: str = "text/plain") -> Response:
    resp = PlainTextResponse(content, status_code=status, media_type=media_type)
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _session_cookies(resp: Response, token: Optional[str], authed: bool) -> None:
    if token:
        resp.set_cookie("hp_track", token, path="/", httponly=True, samesite="lax")
    if authed:
        resp.set_cookie("hp_auth", "1", path="/", httponly=True, samesite="lax")


def _safe_redirect(raw: object, fallback: str) -> str:
    """Restrict post-login redirects to same-origin paths — no open redirects."""
    s = raw if isinstance(raw, str) else ""
    if s.startswith("/") and not s.startswith("//"):
        return s
    return fallback


async def _body_fields(request: Request) -> Tuple[Dict[str, str], Optional[str]]:
    """
    Best-effort capture of submitted fields. Returns a bounded field dict
    plus a raw sample for non-form bodies. Never raises.
    """
    fields: Dict[str, str] = {}
    raw_sample: Optional[str] = None
    try:
        body = await request.body()
    except Exception:
        return fields, raw_sample
    if not body:
        return fields, raw_sample
    ct = (request.headers.get("content-type") or "").lower()
    if "application/x-www-form-urlencoded" in ct:
        try:
            from urllib.parse import parse_qsl
            for k, v in parse_qsl(body.decode("utf-8", errors="replace"),
                                  keep_blank_values=True, max_num_fields=64):
                fields[k[:128]] = v[:512]
        except Exception:
            pass
    elif "application/json" in ct:
        try:
            import json
            parsed = json.loads(body[:65536])
            if isinstance(parsed, dict):
                fields = {str(k)[:128]: str(v)[:512] for k, v in list(parsed.items())[:64]}
        except Exception:
            raw_sample = body[:2048].decode("utf-8", errors="replace")
    else:
        # Raw body (xmlrpc, uploads, etc.) — bounded sample only.
        raw_sample = body[:2048].decode("utf-8", errors="replace")
    return fields, raw_sample


def _body_meta(fields: Dict[str, str], raw_sample: Optional[str]) -> Dict[str, object]:
    meta: Dict[str, object] = {}
    if fields:
        # Field names + lengths, never the values — values go to body_sample
        # via record_event's body param where they're stored, not reflected.
        meta["fields"] = sorted(fields.keys())
    if raw_sample is not None:
        meta["raw_sha256"] = hashlib.sha256(raw_sample.encode()).hexdigest()
        meta["raw_len"] = len(raw_sample)
    return meta


# ---------------------------------------------------------------------------
# Surface handlers
# ---------------------------------------------------------------------------

async def _handle_wordpress(request: Request, session: Optional[str]) -> Response:
    path = _safe_decode(request.url.path).lower()
    ip_hash_ctx = request.state.hp_ip
    cls = _wp_path_class(path)
    authed = request.cookies.get("hp_auth") == "1"

    if cls == "xmlrpc":
        fields, raw = await _body_fields(request)
        record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                     surface="wordpress", action="submit", status=200,
                     session=session, body=raw or fields or None,
                     meta={"xmlrpc": True})
        resp = _text(pages.xmlrpc_response(), media_type="application/xml")
        _session_cookies(resp, session, authed)
        return resp

    if cls == "wp-json":
        record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                     surface="wordpress", action="view", status=200, session=session)
        body = pages.wp_json_users() if "/wp/v2/users" in path else \
            '{"name":"WP Site","description":"Just another WordPress site","url":"https://example.com","gmt_offset":"0"}'
        resp = Response(body, media_type="application/json")
        resp.headers["X-Powered-By"] = "PHP/8.2.15"
        resp.headers["Cache-Control"] = "no-store"
        _session_cookies(resp, session, authed)
        return resp

    if cls == "wp-login":
        if request.method in ("GET", "HEAD"):
            record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                         surface="wordpress", action="view", status=200, session=session)
            resp = _html(pages.wp_login_page())
            resp.set_cookie("wordpress_test_cookie", "WP%20Cookie%20check", path="/")
            _session_cookies(resp, session, authed)
            return resp
        fields, raw = await _body_fields(request)
        username = fields.get("log") or fields.get("username") or fields.get("user")
        password = fields.get("pwd") or fields.get("password") or fields.get("pass")
        record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                     surface="wordpress", action="login", status=302,
                     session=session, username=username,
                     body={"log": username, "pwd": password,
                           "rememberme": fields.get("rememberme")} if (username or password) else raw,
                     meta=_body_meta(fields, raw))
        resp = RedirectResponse(_safe_redirect(fields.get("redirect_to"), "/wp-admin/"),
                                status_code=302)
        _session_cookies(resp, session, True)
        return resp

    if cls == "wp-admin":
        if not authed:
            record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                         surface="wordpress", action="scan", status=302,
                         session=session, meta={"unauthenticated": True})
            target = "/wp-login.php?redirect_to=" + (request.url.path or "/wp-admin/")
            resp = RedirectResponse(target, status_code=302)
            _session_cookies(resp, session, False)
            return resp
        if request.method == "POST":
            fields, raw = await _body_fields(request)
            record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                         surface="wordpress", action="submit", status=302,
                         session=session, body=fields or raw, meta=_body_meta(fields, raw))
            resp = RedirectResponse("/wp-admin/", status_code=302)
            _session_cookies(resp, session, True)
            return resp
        record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                     surface="wordpress", action="view", status=200, session=session)
        resp = _html(pages.wp_admin_page())
        _session_cookies(resp, session, True)
        return resp

    # Fingerprint bait then a plausible bare 404 for everything else WP.
    if re.search(r"(^|/)readme\.html$", path):
        record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                     surface="wordpress", action="bait", status=200, session=session)
        resp = _html(
            "<html><head><title>WordPress 6.4.3</title></head><body>"
            "<h1>Welcome to WordPress 6.4.3</h1>"
            "<p>Version 6.4.3 addressed 5 bugs.</p></body></html>")
        _session_cookies(resp, session, authed)
        return resp
    if re.search(r"(^|/)license\.txt$", path):
        record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                     surface="wordpress", action="bait", status=200, session=session)
        resp = _text("WordPress - Web publishing software\n\n"
                     "Copyright 2011-2024 by the contributors\n\n"
                     "This program is free software; licensed under GPLv2.\n")
        _session_cookies(resp, session, authed)
        return resp

    record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                 surface="wordpress", action="scan", status=404, session=session)
    resp = _text("Not Found\n", status=404)
    _session_cookies(resp, session, authed)
    return resp


async def _handle_secrets(request: Request, session: Optional[str], kind: str) -> Response:
    path = _safe_decode(request.url.path).lower()
    ip_hash_ctx = request.state.hp_ip
    record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                 surface="secrets", action="bait",
                 status=403 if kind == "secrets_403" else 200, session=session)

    if kind == "env":
        resp = _text(pages.env_file())
    elif kind == "npmrc":
        resp = _text(pages.npmrc_file())
    elif kind == "pipconf":
        resp = _text(pages.pip_conf_file())
    elif kind == "backup_sql":
        resp = Response(pages.backup_sql_file(), media_type="application/sql")
        resp.headers["Content-Disposition"] = 'attachment; filename="backup.sql"'
        resp.headers["Cache-Control"] = "no-store"
    elif kind == "git":
        body = "ref: refs/heads/main\n" if path.endswith("/head") else pages.git_config_file()
        resp = _text(body)
    elif kind == "phpinfo":
        resp = _html(pages.phpinfo_page())
    elif kind == "error_log":
        resp = _text(pages.error_log_file())
    elif kind == "wp_config_src":
        resp = _text(pages.wp_config_source())
    elif kind == "actuator":
        if path.endswith("/env"):
            resp = Response(pages.actuator_env(), media_type="application/json")
        elif path.rstrip("/").endswith("/actuator") or path == "/actuator":
            resp = Response(pages.actuator_index(), media_type="application/json")
        else:
            resp = Response('{"status":"UP"}', media_type="application/json")
        resp.headers["Cache-Control"] = "no-store"
    elif kind == "es_cat":
        resp = _text(pages.es_cat_indices())
    elif kind == "solr":
        resp = Response(pages.solr_admin(), media_type="application/json")
        resp.headers["Cache-Control"] = "no-store"
    else:  # secrets_403
        resp = _html(pages.forbidden_403(), status=403, php=False)

    _session_cookies(resp, session, False)
    return resp


_PMA_PREFIXES = ("/phpmyadmin", "/pma", "/myadmin", "/adminer",
                 "/dbadmin", "/sqladmin", "/websql")

_ADMIN_LOGIN_PATHS = {
    "/administrator", "/administrator/", "/admin/config", "/admin/setup",
    "/admin/login", "/debug", "/phpmyadmin", "/phpmyadmin/",
    "/phpmyadmin/index.php", "/adminer.php", "/pma", "/myadmin", "/websql",
    "/dbadmin", "/sqladmin",
}


async def _handle_admin(request: Request, session: Optional[str]) -> Response:
    path = _safe_decode(request.url.path).lower()
    ip_hash_ctx = request.state.hp_ip
    authed = request.cookies.get("hp_auth") == "1"
    is_pma = path.startswith(_PMA_PREFIXES)

    if request.method == "POST":
        fields, raw = await _body_fields(request)
        if is_pma:
            username = fields.get("pma_username") or fields.get("username")
            password = fields.get("pma_password") or fields.get("password")
        else:
            username = fields.get("username") or fields.get("user") or fields.get("log")
            password = fields.get("password") or fields.get("pass") or fields.get("pwd")
        record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                     surface="admin", action="login", status=302,
                     session=session, username=username,
                     body={"username": username, "password": password} if (username or password) else raw,
                     meta={**_body_meta(fields, raw),
                           "tool": "phpmyadmin" if is_pma else "admin"})
        resp = RedirectResponse("/phpmyadmin/index.php" if is_pma else "/administrator/",
                                status_code=302)
        _session_cookies(resp, session, True)
        return resp

    if is_pma:
        record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                     surface="admin", action="view", status=200,
                     session=session, meta={"tool": "phpmyadmin"})
        resp = _html(pages.pma_main_page() if authed else pages.pma_login_page())
        _session_cookies(resp, session, authed)
        return resp

    if path in _ADMIN_LOGIN_PATHS or not authed:
        if path not in _ADMIN_LOGIN_PATHS and not authed:
            record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                         surface="admin", action="scan", status=302,
                         session=session, meta={"unauthenticated": True})
            resp = RedirectResponse("/administrator", status_code=302)
            _session_cookies(resp, session, False)
            return resp
        record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                     surface="admin", action="view", status=200, session=session)
        resp = _html(pages.admin_login_page(), php=False)
        _session_cookies(resp, session, False)
        return resp

    record_event(ip=ip_hash_ctx, method=request.method, path=request.url.path,
                 surface="admin", action="view", status=200, session=session)
    resp = _html(pages.admin_page(), php=False)
    _session_cookies(resp, session, True)
    return resp


# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------

class HoneypotMiddleware(BaseHTTPMiddleware):
    """
    Claims explicit bait paths for unauthenticated probes; everything
    else falls through to the real app. This API has no session auth, so
    there is no authenticated-user exemption to apply — trap paths are
    chosen to never collide with real routes.
    """

    def __init__(self, app: ASGIApp):
        super().__init__(app)

    async def dispatch(self, request: Request, call_next) -> Response:
        if not HONEYPOT_ENABLED:
            return await call_next(request)

        match = match_honeypot_path(request.url.path)
        if not match:
            return await call_next(request)

        try:
            client = request.client.host if request.client else "unknown"
            ip_hash = hash_ip(client)
            request.state.hp_ip = client

            # Budget trap-path work per IP-hash before any DB writes.
            if not _trap_allowed(ip_hash):
                return PlainTextResponse("Too Many Requests\n", status_code=429)

            surface, kind = match
            session = request.cookies.get("hp_track") or secrets.token_hex(8)

            if surface == "secrets":
                return await _handle_secrets(request, session, kind or "secrets_403")
            if surface == "wordpress":
                return await _handle_wordpress(request, session)
            return await _handle_admin(request, session)

        except Exception:
            # Fail-safe: a broken honeypot is worse than no honeypot.
            logger.exception("Honeypot dispatch failed; falling through")
            return await call_next(request)

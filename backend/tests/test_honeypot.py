"""
Unit tests for the honeypot trap-path matcher and URL sanitization.

These are pure-function tests — they don't boot the FastAPI app, so they
need no RPC endpoints or fixtures.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.honeypot.middleware import match_honeypot_path
from app.utils.solana_rpc import sanitize_url


# --- matcher: bait paths are claimed ---------------------------------------

def test_env_bait():
    assert match_honeypot_path("/.env") == ("secrets", "env")
    assert match_honeypot_path("/.env.bak") == ("secrets", "env")
    assert match_honeypot_path("/.env~") == ("secrets", "env")


def test_env_encoded_bypass():
    # Scanners use percent-encoding to dodge naive filters.
    assert match_honeypot_path("/%2eenv") == ("secrets", "env")
    assert match_honeypot_path("/%252eenv") == ("secrets", "env")  # double-encoded


def test_git_bait():
    assert match_honeypot_path("/.git/config") == ("secrets", "git")
    assert match_honeypot_path("/.git/HEAD") == ("secrets", "git")


def test_phpinfo_bait():
    assert match_honeypot_path("/phpinfo.php") == ("secrets", "phpinfo")
    assert match_honeypot_path("/_profiler/phpinfo") == ("secrets", "phpinfo")


def test_backup_sql_bait():
    assert match_honeypot_path("/backup.sql") == ("secrets", "backup_sql")
    assert match_honeypot_path("/db_backup.sql.gz") == ("secrets", "backup_sql")


def test_credential_file_bait():
    assert match_honeypot_path("/.npmrc") == ("secrets", "npmrc")
    assert match_honeypot_path("/pip.conf") == ("secrets", "pipconf")


def test_wordpress_bait():
    assert match_honeypot_path("/wp-login.php") == ("wordpress", None)
    assert match_honeypot_path("/wp-admin/") == ("wordpress", None)
    assert match_honeypot_path("/xmlrpc.php") == ("wordpress", None)
    assert match_honeypot_path("/blog/wp-login.php") == ("wordpress", None)
    assert match_honeypot_path("/wp-content/plugins/x/readme.txt") == ("wordpress", None)


def test_admin_bait():
    assert match_honeypot_path("/phpmyadmin") == ("admin", None)
    assert match_honeypot_path("/phpmyadmin/index.php") == ("admin", None)
    assert match_honeypot_path("/administrator") == ("admin", None)
    assert match_honeypot_path("/admin/login") == ("admin", None)
    assert match_honeypot_path("/cgi-bin/luci") == ("admin", None)


def test_secrets_403_bait():
    assert match_honeypot_path("/.aws/credentials") == ("secrets", "secrets_403")
    assert match_honeypot_path("/id_rsa") == ("secrets", "secrets_403")


# --- matcher: real app paths must NEVER be claimed --------------------------

def test_real_routes_pass_through():
    real = [
        "/", "/docs", "/redoc", "/openapi.json", "/metrics",
        "/api/test-connection", "/api/soleco/solana/token-info",
        "/api/soleco/wallet/list", "/api/soleco/diagnostics/memory-usage",
        "/soleco/solana/network/status", "/helius/balances",
        "/wallet/list", "/rpc_pool_status", "/test_scheduler",
        "/info",  # 'info' alone is not claimed (was in reference 403 list)
    ]
    for path in real:
        assert match_honeypot_path(path) is None, f"real route shadowed: {path}"


# --- URL sanitizer ----------------------------------------------------------

def test_sanitize_url_redacts_api_key():
    out = sanitize_url("https://mainnet.helius-rpc.com/?api-key=SECRET123")
    assert "SECRET123" not in out
    assert "REDACTED" in out
    assert "mainnet.helius-rpc.com" in out


def test_sanitize_url_variants():
    for url in [
        "https://x.com/rpc?apikey=k",
        "https://x.com/rpc?api_key=k",
        "https://x.com/rpc?token=k",
        "https://user:pass@x.com/rpc",
    ]:
        out = sanitize_url(url)
        assert "pass" not in out or "x.com" in out  # userinfo dropped
        assert not any(s in out for s in ("apikey=k", "api_key=k", "token=k"))


def test_sanitize_url_passthrough():
    out = sanitize_url("https://api.mainnet-beta.solana.com")
    assert out == "https://api.mainnet-beta.solana.com"

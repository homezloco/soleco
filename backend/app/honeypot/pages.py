"""
Fake page content for the honeypot trap surface.

Everything returned here is synthetic bait — plausible-looking but
entirely fabricated. No real hostnames, credentials, paths, or
configuration may appear in this file.
"""

# Fabricated seed values — deliberately non-routable / invalid so any
# sighting of them elsewhere is a guaranteed canary signal.
FAKE_DB_USER = "wp_siteuser"
FAKE_DB_PASS = "xK9#mP2$vL8nQ4wR"
FAKE_ADMIN_USER = "siteadmin"
FAKE_API_TOKEN = "sqk_live_9f2c8d4b6a1e5f3c7d9b2a4e6c8f1a3d"


def env_file() -> str:
    return (
        "APP_NAME=Soleco\n"
        "APP_ENV=production\n"
        "APP_DEBUG=false\n"
        "APP_URL=https://example.com\n\n"
        "DB_CONNECTION=mysql\n"
        "DB_HOST=127.0.0.1\n"
        "DB_PORT=3306\n"
        "DB_DATABASE=soleco_prod\n"
        f"DB_USERNAME={FAKE_DB_USER}\n"
        f"DB_PASSWORD={FAKE_DB_PASS}\n\n"
        f"HELIUS_API_KEY={FAKE_API_TOKEN}\n"
        "REDIS_HOST=127.0.0.1\n"
        "REDIS_PASSWORD=null\n"
        "REDIS_PORT=6379\n"
    )


def npmrc_file() -> str:
    return (
        "//registry.npmjs.org/:_authToken=npm_bait9f2c8d4b6a1e5f3c7d9b\n"
        "registry=https://registry.npmjs.org/\n"
        "save-exact=true\n"
    )


def pip_conf_file() -> str:
    return (
        "[global]\n"
        "index-url = https://pypi.internal.example.com/simple\n"
        "extra-index-url = https://deploy:bait_pip_credential_7d9b2a4e@pypi.example.com/simple\n"
        "trusted-host = pypi.internal.example.com\n"
    )


def git_config_file() -> str:
    return (
        "[core]\n"
        "\trepositoryformatversion = 0\n"
        "\tfilemode = true\n"
        "\tbare = false\n"
        "\tlogallrefupdates = true\n"
        "[remote \"origin\"]\n"
        "\turl = git@github.com:example-org/soleco-api.git\n"
        "\tfetch = +refs/heads/*:refs/remotes/origin/*\n"
        "[branch \"main\"]\n"
        "\tremote = origin\n"
        "\tmerge = refs/heads/main\n"
    )


def backup_sql_file() -> str:
    return (
        "-- MySQL dump 10.19, Distrib 10.6.12, for debian-linux-gnu (x86_64)\n"
        "-- Host: localhost    Database: soleco_prod\n"
        "-- ------------------------------------------------------\n\n"
        "CREATE TABLE `wp_users` (\n"
        "  `ID` bigint(20) unsigned NOT NULL AUTO_INCREMENT,\n"
        "  `user_login` varchar(60) NOT NULL DEFAULT '',\n"
        "  `user_pass` varchar(255) NOT NULL DEFAULT '',\n"
        "  `user_email` varchar(100) NOT NULL DEFAULT '',\n"
        "  PRIMARY KEY (`ID`)\n"
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;\n\n"
        "INSERT INTO `wp_users` VALUES\n"
        f"(1,'{FAKE_ADMIN_USER}','$P$BaitHashValue9f2c8d4b6a1e5f3c7d','admin@example.com');\n"
    )


def error_log_file() -> str:
    return (
        "[12-Mar-2025 03:14:22 UTC] PHP Warning:  mysqli_connect(): (HY000/2002): "
        "Connection refused in /var/www/html/wp-includes/wp-db.php on line 1987\n"
        "[12-Mar-2025 03:14:25 UTC] PHP Deprecated:  Function get_magic_quotes_gpc() "
        "is deprecated in /var/www/html/wp-settings.php on line 31\n"
        "[12-Mar-2025 04:01:07 UTC] PHP Fatal error:  Allowed memory size of 268435456 "
        "bytes exhausted in /var/www/html/wp-admin/includes/media.php on line 4112\n"
    )


def wp_config_source() -> str:
    return (
        "<?php\n"
        "define( 'DB_NAME', 'soleco_prod' );\n"
        f"define( 'DB_USER', '{FAKE_DB_USER}' );\n"
        f"define( 'DB_PASSWORD', '{FAKE_DB_PASS}' );\n"
        "define( 'DB_HOST', 'localhost' );\n"
        "define( 'DB_CHARSET', 'utf8mb4' );\n"
        "define( 'AUTH_KEY',         'bait-auth-key-9f2c8d4b6a1e5f3c' );\n"
        "define( 'SECURE_AUTH_KEY',  'bait-secure-auth-7d9b2a4e6c8f' );\n"
        "define( 'LOGGED_IN_KEY',    'bait-logged-in-1a3d5f7b9c2e4' );\n"
        "define( 'NONCE_KEY',        'bait-nonce-6b8d0f2a4c6e8a1c3' );\n"
        "$table_prefix = 'wp_';\n"
        "define( 'WP_DEBUG', false );\n"
        "require_once ABSPATH . 'wp-settings.php';\n"
    )


def wp_login_page() -> str:
    return """<!DOCTYPE html>
<html>
<head><title>Log In &lsaquo; Soleco &#8212; WordPress</title>
<meta name="robots" content="noindex, nofollow">
<style>
body{background:#f0f0f1;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
#login{width:320px;margin:8% auto;padding:26px 24px;background:#fff;border:1px solid #c3c4c7;box-shadow:0 1px 3px rgba(0,0,0,.04)}
h1{text-align:center}.login h1 a{background-image:url(/wp-admin/images/wordpress-logo.svg);display:block;height:84px;text-indent:-9999px}
label{display:block;margin:12px 0 4px;font-size:14px;color:#3c434a}
input[type=text],input[type=password]{width:100%;padding:8px;border:1px solid #8c8f94;font-size:16px}
.button-primary{background:#2271b1;border:0;color:#fff;padding:8px 14px;font-size:14px;cursor:pointer;float:right;margin-top:14px}
</style></head>
<body>
<div id="login">
<h1><a href="https://wordpress.org/">Powered by WordPress</a></h1>
<form name="loginform" id="loginform" action="/wp-login.php" method="post">
<p><label for="user_login">Username or Email Address</label>
<input type="text" name="log" id="user_login" class="input" value="" size="20"></p>
<p><label for="user_pass">Password</label>
<input type="password" name="pwd" id="user_pass" class="input" value="" size="20"></p>
<p class="forgetmenot"><input name="rememberme" type="checkbox" id="rememberme" value="forever">
<label for="rememberme">Remember Me</label></p>
<p class="submit"><input type="submit" name="wp-submit" id="wp-submit" class="button-primary" value="Log In"></p>
</form>
</div>
</body></html>"""


def wp_admin_page() -> str:
    return """<!DOCTYPE html>
<html>
<head><title>Dashboard &lsaquo; Soleco &#8212; WordPress</title>
<style>body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;margin:0}
#adminmenuback{position:fixed;top:0;bottom:0;left:0;width:160px;background:#1d2327}
#adminmenuback div{color:#c3c4c7;padding:10px 16px;font-size:14px}
#wpcontent{margin-left:180px;padding:20px}
.wrap h1{font-size:23px;font-weight:400}
.card{background:#fff;border:1px solid #c3c4c7;padding:20px;max-width:600px;margin-top:16px}
</style></head>
<body>
<div id="adminmenuback">
<div>Dashboard</div><div>Posts</div><div>Media</div><div>Pages</div>
<div>Comments</div><div>Appearance</div><div>Plugins</div><div>Users</div>
<div>Tools</div><div>Settings</div>
</div>
<div id="wpcontent"><div class="wrap"><h1>Dashboard</h1>
<div class="card"><h2>At a Glance</h2><p>4 Posts &middot; 2 Pages &middot; 1 Comment</p>
<p>WordPress 6.4.3 running <a href="/wp-admin/themes.php">Twenty Twenty-Four</a> theme.</p></div>
<div class="card"><h2>Activity</h2><p>Recently Published: <em>Hello world!</em></p></div>
</div></div>
</body></html>"""


def wp_json_users() -> str:
    import json
    return json.dumps([
        {"id": 1, "name": FAKE_ADMIN_USER, "slug": FAKE_ADMIN_USER,
         "link": "https://example.com/author/" + FAKE_ADMIN_USER},
        {"id": 2, "name": "editor", "slug": "editor",
         "link": "https://example.com/author/editor"},
    ])


def xmlrpc_response() -> str:
    return """<?xml version="1.0" encoding="UTF-8"?>
<methodResponse>
  <fault>
    <value>
      <struct>
        <member><name>faultCode</name><value><int>403</int></value></member>
        <member><name>faultString</name><value><string>Incorrect username or password.</string></value></member>
      </struct>
    </value>
  </fault>
</methodResponse>"""


def phpinfo_page() -> str:
    return """<!DOCTYPE html><html><head><title>phpinfo()</title>
<style>body{font-family:sans-serif}table{border-collapse:collapse;margin:0 auto}
td,th{border:1px solid #000;padding:3px 8px;font-size:12px}
h1{color:#990000}th{background:#9999cc}</style></head><body>
<h1 style="text-align:center">PHP Version 8.2.15</h1>
<table><tr><th colspan="2">System</th></tr>
<tr><td>System</td><td>Linux srv-01 6.5.0-21-generic #21-Ubuntu SMP x86_64</td></tr>
<tr><td>Server API</td><td>FPM/FastCGI</td></tr>
<tr><td>Document Root</td><td>/var/www/html</td></tr>
<tr><td>Loaded Configuration File</td><td>/etc/php/8.2/fpm/php.ini</td></tr>
<tr><td>allow_url_fopen</td><td>On</td></tr>
<tr><td>disable_functions</td><td><i>no value</i></td></tr>
<tr><td>open_basedir</td><td><i>no value</i></td></tr>
</table></body></html>"""


def pma_login_page() -> str:
    return """<!DOCTYPE html><html><head><title>phpMyAdmin</title>
<style>body{background:#e7ebf0;font-family:sans-serif}
#login_form{width:340px;margin:10% auto;background:#fff;border:1px solid #aaa;padding:24px}
h1{font-size:18px}input[type=text],input[type=password]{width:100%;padding:6px;margin:4px 0 12px}
input[type=submit]{background:#3b79b4;color:#fff;border:0;padding:8px 18px;cursor:pointer}
</style></head><body>
<div id="login_form"><h1>phpMyAdmin</h1>
<form method="post" action="/phpmyadmin/index.php" name="login_form">
<label>Username:</label><input type="text" name="pma_username" size="24">
<label>Password:</label><input type="password" name="pma_password" size="24">
<input type="hidden" name="server" value="1">
<input type="submit" value="Log in">
</form></div></body></html>"""


def pma_main_page() -> str:
    return """<!DOCTYPE html><html><head><title>phpMyAdmin</title>
<style>body{font-family:sans-serif;font-size:13px}
#nav{float:left;width:220px;border-right:1px solid #aaa;padding:12px}
#main{margin-left:250px;padding:12px}
table{border-collapse:collapse}td{border:1px solid #999;padding:4px 10px}
</style></head><body>
<div id="nav"><b>soleco_prod</b><ul>
<li>wp_users</li><li>wp_posts</li><li>wp_options</li><li>wp_usermeta</li>
<li>api_tokens</li><li>rpc_nodes</li></ul></div>
<div id="main"><h2>Server: localhost (127.0.0.1 via TCP/IP)</h2>
<p>Server version: 10.6.12-MariaDB-0ubuntu0.22.04.1</p>
<table><tr><td>Database</td><td>Tables</td><td>Rows</td><td>Size</td></tr>
<tr><td>soleco_prod</td><td>6</td><td>14,203</td><td>4.2 MiB</td></tr></table>
</div></body></html>"""


def admin_login_page() -> str:
    return """<!DOCTYPE html><html><head><title>Administration Login</title>
<style>body{background:#2c3e50;font-family:sans-serif}
.box{width:300px;margin:12% auto;background:#fff;padding:30px;border-radius:4px}
h2{margin-top:0;color:#2c3e50}input{width:100%;padding:8px;margin:6px 0;box-sizing:border-box}
button{width:100%;padding:10px;background:#2980b9;color:#fff;border:0;cursor:pointer}
</style></head><body>
<div class="box"><h2>Administration</h2>
<form method="post" action="/administrator/">
<input type="text" name="username" placeholder="Username" autocomplete="off">
<input type="password" name="password" placeholder="Password">
<button type="submit">Sign in</button>
</form></div></body></html>"""


def admin_page() -> str:
    return """<!DOCTYPE html><html><head><title>Admin Panel</title>
<style>body{font-family:sans-serif;margin:0}
header{background:#2c3e50;color:#fff;padding:12px 20px}
nav a{color:#ecf0f1;margin-right:18px;text-decoration:none;font-size:14px}
main{padding:24px}
table{border-collapse:collapse}td,th{border:1px solid #bdc3c7;padding:6px 14px;font-size:13px}
</style></head><body>
<header><b>Control Panel</b> &nbsp;
<nav style="display:inline"><a href="/administrator/users">Users</a>
<a href="/administrator/files">Files</a><a href="/administrator/database">Database</a>
<a href="/administrator/settings">Settings</a><a href="/administrator/logs">Logs</a></nav></header>
<main><h3>System Overview</h3>
<table><tr><th>Service</th><th>Status</th><th>Uptime</th></tr>
<tr><td>web</td><td>running</td><td>34 days</td></tr>
<tr><td>db</td><td>running</td><td>34 days</td></tr>
<tr><td>cache</td><td>running</td><td>12 days</td></tr></table>
</main></body></html>"""


def forbidden_403() -> str:
    return (
        "<html><head><title>403 Forbidden</title></head><body>"
        "<center><h1>403 Forbidden</h1></center>"
        "<hr><center>nginx/1.24.0</center></body></html>"
    )


def actuator_index() -> str:
    import json
    return json.dumps({"_links": {
        "self": {"href": "/actuator"},
        "health": {"href": "/actuator/health"},
        "env": {"href": "/actuator/env"},
        "metrics": {"href": "/actuator/metrics"},
    }})


def actuator_env() -> str:
    import json
    return json.dumps({
        "activeProfiles": ["prod"],
        "propertySources": [
            {"name": "applicationConfig", "properties": {
                "spring.datasource.url": "jdbc:mysql://127.0.0.1:3306/soleco_prod",
                "spring.datasource.username": FAKE_DB_USER,
                "spring.datasource.password": FAKE_DB_PASS,
            }},
            {"name": "systemEnvironment", "properties": {
                "HELIUS_API_KEY": FAKE_API_TOKEN,
            }},
        ],
    })


def es_cat_indices() -> str:
    return (
        "health status index        pri rep docs.count store.size\n"
        "yellow open   app-logs       5   1      48210      38.2mb\n"
        "yellow open   users          1   1       1204       1.1mb\n"
    )


def solr_admin() -> str:
    import json
    return json.dumps({
        "responseHeader": {"status": 0},
        "core": "soleco_prod",
        "lucene": {"solr-spec-version": "9.5.0"},
    })

"""
Honeypot trap surface for the Soleco API.

Serves fake vulnerable surfaces (wp-login, .env, phpinfo, .git,
phpMyAdmin, generic admin console) for unauthenticated probes and
records everything they do to a local SQLite store.

Design invariants (ported from the RootWatch honeypot):
  - Only paths matched by the explicit matcher are claimed — never a
    wildcard or prefix that could shadow a real route added later.
  - Nothing here executes, reads real data, or authenticates for real.
    "Log in" always succeeds; submitted secrets are recorded, never
    reflected back in a response.
  - The trap must never 500 the app — on any internal failure the
    request falls through to the real handlers.
  - Enabled by default; set HONEYPOT_ENABLED=0 to disable.
"""

import os

HONEYPOT_ENABLED = os.getenv("HONEYPOT_ENABLED", "1").lower() not in ("0", "false", "no")

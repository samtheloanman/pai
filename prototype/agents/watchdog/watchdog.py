"""PAI watchdog: a read-only mini-agent.

Checks that the activity log's hash chain is intact and counts actions waiting for the owner. It holds an
'agent' device token, so it can read but never write, send, confirm or pair. Prints one JSON line per check.
Exit codes with --once: 0 intact, 1 chain broken, 2 the box could not be reached or refused the token.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = os.getenv("PAI_URL", "http://app:8088")
TOKEN_FILE = os.getenv("PAI_AGENT_TOKEN_FILE", "/run/secrets/agent_token")
INTERVAL = int(os.getenv("PAI_WATCHDOG_INTERVAL", "3600"))


def http_get(path: str) -> object:
    token = Path(TOKEN_FILE).read_text().strip()
    req = urllib.request.Request(BASE + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def check(get=http_get) -> dict:
    """One report. `get` maps an API path to its decoded JSON body."""
    verdict = get("/api/activity/verify")
    pending = get("/api/actions")
    return {"intact": verdict["intact"] is True, "first_broken": verdict.get("first_broken"),
            "pending_actions": len(pending)}


def run_once(get=http_get, out=sys.stdout) -> int:
    try:
        report = check(get)
    except (OSError, urllib.error.URLError, KeyError, TypeError, ValueError) as e:
        print(json.dumps({"error": type(e).__name__, "detail": str(e)[:200]}), file=out, flush=True)
        return 2
    print(json.dumps(report), file=out, flush=True)
    return 0 if report["intact"] else 1


if __name__ == "__main__":
    if "--once" in sys.argv:
        sys.exit(run_once())
    while True:
        run_once()
        time.sleep(INTERVAL)

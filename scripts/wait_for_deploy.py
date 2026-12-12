"""Wait until a deployed app reports the expected commit from its health check.

Usage: python scripts/wait_for_deploy.py https://liftlog.onrender.com <commit-sha>

Polls <url>/api/health until it answers with status "ok" and "version" equal to the commit,
then exits 0. Exits 1 if that doesn't happen within the time limit. Free Render services sleep
when idle and builds take a few minutes, so errors and old versions are retried, not fatal.
"""

import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable

TIMEOUT_SECONDS = 20 * 60
INTERVAL_SECONDS = 15


def fetch_health(base_url: str) -> dict:
    with urllib.request.urlopen(f"{base_url.rstrip('/')}/api/health", timeout=30) as response:  # noqa: S310
        return json.load(response)


def wait_for(
    base_url: str,
    commit: str,
    fetch: Callable[[str], dict] = fetch_health,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    timeout: float = TIMEOUT_SECONDS,
    interval: float = INTERVAL_SECONDS,
) -> dict | None:
    """The health response once `commit` is live and healthy, or None on timeout."""
    deadline = clock() + timeout
    while True:
        try:
            health = fetch(base_url)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            print(f"Not answering yet: {exc}")
        else:
            live = health.get("version")
            if live == commit and health.get("status") == "ok":
                return health
            print(f"Live version {live!r}, status {health.get('status')!r}; waiting for {commit}")
        if clock() + interval > deadline:
            return None
        sleep(interval)


def main(argv: list[str]) -> int:
    base_url, commit = argv[1], argv[2]
    health = wait_for(base_url, commit)
    if health is None:
        print(f"::error::{commit} wasn't live and healthy at {base_url} after {TIMEOUT_SECONDS}s")
        return 1
    print(f"Live and healthy: {json.dumps(health)}")
    if health.get("cache") != "ok":
        print(f"::warning::Deployed, but the cache is {health.get('cache')!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

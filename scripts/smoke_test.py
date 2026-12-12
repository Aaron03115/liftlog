"""Check that a running LiftLog serves its pages, as a user's browser would.

Usage:
    python scripts/smoke_test.py http://localhost:8000          # full: signs up, uses every page
    python scripts/smoke_test.py https://example.com --read-only  # public pages only

The full run creates a throwaway account, so CI uses it on the Docker container. Against
production, --read-only checks the public pages without creating anything. Unit tests run
against the source folder; this checks the installed app, so it catches files left out of the
package and other problems that only exist once deployed.
"""

import http.cookiejar
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request

PUBLIC_PAGES = {
    "/": "LiftLog",
    "/signup": "Create your account",
    "/login": "Log in",
    "/api/docs": "API documentation",
    "/api/openapi.json": '"openapi"',
    "/static/app.css": "{",
}
CSRF = re.compile(
    r'name="csrf_token" type="hidden" value="([^"]+)"|'
    r'name="csrf_token" value="([^"]+)"'
)


class Session:
    def __init__(self, base_url: str):
        if urllib.parse.urlsplit(base_url).scheme not in ("http", "https"):
            raise ValueError(f"Expected an http(s) URL, got {base_url!r}")
        self.base_url = base_url.rstrip("/")
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def get(self, path: str) -> tuple[int, str, str]:
        return self._open(urllib.request.Request(self.base_url + path))  # noqa: S310 - http(s) only

    def post_form(self, path: str, fields: dict[str, str]) -> tuple[int, str, str]:
        _, page, _ = self.get(path)
        match = CSRF.search(page)
        if not match:
            raise AssertionError(f"No CSRF token on {path}")
        data = urllib.parse.urlencode({"csrf_token": match.group(1) or match.group(2), **fields})
        request = urllib.request.Request(self.base_url + path, data=data.encode())  # noqa: S310
        return self._open(request)

    def _open(self, request) -> tuple[int, str, str]:
        try:
            with self.opener.open(request, timeout=60) as response:  # noqa: S310 - given URL
                return response.status, response.read().decode(), response.url
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode(errors="replace"), request.full_url


def expect(session: Session, path: str, text: str) -> str:
    status, body, _ = session.get(path)
    if status != 200 or text not in body:
        raise AssertionError(f"GET {path}: status {status}, expected text {text!r} missing")
    print(f"ok  GET {path}")
    return body


def run(base_url: str, read_only: bool) -> None:
    session = Session(base_url)
    for path, text in PUBLIC_PAGES.items():
        expect(session, path, text)
    if read_only:
        return

    email = f"smoke-{secrets.token_hex(4)}@example.com"
    password = secrets.token_urlsafe(12)
    status, body, _ = session.post_form(
        "/signup",
        {"display_name": "Smoke Test", "email": email, "password": password, "confirm": password},
    )
    if status != 200 or "Welcome back, Smoke Test" not in body:
        raise AssertionError(f"Sign up failed: status {status}")
    print("ok  POST /signup")

    expect(session, "/calendar", "Plan a workout")
    expect(session, "/progress", "Personal records")
    status, body, url = session.post_form(
        "/workouts/new", {"title": "Smoke test", "scheduled_on": "2026-01-05", "status": "planned"}
    )
    if status != 200 or "/workouts/" not in url or "Log a set" not in body:
        raise AssertionError(f"Planning a workout failed: status {status}, at {url}")
    print(f"ok  POST /workouts/new -> {urllib.parse.urlsplit(url).path}")
    expect(session, "/calendar?month=2026-01", "Smoke test")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    try:
        run(argv[1], read_only="--read-only" in argv[2:])
    except (AssertionError, urllib.error.URLError) as exc:
        print(f"::error::Smoke test failed: {exc}")
        return 1
    print("Smoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

"""The CI deploy job's wait script, with the network and clock replaced."""

import importlib.util
import urllib.error
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "wait_for_deploy.py"
spec = importlib.util.spec_from_file_location("wait_for_deploy", SCRIPT)
wait_for_deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wait_for_deploy)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def run(responses, timeout=100):
    clock = FakeClock()
    answers = iter(responses)

    def fetch(_url):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    result = wait_for_deploy.wait_for(
        "https://app.test", "new", fetch=fetch, sleep=clock.sleep, clock=clock,
        timeout=timeout, interval=10,
    )  # fmt: skip
    return result, clock.now


def test_waits_through_sleeping_service_and_old_version():
    healthy = {"status": "ok", "version": "new", "cache": "ok"}
    result, waited = run(
        [
            urllib.error.URLError("connection refused"),  # waking up
            {"status": "ok", "version": "old", "cache": "ok"},  # old deploy still serving
            {"status": "error", "version": "new", "cache": "ok"},  # new one, database not ready
            healthy,
        ]
    )
    assert result == healthy
    assert waited == 30


def test_gives_up_after_the_timeout():
    old = {"status": "ok", "version": "old", "cache": "ok"}
    result, waited = run([old] * 20, timeout=45)
    assert result is None
    assert waited <= 45


def test_main_reports_failure_with_exit_code(monkeypatch, capsys):
    monkeypatch.setattr(wait_for_deploy, "wait_for", lambda *_: None)
    assert wait_for_deploy.main(["x", "https://app.test", "abc"]) == 1
    assert "::error::abc wasn't live" in capsys.readouterr().out


def test_main_warns_when_the_cache_is_down(monkeypatch, capsys):
    health = {"status": "ok", "version": "abc", "cache": "unavailable"}
    monkeypatch.setattr(wait_for_deploy, "wait_for", lambda *_: health)
    assert wait_for_deploy.main(["x", "https://app.test", "abc"]) == 0
    assert "::warning::Deployed, but the cache is 'unavailable'" in capsys.readouterr().out

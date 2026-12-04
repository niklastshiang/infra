"""Tests for scripts/observatory.py against a stand-in for the Observatory API."""

import http.server
import importlib.util
import json
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
POLL = 0.01  # seconds; shutdown() waits for the server's next poll, half a second by default
_spec = importlib.util.spec_from_file_location(
    "scripts.observatory", ROOT / "scripts" / "observatory.py"
)
assert _spec and _spec.loader
observatory = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(observatory)

LINK = "https://developer.mozilla.org/en-US/observatory/analyze?host=site.test"


def scan(grade="A+", score=105, failed=0, **extra):
    body = {"grade": grade, "score": score, "tests_failed": failed, "details_url": LINK}
    return {**body, **extra}


@pytest.fixture
def observatory_api():
    """A local server. `scan` and `analyze` are (status, body) it answers with."""
    box = {"scan": (200, scan()), "analyze": (200, {"tests": {}}), "calls": []}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def answer(self, key):
            box["calls"].append((self.command, self.path, self.headers["User-Agent"]))
            status, body = box[key]
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):  # the name http.server asks for
            self.answer("scan")

        def do_GET(self):  # the name http.server asks for
            self.answer("analyze")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(POLL,), daemon=True).start()
    box["api"] = f"http://127.0.0.1:{server.server_address[1]}"
    yield box
    server.shutdown()
    server.server_close()


@pytest.fixture
def run(monkeypatch, observatory_api):
    def call(*args: str, api: str | None = None) -> int:
        argv = ["observatory.py", "site.test", "--api", api or observatory_api["api"], *args]
        monkeypatch.setattr(sys, "argv", argv)
        with pytest.raises(SystemExit) as exit_info:
            observatory.main()
        return exit_info.value.code

    return call


def test_an_a_plus_passes(run, observatory_api, capsys):
    assert run() == 0
    out = capsys.readouterr().out
    assert "grade A+, score 105" in out
    assert LINK in out
    assert "failing" not in out
    assert observatory_api["calls"] == [
        ("POST", "/api/v2/scan?host=site.test", "infra-observatory-check")
    ]


def test_an_a_fails_and_names_the_failing_tests(run, observatory_api, capsys):
    observatory_api["scan"] = (200, scan("A", 90, failed=2))
    observatory_api["analyze"] = (
        200,
        {"tests": {"hsts": {"pass": True}, "csp": {"pass": False}, "cookies": {"pass": False}}},
    )
    assert run() == 1
    captured = capsys.readouterr()
    assert "grade A, score 90" in captured.out
    assert "failing tests: cookies, csp" in captured.out
    assert LINK in captured.out
    assert "wanted at least A+" in captured.err


def test_failed_tests_without_names_are_counted(run, observatory_api, capsys):
    observatory_api["scan"] = (200, scan("A", 90, failed=3))
    observatory_api["analyze"] = (500, {})
    assert run() == 1
    assert "3 test(s) failed (names not available)" in capsys.readouterr().out


def test_want_sets_the_bar(run, observatory_api):
    observatory_api["scan"] = (200, scan("B", 70, failed=1))
    assert run("--want", "B") == 0
    assert run("--want", "B+") == 1


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        ((200, b"not json"), ""),
        ((200, ["a list"]), "the answer is not a JSON object"),
        ((200, {"grade": "A+"}), "score"),
        ((200, scan(grade="Z")), "grade or score is not what the API documents"),
        ((200, scan(score="high")), "grade or score is not what the API documents"),
        ((200, scan(details_url=None)), "details_url is not a string"),
        (
            (422, {"error": "invalid-hostname-lookup", "message": "cannot be resolved"}),
            "the API answered status 422",
        ),
    ],
)
def test_a_bad_answer_is_exit_2(run, observatory_api, capsys, answer, why):
    observatory_api["scan"] = answer
    assert run() == 2
    err = capsys.readouterr().err
    assert "could not be done" in err
    assert why in err


def test_an_unknown_grade_as_the_bar_is_refused(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["observatory.py", "site.test", "--want", "Z"])
    monkeypatch.setattr(observatory, "request", lambda *args: pytest.fail("no scan wanted"))
    with pytest.raises(SystemExit) as exit_info:
        observatory.main()
    assert exit_info.value.code == 2


def test_mozilla_is_the_default_address(monkeypatch):
    seen = []

    def fake(method, url):
        seen.append(url)
        raise ValueError("stop")

    monkeypatch.setattr(observatory, "request", fake)
    monkeypatch.setattr(sys, "argv", ["observatory.py", "site.test"])
    with pytest.raises(SystemExit):
        observatory.main()
    assert seen == ["https://observatory-api.mdn.mozilla.net/api/v2/scan?host=site.test"]


def test_an_unreachable_api_is_exit_2(run, capsys):
    assert run(api="http://127.0.0.1:1") == 2  # nothing listens there
    assert "could not be done" in capsys.readouterr().err


def test_trailing_slashes_of_the_api_address_are_dropped(monkeypatch):
    seen = []

    def fake(method, url):
        seen.append((method, url))
        raise ValueError("stop")

    monkeypatch.setattr(observatory, "request", fake)
    monkeypatch.setattr(sys, "argv", ["observatory.py", "site.test", "--api", "http://hostX//"])
    with pytest.raises(SystemExit):
        observatory.main()
    assert seen == [("POST", "http://hostX/api/v2/scan?host=site.test")]

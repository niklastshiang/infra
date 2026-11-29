"""Tests for scripts/notify.py against a stand-in for Telegram."""

import http.server
import importlib.util
import io
import json
import sys
import threading
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("notify", ROOT / "scripts" / "notify.py")
assert _spec and _spec.loader
notify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(notify)

TOKEN = "123456:made-up-for-the-test"
CHAT = "4711"


@pytest.fixture
def telegram():
    """A local server that records what it is sent. `status` is what it answers."""
    box = {"sent": [], "paths": [], "status": 200}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):  # the name http.server asks for
            body = self.rfile.read(int(self.headers["Content-Length"])).decode()
            box["paths"].append(self.path)
            box["sent"].append(urllib.parse.parse_qs(body))
            self.send_response(box["status"])
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    box["api"] = f"http://127.0.0.1:{server.server_address[1]}"
    yield box
    server.shutdown()
    server.server_close()


@pytest.fixture
def run(monkeypatch, tmp_path, telegram):
    state = tmp_path / "watch" / "state.json"

    def call(*problems: str, api: str | None = None) -> int:
        monkeypatch.setenv("TELEGRAM_TOKEN", TOKEN)
        monkeypatch.setenv("TELEGRAM_CHAT", CHAT)
        monkeypatch.setattr(sys, "stdin", io.StringIO("".join(p + "\n" for p in problems)))
        argv = ["notify.py", "--name", "site.test", "--state", str(state)]
        monkeypatch.setattr(sys, "argv", [*argv, "--api", api or telegram["api"]])
        with pytest.raises(SystemExit) as exit_info:
            notify.main()
        return exit_info.value.code

    call.state = state
    return call


def texts(telegram) -> list[str]:
    return [m["text"][0] for m in telegram["sent"]]


def parts(text: str) -> tuple[str, str]:
    opener, second = text.split("\n")  # a message is exactly two lines
    return opener, second


def test_a_new_problem_is_one_message(run, telegram):
    assert run("the site does not answer") == 0
    (text,) = texts(telegram)
    opener, second = parts(text)
    assert opener in notify.OPENERS_NEW
    assert second == "site.test: the site does not answer"
    assert telegram["sent"][0]["chat_id"] == [CHAT]
    assert telegram["paths"] == [f"/bot{TOKEN}/sendMessage"]


def test_no_opener_is_an_alarm():
    for opener in (*notify.OPENERS_NEW, *notify.OPENERS_GONE):
        assert "🚨" not in opener
        assert "alarm" not in opener.lower()
    assert all(o.startswith("🪙 ") for o in notify.OPENERS_NEW)
    assert all(o.startswith("💰 ") for o in notify.OPENERS_GONE)


def test_pick_decides_the_opener():
    got = notify.messages("n", ["old"], ["new"], pick=lambda options: options[-1])
    assert got == [
        ("new", f"{notify.OPENERS_NEW[-1]}\nn: new"),
        ("old", f"{notify.OPENERS_GONE[-1]}\nn, wieder gut: old"),
    ]


def test_the_same_problem_is_not_reported_again(run, telegram):
    run("the site does not answer")
    assert run("the site does not answer") == 0
    assert len(telegram["sent"]) == 1


def test_a_problem_that_is_over_is_one_more_message(run, telegram):
    run("the site does not answer")
    assert run() == 0
    opener, second = parts(texts(telegram)[1])
    assert opener in notify.OPENERS_GONE
    assert second == "site.test, wieder gut: the site does not answer"
    assert run() == 0
    assert len(telegram["sent"]) == 2


def test_each_problem_has_its_own_messages(run, telegram):
    run("a", "b")
    run("b", "c")
    assert [parts(t)[1] for t in texts(telegram)] == [
        "site.test: a",
        "site.test: b",
        "site.test: c",
        "site.test, wieder gut: a",
    ]
    assert json.loads(run.state.read_text()) == ["b", "c"]


def test_a_problem_named_twice_in_one_run_is_one_message(run, telegram):
    run("a", "a", "  ", "a ")
    assert [parts(t)[1] for t in texts(telegram)] == ["site.test: a"]


def test_a_message_that_could_not_be_sent_is_tried_again(run, telegram, capsys):
    telegram["status"] = 500
    assert run("a") == 1
    assert "could not be sent (status 500)" in capsys.readouterr().err
    assert json.loads(run.state.read_text()) == []
    telegram["status"] = 200
    assert run("a") == 0
    assert parts(texts(telegram)[-1])[1] == "site.test: a"


def test_a_solved_message_that_could_not_be_sent_is_tried_again(run, telegram):
    run("a")
    telegram["status"] = 500
    assert run() == 1
    assert json.loads(run.state.read_text()) == ["a"]
    telegram["status"] = 200
    assert run() == 0
    assert parts(texts(telegram)[-1])[1] == "site.test, wieder gut: a"


def test_the_token_never_appears_in_the_output(run, telegram, capsys):
    telegram["status"] = 403
    run("a")
    run("b", api="http://127.0.0.1:1")  # nothing listens there
    out = capsys.readouterr()
    assert "could not be sent" in out.err
    assert TOKEN not in out.err + out.out
    assert "made-up" not in out.err + out.out


def test_without_the_token_the_script_cannot_run(run, monkeypatch, capsys, telegram):
    monkeypatch.setattr(sys, "stdin", io.StringIO("a\n"))
    monkeypatch.setattr(sys, "argv", ["notify.py", "--name", "x", "--state", str(run.state)])
    monkeypatch.delenv("TELEGRAM_TOKEN", raising=False)
    monkeypatch.setenv("TELEGRAM_CHAT", CHAT)
    with pytest.raises(SystemExit) as exit_info:
        notify.main()
    assert exit_info.value.code == 2
    assert telegram["sent"] == []


@pytest.mark.parametrize("content", ["not json", '{"a": 1}', "[1, 2]"])
def test_an_unreadable_state_counts_as_nothing_reported(run, telegram, content):
    run.state.parent.mkdir(parents=True)
    run.state.write_text(content)
    assert run("a") == 0
    assert [parts(t)[1] for t in texts(telegram)] == ["site.test: a"]
    assert json.loads(run.state.read_text()) == ["a"]

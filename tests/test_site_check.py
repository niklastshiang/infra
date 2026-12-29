"""Tests for scripts/site_check.py against a local server that is right once and wrong in each
way once."""

import datetime
import http.server
import importlib.util
import json
import socket
import ssl
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
POLL = 0.01  # seconds; shutdown() waits for the server's next poll, half a second by default
_spec = importlib.util.spec_from_file_location(
    "scripts.site_check", ROOT / "scripts" / "site_check.py"
)
assert _spec and _spec.loader
site_check = importlib.util.module_from_spec(_spec)
sys.modules["site_check"] = site_check  # needed for @dataclass
_spec.loader.exec_module(site_check)

NAME = "site.test"
ALIAS = "www.site.test"
CSP = "default-src 'none'; style-src 'self'; img-src 'self'"
HEADERS = {
    "Strict-Transport-Security": "max-age=300",
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
}
POLICY_HOST = "mta-sts.site.test"
POLICY = b"version: STSv1\r\nmode: testing\r\nmx: *.mail.test\r\nmax_age: 86400\r\n"
FULL_HSTS = "max-age=63072000; includeSubDomains; preload"
SITE = {
    "domain": NAME,
    "aliases": [ALIAS],
    "headers": HEADERS,
    "redirects": [{"from": "/now", "to": "/jetzt/"}],
    "error_pages": [{"path": "/en/", "page": "/en/404.html"}, {"path": "/", "page": "/404.html"}],
    "immutable": ["/css/site.min.*.css", "*_hu_*"],
    "short_cache": ["/fonts/*"],
}
PAGE = (
    b'<html><link rel=stylesheet href="/css/site.min.abc.css"><link href="/fonts/a.woff2">'
    b'<img src="/hero_hu_1.webp" srcset="/hero_hu_2.webp 2x, /hero_hu_3.webp 3x">'
    b'<a href="https://example.org/x">out</a><a href="//cdn.example.org/y">cdn</a>'
    b'<a href="/jetzt/#top">now</a></html>'
)
EN_PAGE = b"<html>English</html>"
TEXT = b"\x1b[1mtshia.ng\x1b[0m\n"
TEAPOT = b"  _\n (_)\n418 I'm a teapot\n"
PLAIN = "text/plain; charset=utf-8"
HTML = "text/html; charset=utf-8"


def handler_for(faults: set[str], plain: bool):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the test output quiet
            pass

        def answer(self, status, body=b"", **extra):
            self.send_response_only(status)
            headers = dict(HEADERS)
            if "header-missing" in faults:
                del headers["X-Content-Type-Options"]
            if "header-wrong" in faults:
                headers["Strict-Transport-Security"] = "max-age=1"
            if "inline-script" in faults:
                headers["Content-Security-Policy"] = CSP + "; script-src 'self' 'unsafe-inline'"
            if "server-header" in faults:
                headers["Server"] = "Caddy"
            headers.update(extra)
            headers["Content-Length"] = str(len(body))
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def policy(self, path):
            if path == "/.well-known/mta-sts.txt":
                if "policy-redirect" in faults:
                    return self.answer(301, Location=f"https://{NAME}/")
                body = POLICY
                if "policy-lf" in faults:
                    body = POLICY.replace(b"\r\n", b"\n")
                if "policy-mx" in faults:
                    body = POLICY.replace(b"*.mail.test", b"*.other.test")
                kind = "text/html" if "policy-type" in faults else "text/plain; charset=utf-8"
                return self.answer(200, body, **{"Content-Type": kind})
            if "policy-everywhere" in faults:
                return self.answer(200, POLICY)
            return self.answer(404)

        def teapot(self):
            if "teapot-200" in faults:
                return self.answer(200, TEAPOT, **{"Content-Type": PLAIN})
            body = b"a teapot" if "teapot-body" in faults else TEAPOT
            kind = HTML if "teapot-type" in faults else PLAIN
            return self.answer(418, body, **{"Content-Type": kind})

        def page(self, path, body):
            """A page that may have a text for curl (the site's `curl` entry)."""
            if "curl" not in faults:
                return self.answer(200, body, **{"Content-Type": HTML})
            vary = {} if "curl-no-vary" in faults else {"Vary": "User-Agent"}
            agent = self.headers.get("User-Agent", "")
            by_curl = agent.startswith("curl/") and "curl-ignored" not in faults
            if path == "/" and (by_curl or "curl-always" in faults):
                kind = HTML if "curl-type" in faults else PLAIN
                return self.answer(200, TEXT, **{"Content-Type": kind}, **vary)
            if path == "/en/" and by_curl and "curl-missing-404" in faults:
                return self.answer(404, b"not found", **vary)
            return self.answer(200, body, **{"Content-Type": HTML}, **vary)

        def do_GET(self):  # the name http.server asks for
            host = self.headers.get("Host", "")
            path = self.path
            agent = self.headers.get("User-Agent", "")
            by_curl = agent.startswith("curl/") and "curl-http-redirect" not in faults
            if plain and "curl" in faults and path == "/" and by_curl:
                kind = HTML if "curl-type" in faults else PLAIN
                return self.answer(200, TEXT, **{"Content-Type": kind, "Vary": "User-Agent"})
            if plain and "curl-http-everyone" in faults and path == "/":
                return self.answer(200, TEXT, **{"Content-Type": PLAIN, "Vary": "User-Agent"})
            if plain and "curl-http-missing" in faults and path == "/en/":
                return self.answer(200, EN_PAGE, **{"Content-Type": HTML})
            if plain:
                status = 308 if "http-308" in faults else 301
                return self.answer(status, Location=f"https://{host}{path}")
            if host == POLICY_HOST and not plain:
                return self.policy(path)
            if host == ALIAS:
                target = (
                    "https://elsewhere.test/"
                    if "alias-wrong" in faults
                    else f"https://{NAME}{path}"
                )
                # Another site's headers on the alias (found by the security review, 2026-11-28).
                extra = {}
                if "alias-headers" in faults:
                    extra["Strict-Transport-Security"] = FULL_HSTS
                return self.answer(301, Location=target, **extra)
            if path in ("/teapot", "/teapot/") and "teapot" in faults:
                return self.teapot()
            if "empty" in faults and path not in ("/now", "/now/"):
                return self.answer(404)
            if path == "/" and self.headers.get("Accept-Encoding", "") != "identity":
                extra = {}
                asked = self.headers.get("Accept-Encoding", "")
                if asked in ("zstd", "gzip") and "no-compression" not in faults:
                    extra["Content-Encoding"] = asked
                return self.answer(200, PAGE, **extra)
            if path == "/" and "page-cached" in faults:
                return self.answer(200, PAGE, **{"Cache-Control": "max-age=31536000"})
            if path in ("/", "/en/"):
                return self.page(path, PAGE if path == "/" else EN_PAGE)
            if path == "/terminal.txt":
                return self.answer(200, TEXT, **{"Content-Type": PLAIN})
            if path in ("/now", "/now/"):
                if "redirect-status" in faults:
                    return self.answer(302, Location="/jetzt/")
                target = "/elsewhere/" if "redirect-target" in faults else "/jetzt/"
                return self.answer(301, Location=target)
            if path.startswith("/css/") or "_hu_" in path:
                cache = "max-age=60" if "immutable-wrong" in faults else site_check.IMMUTABLE
                return self.answer(200, b"x", **{"Cache-Control": cache})
            if path.startswith("/fonts/"):
                extra = {} if "font-uncached" in faults else {"Cache-Control": "max-age=259200"}
                return self.answer(200, b"x", **extra)
            if path == "/.well-known/security.txt":
                kind = "text/html" if "security-txt-type" in faults else "text/plain; charset=utf-8"
                return self.answer(200, b"Contact: x", **{"Content-Type": kind})
            if path == "/404.html":
                return self.answer(200, b"nicht gefunden")
            if path == "/en/404.html":
                return self.answer(200, b"not found")
            if "missing-is-200" in faults:
                return self.answer(200, b"nicht gefunden")
            body = b"not found" if path.startswith("/en/") else b"nicht gefunden"
            if "missing-wrong-page" in faults:
                body = b"something else"
            return self.answer(404, body)

    return Handler


@pytest.fixture(scope="session")
def certificate(tmp_path_factory):
    folder = tmp_path_factory.mktemp("tls")
    key, cert = folder / "key.pem", folder / "cert.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30",
         "-keyout", str(key), "-out", str(cert), "-subj", f"/CN={NAME}",
         "-addext", f"subjectAltName=DNS:{NAME},DNS:{ALIAS},DNS:{POLICY_HOST}"],
        check=True, capture_output=True,
    )  # fmt: skip
    return key, cert


@pytest.fixture
def serve(certificate):
    servers = []

    def start(*faults: str):
        key, cert = certificate
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        weak = ":AES128-GCM-SHA256" if "weak-suite" in faults else ""
        context.set_ciphers("ECDHE+AESGCM:ECDHE+CHACHA20" + weak)
        ports = []
        for plain in (True, False):
            server = http.server.ThreadingHTTPServer(
                ("127.0.0.1", 0), handler_for(set(faults), plain)
            )
            if not plain:
                server.socket = context.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, args=(POLL,), daemon=True).start()
            servers.append(server)
            ports.append(server.server_address[1])
        return site_check.Where("127.0.0.1", ports[0], ports[1], str(cert))

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def problems(where, site=SITE, min_days=14) -> list[str]:
    return site_check.check_site(where, site, min_days)


def test_a_site_that_does_everything_right_has_no_problem(serve):
    assert problems(serve()) == []


@pytest.mark.parametrize(
    ("fault", "says"),
    [
        ("header-missing", "header X-Content-Type-Options is None, expected 'nosniff'"),
        ("header-wrong", "header Strict-Transport-Security is 'max-age=1', expected 'max-age=300'"),
        ("inline-script", "Content-Security-Policy: script-src allows 'unsafe-inline'"),
        ("server-header", "sends a Server header"),
        ("no-compression", "asked for zstd, got None"),
        ("page-cached", "the page is cached for 31536000 s"),
        ("redirect-status", "/now: status 302 to '/jetzt/', expected 301 to '/jetzt/'"),
        ("redirect-target", "https://site.test/now/: status 301 to '/elsewhere/'"),
        ("immutable-wrong", "/css/site.min.abc.css: Cache-Control is 'max-age=60'"),
        ("immutable-wrong", "https://site.test/hero_hu_3.webp: Cache-Control is 'max-age=60'"),
        ("font-uncached", "/fonts/a.woff2: Cache-Control is None, expected a few days"),
        ("security-txt-type", "security.txt: Content-Type is 'text/html'"),
        ("missing-is-200", "status 200, expected 404"),
        ("missing-wrong-page", "/en/this-path-does-not-exist-c4e1: is not the page /en/404.html"),
        ("missing-wrong-page", "test/this-path-does-not-exist-c4e1: is not the page /404.html"),
        ("http-308", "http://site.test/: status 308 to 'https://site.test/', expected 301"),
        ("alias-wrong", "https://www.site.test/some/path: status 301 to 'https://elsewhere.test/'"),
        ("alias-headers", "site.test/some/path: header Strict-Transport-Security is 'max-age=63"),
        ("weak-suite", "accepts the weak suite AES128-GCM-SHA256"),
    ],
)  # fmt: skip
def test_each_fault_is_named(serve, fault, says):
    found = problems(serve(fault))
    assert any(says in problem for problem in found), found


def test_a_fault_shows_on_error_pages_and_redirects_too(serve):
    found = problems(serve("header-missing"))
    # the page, two 404s, /now, /now/, the alias
    assert sum("X-Content-Type-Options" in p for p in found) == 6


def test_a_certificate_that_ends_soon_is_a_problem(serve):
    found = problems(serve(), min_days=60)
    assert any("the certificate has" in p and "day(s) left" in p for p in found), found


def test_a_site_that_is_down_is_one_problem(serve):
    where = serve()
    where.https_port = 1  # nothing listens there
    found = problems(where)
    assert any("does not answer" in p for p in found), found
    assert any("TLS 1.3 is refused" in p for p in found), found


def test_an_old_tls_version_that_is_accepted_is_a_problem(serve, monkeypatch):
    real = site_check.handshake

    def accepts_everything(where, name, version, ciphers=None):
        if version < ssl.TLSVersion.TLSv1_2:
            return "TLSv1.1", "AES128-SHA", {}
        return real(where, name, version, ciphers)

    monkeypatch.setattr(site_check, "handshake", accepts_everything)
    found = problems(serve())
    assert "https://site.test: TLS 1.0 is accepted" in found
    assert "https://site.test: TLS 1.1 is accepted" in found


def test_a_tls_1_2_suite_outside_the_profile_is_a_problem(serve, monkeypatch):
    real = site_check.handshake

    def cbc(where, name, version, ciphers=None):
        if version == ssl.TLSVersion.TLSv1_2 and ciphers is None:
            return "TLSv1.2", "ECDHE-RSA-AES128-SHA", {}
        return real(where, name, version, ciphers)

    monkeypatch.setattr(site_check, "handshake", cbc)
    assert "https://site.test: TLS 1.2 uses the suite ECDHE-RSA-AES128-SHA" in problems(serve())


def test_the_server_really_refuses_old_tls(serve):
    assert site_check.handshake(serve(), NAME, ssl.TLSVersion.TLSv1_1) is None


NO_RULE = "the policy has neither default-src nor script-src, so any script may run"
UNSAFE_INLINE = ["script-src allows 'unsafe-inline'"]


@pytest.mark.parametrize(
    ("policy", "found"),
    [
        ("default-src 'none'; style-src 'self'", []),
        ("default-src 'none'; script-src 'self'", []),
        ("default-src 'self'", []),
        ("default-src 'none'; script-src 'self' 'unsafe-inline'", UNSAFE_INLINE),
        ("default-src 'none'; script-src 'unsafe-eval'", ["script-src allows 'unsafe-eval'"]),
        ("default-src 'none'; script-src https://cdn.test", ["script-src allows https://cdn.test"]),
        ("default-src *", ["default-src allows *"]),
        ("default-src 'none'; script-src-elem 'self' data:", ["script-src-elem allows data:"]),
        ("style-src 'self'", [NO_RULE]),
        ("default-src 'none'; ; script-src 'self'", []),
    ],
)  # fmt: skip
def test_what_a_policy_allows_scripts(policy, found):
    assert site_check.script_problems(policy) == found


def test_only_the_sites_own_paths_are_followed():
    assert site_check.linked_paths(PAGE) == {
        "/css/site.min.abc.css", "/fonts/a.woff2", "/hero_hu_1.webp", "/hero_hu_2.webp",
        "/hero_hu_3.webp", "/jetzt/",
    }  # fmt: skip


def test_days_left_counts_whole_days():
    now = datetime.datetime(2026, 11, 26, 12, 0, tzinfo=datetime.UTC)
    assert site_check.days_left({"notAfter": "Dec 10 12:00:00 2026 GMT"}, now) == 14
    assert site_check.days_left({"notAfter": "Nov 25 12:00:00 2026 GMT"}, now) == -1


def run_main(monkeypatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", ["site_check.py", *args])
    with pytest.raises(SystemExit) as exit_info:
        site_check.main()
    return exit_info.value.code


def arguments(where, path) -> list[str]:
    return [str(path), "--connect", where.address, "--http-port", str(where.http_port),
            "--https-port", str(where.https_port), "--cafile", where.cafile]  # fmt: skip


def test_the_command_passes_a_good_site(serve, tmp_path, monkeypatch, capsys):
    path = tmp_path / "expect.json"
    path.write_text(json.dumps({"sites": [SITE]}))
    assert run_main(monkeypatch, *arguments(serve(), path)) == 0
    assert "site.test answers as expected" in capsys.readouterr().out


def test_the_command_names_every_difference(serve, tmp_path, monkeypatch, capsys):
    path = tmp_path / "expect.json"
    path.write_text(json.dumps({"sites": [SITE]}))
    assert run_main(monkeypatch, *arguments(serve("server-header"), path)) == 1
    assert "sends a Server header" in capsys.readouterr().err


@pytest.mark.parametrize("content", [None, "not json", "{}", "[]"])
def test_the_command_cannot_run_without_a_readable_file(tmp_path, monkeypatch, capsys, content):
    path = tmp_path / "expect.json"
    if content is not None:
        path.write_text(content)
    assert run_main(monkeypatch, str(path)) == 2
    assert "cannot read" in capsys.readouterr().err


def test_a_site_needs_only_its_domain(serve):
    assert problems(serve(), {"domain": NAME}) == []


EMPTY = {**SITE, "empty": True}


def test_a_site_without_files_is_checked_for_everything_but_its_pages(serve):
    assert problems(serve("empty"), EMPTY) == []


def test_a_site_without_files_still_shows_a_wrong_header(serve):
    found = problems(serve("empty", "header-missing"), EMPTY)
    assert sum("X-Content-Type-Options" in p for p in found) == 4  # the 404, /now, /now/, the alias


def test_a_site_without_files_still_shows_a_wrong_redirect(serve):
    found = problems(serve("empty", "redirect-status", "http-308", "alias-wrong"), EMPTY)
    assert len(found) == 4, found  # /now, /now/, http, the alias


def test_a_site_that_has_files_is_not_taken_for_one_without(serve):
    assert "https://site.test/: status 200, expected 404" in problems(serve(), EMPTY)


def test_a_site_that_lost_its_files_is_a_problem(serve):
    assert "https://site.test/: status 404, expected 200" in problems(serve("empty"))


def test_the_command_says_what_it_did_not_check(serve, tmp_path, monkeypatch, capsys):
    path = tmp_path / "expect.json"
    path.write_text(json.dumps({"sites": [EMPTY]}))
    assert run_main(monkeypatch, *arguments(serve("empty"), path)) == 0
    assert capsys.readouterr().out == (
        "site_check: site.test answers as expected (nothing uploaded yet: pages not checked)\n"
    )


MTA_SITE = {**SITE, "mta_sts": {"mode": "testing", "mx": ["*.mail.test"], "max_age": 86400}}


def test_a_site_with_a_right_policy_has_no_problem(serve):
    assert problems(serve(), MTA_SITE) == []


def test_the_policy_is_built_from_the_entry():
    entry = {"mode": "enforce", "mx": ["a.test", "*.b.test"], "max_age": 5}
    assert site_check.mta_sts_policy(entry) == (
        b"version: STSv1\r\nmode: enforce\r\nmx: a.test\r\nmx: *.b.test\r\nmax_age: 5\r\n"
    )


@pytest.mark.parametrize(
    ("fault", "says"),
    [
        ("policy-redirect", "mta-sts.txt: status 301, expected 200"),
        ("policy-redirect", "mta-sts.txt: redirects"),
        ("policy-type", "mta-sts.txt: Content-Type is 'text/html'"),
        ("policy-lf", "mta-sts.txt: the policy is"),
        ("policy-mx", "mta-sts.txt: the policy is"),
        ("policy-everywhere", "https://mta-sts.site.test/: status 200, expected 404"),
        ("header-missing", "mta-sts.txt: header X-Content-Type-Options is None"),
        ("header-missing", "https://mta-sts.site.test/: header X-Content-Type-Options is None"),
    ],
)
def test_each_policy_fault_is_named(serve, fault, says):
    found = problems(serve(fault), MTA_SITE)
    assert any(says in problem for problem in found), found


def test_a_site_without_an_entry_is_not_asked_for_a_policy(serve):
    assert not any("mta-sts" in p for p in problems(serve("policy-everywhere")))


TEAPOT_SITE = {**SITE, "teapot": True}


def test_a_site_with_a_teapot_has_no_problem(serve):
    assert problems(serve("teapot"), TEAPOT_SITE) == []


@pytest.mark.parametrize(
    ("fault", "says"),
    [
        ("teapot-200", "https://site.test/teapot: status 200, expected 418"),
        ("teapot-200", "https://site.test/teapot/: status 200, expected 418"),
        ("teapot-type", "/teapot: Content-Type is 'text/html; charset=utf-8'"),
        ("teapot-body", '/teapot: the body does not say "418 I\'m a teapot"'),
        ("header-missing", "/teapot: header X-Content-Type-Options is None"),
    ],
)
def test_each_teapot_fault_is_named(serve, fault, says):
    found = problems(serve("teapot", fault), TEAPOT_SITE)
    assert any(says in problem for problem in found), found


def test_a_site_without_the_teapot_has_none(serve):
    found = problems(serve("teapot"))
    assert "https://site.test/teapot: status 418, but the site has no teapot" in found


def test_a_site_without_files_still_has_its_teapot(serve):
    assert problems(serve("empty", "teapot"), {**TEAPOT_SITE, "empty": True}) == []
    found = problems(serve("empty"), {**TEAPOT_SITE, "empty": True})
    assert "https://site.test/teapot: status 404, expected 418" in found


CURL_SITE = {**SITE, "curl": {"/": "/terminal.txt", "/en/": "/en/terminal.txt"}}


def test_a_site_with_a_text_for_curl_has_no_problem(serve):
    assert problems(serve("curl"), CURL_SITE) == []


@pytest.mark.parametrize(
    ("fault", "says"),
    [
        ("curl-ignored", "https://site.test/: curl does not get /terminal.txt"),
        ("curl-always", "https://site.test/: a browser gets 'text/plain; charset=utf-8'"),
        ("curl-type", "https://site.test/: Content-Type for curl is 'text/html; charset=utf-8'"),
        ("curl-no-vary", "https://site.test/: Vary for a browser is None, expected User-Agent"),
        ("curl-no-vary", "https://site.test/: Vary for curl is None, expected User-Agent"),
        ("curl-no-vary", "https://site.test/en/: Vary for curl is None, expected User-Agent"),
        ("curl-missing-404", "https://site.test/en/: status 404 for curl, expected 200"),
        ("curl-missing-404", "https://site.test/en/: curl does not get the page"),
        ("header-missing", "https://site.test/en/: header X-Content-Type-Options is None"),
        ("curl-http-redirect", "http://site.test/: status 301 for curl, expected 200"),
        ("curl-type", "http://site.test/: Content-Type for curl is 'text/html; charset=utf-8'"),
        ("header-missing", "http://site.test/: header X-Content-Type-Options is None"),
        ("curl-http-everyone", "http://site.test/: status 200 for a browser, expected 301"),
        ("curl-http-missing", "http://site.test/en/: status 200 for curl, expected 301"),
    ],
)
def test_each_curl_fault_is_named(serve, fault, says):
    found = problems(serve("curl", fault), CURL_SITE)
    assert any(says in problem for problem in found), found


def test_vary_may_name_more_than_the_user_agent():
    answer = site_check.Answer(200, {"vary": "Accept-Encoding, user-agent"})
    assert site_check.varies_by_agent(answer)
    assert not site_check.varies_by_agent(site_check.Answer(200, {"vary": "Accept-Encoding"}))


def test_a_site_without_files_is_not_asked_for_its_text(serve):
    assert problems(serve("empty", "curl"), {**CURL_SITE, "empty": True}) == []


def run_main_with_fake_check(monkeypatch, tmp_path, outcomes, *args):
    """Run main() with check_site replaced; returns the exit code and what check_site got."""
    path = tmp_path / "expect.json"
    path.write_text(json.dumps({"sites": [{"domain": d} for d in outcomes]}))
    calls = []

    def fake(where, site, min_days):
        calls.append((where, site["domain"], min_days))
        return outcomes[site["domain"]]

    monkeypatch.setattr(site_check, "check_site", fake)
    return run_main(monkeypatch, str(path), *args), calls


def test_the_command_defaults_to_the_usual_ports_and_fourteen_days(monkeypatch, tmp_path):
    code, calls = run_main_with_fake_check(monkeypatch, tmp_path, {"a.test": []})
    assert code == 0
    assert calls == [(site_check.Where(None, 80, 443, None), "a.test", 14)]


def test_the_command_hands_its_options_on_as_numbers(monkeypatch, tmp_path):
    options = ["--connect", "10.0.0.1", "--http-port", "8080", "--https-port", "8443",
               "--cafile", "root.crt", "--min-cert-days", "30"]  # fmt: skip
    code, calls = run_main_with_fake_check(monkeypatch, tmp_path, {"a.test": []}, *options)
    assert code == 0
    assert calls == [(site_check.Where("10.0.0.1", 8080, 8443, "root.crt"), "a.test", 30)]


def test_the_command_reports_each_site_and_each_problem_on_its_stream(
    monkeypatch, tmp_path, capsys
):
    outcomes = {"a.test": ["first", "second"], "b.test": [], "c.test": ["third"]}
    code, _ = run_main_with_fake_check(monkeypatch, tmp_path, outcomes)
    captured = capsys.readouterr()
    assert code == 1
    assert captured.err == "site_check: first\nsite_check: second\nsite_check: third\n"
    assert captured.out == "site_check: b.test answers as expected\n"


def test_the_command_fails_when_only_the_first_site_has_a_problem(monkeypatch, tmp_path):
    code, _ = run_main_with_fake_check(monkeypatch, tmp_path, {"a.test": ["x"], "b.test": []})
    assert code == 1


def test_the_command_says_nothing_about_files_for_a_site_that_has_some(
    monkeypatch, tmp_path, capsys
):
    run_main_with_fake_check(monkeypatch, tmp_path, {"a.test": []})
    assert capsys.readouterr().out == "site_check: a.test answers as expected\n"


def test_the_command_names_the_file_it_cannot_read(tmp_path, monkeypatch, capsys):
    path = tmp_path / "missing.json"
    assert run_main(monkeypatch, str(path)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith(f"site_check: cannot read {path}: ")


# The tests below run the checks against a scripted `fetch`: no server, so every argument a check
# passes and every message it builds can be compared exactly.

GOOD = {key.lower(): value for key, value in HEADERS.items()}
BROWSER = site_check.BROWSER_AGENT
CURL = site_check.CURL_AGENT
TEXT_HEADERS = {"content-type": PLAIN, "vary": "User-Agent"}
HTML_HEADERS = {"content-type": HTML, "vary": "User-Agent"}
SHORT_MAX = site_check.SHORT_CACHE_MAX


class Script:
    """A stand-in for `fetch`: answers from a table and remembers every request."""

    def __init__(self, routes, default):
        self.routes = routes
        self.default = default
        self.calls = []

    def __call__(self, where, scheme, name, path, accept_encoding="", user_agent=""):
        key = (scheme, name, path, accept_encoding, user_agent)
        self.calls.append(key)
        return self.routes.get(key, self.default)


def scripted(monkeypatch, routes, default=None):
    script = Script(routes, default or site_check.Answer(404, dict(GOOD)))
    monkeypatch.setattr(site_check, "fetch", script)
    return script


def run_check(check, site):
    report = site_check.Report()
    check(report, site_check.Where("127.0.0.1", 1, 2, None), site)
    return report.problems


def https(path, name=NAME, enc="", ua=""):
    return ("https", name, path, enc, ua)


def http_(path, ua="", name=NAME):
    return ("http", name, path, "", ua)


def answer(status=200, body=b"", **headers):
    return site_check.Answer(status, {k.replace("_", "-"): v for k, v in headers.items()}, body)


def test_location_matches_the_target_itself_or_the_same_target_on_https():
    assert site_check.location_matches("/jetzt/", NAME, "/jetzt/")
    assert site_check.location_matches("https://site.test/jetzt/", NAME, "/jetzt/")
    assert not site_check.location_matches("https://other.test/jetzt/", NAME, "/jetzt/")
    assert not site_check.location_matches("http://site.test/jetzt/", NAME, "/jetzt/")
    assert not site_check.location_matches("", NAME, "/jetzt/")


def test_content_type_and_vary_read_missing_headers_as_empty():
    assert site_check.content_type(site_check.Answer(200, {})) == ""
    assert site_check.content_type(site_check.Answer(200, {"content-type": "Text/HTML; A=b"})) == (
        "text/html;a=b"
    )
    assert not site_check.varies_by_agent(site_check.Answer(200, {}))
    assert site_check.varies_by_agent(
        site_check.Answer(200, {"vary": "Accept-Encoding,user-agent"})
    )


def test_linked_paths_survive_bytes_that_are_not_utf8():
    assert site_check.linked_paths(b'<a href="/ok\xff">\xfe<img src="/b">') == {"/ok�", "/b"}


@pytest.mark.parametrize(
    ("html", "found"),
    [
        (b'<img srcset="/a 1x,/b 2x">', {"/a", "/b"}),
        (b'<img srcset="/a 1x, /b 2x,">', {"/a", "/b"}),
        (b'<img srcset="/a,">', {"/a"}),
        (b"<a href=/bare>", {"/bare"}),
        (b"<a href = '/spaced?x=1#y'>", {"/spaced"}),
        (b'<a href="/a#b?c">', {"/a"}),
        (b'<a href="/a?b#c">', {"/a"}),
    ],
)
def test_linked_paths_in_odd_attribute_forms(html, found):
    assert site_check.linked_paths(html) == found


def test_a_policy_with_only_script_src_is_complete():
    assert site_check.script_problems("script-src 'self'") == []
    assert site_check.script_problems("script-src 'unsafe-eval'") == [
        "script-src allows 'unsafe-eval'"
    ]


def test_script_problems_checks_every_script_directive_in_order():
    policy = "default-src *; script-src-attr 'unsafe-inline'; script-src-elem data:; script-src a:"
    assert site_check.script_problems(policy) == [
        "script-src allows a:",
        "script-src-elem allows data:",
        "script-src-attr allows 'unsafe-inline'",
    ]
    assert site_check.script_problems("default-src *; script-src 'self'") == []
    assert site_check.script_problems("default-src *; script-src-attr 'none'") == [
        "default-src allows *"
    ]


def test_headers_problems_name_the_address_they_were_found_at():
    report = site_check.Report()
    answer_ = site_check.Answer(
        200, {"server": "x", "content-security-policy": "default-src *"}, b""
    )
    site_check.check_headers(report, "https://a.test/p", answer_, {})
    assert report.problems == [
        "https://a.test/p: sends a Server header",
        "https://a.test/p: Content-Security-Policy: default-src allows *",
    ]


# fetch, against a server that writes down the request bytes it gets


def raw_server(response: bytes):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    requests = []

    def serve_once():
        conn, _ = listener.accept()
        data = b""
        while b"\r\n\r\n" not in data:
            data += conn.recv(4096)
        requests.append(data)
        conn.sendall(response)
        conn.close()
        listener.close()

    threading.Thread(target=serve_once, daemon=True).start()
    return listener.getsockname()[1], requests


RAW_ANSWER = (
    b"HTTP/1.1 203 Odd\r\nSet-Cookie: a=1\r\nsEt-cookie: b=2\r\nX-Y: z\r\n"
    b"Content-Length: 2\r\nConnection: close\r\n\r\nhi"
)


def test_fetch_sends_host_and_identity_and_no_user_agent_by_default():
    port, requests = raw_server(RAW_ANSWER)
    got = site_check.fetch(site_check.Where("127.0.0.1", port), "http", NAME, "/p?q=1")
    request = requests[0]
    assert request.startswith(b"GET /p?q=1 HTTP/1.1\r\n")
    assert b"\r\nHost: site.test\r\n" in request
    assert b"\r\nAccept-Encoding: identity\r\n" in request
    assert b"user-agent" not in request.lower()
    assert got.status == 203
    assert got.body == b"hi"
    assert got.headers["set-cookie"] == "a=1, b=2"
    assert got.headers["x-y"] == "z"


def test_fetch_sends_the_encoding_and_the_agent_it_is_given():
    port, requests = raw_server(RAW_ANSWER)
    site_check.fetch(
        site_check.Where("127.0.0.1", port), "http", NAME, "/", "zstd", user_agent="agent/1"
    )
    assert b"\r\nAccept-Encoding: zstd\r\n" in requests[0]
    assert b"\r\nUser-Agent: agent/1\r\n" in requests[0]


def test_fetch_and_handshake_connect_to_the_address_but_ask_for_the_name(serve, monkeypatch):
    chosen = []

    class Spy(ssl.SSLContext):
        def set_ciphers(self, ciphers):
            chosen.append(ciphers)
            super().set_ciphers(ciphers)

    class SpyWhere(site_check.Where):
        def context(self):
            context = Spy(ssl.PROTOCOL_TLS_CLIENT)
            context.load_verify_locations(self.cafile)
            return context

    base = serve()
    where = SpyWhere(base.address, base.http_port, base.https_port, base.cafile)
    seen = []
    real = socket.create_connection

    def spy(address, *args, **kwargs):
        seen.append(address)
        return real(address, *args, **kwargs)

    monkeypatch.setattr(site_check.socket, "create_connection", spy)
    assert site_check.fetch(where, "https", NAME, "/").status == 200
    version, suite, certificate_ = site_check.handshake(where, NAME, ssl.TLSVersion.TLSv1_3)
    assert version == "TLSv1.3"
    assert suite
    assert "notAfter" in certificate_
    version, suite, _ = site_check.handshake(where, NAME, ssl.TLSVersion.TLSv1_2)
    assert version == "TLSv1.2"
    assert suite in site_check.TLS12_SUITES
    assert seen == [("127.0.0.1", where.https_port)] * 3
    # this computer's own rules are loosened only for versions before TLS 1.2
    assert chosen == []
    site_check.handshake(where, NAME, ssl.TLSVersion.TLSv1_1)
    assert chosen == ["ALL:@SECLEVEL=0"]
    site_check.handshake(where, NAME, ssl.TLSVersion.TLSv1_2, ciphers="AES128-GCM-SHA256")
    assert chosen == ["ALL:@SECLEVEL=0", "AES128-GCM-SHA256"]


def tls_script(monkeypatch, *, days, refuse=(), weak=False):
    """handshake that is right, except for what is asked; the certificate has `days` left."""
    end = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=days, hours=1)
    certificate_ = {"notAfter": end.strftime("%b %d %H:%M:%S %Y GMT")}

    def fake(where, name, version, ciphers=None):
        if ciphers is not None:
            return ("TLSv1.2", "AES128-GCM-SHA256", certificate_) if weak else None
        if version in refuse or version < ssl.TLSVersion.TLSv1_2:
            return None
        suite = "ECDHE-RSA-AES128-GCM-SHA256" if version == ssl.TLSVersion.TLSv1_2 else "TLS_X"
        return f"{version}", suite, certificate_

    monkeypatch.setattr(site_check, "handshake", fake)


def tls_problems(min_days):
    report = site_check.Report()
    site_check.check_tls(report, site_check.Where(), {"domain": NAME}, min_days)
    return report.problems


def test_a_certificate_with_exactly_the_minimum_of_days_is_fine(monkeypatch):
    tls_script(monkeypatch, days=10)
    assert tls_problems(10) == []
    assert tls_problems(11) == ["https://site.test: the certificate has 10 day(s) left"]


def test_check_tls_names_each_refused_version_and_the_weak_suite(monkeypatch):
    tls_script(monkeypatch, days=30, refuse=(ssl.TLSVersion.TLSv1_2,), weak=True)
    assert tls_problems(14) == [
        "https://site.test: TLS 1.2 is refused",
        "https://site.test: accepts the weak suite AES128-GCM-SHA256",
    ]
    tls_script(monkeypatch, days=30, refuse=(ssl.TLSVersion.TLSv1_3,))
    assert tls_problems(14) == ["https://site.test: TLS 1.3 is refused"]


# the checks, one by one


def test_redirects_ask_for_both_forms_of_the_path_over_https_then_http_then_the_aliases(
    monkeypatch,
):
    site = {
        "domain": NAME,
        "aliases": [ALIAS],
        "redirects": [{"from": "/goneX/", "to": "/new/"}],
    }
    script = scripted(
        monkeypatch,
        {
            https("/goneX"): answer(301, location="https://site.test/new/"),
            https("/goneX/"): answer(301, location="/new/"),
            http_("/"): answer(301, location="https://site.test/"),
            https("/some/path", ALIAS): answer(301, location="https://site.test/some/path"),
        },
    )
    assert run_check(site_check.check_redirects, site) == []
    assert script.calls == [
        https("/goneX"),
        https("/goneX/"),
        http_("/"),
        https("/some/path", ALIAS),
    ]


def test_a_redirect_with_a_status_of_its_own_expects_that_status(monkeypatch):
    site = {"domain": NAME, "redirects": [{"from": "/blog", "to": "/#story", "status": 302}]}
    scripted(
        monkeypatch,
        {
            https("/blog"): answer(302, location="/#story"),
            https("/blog/"): answer(301, location="/#story"),
            http_("/"): answer(301, location="https://site.test/"),
        },
    )
    assert run_check(site_check.check_redirects, site) == [
        "https://site.test/blog/: status 301 to '/#story', expected 302 to '/#story'",
    ]


def test_redirects_that_are_not_answered_are_named_with_an_empty_target(monkeypatch):
    site = {
        "domain": NAME,
        "aliases": [ALIAS],
        "headers": {"X-Content-Type-Options": "nosniff"},
        "redirects": [{"from": "/gone", "to": "/new/"}],
    }
    scripted(monkeypatch, {}, answer(404))
    missing = "header X-Content-Type-Options is None, expected 'nosniff'"
    assert run_check(site_check.check_redirects, site) == [
        "https://site.test/gone: status 404 to '', expected 301 to '/new/'",
        f"https://site.test/gone: {missing}",
        "https://site.test/gone/: status 404 to '', expected 301 to '/new/'",
        f"https://site.test/gone/: {missing}",
        "http://site.test/: status 404 to '', expected 301",
        "https://www.site.test/some/path: status 404 to ''",
        f"https://www.site.test/some/path: {missing}",
    ]


def pages_routes(**changes):
    page = (
        b'<a href="/aaa"><a href="/css/x.css"><a href="/fonts/y"><a href="/zzz">'
        b'<a href="/css/a.css">'
    )
    routes = {
        https("/"): answer(200, page, **GOOD),
        https("/", enc="zstd"): answer(200, b"", **GOOD, content_encoding="zstd"),
        https("/", enc="gzip"): answer(200, b"", **GOOD, content_encoding="gzip"),
        https("/css/x.css"): answer(200, cache_control=site_check.IMMUTABLE),
        https("/css/a.css"): answer(200, cache_control=site_check.IMMUTABLE),
        https("/fonts/y"): answer(200, cache_control="max-age=100"),
        https("/enX" + site_check.MISSING): answer(404, b"E", **GOOD),
        https("/enX/404.html"): answer(200, b"E", **GOOD),
        https(site_check.MISSING): answer(404, b"N", **GOOD),
        https("/404.html"): answer(200, b"N", **GOOD),
        http_("/"): answer(301, location="https://site.test/"),
    }
    routes.update(changes)
    return routes


PAGES_SITE = {
    "domain": NAME,
    "headers": HEADERS,
    "immutable": ["/css/*"],
    "short_cache": ["/fonts/*"],
    "error_pages": [{"path": "/", "page": "/404.html"}, {"path": "/enX/", "page": "/enX/404.html"}],
}


def test_pages_ask_for_exactly_what_they_check_with_the_longest_error_path_first(monkeypatch):
    script = scripted(monkeypatch, pages_routes())
    assert run_check(site_check.check_pages, PAGES_SITE) == []
    asked = [path for _, _, path, _, _ in script.calls]
    assert asked[:3] == ["/", "/", "/"]
    assert [c[3] for c in script.calls[:3]] == ["", "zstd", "gzip"]
    # every linked path with a rule is fetched, also after one without a rule
    assert asked[3:6] == ["/css/a.css", "/css/x.css", "/fonts/y"]
    missing = [p for p in asked if site_check.MISSING in p]
    assert missing == ["/enX" + site_check.MISSING, site_check.MISSING]


@pytest.mark.parametrize(
    ("cache", "fine"),
    [
        (None, False),
        ("max-age=0", False),
        ("max-age=1", True),
        (f"max-age={SHORT_MAX}", True),
        (f"max-age={SHORT_MAX + 1}", False),
    ],
)
def test_a_short_cache_is_between_one_second_and_a_week(monkeypatch, cache, fine):
    headers = {} if cache is None else {"cache_control": cache}
    scripted(monkeypatch, pages_routes() | {https("/fonts/y"): answer(200, **headers)})
    found = run_check(site_check.check_pages, PAGES_SITE)
    assert (found == []) is fine, found


@pytest.mark.parametrize(("age", "fine"), [(SHORT_MAX, True), (SHORT_MAX + 1, False)])
def test_the_start_page_may_be_cached_for_a_week_at_most(monkeypatch, age, fine):
    page = pages_routes()[https("/")]
    page.headers["cache-control"] = f"max-age={age}"
    scripted(monkeypatch, pages_routes() | {https("/"): page})
    found = run_check(site_check.check_pages, PAGES_SITE)
    assert (found == []) is fine, found


def test_pages_name_the_address_for_every_kind_of_problem(monkeypatch):
    bare = {k: v for k, v in GOOD.items() if k != "x-content-type-options"}
    routes = pages_routes() | {
        https("/"): answer(200, b"", **bare, cache_control=f"max-age={SHORT_MAX + 1}"),
        https("/", enc="zstd"): answer(200),
        https("/enX" + site_check.MISSING): answer(200, b"E", **bare),
    }
    scripted(monkeypatch, routes)
    nosniff = "header X-Content-Type-Options is None, expected 'nosniff'"
    en = "https://site.test/enX/this-path-does-not-exist-c4e1"
    assert run_check(site_check.check_pages, PAGES_SITE) == [
        f"https://site.test/: {nosniff}",
        f"https://site.test/: the page is cached for {SHORT_MAX + 1} s",
        "https://site.test/: asked for zstd, got None",
        f"{en}: status 200, expected 404",
        f"{en}: {nosniff}",
    ]


def test_teapot_and_curl_and_policy_need_no_headers_entry(monkeypatch):
    teapot = answer(418, TEAPOT, content_type=PLAIN)
    scripted(monkeypatch, {https("/teapot"): teapot, https("/teapot/"): teapot})
    assert run_check(site_check.check_teapot, {"domain": NAME, "teapot": True}) == []


def curl_routes(**changes):
    routes = {
        https("/terminal.txt"): answer(200, TEXT, **TEXT_HEADERS),
        https("/", ua=BROWSER): answer(200, b"<html>", **HTML_HEADERS),
        https("/", ua=CURL): answer(200, TEXT, **TEXT_HEADERS),
        http_("/", BROWSER): answer(301, location="https://site.test/"),
        http_("/", CURL): answer(200, TEXT, **TEXT_HEADERS),
    }
    routes.update(changes)
    return routes


CURL_ONLY = {"domain": NAME, "curl": {"/": "/terminal.txt"}}


def test_curl_asks_as_a_browser_and_as_curl_over_https_then_http(monkeypatch):
    script = scripted(monkeypatch, curl_routes())
    assert run_check(site_check.check_curl, CURL_ONLY) == []
    assert script.calls == [
        https("/terminal.txt"),
        https("/", ua=BROWSER),
        https("/", ua=CURL),
        http_("/", BROWSER),
        http_("/", CURL),
    ]


def test_curl_names_a_wrong_vary_with_what_the_server_sent(monkeypatch):
    routes = curl_routes() | {
        https("/", ua=BROWSER): answer(200, b"<html>", content_type=HTML, vary="Accept-Encoding"),
    }
    scripted(monkeypatch, routes)
    assert run_check(site_check.check_curl, CURL_ONLY) == [
        "https://site.test/: Vary for a browser is 'Accept-Encoding', expected User-Agent"
    ]


def test_curl_over_http_with_a_text_names_each_difference(monkeypatch):
    wrong = answer(200, b"other", content_type="text/html", vary="Accept")
    scripted(monkeypatch, {http_("/", BROWSER): answer(301, location="https://site.test/x"),
                           http_("/", CURL): wrong})  # fmt: skip
    report = site_check.Report()
    site_check.check_curl_http(report, site_check.Where(), {"domain": NAME}, "/", TEXT)
    assert report.problems == [
        "http://site.test/: a browser is sent to 'https://site.test/x'",
        "http://site.test/: curl does not get the text",
        "http://site.test/: Content-Type for curl is 'text/html'",
        "http://site.test/: Vary for curl is 'Accept', expected User-Agent",
    ]


def test_curl_over_http_without_a_text_expects_the_redirect_for_everyone(monkeypatch):
    script = scripted(monkeypatch, {http_("/en/", BROWSER): answer(301),
                                    http_("/en/", CURL): answer(200, TEXT)})  # fmt: skip
    report = site_check.Report()
    site_check.check_curl_http(report, site_check.Where(), {"domain": NAME}, "/en/", None)
    assert script.calls == [http_("/en/", BROWSER), http_("/en/", CURL)]
    assert report.problems == [
        "http://site.test/en/: a browser is sent to ''",
        "http://site.test/en/: status 200 for curl, expected 301",
        "http://site.test/en/: curl is sent to ''",
    ]


def test_curl_over_http_with_a_text_checks_the_sites_headers_on_that_answer(monkeypatch):
    scripted(monkeypatch, {http_("/", BROWSER): answer(301, location="https://site.test/"),
                           http_("/", CURL): answer(200, TEXT, **TEXT_HEADERS)})  # fmt: skip
    report = site_check.Report()
    site = {"domain": NAME, "headers": {"X-Frame-Options": "DENY"}}
    site_check.check_curl_http(report, site_check.Where(), site, "/", TEXT)
    assert report.problems == ["http://site.test/: header X-Frame-Options is None, expected 'DENY'"]


def mta_routes(content_type, host="mta-sts.site.test"):
    path = "/.well-known/mta-sts.txt"
    return {https(path, host): answer(200, POLICY, content_type=content_type)}


MTA_ONLY = {
    "domain": NAME,
    "mta_sts": {"mode": "testing", "mx": ["*.mail.test"], "max_age": 86400},
}


@pytest.mark.parametrize(
    ("kind", "fine"),
    [
        ("text/plain", True),
        ("text/plain; charset=utf-8", True),
        ("Text/Plain; Charset=UTF-8", True),
        ("text/plain; charset=latin1", False),
        ("text/plain; charset=utf-8; format=flowed", False),
        ("text/plain; format=flowed", False),
        ("text/html", False),
    ],
)
def test_the_policy_is_text_plain_with_at_most_a_utf_8_charset(monkeypatch, kind, fine):
    scripted(monkeypatch, mta_routes(kind))
    found = run_check(site_check.check_mta_sts, MTA_ONLY)
    assert (found == []) is fine, found
    if not fine:
        assert found == [
            f"https://mta-sts.site.test/.well-known/mta-sts.txt: Content-Type is {kind!r}, "
            "expected text/plain"
        ]


def test_the_policy_host_is_asked_for_the_policy_and_four_other_paths(monkeypatch):
    script = scripted(monkeypatch, mta_routes("text/plain"))
    assert run_check(site_check.check_mta_sts, MTA_ONLY) == []
    host = "mta-sts.site.test"
    assert script.calls == [
        https("/.well-known/mta-sts.txt", host),
        https("/", host),
        https("/.well-known/", host),
        https("/.well-known/mta-sts.txt/x", host),
        https(site_check.MISSING, host),
    ]


def test_the_command_describes_itself_and_its_options(monkeypatch, capsys):
    assert run_main(monkeypatch, "--help") == 0
    out = " ".join(capsys.readouterr().out.split())
    assert site_check.__doc__.split("\n\n")[0].replace("\n", " ") in out
    for text in ("the JSON file that says what to expect", "an address to reach every site at",
                 "a CA to trust instead of this computer's"):  # fmt: skip
        assert text in out

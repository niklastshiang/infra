"""Tests for scripts/site_check.py against a local server that is right once and wrong in each
way once."""

import datetime
import http.server
import importlib.util
import json
import ssl
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("site_check", ROOT / "scripts" / "site_check.py")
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
            threading.Thread(target=server.serve_forever, daemon=True).start()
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
    assert "nothing uploaded yet" in capsys.readouterr().out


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

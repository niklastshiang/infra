#!/usr/bin/env python3
"""Checks from outside that a site answers the way SPEC.md ("web") says.

One check for three uses: the audit after every run, the machine test, and the watcher that
runs once an hour. It reads what to expect from a JSON file and asks the server; it trusts
nothing the server's configuration says about itself.

    uv run python scripts/site_check.py expect.json
    uv run python scripts/site_check.py expect.json --connect 127.0.0.1 --http-port 8080 \\
        --https-port 8443 --cafile root.crt       # a test machine behind forwarded ports

The file: {"sites": [{"domain": "…", "aliases": ["…"], "headers": {"name": "value"},
"redirects": [{"from": "/a", "to": "/b/", "status": 302}],
"error_pages": [{"path": "/", "page": "/404.html"}],
"immutable": ["/css/*.css"], "short_cache": ["/fonts/*"], "empty": false,
"mta_sts": {"mode": "testing", "mx": ["*.mail.test"], "max_age": 86400}, "teapot": true,
"curl": {"/": "/terminal.txt"}}]}. Everything but "domain" may be left out; without a "status"
a redirect is a 301. "empty" says that nobody has uploaded the site yet: its start page must
then answer 404, and its pages, compression, caching and texts for curl are not checked. TLS,
the headers, every redirect and the teapot are. "teapot" says that /teapot answers 418; without
it, /teapot must not. "curl" maps a path to the file curl gets there instead of the page, when
that file exists, over HTTPS and over plain HTTP (where everyone else gets the 301). Requests
carry no User-Agent unless a check needs one, so the plain HTTP check of every site still
expects the 301.

Exit 0 = every site answers as expected, 1 = at least one difference (each is named),
2 = the check could not run. Standard library only.
"""

from __future__ import annotations

import argparse
import datetime
import fnmatch
import http.client
import json
import re
import socket
import ssl
import sys
import warnings
from dataclasses import dataclass, field
from pathlib import Path

# Mozilla's "intermediate" profile, guidelines 6.0 (ssl-config.mozilla.org/guidelines/6.0.json,
# read on 2026-11-26): TLS 1.2 and 1.3, and for TLS 1.2 exactly these suites.
TLS12_SUITES = {
    "ECDHE-ECDSA-AES128-GCM-SHA256",
    "ECDHE-RSA-AES128-GCM-SHA256",
    "ECDHE-ECDSA-AES256-GCM-SHA384",
    "ECDHE-RSA-AES256-GCM-SHA384",
    "ECDHE-ECDSA-CHACHA20-POLY1305",
    "ECDHE-RSA-CHACHA20-POLY1305",
}
# Suites a server of that profile must refuse: no forward secrecy, or CBC with SHA-1.
WEAK_SUITES = "AES128-GCM-SHA256:AES256-GCM-SHA384:ECDHE-RSA-AES128-SHA:ECDHE-ECDSA-AES128-SHA"
IMMUTABLE = "public, max-age=31536000, immutable"
SHORT_CACHE_MAX = 7 * 24 * 3600
MISSING = "/this-path-does-not-exist-c4e1"
TIMEOUT = 10
PLAIN_TEXT = "text/plain;charset=utf-8"
TEAPOT_LINE = b"418 I'm a teapot"
CURL_AGENT = "curl/8.11.1"
BROWSER_AGENT = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"


@dataclass
class Where:
    """Where to reach the sites. By default each domain itself, on the usual ports."""

    address: str | None = None
    http_port: int = 80
    https_port: int = 443
    cafile: str | None = None

    def context(self) -> ssl.SSLContext:
        return ssl.create_default_context(cafile=self.cafile)


@dataclass
class Answer:
    status: int
    headers: dict[str, str]
    body: bytes = b""


@dataclass
class Report:
    problems: list[str] = field(default_factory=list)

    def expect(self, ok: bool, where: str, what: str) -> None:
        if not ok:
            self.problems.append(f"{where}: {what}")


class _Connection(http.client.HTTPSConnection):
    """An HTTPS connection to one address that asks for another name (SNI and Host)."""

    def __init__(self, name: str, address: str, port: int, context: ssl.SSLContext) -> None:
        super().__init__(name, port, timeout=TIMEOUT, context=context)
        self._address = address
        self._context = context

    def connect(self) -> None:
        sock = socket.create_connection((self._address, self.port), timeout=TIMEOUT)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def fetch(
    where: Where,
    scheme: str,
    name: str,
    path: str,
    accept_encoding: str = "",
    user_agent: str = "",
) -> Answer:
    """One request, redirects not followed. No User-Agent unless one is given."""
    address = where.address or name
    if scheme == "https":
        conn: http.client.HTTPConnection = _Connection(
            name, address, where.https_port, where.context()
        )
    else:
        conn = http.client.HTTPConnection(address, where.http_port, timeout=TIMEOUT)
    try:
        headers = {"Host": name, "Accept-Encoding": accept_encoding or "identity"}
        if user_agent:
            headers["User-Agent"] = user_agent
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        found: dict[str, str] = {}
        for key, value in response.getheaders():
            key = key.lower()
            found[key] = f"{found[key]}, {value}" if key in found else value
        return Answer(response.status, found, response.read())
    finally:
        conn.close()


def script_problems(policy: str) -> list[str]:
    """What a Content-Security-Policy allows scripts to do beyond the site's own files."""
    directives: dict[str, list[str]] = {}
    for part in policy.split(";"):
        words = part.split()
        if words:
            directives.setdefault(words[0].lower(), words[1:])
    if "default-src" not in directives and "script-src" not in directives:
        return ["the policy has neither default-src nor script-src, so any script may run"]
    found = []
    for name in ("script-src", "script-src-elem", "script-src-attr", "default-src"):
        if name == "default-src" and "script-src" in directives:
            continue
        for source in directives.get(name, []):
            if source.lower() not in ("'none'", "'self'"):
                found.append(f"{name} allows {source}")
    return found


def location_matches(location: str, name: str, to: str) -> bool:
    return location in (to, f"https://{name}{to}")


def check_headers(report: Report, where: str, answer: Answer, expected: dict[str, str]) -> None:
    for key, value in expected.items():
        got = answer.headers.get(key.lower())
        report.expect(got == value, where, f"header {key} is {got!r}, expected {value!r}")
    report.expect("server" not in answer.headers, where, "sends a Server header")
    policy = answer.headers.get("content-security-policy")
    if policy is not None:
        for problem in script_problems(policy):
            report.expect(False, where, f"Content-Security-Policy: {problem}")


def content_type(answer: Answer) -> str:
    return answer.headers.get("content-type", "").lower().replace(" ", "")


def varies_by_agent(answer: Answer) -> bool:
    vary = answer.headers.get("vary", "")
    return "user-agent" in [part.strip().lower() for part in vary.split(",")]


def linked_paths(html: bytes) -> set[str]:
    """The site's own paths a page links to (href, src, srcset)."""
    text = html.decode("utf-8", errors="replace")
    found = set()
    for value in re.findall(r"""(?:href|src|srcset)\s*=\s*["']?([^"'>]+)""", text):
        for part in value.split(","):
            path = part.split()[0] if part.split() else ""
            if path.startswith("/") and not path.startswith("//"):
                found.add(path.split("#")[0].split("?")[0])
    return found


def max_age(cache_control: str | None) -> int | None:
    m = re.search(r"max-age=(\d+)", cache_control or "")
    return int(m.group(1)) if m else None


def check_redirects(report: Report, where: Where, site: dict) -> None:
    """What a site answers without any of its files: the redirects, plain HTTP, the aliases."""
    name = site["domain"]
    expected = site.get("headers", {})
    base = f"https://{name}"

    for entry in site.get("redirects", []):
        status = entry.get("status", 301)
        for path in (entry["from"].rstrip("/"), entry["from"].rstrip("/") + "/"):
            answer = fetch(where, "https", name, path)
            location = answer.headers.get("location", "")
            ok = answer.status == status and location_matches(location, name, entry["to"])
            report.expect(
                ok,
                base + path,
                f"status {answer.status} to {location!r}, expected {status} to {entry['to']!r}",
            )
            check_headers(report, base + path, answer, expected)

    plain = fetch(where, "http", name, "/")
    location = plain.headers.get("location", "")
    ok = plain.status == 301 and location == f"https://{name}/"
    report.expect(ok, f"http://{name}/", f"status {plain.status} to {location!r}, expected 301")

    for alias in site.get("aliases", []):
        answer = fetch(where, "https", alias, "/some/path")
        location = answer.headers.get("location", "")
        ok = answer.status == 301 and location == f"https://{name}/some/path"
        report.expect(ok, f"https://{alias}/some/path", f"status {answer.status} to {location!r}")
        check_headers(report, f"https://{alias}/some/path", answer, expected)


def check_pages(report: Report, where: Where, site: dict) -> None:
    name = site["domain"]
    expected = site.get("headers", {})
    base = f"https://{name}"

    page = fetch(where, "https", name, "/")
    status = 404 if site.get("empty") else 200
    report.expect(page.status == status, f"{base}/", f"status {page.status}, expected {status}")
    check_headers(report, f"{base}/", page, expected)
    if site.get("empty"):
        check_redirects(report, where, site)
        check_teapot(report, where, site)
        return
    age = max_age(page.headers.get("cache-control"))
    report.expect(
        age is None or age <= SHORT_CACHE_MAX, f"{base}/", f"the page is cached for {age} s"
    )

    for encoding in ("zstd", "gzip"):
        packed = fetch(where, "https", name, "/", accept_encoding=encoding)
        got = packed.headers.get("content-encoding")
        report.expect(got == encoding, f"{base}/", f"asked for {encoding}, got {got!r}")

    for path in sorted(linked_paths(page.body)):
        immutable = any(fnmatch.fnmatch(path, glob) for glob in site.get("immutable", []))
        short = any(fnmatch.fnmatch(path, glob) for glob in site.get("short_cache", []))
        if not (immutable or short):
            continue
        cache = fetch(where, "https", name, path).headers.get("cache-control")
        if immutable:
            report.expect(cache == IMMUTABLE, base + path, f"Cache-Control is {cache!r}")
        else:
            age = max_age(cache)
            ok = age is not None and 0 < age <= SHORT_CACHE_MAX
            report.expect(ok, base + path, f"Cache-Control is {cache!r}, expected a few days")

    for entry in sorted(site.get("error_pages", []), key=lambda e: len(e["path"]), reverse=True):
        path = entry["path"].rstrip("/") + MISSING
        missing = fetch(where, "https", name, path)
        report.expect(missing.status == 404, base + path, f"status {missing.status}, expected 404")
        check_headers(report, base + path, missing, expected)
        wanted = fetch(where, "https", name, entry["page"]).body
        report.expect(missing.body == wanted, base + path, f"is not the page {entry['page']}")

    text = fetch(where, "https", name, "/.well-known/security.txt")
    if text.status == 200:
        report.expect(
            content_type(text) == PLAIN_TEXT,
            f"{base}/.well-known/security.txt",
            f"Content-Type is {text.headers.get('content-type')!r}",
        )

    check_curl(report, where, site)
    check_redirects(report, where, site)
    check_teapot(report, where, site)


def check_teapot(report: Report, where: Where, site: dict) -> None:
    """/teapot answers 418 as text with the site's headers when the site says `teapot`, and
    not 418 when it does not (SPEC.md, "web"; RFC 2324, RFC 9110 section 15.5.19)."""
    name = site["domain"]
    expected = site.get("headers", {})
    if not site.get("teapot"):
        answer = fetch(where, "https", name, "/teapot")
        report.expect(
            answer.status != 418,
            f"https://{name}/teapot",
            "status 418, but the site has no teapot",
        )
        return
    for path in ("/teapot", "/teapot/"):
        here = f"https://{name}{path}"
        answer = fetch(where, "https", name, path)
        report.expect(answer.status == 418, here, f"status {answer.status}, expected 418")
        report.expect(
            content_type(answer) == PLAIN_TEXT,
            here,
            f"Content-Type is {answer.headers.get('content-type')!r}",
        )
        report.expect(TEAPOT_LINE in answer.body, here, 'the body does not say "418 I\'m a teapot"')
        check_headers(report, here, answer, expected)


def check_curl(report: Report, where: Where, site: dict) -> None:
    """A path of the site's `curl` entry: curl gets the file as text when it exists and the
    page when it does not; a browser always gets the page; both answers say Vary: User-Agent
    (SPEC.md, "web")."""
    name = site["domain"]
    expected = site.get("headers", {})
    for path, file in sorted(site.get("curl", {}).items()):
        here = f"https://{name}{path}"
        text = fetch(where, "https", name, file)
        browser = fetch(where, "https", name, path, user_agent=BROWSER_AGENT)
        terminal = fetch(where, "https", name, path, user_agent=CURL_AGENT)
        for label, answer in (("a browser", browser), ("curl", terminal)):
            report.expect(
                answer.status == 200, here, f"status {answer.status} for {label}, expected 200"
            )
            report.expect(
                varies_by_agent(answer),
                here,
                f"Vary for {label} is {answer.headers.get('vary')!r}, expected User-Agent",
            )
            check_headers(report, here, answer, expected)
        report.expect(
            content_type(browser).startswith("text/html"),
            here,
            f"a browser gets {browser.headers.get('content-type')!r}, expected text/html",
        )
        if text.status == 200:
            report.expect(terminal.body == text.body, here, f"curl does not get {file}")
            report.expect(
                content_type(terminal) == PLAIN_TEXT,
                here,
                f"Content-Type for curl is {terminal.headers.get('content-type')!r}",
            )
        else:
            report.expect(
                terminal.body == browser.body,
                here,
                f"curl does not get the page ({file} is missing)",
            )
        check_curl_http(report, where, site, path, text.body if text.status == 200 else None)


def check_curl_http(
    report: Report, where: Where, site: dict, path: str, text: bytes | None
) -> None:
    """The same path over plain HTTP (`curl tshia.ng`): curl gets the text there too when it
    exists, everyone else and curl without the text get the 301 to HTTPS."""
    name = site["domain"]
    here = f"http://{name}{path}"
    target = f"https://{name}{path}"
    browser = fetch(where, "http", name, path, user_agent=BROWSER_AGENT)
    terminal = fetch(where, "http", name, path, user_agent=CURL_AGENT)
    for label, answer, status in (
        ("a browser", browser, 301),
        ("curl", terminal, 301 if text is None else 200),
    ):
        report.expect(
            answer.status == status, here, f"status {answer.status} for {label}, expected {status}"
        )
        if status == 301:
            location = answer.headers.get("location", "")
            report.expect(location == target, here, f"{label} is sent to {location!r}")
    if text is not None and terminal.status == 200:
        report.expect(terminal.body == text, here, "curl does not get the text")
        report.expect(
            content_type(terminal) == PLAIN_TEXT,
            here,
            f"Content-Type for curl is {terminal.headers.get('content-type')!r}",
        )
        report.expect(
            varies_by_agent(terminal),
            here,
            f"Vary for curl is {terminal.headers.get('vary')!r}, expected User-Agent",
        )
        check_headers(report, here, terminal, site.get("headers", {}))


def mta_sts_policy(entry: dict) -> bytes:
    """The policy file for an `mta_sts` entry, written down here once more on purpose: RFC 8461
    (https://www.rfc-editor.org/rfc/rfc8461, section 3.2, read on 2026-11-29), CRLF-separated
    key/value pairs, version first, one mx line per host, every line ended by CRLF."""
    lines = ["version: STSv1", f"mode: {entry['mode']}"]
    lines += [f"mx: {host}" for host in entry["mx"]]
    lines.append(f"max_age: {entry['max_age']}")
    return "".join(f"{line}\r\n" for line in lines).encode()


def check_mta_sts(report: Report, where: Where, site: dict) -> None:
    """The policy on mta-sts.<domain>: 200 with no redirect, text/plain, the exact body and the
    site's headers; every other path 404 (SPEC.md, "web")."""
    name = f"mta-sts.{site['domain']}"
    expected = site.get("headers", {})
    path = "/.well-known/mta-sts.txt"
    here = f"https://{name}{path}"
    answer = fetch(where, "https", name, path)
    report.expect(answer.status == 200, here, f"status {answer.status}, expected 200")
    report.expect("location" not in answer.headers, here, "redirects")
    kind = answer.headers.get("content-type", "").lower().replace(" ", "")
    report.expect(
        kind.split(";")[0] == "text/plain" and kind.split(";")[1:] in ([], ["charset=utf-8"]),
        here,
        f"Content-Type is {answer.headers.get('content-type')!r}, expected text/plain",
    )
    wanted = mta_sts_policy(site["mta_sts"])
    report.expect(
        answer.body == wanted, here, f"the policy is {answer.body!r}, expected {wanted!r}"
    )
    check_headers(report, here, answer, expected)
    for other in ("/", "/.well-known/", "/.well-known/mta-sts.txt/x", MISSING):
        missing = fetch(where, "https", name, other)
        report.expect(
            missing.status == 404,
            f"https://{name}{other}",
            f"status {missing.status}, expected 404",
        )
        check_headers(report, f"https://{name}{other}", missing, expected)


def handshake(
    where: Where, name: str, version: ssl.TLSVersion, ciphers: str | None = None
) -> tuple[str, str, dict] | None:
    """A TLS handshake with exactly one version. None when the server refuses it."""
    context = where.context()
    with warnings.catch_warnings():
        # Python calls TLS 1.0 and 1.1 deprecated. Offering them is the point here: it is the
        # only way to see that the server refuses them.
        warnings.simplefilter("ignore", DeprecationWarning)
        context.minimum_version = context.maximum_version = version
    if ciphers:
        context.set_ciphers(ciphers)
    elif version < ssl.TLSVersion.TLSv1_2:
        # This computer's own rules would refuse the old versions before the server is asked.
        context.set_ciphers("ALL:@SECLEVEL=0")
    try:
        with (
            socket.create_connection((where.address or name, where.https_port), TIMEOUT) as sock,
            context.wrap_socket(sock, server_hostname=name) as tls,
        ):
            cipher = tls.cipher()
            return tls.version() or "", cipher[0] if cipher else "", tls.getpeercert() or {}
    except (ssl.SSLError, ConnectionError):
        return None


def days_left(certificate: dict, now: datetime.datetime) -> int:
    end = datetime.datetime.fromtimestamp(
        ssl.cert_time_to_seconds(certificate["notAfter"]), tz=datetime.UTC
    )
    return (end - now).days


def check_tls(report: Report, where: Where, site: dict, min_days: int) -> None:
    name = site["domain"]
    here = f"https://{name}"
    with_tls = {"TLS 1.2": ssl.TLSVersion.TLSv1_2, "TLS 1.3": ssl.TLSVersion.TLSv1_3}
    for label, version in with_tls.items():
        done = handshake(where, name, version)
        report.expect(done is not None, here, f"{label} is refused")
        if done and version == ssl.TLSVersion.TLSv1_2:
            report.expect(done[1] in TLS12_SUITES, here, f"TLS 1.2 uses the suite {done[1]}")
        if done and version == ssl.TLSVersion.TLSv1_3:
            left = days_left(done[2], datetime.datetime.now(datetime.UTC))
            report.expect(left >= min_days, here, f"the certificate has {left} day(s) left")
    for label, version in {
        "TLS 1.0": ssl.TLSVersion.TLSv1,
        "TLS 1.1": ssl.TLSVersion.TLSv1_1,
    }.items():
        report.expect(handshake(where, name, version) is None, here, f"{label} is accepted")
    weak = handshake(where, name, ssl.TLSVersion.TLSv1_2, ciphers=WEAK_SUITES)
    report.expect(weak is None, here, f"accepts the weak suite {weak[1] if weak else ''}")


def check_site(where: Where, site: dict, min_days: int) -> list[str]:
    report = Report()
    try:
        check_tls(report, where, site, min_days)
        check_pages(report, where, site)
        if site.get("mta_sts"):
            check_mta_sts(report, where, site)
    except (OSError, http.client.HTTPException) as error:
        report.problems.append(f"https://{site['domain']}: does not answer ({error})")
    return report.problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("expect", type=Path, help="the JSON file that says what to expect")
    parser.add_argument("--connect", help="an address to reach every site at, instead of DNS")
    parser.add_argument("--http-port", type=int, default=80)
    parser.add_argument("--https-port", type=int, default=443)
    parser.add_argument("--cafile", help="a CA to trust instead of this computer's")
    parser.add_argument("--min-cert-days", type=int, default=14)
    args = parser.parse_args()

    try:
        sites = json.loads(args.expect.read_text(encoding="utf-8"))["sites"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"site_check: cannot read {args.expect}: {error!r}", file=sys.stderr)
        sys.exit(2)

    where = Where(args.connect, args.http_port, args.https_port, args.cafile)
    failed = False
    for site in sites:
        problems = check_site(where, site, args.min_cert_days)
        if problems:
            failed = True
            for problem in problems:
                print(f"site_check: {problem}", file=sys.stderr)
        else:
            note = " (nothing uploaded yet: pages not checked)" if site.get("empty") else ""
            print(f"site_check: {site['domain']} answers as expected{note}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

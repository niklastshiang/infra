#!/usr/bin/env python3
"""Asks Mozilla's HTTP Observatory for a host's grade and fails unless it is good enough.

    uv run scripts/observatory.py tshia.ng [--want A+] [--api URL]

Prints the grade, the score, the names of the failing tests and a link to the full result.
Exit 0 = the grade is at least --want (default A+), 1 = it is lower, 2 = the scan could not be
done (network error, bad answer). Standard library only. Nothing personal is sent: the host
name and a generic User-Agent.

What the API documents (checked on 2026-11-29; sources: the README of
https://github.com/mdn/mdn-http-observatory and, for the routes of `analyze`, its source
https://github.com/mdn/mdn-http-observatory/tree/main/src/api/v2; MDN's own page for the
Observatory gave a 404 when fetched, so the README is the primary source):

- Public API: https://observatory-api.mdn.mozilla.net/. The v1 API (`/api/v1/analyze`) was shut
  down on 2024-10-31.
- Start a scan: `POST /api/v2/scan?host=<hostname>`, no authentication, no body. Answer (JSON):
  `id`, `details_url` (the full result on developer.mozilla.org), `algorithm_version`,
  `scanned_at`, `error` (null on success), `grade` (for example "A+"), `score`,
  `status_code`, `tests_failed`, `tests_passed`, `tests_quantity`. There is no separate
  "fetch" route in the README.
- Errors: HTTP 422 (host invalid, unresolvable, unreachable or answering with an unexpected
  status; body `{"error": ..., "message": ...}`) and 500 (service side).
- Rate limit and caching: a host is scanned at most once per `api.cooldown` seconds (default
  one minute); a request inside that window gets the cached result instead of a new scan.
  No cache lifetime, rate-limit headers or per-client limit are documented.
- User agent: nothing is documented, so none is required.
- The names of the failing tests are not in the scan answer. `GET /api/v2/analyze?host=<host>`
  answers `{"scan": ..., "tests": ..., "history": ...}`, and `tests` maps a test's name to an
  object whose `"pass"` is true, false, or null when the test does not apply (checked against
  the real answer for tshia.ng on 2026-11-29: twelve tests, `cookies` and
  `subresource-integrity` null). Only `false` counts as failing; when `tests` cannot be read,
  the script falls back to the counts.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://observatory-api.mdn.mozilla.net"
TIMEOUT = 20
USER_AGENT = "infra-observatory-check"
# Best to worst, as the Observatory grades.
GRADES = ("A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-", "F")


def request(method: str, url: str) -> dict:
    """One JSON object from the API. Raises ValueError (bad answer) or OSError (network)."""
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
            body = json.load(response)
    except urllib.error.HTTPError as error:
        raise ValueError(f"the API answered status {error.code}") from error
    if not isinstance(body, dict):
        raise ValueError("the answer is not a JSON object")
    return body


def failing_tests(api: str, host: str) -> list[str]:
    """Names of the failed tests; empty when the API does not tell (see the docstring)."""
    try:
        tests = request("GET", f"{api}/api/v2/analyze?host={urllib.parse.quote(host)}")["tests"]
        return sorted(name for name, test in tests.items() if test.get("pass") is False)
    except (ValueError, OSError, KeyError, AttributeError):
        return []


def at_least(grade: str, want: str) -> bool:
    return GRADES.index(grade) <= GRADES.index(want)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("host", help="the host name to scan, for example tshia.ng")
    parser.add_argument("--want", default="A+", choices=GRADES, help="the lowest grade accepted")
    parser.add_argument("--api", default=API, help="another address than Mozilla's, for tests")
    args = parser.parse_args()
    api = args.api.rstrip("/")

    try:
        scan = request("POST", f"{api}/api/v2/scan?host={urllib.parse.quote(args.host)}")
        grade, score, link = scan["grade"], scan["score"], scan["details_url"]
        if grade not in GRADES or isinstance(score, bool) or not isinstance(score, int):
            raise ValueError("grade or score is not what the API documents")
        if not isinstance(link, str):
            raise ValueError("details_url is not a string")
    except (ValueError, OSError, KeyError) as error:
        print(f"observatory: the scan could not be done ({error})", file=sys.stderr)
        sys.exit(2)

    print(f"observatory: {args.host} has grade {grade}, score {score}")
    failed = failing_tests(api, args.host) if scan.get("tests_failed") else []
    if failed:
        print(f"observatory: failing tests: {', '.join(failed)}")
    elif scan.get("tests_failed"):
        print(f"observatory: {scan['tests_failed']} test(s) failed (names not available)")
    print(f"observatory: full result: {link}")
    if at_least(grade, args.want):
        sys.exit(0)
    print(f"observatory: wanted at least {args.want}", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()

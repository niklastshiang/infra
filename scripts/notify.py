#!/usr/bin/env python3
"""Tells the owner about a problem once, and once more when it is over (SPEC.md, "watch").

A watcher runs every hour and finds the same problem every time. This script remembers what
it has already reported: it reads the problems of this run, one per line, compares them with
the last run's, and sends a Telegram message only for a problem that is new or gone.

A message is two lines, in German, on the theme of Dagobert's money bin: a random opener with a
Taler (never an alarm), then the server's name and the problem, exact. Openers rotate a little.

    … | python3 scripts/notify.py --name tshia.ng --state /var/lib/infra/watch/state.json

The bot's token and the chat come from the environment (TELEGRAM_TOKEN, TELEGRAM_CHAT). They
are never printed, and neither is an address that contains the token.

Exit 0 = everything that had to be said was sent, 1 = a message could not be sent (it is tried
again on the next run), 2 = the script could not run. Standard library only, and no newer
Python than the server's 3.12.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path

API = "https://api.telegram.org"
TIMEOUT = 20

OPENERS_NEW = (
    "🪙 Jemand rüttelt am Geldspeicher!",
    "🪙 Im Geldspeicher fehlt ein Taler!",
    "🪙 Die Panzerknacker schleichen ums Haus!",
    "🪙 Unruhe im Geldspeicher!",
    "🪙 Da klimpert etwas Falsches im Speicher!",
)
OPENERS_GONE = (
    "💰 Taler gezählt, alles da.",
    "💰 Die Panzerknacker sind abgezogen.",
    "💰 Der Geldspeicher ist wieder dicht.",
    "💰 Alles ruhig, zurück ins Talerbad.",
    "💰 Jeder Kreuzer an seinem Platz.",
)


def read_state(path: Path) -> list[str]:
    """The problems the last run reported. A missing or unreadable file means none."""
    try:
        known = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [p for p in known if isinstance(p, str)] if isinstance(known, list) else []


def write_state(path: Path, problems: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    part.write_text(json.dumps(problems, indent=1) + "\n", encoding="utf-8")
    part.replace(path)  # in one step, so a crash never leaves half a file


def messages(
    name: str,
    known: list[str],
    current: list[str],
    pick: Callable[[Sequence[str]], str] = random.choice,
) -> list[tuple[str, str]]:
    """(problem, text to send) for every problem that is new or gone, new ones first.

    The text is an opener chosen by `pick`, a line break, and a second line that stays exact.
    """
    new = [p for p in current if p not in known]
    gone = [p for p in known if p not in current]
    return [(p, f"{pick(OPENERS_NEW)}\n{name}: {p}") for p in new] + [
        (p, f"{pick(OPENERS_GONE)}\n{name}, wieder gut: {p}") for p in gone
    ]


def send(api: str, token: str, chat: str, text: str) -> str | None:
    """Sends one message. None when Telegram took it, otherwise why not (without the token)."""
    data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    request = urllib.request.Request(f"{api}/bot{token}/sendMessage", data=data, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return None if response.status == 200 else f"status {response.status}"
    except urllib.error.HTTPError as error:
        return f"status {error.code}"
    except (urllib.error.URLError, OSError) as error:
        reason = getattr(error, "reason", error)
        return type(reason).__name__ if isinstance(reason, Exception) else str(reason)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--name", required=True, help="what the messages start with")
    parser.add_argument("--state", required=True, type=Path, help="where the last run is kept")
    parser.add_argument("--api", default=API, help="another address than Telegram's, for tests")
    args = parser.parse_args()

    token, chat = os.environ.get("TELEGRAM_TOKEN", ""), os.environ.get("TELEGRAM_CHAT", "")
    if not token or not chat:
        print("notify: TELEGRAM_TOKEN and TELEGRAM_CHAT must be set", file=sys.stderr)
        sys.exit(2)

    current = list(dict.fromkeys(line.strip() for line in sys.stdin if line.strip()))
    known = read_state(args.state)
    reported = list(known)
    failed = False
    for problem, text in messages(args.name, known, current):
        why = send(args.api, token, chat, text)
        if why is not None:
            failed = True
            print(f"notify: a message could not be sent ({why})", file=sys.stderr)
        elif problem in current:
            reported.append(problem)
        else:
            reported.remove(problem)
    write_state(args.state, reported)
    print(f"notify: {len(current)} problem(s) now, {len(reported)} reported")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

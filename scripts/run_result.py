#!/usr/bin/env python3
"""Reads the recap of an ansible-playbook run and says whether the run was good.

The machine test runs the command twice against a fresh machine (scripts/vm.sh run). The first
run has to end without a failure; the second must change nothing, which is what "the same
command brings an existing server back in line" means. A run that reached no host is not a
good run either: it proved nothing.

Usage: uv run python scripts/run_result.py --first|--second <log of the run>
Exit 0 = good, 1 = not good, 2 = wrong usage.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ANSI = re.compile(r"\x1b\[[0-9;]*m")
HOST = re.compile(
    r"^(?P<name>\S+)\s*:\s*ok=(?P<ok>\d+)\s+changed=(?P<changed>\d+)"
    r"\s+unreachable=(?P<unreachable>\d+)\s+failed=(?P<failed>\d+)"
)


@dataclass
class Host:
    name: str
    ok: int
    changed: int
    unreachable: int
    failed: int


def parse(text: str) -> list[Host]:
    """The hosts of the last recap in a run's output."""
    recap = ANSI.sub("", text).rpartition("PLAY RECAP")[2]
    hosts = []
    for line in recap.splitlines():
        if m := HOST.match(line.strip()):
            counts = {k: int(v) for k, v in m.groupdict().items() if k != "name"}
            hosts.append(Host(m["name"], **counts))
    return hosts


def problems(hosts: list[Host], *, second: bool) -> list[str]:
    if not hosts:
        return ["no host in the recap: the run did nothing"]
    found = []
    for h in hosts:
        if h.unreachable:
            found.append(f"{h.name}: the host was not reachable")
        elif h.failed:
            found.append(f"{h.name}: {h.failed} task(s) failed")
        elif h.ok == 0:
            found.append(f"{h.name}: no task ran")
        elif second and h.changed:
            found.append(
                f"{h.name}: the second run changed {h.changed} thing(s); it must change nothing"
            )
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--first", action="store_true", help="the run against a fresh machine")
    which.add_argument("--second", action="store_true", help="the run directly after it")
    parser.add_argument("log", type=Path)
    args = parser.parse_args()

    hosts = parse(args.log.read_text(encoding="utf-8", errors="replace"))
    found = problems(hosts, second=args.second)
    for h in hosts:
        print(f"run_result: {h.name}: ok={h.ok} changed={h.changed} failed={h.failed}")
    if found:
        for line in found:
            print(f"run_result: {line}", file=sys.stderr)
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()

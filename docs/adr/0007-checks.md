# ADR 0007: Checks and coverage

- Status: accepted; the machine test runs Rocky Linux 10.3 since
  [ADR 0009](0009-test-machine-rocky.md) and [ADR 0010](0010-rocky-only.md);
  the coverage number is 85 % since [ADR 0012](0012-coverage-and-mutation.md)
- Confirmed: by the owner on 2026-12-01, after the real server met it (checkpoint harness)
- Date: 2026-11-26
- Decided by: owner

## Context

The owner's principles ask for tests and a coverage threshold from the first commit. This
repository holds two kinds of code: Ansible roles and playbooks, for which no line coverage
exists, and a little Python (the floor guard, the version test, small scripts).

## Options

How each kind is checked was put to the owner as one table:

| What | Checked with | Tier |
|---|---|---|
| Ansible roles and playbooks | ansible-lint in its strictest profile and a syntax check | fast, task, full |
| Python helper code | pytest with a coverage threshold | task, full |
| The finished server | The playbook runs in CI against a fresh AlmaLinux 10.3 machine; the second run must change nothing; then the CIS scan, ssh-audit and the header check | full |

The number to choose was the coverage threshold for the Python code:

- 80 %: the default of `constraint-driven-development`; a reachable start that can be raised.
- 95 %: where Stickler stands today. Reachable for a few small scripts, but every error path
  needs a test of its own.

## Decision

"95 %."

## Consequences

- `CONSTRAINTS.md` enforces 95 % line coverage of the Python code in `scripts/` from the first
  commit.
- CI has one job, on Linux: the command is only ever started from a Linux computer.
- The test against a fresh machine belongs to the spec, not to the Day 1 scaffold: there are no
  roles yet. Whether GitHub's runners can start a virtual machine for a private repository was
  settled on 2026-11-26: they can ([ADR 0008](0008-test-machine.md)).

## Sources

- `agent-skills/constraint-driven-development` 0.6.16, *Defaults* (read on 2026-11-26)

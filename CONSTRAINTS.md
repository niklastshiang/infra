# Constraints

Last reviewed: 2026-11-26 by the project owner (Day 1).

Applies to everything in this repository: the Ansible playbooks, roles and inventory, the Python in `scripts/` and `tests/`, and the workflows. `scripts/ai_usage.py` is an unchanged copy from the kickoff plugin: the floor applies to it, lint, format and coverage do not. `scripts/badges.py` only draws the README's badges; the owner exempted it from coverage on 2026-11-28 (the floor, lint and format still apply to it).

## Floor (always enforced, no setup required)

- No new suppression comments: `# noqa` (ruff and ansible-lint), `# type: ignore`, `# pragma: no cover`, `skip_ansible_lint`, `# yamllint disable`, and no `skip_list` or `warn_list` in `.ansible-lint`
- No task whose failure is switched off: `ignore_errors: true`, `failed_when: false`
- No unimplemented stubs: `raise NotImplementedError`, an `except` that only passes, work marked as still to do
- No skipped or deleted tests without a reason in the commit message: `@pytest.mark.skip`, `@pytest.mark.xfail`, `pytest.skip(`, a deleted test file, an assertion removed
- No secrets in source: tokens and keys only come from the environment or the platform's credential store. This repository holds none at all, so an Ansible Vault file counts as one
- No build output or large binaries in git: machine images, packages, archives and key files (`.qcow2`, `.iso`, `.img`, `.raw`, `.rpm`, `.tar`, `.tgz`, `.gz`, `.xz`, `.zst`, `.zip`, `.pem`, `.key`) are in `.gitignore`
- This file does not get weakened to make a change pass

Checked by `uv run --locked python scripts/floor_guard.py` (diff-based, exit 0 clean / 1 violation / 2 guard could not run), ported from the reference in `agent-skills/constraint-driven-development/references/floor-guard.md`.

## Enforced with numbers

| Dimension | Rule | Checked by | Runs at |
|-----------|------|-----------|---------|
| Lint | Zero errors | `uv run --locked ruff check .` and `uv run --locked ansible-lint` (profile `production`) | fast, task, full |
| Format | Zero files needing reformat | `uv run --locked ruff format --check .` | fast, task, full |
| Floor | Zero floor violations in the diff | `uv run --locked python scripts/floor_guard.py` (CI: `--base` = the state before the push) | fast, task, full |
| Syntax | The playbook parses | `uv run --locked ansible-playbook --syntax-check site.yml` | task, full |
| Tests | All tests pass | `uv run --locked pytest -q` | task, full |
| Coverage | Line coverage >= 85 % of the Python in `scripts/` | `uv run --locked pytest -q --cov --cov-fail-under=85` | task, full |
| Mutation | The tests catch >= 95 % of the mutants of the Python in `scripts/` (a failing test or the time limit) | `uv run --locked mutmut run`, then `scripts/mutation_gate.py --min 95` | full |
| Version | The version is `<major>.<minor>` (two numbers, no leading zeros, ADR 0013) and the same everywhere it appears | a test in the suite | task, full |
| Machine | Against a fresh Rocky Linux 10.3 machine (ADR 0009) the command ends without a failure, and a second run changes nothing | `scripts/vm.sh run` | full |
| CIS | No rule of CIS Level 2 Server fails outside `hardening/exceptions.yml` (six rules, approved on 2026-11-27, and a seventh for Rocky Linux, approved on 2026-11-28) | the command itself (`roles/hardening`), in the machine test | full |
| Lynis | No warning; hardening index >= 87 (measured on 2026-11-28, must not fall) | the command itself (`roles/audit`), in the machine test | full |
| SSH | ssh-audit reports no failure and no warning | the command itself (`roles/audit`), in the machine test | full |
| Sites | Every site answers as specified: headers, redirects, error pages, TLS, caching | the command itself (`scripts/site_check.py`), in the machine test | full |
| Secrets | No secrets anywhere in the git history | `gitleaks git . --redact --no-banner` | full (CI) |

Reasons:
- **Coverage 85 %** (2026-12-04, ADR 0012): the owner's number, lowered from the 95 % of ADR 0007 after the first mutation run: a net against a script without tests, while the mutation run shows what the tests check. Ansible has no line coverage; the roles are checked by lint, the syntax check and the machine test.
- **Mutation 95 %** (2026-12-04, ADR 0012): where the tests stood after the survivors of the first run were worked through; the owner made it blocking the same day. The mutants left change a help text, a message's wording, a timeout or an encoding's spelling.
- **Violations block:** `.githooks/pre-commit` runs `scripts/check.sh task`; a red check prevents the commit. CI runs `scripts/check.sh full` on every push and pull request.
- **Time budget:** `fast` < 20 s, `task` < 60 s.

## Measured, not yet enforced

| Metric | Today | Direction |
|--------|-------|-----------|
| The finished server against CIS Level 2 Server, ssh-audit, Lynis, Mozilla Observatory and securityheaders.com (ADR 0006) | no server yet | every check enforced in `full` or in the command itself, from the spec on |
| Of these, enforced since 2026-11-27 (table above): CIS, ssh-audit, Lynis. Mozilla Observatory and securityheaders.com need the public server | no server yet | A+ at both, checked at go-live |
| Files a run fetches that are pinned by version but not by hash | 1 (the collection `ansible.posix`) | 0 |

## Exceptions

| ID | Rule | Path | Reason | Owner | Expires |
|----|------|------|--------|-------|---------|

# infra

Sets up the web server for tshia.ng and its static sites with one command.

Read CONSTRAINTS.md before writing code. Do not weaken it to make a change pass.

- Intent: docs/intent/webserver.md (confirmed by the owner on 2026-11-26).
- Specification: SPEC.md (living document; when a decision changes, update SPEC.md first)
- Plan and tasks: tasks/plan.md, tasks/todo.md. A task is named by its module and a number within it (`<module>-3`), a checkpoint by its module; there is no counter for the whole project.
- Decisions: docs/adr/ (Day 1 decisions: ADR 0001 to 0007, 2026-11-26; later ones follow). ADR 0001: the server is a Windcloud VPS with Rocky Linux 10.3 (2026-11-28).
- Working rules: the `house-rules` skill of the `kickoff` plugin; this file and the ADRs win over it.
- Languages: code, comments, docs and commit messages in English. Talk to the owner in German.
- Stack: Ansible, Rocky Linux 10 (ADR 0002, ADR 0010) and Caddy. Versions: ansible-core 2.22.0, ansible-lint 26.11.1, collection ansible.posix 2.2.2, Python 3.15 and uv 0.13.14 or newer (a minimum since 2026-12-11; CI pins 0.13.14) on the control computer; Rocky Linux 10.3 and Caddy 2.11.9 from the COPR `@caddy/caddy` on the server, checked on 2026-11-26, 2026-11-28 and 2026-11-29 (release 1); checked again before every release, an update is its own commit (ADR 0003).
- Toolchain: uv is the only tool the computer needs (on the owner's Fedora Atomic it comes from Homebrew; nothing is layered onto the host). `uv sync --locked` installs Python 3.15 and the pinned tools into `.venv/`, then `uv run --locked ansible-galaxy collection install -r requirements.yml` puts the collection into `.ansible/`. Start every tool with `uv run`.
- Security: the server has to pass CIS Level 2 Server and the other checks of ADR 0006. A CIS rule passes or has a written exception with its reason; never add an exception without the owner.
- A task that writes a file, mode or setting in a path the hardening role or the CIS remediation also touches uses their values from the start; check with the second run (docs/lessons.md, seen three times by 2026-11-29).
- The repository is public since 2026-11-29 (ADR 0004): every commit is public.
- Checks: `scripts/check.sh fast` after every change (< 20 s), `scripts/check.sh task` before every commit (< 60 s; also the pre-commit hook), `scripts/check.sh full` in CI (it adds the machine test, `scripts/vm.sh run`, which needs podman and `/dev/kvm`; run it before a push that changes a role). Enable the hook in every clone: `git config core.hooksPath .githooks`.
- Start of a session: `git fetch`, then see how far the checkout is behind its remote branch and `main`, and whether `main` is green (`gh run list --branch main --limit 1`). Write specs, plans and task lists only on a current checkout.
- Run the real program: `uv run ansible-playbook site.yml`; it asks for the admin's password. The inventory names the Windcloud server (`inventory/hosts.yml`). Against a test machine: `scripts/vm.sh run`.
- Large features: an interview first (`interview-me`), its result in `docs/intent/<feature>.md` from `docs/intent/0000-template.md`, confirmed by the owner before the spec.
- Lessons: before every release, read the commits since the one named in `docs/lessons.md` for work that was done twice, and write one entry per finding. A lesson seen a second time becomes a rule in this file.
- Usage per device: at the end of every session that commits and before every release, `python3 scripts/ai_usage.py --record <device>` (a short name of one's own, never the host's); `docs/usage/<device>.json` goes into that commit. `--summary` adds up every device for the README.
- Releases are numbered `<major>.<minor>`, two numbers and no third (ADR 0013): a major release is one with a catcher worth announcing, a minor one is everything between two of them (fixes, a new package, a small change); the owner says which it is when the catcher is settled. Not SemVer, and the count never starts again. The tag is `v<major>.<minor>`, the title on GitHub `Release <major>.<minor>: <catcher>`. Each release publishes how the project was made (who wrote the code, who decided, which guardrails held, what the AI cost).
- Facts about outside projects (maintenance, licence, versions, platform rules) come from the web on the day they are written down, with that date.
- Secrets (none in this repository, not even encrypted; the owner's SSH keys under `~/.ssh/`; where the tokens for mail or Telegram live is decided in the spec and named here then): never `source`, `cat` or print them, never print raw API responses, never put them into a subagent's brief. Check them only by metadata or a silent pattern match.

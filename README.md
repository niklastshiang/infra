<h1 align="center">
  <code>INFRA://WEBSERVER</code>
</h1>

<p align="center">
  <strong>One command turns a fresh VPS into the web server for tshia.ng.</strong>
</p>

---

## What is this

The configuration of the server that delivers [tshia.ng](https://tshia.ng) and, later, a few more
static sites. It is written with Ansible for Rocky Linux 10 (or AlmaLinux 10) and Caddy. The promise: rent a server,
enter its address, run one command, and the same server stands again, with TLS, the security
headers, the redirects, hardening and automatic updates.

It is one person's setup, not a product. The repository starts private and is meant to become
public later, to show how it was made.

---

## Status

**Day 1 (2026-11-26).** The decisions are made and written down in [docs/adr/](docs/adr/); the
checks run from the first commit. There are no roles yet, and no server: the command runs and ends
with "no hosts matched". The hosting provider is still open
([ADR 0001](docs/adr/0001-hosting-provider.md)).

What it has to do is in [docs/intent/webserver.md](docs/intent/webserver.md). The spec comes next.

---

## Security

The finished server is measured, not described ([ADR 0006](docs/adr/0006-security-baseline.md)):

- the operating system against the CIS Benchmark for its distribution, Level 2 Server, with OpenSCAP;
  a rule passes or has a written exception
- SSH with ssh-audit
- TLS and the headers with Mozilla Observatory and securityheaders.com, goal A+
- the whole system once more with Lynis

The repository holds no secrets, not even encrypted ones.

---

## Build it yourself

You need [uv](https://docs.astral.sh/uv/) 0.13.10 and git, on Linux.

```sh
git config core.hooksPath .githooks                                   # the pre-commit hook
uv sync --locked                                                      # Python 3.15 and the pinned tools
uv run --locked ansible-galaxy collection install -r requirements.yml # the one collection
uv run ansible-playbook site.yml                                      # the command
scripts/check.sh task                                                 # every check, before a commit
```

The quality bar is [CONSTRAINTS.md](CONSTRAINTS.md).

---

## How it is made

Claude Code writes the configuration and the code. The owner makes every decision; each one is an
ADR with the options he was given and his answer. Guardrails hold the bar: decisions and a spec
before code, 95 % test coverage of the Python, a guard that fails a commit when a check is weakened,
and a server that is measured against its standards. Tokens and cost are recorded per computer in
`docs/usage/` and published with every release.

---

## Licence

[GPL-3.0-or-later](LICENSE) ([ADR 0005](docs/adr/0005-licence.md)).

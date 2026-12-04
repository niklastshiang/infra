<h1 align="center">
  <code>TSHIA.NG://INFRA</code>
</h1>

<p align="center">
  <strong>One command turns a fresh VPS into the web server for tshia.ng.</strong><br/>
  <em>The server is cattle, not a pet. The pet is the playbook.</em>
</p>

<p align="center">
  <a href="LICENSE"><img src="docs/badges/facts-license.svg" alt="license: GPL-3.0-or-later" /></a>
  <img src="docs/badges/facts-rocky.svg" alt="Rocky Linux 10.3" />
  <img src="docs/badges/facts-ansible.svg" alt="Ansible core 2.22" />
  <img src="docs/badges/facts-coverage.svg" alt="coverage" />
  <img src="docs/badges/facts-cis.svg" alt="CIS Level 2: passed (with 7 written exceptions)" />
  <img src="docs/badges/facts-lynis.svg" alt="Lynis hardening index 87" />
  <img src="docs/badges/facts-ssh-audit.svg" alt="ssh-audit: clean" />
</p>

<p align="center">
  <img src="docs/badges/fun-burgers.svg" alt="burgers" />
</p>

<p align="center"><sub>Badges: <a href="scripts/badges.py">scripts/badges.py</a>, rendered with <a href="https://shieldcn.dev">shieldcn</a>.</sub></p>

<p align="center">
  <a href="#-what-is-this"><strong>What is this</strong></a> ·
  <a href="#-what-it-measures">What it measures</a> ·
  <a href="#-how-it-works">How it works</a> ·
  <a href="#-status">Status</a> ·
  <a href="#-build-it-yourself">Build it yourself</a> ·
  <a href="docs/runbook.md">Runbook</a> ·
  <a href="docs/adr/">Decisions</a>
</p>

---

## `> WHAT IS THIS`

The configuration of the web server for [tshia.ng](https://tshia.ng) and its static sites. One
command,

```console
uv run ansible-playbook site.yml
```

turns a fresh Rocky Linux 10.3 VPS into that server, and brings an existing one back in line. It
sets up Caddy 2.11.9 with TLS, the security headers and the redirects, hardens the system, and
turns on nightly automatic updates. It is written with Ansible (ansible-core 2.22.0).

**tshia.ng is online on it** (since 2026-11-29; its source is
[TSHIA.NG://SITE](https://github.com/niklastshiang/tshia.ng)), with real Let's Encrypt certificates and HSTS
for the domain and every subdomain. Two watchers, one on the server and one on GitHub, message the
owner on Telegram when something breaks and when it is fixed again. A site can also publish an
MTA-STS policy for its mail; tshia.ng's is in testing mode.

Sites are entries in [`inventory/group_vars/webservers/sites.yml`](inventory/group_vars/webservers/sites.yml).
Each site uploads with rsync through its own write-only account, so one site's key cannot touch
another's files.

The server is a Windcloud VPS XS in North Frisia. Windcloud says it runs on locally generated wind
power with solar and biogas, and that its waste heat warms an algae farm. Those are the provider's
own claims, see [ADR 0001](docs/adr/0001-hosting-provider.md).

It is one person's setup, not a product. It is public to show how it was made.

---

## `> WHAT IT MEASURES`

"Hardened" is a claim until someone measures it. These are measured on the real server, not
described ([ADR 0006](docs/adr/0006-security-baseline.md)):

| What | Result |
|---|---|
| CIS Red Hat Enterprise Linux 10 Benchmark, Level 2 Server (OpenSCAP) | No failing rule outside 7 written exceptions, see [`hardening/exceptions.yml`](hardening/exceptions.yml) |
| Lynis 3.1.7 | Hardening index 87, no warning |
| ssh-audit | No failure, no warning |
| SELinux | Enforcing |
| Firewall | Default drop; only SSH, HTTP, HTTPS and HTTP/3 are open |
| SSH | Keys only; post-quantum key exchange only |
| Updates | Nightly, automatic |
| Mozilla Observatory, tshia.ng | A+, score 140, no failing test (`scripts/observatory.py`) |
| securityheaders.com, tshia.ng | A+ |
| HSTS | `max-age=63072000; includeSubDomains; preload` (not on the preload list) |
| Journal | Kept for 14 days |

Results of the real server, 2026-11-29. The audit (CIS, Lynis, ssh-audit and a check of every
site) is the last part of the command and fails the run when one of them fails.

---

## `> HOW IT WORKS`

The promise "one command" has to be proven, so there is a test machine. QEMU/KVM runs inside a
podman container and boots the official Rocky Linux 10.3 cloud image, pinned by checksum. The
machine gets the command **twice**:

1. The first run builds the server from nothing.
2. The second run must change **nothing**. If it does, the playbook is not idempotent and the test
   fails.
3. Then the checks of [`tests/vm/verify.sh`](tests/vm/verify.sh) look at the result: the sites, the
   headers, the firewall, SSH, SELinux, the updates, the watchers.

It runs in CI on every push and on the owner's computer with `scripts/vm.sh run`.

<details>
<summary><b>Where what is</b></summary>

```
infra/
├── site.yml          # the one playbook
├── roles/            # what the server gets, one role per concern
├── inventory/        # hosts.yml, group_vars/webservers/{base,sites}.yml
├── hardening/        # the 7 written exceptions to the CIS benchmark
├── tests/            # pytest for the scripts; tests/vm/ is the test machine
├── scripts/          # check.sh, vm.sh, site_check.py, notify.py, observatory.py, ...
├── docs/adr/         # decision records
├── SPEC.md           # what it has to do
├── CONSTRAINTS.md    # the quality bar
└── tasks/todo.md     # plan and status
```

</details>

---

## `> STATUS`

**Release 1, 2026-11-29.** The real server is set up and its audit is green, tshia.ng is online
with A+ at Mozilla Observatory and securityheaders.com, and the rebuild is proven: a second fresh
machine, the same command, the same audit, nothing taken from the first server.

- [x] **The watchers**: on the server (`watch-2`) and from outside (`watch-3`), telling on Telegram
- [x] **tshia.ng online** (`golive-3`), including the A+ header grades
- [x] **The rebuild, proven** (`golive-4`): CIS, Lynis 87 and ssh-audit as on the real server, the second run `changed=0`
- [x] **Release 1** (`golive-5`)
- [ ] **MTA-STS to `enforce`** for tshia.ng, after one or two weeks without a TLS report of a failure (`web-6`)
- [x] **Stickler's site on this server** (`golive-6`), instead of GitHub Pages

The full plan is in [`tasks/todo.md`](tasks/todo.md).

---

## `> BUILD IT YOURSELF`

[uv](https://docs.astral.sh/uv/) is the only tool you need (on Fedora Atomic, from Homebrew).

```console
uv sync --locked
uv run --locked ansible-galaxy collection install -r requirements.yml
git config core.hooksPath .githooks
```

Checks, from quick to complete:

```console
scripts/check.sh fast
scripts/check.sh task
scripts/check.sh full
```

The test machine needs podman and `/dev/kvm`: `scripts/vm.sh run`. Renting a server, DNS, the
secrets, the first run and a rebuild are in the [runbook](docs/runbook.md).

To adapt it for your own server, change `inventory/hosts.yml` and
`inventory/group_vars/webservers/{base,sites}.yml`. Read [`SPEC.md`](SPEC.md) first; it says what
the playbook promises.

---

## `> ORIGIN`

<p align="center">
  <img src="docs/badges/origin-built-with.svg" alt="built with Claude Code" />
  <img src="docs/badges/origin-code.svg" alt="code: 100% AI" />
  <img src="docs/badges/origin-decisions.svg" alt="decisions: 100% human" />
  <img src="docs/badges/origin-ai-cost.svg" alt="AI cost at API prices" />
  <img src="docs/badges/origin-tokens.svg" alt="tokens used" />
</p>

Claude (Anthropic) wrote all the code, tests and documentation, in Claude Code. The owner made
every decision: the ADRs, the exceptions to the CIS benchmark, which provider.

<details>
<summary><b>How the code is kept honest</b>: four rules the repository enforces</summary>

- **Specification first, then code.** What gets built is in [`SPEC.md`](SPEC.md), the plan in
  [`tasks/`](tasks/), every decision in [`docs/adr/`](docs/adr/).
- **Tests first** and a minimum coverage of 85%; a mutation run shows what the tests
  check, and they have to catch 95% of the mutants.
- **A floor guard checks every diff.** It triggers when checks are silenced, tests are skipped or
  limits are lowered. Such a commit is blocked, see [`CONSTRAINTS.md`](CONSTRAINTS.md).
- **The machine test.** Nothing counts as working until a fresh machine has run the command twice
  and passed the checks of `tests/vm/verify.sh`.

At release 1: 161 tests with 98% coverage, the machine test green in CI, and one lesson that was
seen three times and became a rule (see [`docs/lessons.md`](docs/lessons.md)): a new task has to
use the values the hardening applies later, or the second run changes them back.

</details>

<details>
<summary><b>What the AI cost</b>: about 56 USD at API prices up to release 1</summary>

Claude Code logs the tokens of every response; [`scripts/ai_usage.py`](scripts/ai_usage.py) sums
them and prices them with Anthropic's
[API prices](https://platform.claude.com/docs/en/about-claude/pricing). Up to release 1 the figure
is 950 responses and 160 M tokens, about 11 hours of active work, all on one device, the owner's
Linux computer (`bluefin`, [`docs/usage/`](docs/usage/)). On a subscription the real cost differs;
this is what the same work would cost on the API.

**It is not exact either way.** The logs of the first two days (26 and 27 November 2026) are no
longer on that computer, so they are missing. And the sessions of 29 November also built parts of
the website ([TSHIA.NG://SITE](https://github.com/niklastshiang/tshia.ng)) in between, which are
counted here. Figures of 2026-11-29:

| Model | Responses | API cost |
|---|---:|---:|
| Claude Opus 5.5 (the work, reviews) | 623 | 42.24 USD |
| Claude Sonnet 5.5 (subagents) | 247 | 8.09 USD |
| Claude Fable 5.2 | 66 | 5.31 USD |
| Claude Haiku 5.5 (subagents) | 14 | 0.03 USD |

</details>

---

## `> LICENSE`

[**GNU General Public License, version 3 or later**](LICENSE) (GPL-3.0-or-later), see
[ADR 0005](docs/adr/0005-licence.md). You may use, study, change and share it, also commercially;
whoever passes on a changed version must pass it on under the same licence, with its source code.
Copyright © 2026 Niklas Tshiang Tshiananga.

---

## `> SUPPORT MY WORK`

Nobody reads this anyway. But if you ever run into me in real life, feel free to buy me a
burger. 🍔

---

<p align="center">
  <a href="https://tshia.ng">tshia.ng</a> ·
  <a href="https://github.com/niklastshiang/infra">GitHub</a> ·
  <a href="docs/adr/">Decisions</a> ·
  <a href="tasks/todo.md">Plan</a>
</p>

<p align="center">
  <strong><code>> ONE COMMAND. TWO RUNS. ZERO CHANGES._</code></strong>
</p>

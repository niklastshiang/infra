# Implementation Plan: infra V1

Source spec: [SPEC.md](../SPEC.md), approved on 2026-11-26. Tasks: [todo.md](todo.md).
This plan was approved by the owner on 2026-11-26.

## Overview

Eight modules, built in the order of the spec: a test machine first, then the server one layer
at a time, each layer proven on the test machine before the next starts. The real server is
touched only in the last module. 26 tasks, seven checkpoints with the owner.

## Architecture Decisions

- **The test machine comes first.** Every later task is written against it: the check that
  fails on a fresh machine first, then the role that makes it pass. It is a QEMU/KVM machine
  from the official AlmaLinux 10.3 cloud image, pinned by checksum, set up through cloud-init
  with a key made for that run. How QEMU is provided on the owner's Fedora Atomic and in CI is
  the result of the spike `harness-1`.
- **One playbook, one role per module.** `site.yml` runs base, web, deploy, hardening and watch
  on the server, then the audit as its last play. There is no wrapper script around it.
- **The risky facts are checked early.** `harness-1` answers whether CI can run the machine
  test at all, `harness-2` whether AlmaLinux ships the CIS profile, `hardening-1` how much
  memory a scan needs. Each can change a decision (ADR 0001, 0006, 0007) before work builds on
  it.
- **Remediation and measurement share one source.** The CIS rules are applied from the same
  `scap-security-guide` content that the scan measures. `hardening/exceptions.yml` is the only
  place a rule is switched off; a small tested Python script turns it into the tailoring file
  the scan uses.
- **One HTTP and TLS check for three uses.** `scripts/site_check.py` is the audit after a run,
  the machine test, and the outside watcher. It uses the standard library only.
- **Hardening comes after web and deploy,** so that what it breaks is visible at once: the
  machine test already serves a site and accepts an upload when the CIS rules arrive.
- **Secrets never pass through the repository.** The command reads
  `~/.config/infra/secrets.yml`; the machine test uses made-up values and a fake Telegram
  endpoint.

## Task List

The tasks, with acceptance criteria and verification, are in [todo.md](todo.md).

| Phase | Tasks | Checkpoint with the owner |
|---|---|---|
| 1 harness | harness-1 to harness-3 | Where the machine test runs; ADR 0006 and 0007 confirmed or reopened |
| 2 base | base-1 to base-4 | The admin's name and password handling (needed for base-1) |
| 3 web | web-1 to web-4 | Where a site's headers are kept (needed for web-3); the Caddyfile is readable |
| 4 deploy | deploy-1 | – (reviewed with web) |
| 5 hardening | hardening-1 to hardening-4 | Every CIS exception, one by one; memory and ADR 0001 |
| 6 audit | audit-1, audit-2 | Success criteria 1 to 5 on the test machine |
| 7 watch | watch-1 to watch-3 | A real Telegram message arrives |
| 8 golive | golive-1 to golive-5 | Release 1 |

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| GitHub's runners cannot start a virtual machine for a private repository | High | `harness-1` finds out first. Fallback in the spec: the machine test runs on the owner's computer and gates every real run; the owner decides |
| AlmaLinux's `scap-security-guide` has no CIS Level 2 profile for version 10 | High | `harness-2` reads `oscap info` on the first machine. If it is missing, ADR 0006 is reopened before `hardening` starts |
| A CIS rule locks the admin out or stops Caddy | High | Hardening runs on the test machine only, after web and deploy; the machine test logs in and fetches a page after remediation |
| 1 GB of memory is too little for a scan or AIDE | Medium | `hardening-1` measures it on machines with 1, 2 and 4 GB; the result goes into ADR 0001 |
| The CIS remediation makes the CI run too long | Medium | Measured in `hardening-3`; the CI time limit is set from it, and the image and packages are cached |
| Caddy from the COPR has no SELinux policy of its own | Medium | `web-2` checks the domain it runs in and labels the web root to match; a finding goes to the owner |
| A fact about an outside tool in the spec is wrong ("to verify") | Medium | Each is read on the tool's own pages in the task that needs it; a difference changes the spec first |
| Let's Encrypt's limits during the first real runs | Low | The test machine never asks Let's Encrypt; real runs use its staging service until the audit is green |
| Telegram is down or the bot is blocked | Low | GitHub's own mail about the failed watcher is the fallback |

## What the owner does by hand

In the order it is needed:

1. Decide the admin's name and how the password is given (before `base-1`).
2. Settle where a site's headers are kept (before `web-3`).
3. Approve each CIS exception (`hardening-4`).
4. Create a Telegram bot and note its token and the chat id (before `watch-3`).
5. Decide the provider and rent the server (ADR 0001, before `golive-2`).
6. Set the DNS records, start the first real run, set the deploy secrets in the website's
   repository (`golive-2`, `golive-3`).
7. Check securityheaders.com by hand (`golive-3`).

## Open Questions

The three of the spec: the provider, the admin's name and password, where the headers are kept.

Settled with this plan (owner, 2026-11-26): the rebuild proof (`golive-4`) uses a second test
machine, not a second rented server.

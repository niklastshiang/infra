# ADR 0006: Security baseline

- Status: accepted; on Rocky Linux the benchmark is the one for Red Hat Enterprise Linux 10
  ([ADR 0010](0010-rocky-only.md), 2026-11-28)
- Confirmed: by the owner on 2026-12-01, after the real server met it (checkpoint harness)
- Date: 2026-11-26
- Decided by: owner

## Context

The owner, on 2026-11-26: "Es ist mir extrem wichtig, alle relevanten Sicherheitsstandards zu
nutzen." A standard only counts here when a tool measures it on the finished server, so that
"met" is a result and not a claim.

## Options

The layers and their checks were put to the owner as one table (see *Decision*). The choice was
how strict the operating system has to be:

- CIS Level 2 Server with written exceptions: the stricter CIS level. It adds, among others, an
  audit log of security events (`auditd`) and a check for changed system files (AIDE). A small
  VPS cannot meet some rules, such as separate partitions for `/var` and `/tmp`.
- CIS Level 1 Server: the base level for any server. Fewer exceptions, less protection and less
  evidence.
- The BSI profile (IT-Grundschutz SYS.1.1 and SYS.1.3) as a second report next to CIS: a German
  measure, but twice the work on exceptions.

Not proposed: ISO 27001 and an IT-Grundschutz certification concern organisations, not one
server. The STIG profile is out of proportion for a static website.

## Decision

"Ja, CIS Level 2 mit Ausnahmen."

| Layer | Standard | Checked with |
|---|---|---|
| Operating system | CIS AlmaLinux OS 10 Benchmark v1.0.0, Level 2 Server | OpenSCAP 1.4.6 with `scap-security-guide` 0.1.82, both from AlmaLinux |
| SSH | Keys only, no root login, current algorithms only | ssh-audit 3.9.0 |
| TLS and HTTP | Mozilla "intermediate", HSTS with preload, the headers of the website's `docs/security-headers.md` | Mozilla Observatory and securityheaders.com, goal A+ |
| The whole system, second opinion | – | Lynis 3.1.7 |
| The repository | Pinned versions, actions pinned to commit shas, no secret in the repository | ansible-lint, gitleaks, floor guard |

Already decided in [ADR 0002](0002-stack.md): SELinux stays enforcing, automatic security updates.
The firewall lets only SSH, HTTP and HTTPS through.

## Consequences

- Every CIS rule passes or has a written exception with its reason in the repository. An
  exception is never added to get a run green without the owner.
- The scan is part of the command that sets the server up, and its report is kept.
- Confirmed on 2026-11-26 with `oscap info` on an AlmaLinux 10.3 machine
  ([ADR 0008](0008-test-machine.md)): `scap-security-guide` 0.1.82 has the profile "CIS
  AlmaLinux OS 10 Benchmark for Level 2 - Server".
- Rocky Linux 10 stays an equal replacement only if its content has the same profile.
  Confirmed on 2026-11-28 on a Rocky Linux 10.3 machine: `ssg-rl10-ds.xml` has the same
  profile ([ADR 0001](0001-hosting-provider.md), "Rocky Linux 10.3, measured").

## Sources

All read on 2026-11-26.

- https://www.cisecurity.org/insights/blog/cis-benchmarks-update-november-2025
- https://www.cisecurity.org/benchmark/almalinuxos_linux
- https://repo.almalinux.org/almalinux/10/AppStream/x86_64/os/Packages/
- https://git.almalinux.org/rpms/scap-security-guide/commit/30ea21629eaeda7adfd321cf885f5f27092e4f5e
- https://github.com/ComplianceAsCode/content/tree/master/products/rhel10/profiles
- https://github.com/ComplianceAsCode/content/releases/tag/v0.1.82
- https://github.com/jtesta/ssh-audit/releases/tag/v3.9.0
- https://github.com/CISOfy/lynis/releases/tag/3.1.7

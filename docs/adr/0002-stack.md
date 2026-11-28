# ADR 0002: Stack

- Status: accepted; the operating system is Rocky Linux only since
  [ADR 0010](0010-rocky-only.md) (2026-11-28)
- Date: 2026-11-26
- Decided by: owner

## Context

One command has to turn a fresh VPS into the finished web server, and the same command has to
bring an existing server back in line ([intent](../intent/webserver.md)). The owner does not
care which tool does it; Claude chooses, writes and maintains the configuration. The owner works
on Fedora Atomic and asked for an RPM-based system on the server.

## Options

**Setting the server up**

- Ansible: needs only SSH and Python on the server; a run can be repeated as often as wanted.
- A shell script with cloud-init: fewer tools, but repeatability has to be built by hand.
- NixOS: the strictest reproducibility, but no standard image at the providers and much to learn.

**Operating system**

- AlmaLinux 10 or Rocky Linux 10: rebuilds of Red Hat Enterprise Linux, the same family as the
  owner's Fedora (`dnf`, SELinux, `firewalld`), security updates until 2035-05-31.
- Debian 13: common at every provider, shorter support.
- Fedora Server 45: about 13 months of support, so one upgrade to the next release every year.

**Web server**

- Caddy: obtains and renews its TLS certificates itself; headers, redirects and several sites
  are a few readable lines per site.
- nginx: the most widespread; has its own ACME module since 2025, but needs far more
  configuration for the same result.

## Decision

"Ja, Ansible, AlmaLinux 10 oder Rocky und Caddy." Claude recommended AlmaLinux 10 and holds
Rocky Linux 10 as an equal replacement.

## Consequences

- The command runs from the owner's computer. Ansible is not installed on the Fedora Atomic host
  but pinned in the repository.
- Nothing in the roles may depend on what only one of AlmaLinux and Rocky has.
- SELinux stays enforcing; the roles label the web content so that Caddy may read it.
- Automatic updates use `dnf-automatic`.
- Caddy is not in the base system; where its package comes from is part of ADR 0003.
- The TLS settings of the website's spec (Mozilla "intermediate") are set explicitly in Caddy and
  checked against the A+ goal.

## Sources

All read on 2026-11-26.

- https://endoflife.date/ansible-core
- https://docs.ansible.com/projects/ansible/latest/reference_appendices/release_and_maintenance.html
- https://wiki.almalinux.org/release-notes/
- https://endoflife.date/almalinux
- https://docs.rockylinux.org/10/releases/
- https://www.debian.org/News/2026/20261121
- https://fedoraproject.org/wiki/User:Jkurik/Fedora_Release_Life_Cycle.diff
- https://en.wikipedia.org/wiki/Caddy_(web_server)
- https://en.wikipedia.org/wiki/Nginx

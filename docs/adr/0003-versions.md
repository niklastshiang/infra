# ADR 0003: Versions

- Status: accepted; the operating system's version is in [ADR 0010](0010-rocky-only.md)
  (2026-11-28)
- Date: 2026-11-26
- Decided by: owner

## Context

The owner's principle: the newest stable release that every core dependency supports, checked on
the web on Day 1. The stack is Ansible, AlmaLinux 10 (or Rocky Linux 10) and Caddy
([ADR 0002](0002-stack.md)). Caddy is not in the base system of AlmaLinux 10, and two package
sources exist for it.

## Options

Every component has one newest stable release; only Caddy's source was a choice.

- Caddy 2.11.9 from the Caddy project's COPR repository `@caddy/caddy`: the way Caddy's own
  documentation names for RHEL systems. The build for `epel-10` succeeded on 2026-11-19 and the
  repository is signed (`gpgcheck=1`).
- Caddy 2.10.2 from EPEL 10: maintained by Fedora packagers and more conservative, but one minor
  release behind. This would deviate from the principle.

## Decision

"Passt, Caddy 2.11.9 aus dem COPR." The versions:

| Component | Version | Released |
|---|---|---|
| AlmaLinux | 10.3 | 2026-11-16 |
| Python on the server | 3.12.16 (ships with AlmaLinux 10.3) | – |
| ansible-core | 2.22.0 | 2026-11-02 |
| Python on the control computer | 3.15 | 3.15.2 on 2026-11-26 |
| ansible-lint | 26.11.1 | 2026-11-25 |
| Collection `ansible.posix` | 2.2.2 | – |
| uv | 0.13.10 | – |
| Caddy | 2.11.9, COPR `@caddy/caddy` | 2026-11-05 |

`ansible-core` with single collections, not the `ansible` package 15.0.0: that one brings more
than a hundred collections, and this repository needs one.

## Consequences

- uv pins Python, ansible-core and ansible-lint in the repository (`pyproject.toml`, `uv.lock`,
  `.python-version`); the collection is pinned in `requirements.yml`.
- The roles enable the COPR repository with its GPG key and install Caddy from it.
- ansible-core 2.22.0 needs Python 3.13 or newer on the control computer (PyPI). That it supports
  3.13 to 3.15 there and 3.9 to 3.15 on the server comes from endoflife.date; the official support
  matrix answered with HTTP 429 on 2026-11-26 and has to be read before the first release.
- The versions are checked again before every release; an update is its own commit.

## Sources

All read on 2026-11-26.

- https://pypi.org/project/ansible-core/2.22.0/
- https://pypi.org/project/ansible-lint/26.11.1/
- https://pypi.org/project/ansible/15.0.0/
- https://endoflife.date/ansible-core
- https://galaxy.ansible.com/api/v3/plugin/ansible/content/published/collections/index/ansible/posix/
- https://wiki.almalinux.org/release-notes/10.3.html
- https://repo.almalinux.org/almalinux/10/BaseOS/x86_64/os/Packages/
- https://endoflife.date/api/python.json
- https://caddyserver.com/docs/install
- https://github.com/caddyserver/caddy/releases/tag/v2.11.9
- https://copr.fedorainfracloud.org/api_3/monitor?ownername=@caddy&projectname=caddy
- https://packages.fedoraproject.org/pkgs/caddy/caddy/

## Update 2026-12-11: uv as a minimum

Homebrew updates uv on the owner's computer on its own, and the exact `required-version` stopped
every command twice (2026-12-02, 2026-12-11) until the pin followed. The owner, on 2026-12-11:
an update of uv must not block. `required-version` is now a minimum (`>=0.13.14`); a newer uv
on the computer just runs. CI keeps one exact version, so its runs stay reproducible; it is
raised as before, in a commit of its own.

## Update 2026-12-28: the collection comes from GitHub

galaxy.ansible.com has answered 503 since 2026-12-26, without a date for its return
(https://forum.ansible.com/t/galaxy-ansible-com-currently-down/47041, read on 2026-12-28). Every
run of CI and of the outside watcher stopped at the download of `ansible.posix`. The owner, on
2026-12-28: `requirements.yml` takes the collection from its own repository,
https://github.com/ansible-collections/ansible.posix, pinned to the commit of the tag 2.2.2. The
version stays the same. A run no longer needs Galaxy, and the commit pins the content, which the
version number alone did not. An update changes the commit and the version in its comment.
ansible-lint runs offline since then (`.ansible-lint`): it used to install the collection again
on every run, and a git clone inside the pre-commit hook overwrote the index of this repository.

## Update 2026-12-29: ansible-core 2.22.1

ansible-core 2.22.1 was released on 2026-11-30 (https://pypi.org/project/ansible-core/2.22.1/,
read on 2026-12-29); ansible-lint 26.11.1 is still the newest. Its release notes
(https://github.com/ansible/ansible/blob/v2.22.1/changelogs/CHANGELOG-v2.22.rst, read the same
day) name a security fix in `ansible-galaxy collection install` (CVE-2026-130644: the
collection's name is validated before it is used to build the installation path) and a fix of a
buffer that was too small in password hashing; nothing else touches what this repository uses.
It needs Python 3.13 or newer, as before. The pin, `uv.lock`, SPEC.md, CLAUDE.md and the README
name 2.22.1 now. The two deprecation warnings of `harness-4` are the same with it.

# ADR 0005: Licence

- Status: accepted
- Date: 2026-11-26
- Decided by: owner

## Context

The repository starts private and becomes public later ([ADR 0004](0004-repository.md)), so the
licence is fixed on Day 1: in Stickler a late change touched every file that names the licence.
The repository installs Ansible and Caddy but ships neither. ansible-core and the collection
`ansible.posix` are under GPL-3.0-or-later, Caddy under Apache-2.0. No official statement by
Ansible was found on whether playbooks are derived works.

## Options

- GPL-3.0-or-later: the licence of Ansible itself and of Stickler. The question of derived works
  does not arise.
- MIT: the simplest for others to reuse. Common for playbooks next to GPL-licensed Ansible, but
  confirmed nowhere officially.
- Apache-2.0: like MIT with an explicit patent clause, which a server configuration does not need.

## Decision

"Ja, GPL-3.0-or-later."

## Consequences

- `LICENSE` holds the text of the GPL, version 3, from gnu.org.
- The README and every place that names a licence say `GPL-3.0-or-later`.
- A role or collection taken in from elsewhere must have a licence compatible with it.

## Sources

All read on 2026-11-26.

- https://pypi.org/project/ansible-core/2.22.0/
- https://github.com/caddyserver/caddy/releases/tag/v2.11.9
- https://news.ycombinator.com/item?id=6352111

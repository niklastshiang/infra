# ADR 0004: Repository

- Status: accepted
- Date: 2026-11-26
- Decided by: owner

## Context

The owner's principle is GitHub; public or private is decided per project. The repository
describes one real server in detail: firewall, SSH access, users, monitoring. The owner also
publishes how each project was made. `tshia.ng` is private; Stickler is public.

## Options

- Private: nobody has to be able to read how the server is set up. It can be made public at any
  time, after the whole history is scanned for secrets.
- Public: fits the principle *How it was made*, and others can rebuild the setup. Every commit has
  to be fit to be public from the first one.

## Decision

"Erst privat, später öffentlich." With it the owner said: "Es ist mir extrem wichtig, alle
relevanten Sicherheitsstandards zu nutzen."

## Consequences

- Every commit is written as if it were public (it is, since 2026-11-29): no secrets, no addresses or names that must stay
  private. Secrets never live in the repository.
- The licence is decided on Day 1 ([ADR 0005](0005-licence.md)), so going public changes no file.
- Before the repository goes public, the whole history is scanned for secrets (principle
  *Secrets*).
- The security standards the server has to meet are a decision of their own
  ([ADR 0006](0006-security-baseline.md)) and are checked by a tool, not by reading.
- GitHub and AI-generated code: no rule was found on 2026-11-26 that restricts it in
  repositories. GitHub's own terms were only read through a third-party tracker; they place the
  responsibility for the code on the user.

## Sources

All read on 2026-11-26.

- https://docs.github.com/en/site-policy/github-terms/github-terms-of-service
- https://conductatlas.com/platform/github/github-copilot-product-terms/customer-responsibility-for-all-code/

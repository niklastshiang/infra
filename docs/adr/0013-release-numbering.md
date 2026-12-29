# ADR 0013: Release numbers are major and minor

- Status: accepted
- Date: 2026-12-29
- Decided by: owner

## Context

The version was a plain integer, +1 per release, after the owner's principle *Release numbering*
of that time (`CLAUDE.md`, `CONSTRAINTS.md`). A release with only small changes counted like one
with something new to tell.

## Decision

The owner, on 2026-12-29; it replaces the plain integers in all his projects:

- A release number is `<major>.<minor>`, two numbers and no third.
- A major release is one with a catcher worth announcing; a minor one is everything between two
  of them (fixes, a new package, a small change). The owner says which it is when the catcher is
  settled.
- Not SemVer: the number promises nothing about compatibility. The count goes on and never
  starts again.
- The tag is `v<major>.<minor>`, the title on GitHub `Release <major>.<minor>: <catcher>`. Where
  a tool asks for three parts, `.0` is appended.
- CI fails when the tag and the version in the code differ.

## Consequences

- The version goes from `1` to `1.0`. The tag `1` stays as it is.
- This repository's CI has no step that compares a tag with the version yet.
- The role `taaada` still takes Taaada's release number as both tag and wheel version; it has to
  tell them apart when Taaada's next release is installed (`tasks/todo.md`, taaada-3).

## Sources

The row *Release numbering* of the owner's kickoff principles (read on 2026-12-29).

# ADR 0010: Rocky Linux only

- Status: accepted
- Date: 2026-11-28
- Decided by: owner
- Changes: [ADR 0002](0002-stack.md) (the operating system), [ADR 0003](0003-versions.md) (its
  version), [ADR 0006](0006-security-baseline.md) (the benchmark's name),
  [ADR 0009](0009-test-machine-rocky.md) (AlmaLinux as the second test machine)

## Context

ADR 0002 chose "AlmaLinux 10 oder Rocky" and held both as equal. The server is Rocky Linux 10.3
([ADR 0001](0001-hosting-provider.md)), and since ADR 0009 the machine test and CI run Rocky.
AlmaLinux was kept as a fallback for a later provider without Rocky. Keeping it costs a second
pinned image to update with every version check, a machine test by hand before every release,
and a second branch in the role, `scripts/vm.sh` and the docs.

## Options

- Rocky Linux only. Bringing AlmaLinux back later costs one line in the role and one machine
  test (both green on 2026-11-28).
- AlmaLinux stays the equal replacement, as ADR 0009 left it.

## Decision

Rocky Linux only (the owner, 2026-11-28). Claude recommended it.

- The server's operating system is Rocky Linux 10.3, released on 2026-11-16; Rocky Linux 10 has
  security updates until 2035-05-31 (endoflife.date, read on 2026-11-28). Python on the server
  is 3.12.16, `scap-security-guide` 0.1.82 and OpenSCAP 1.4.6, all from Rocky Linux (read on
  the server on 2026-11-28).
- The measure of ADR 0006 is Rocky's content `ssg-rl10-ds.xml`, profile
  `xccdf_org.ssgproject.content_profile_cis`. Its title is "CIS Red Hat Enterprise Linux 10
  Benchmark for Level 2 - Server": Rocky ships the benchmark of the distribution it rebuilds.
- The container that runs QEMU for the test machine becomes Rocky Linux 10.3 too
  (`quay.io/rockylinux/rockylinux:10.3`, digest
  `sha256:d24beedc58f79b9e0e9289fedaa4fcbcbe692b1438883a86f177fd7c51053ca8`, read on
  2026-11-28), so that nothing in the repository depends on AlmaLinux.

## Consequences

- `roles/hardening` knows one datastream and stops on any other distribution.
- `scripts/vm.sh` starts the Rocky image only; `VM_DISTRO` is gone.
- The accepted ADRs keep their text as history; what they say about AlmaLinux is replaced
  here.

## Sources

- https://endoflife.date/rocky-linux (read on 2026-11-28)
- https://quay.io/repository/rockylinux/rockylinux?tab=tags (read on 2026-11-28)

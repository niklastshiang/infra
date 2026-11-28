# ADR 0009: The test machine runs Rocky Linux

- Status: accepted; AlmaLinux is no longer tested or supported since
  [ADR 0010](0010-rocky-only.md) (2026-11-28)
- Date: 2026-11-28
- Decided by: owner
- Changes: [ADR 0008](0008-test-machine.md), the image of the test machine

## Context

ADR 0002 holds AlmaLinux 10 and Rocky Linux 10 as equal, and ADR 0008 made the test machine
AlmaLinux 10.3. The first real server is Rocky Linux 10.3: Windcloud offers no AlmaLinux
([ADR 0001](0001-hosting-provider.md)). On 2026-11-28 the two turned out to differ in three
places the roles touch: the file of the CIS content, a line of `/etc/default/grub`, and the
package key one CIS rule asks for (ADR 0001, "Rocky Linux 10.3, measured"). A machine test on
AlmaLinux would not have seen any of them.

## Options

- Rocky Linux in the machine test and in CI: the test measures what the server runs.
  AlmaLinux is tried by hand with `VM_DISTRO=almalinux`.
- Both in CI: covers both, but doubles the longest check (about 13 minutes on 2026-11-27).
- AlmaLinux stays: nothing changes, and Rocky is only tried by hand before a run against the
  server.

## Decision

Rocky Linux in the machine test and in CI (the owner, 2026-11-28). Claude recommended it.

- The machine is `Rocky-10-GenericCloud-Base-10.3-20261112.0.x86_64.qcow2`, SHA-256
  `68eae06d402c8b19e7dca06e85bdc43a3476089afa3ee20d93d0d43cf9871e9e` (Rocky Linux's
  `.CHECKSUM` file, read on 2026-11-28). The "Base" image has one partition for everything,
  like the rented server; the "LVM" image does not.
- `scripts/vm.sh` starts it by default. `VM_DISTRO=almalinux` starts the AlmaLinux image of
  ADR 0008, which stays pinned.
- The container that runs QEMU stays AlmaLinux 10.3: it is a tool, not part of the server.

## Consequences

- CONSTRAINTS.md, the spec's checks and its first success criterion name Rocky Linux 10.3.
- AlmaLinux stays an equal replacement (ADR 0002), but nothing proves that on every push any
  more. Before a release, and before a server with AlmaLinux is set up, the machine test runs
  once with `VM_DISTRO=almalinux`.
- The roles keep working on both: what differs is chosen by the distribution the role finds,
  never by a setting someone has to remember.

## Sources

- https://dl.rockylinux.org/pub/rocky/10/images/x86_64/ (read on 2026-11-28)
- https://dl.rockylinux.org/pub/rocky/10/images/x86_64/Rocky-10-GenericCloud-Base-10.3-20261112.0.x86_64.qcow2.CHECKSUM
  (read on 2026-11-28)

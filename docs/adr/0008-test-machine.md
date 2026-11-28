# ADR 0008: The test machine

- Status: accepted; the machine's image changed to Rocky Linux 10.3 in
  [ADR 0009](0009-test-machine-rocky.md), the container's in [ADR 0010](0010-rocky-only.md)
  (2026-11-28)
- Date: 2026-11-26
- Decided by: Claude, within the approved spec (task `harness-1`); the owner reviews it at the
  checkpoint of `harness`

## Context

The spec proves "one command, and the server stands" by running the command against a fresh
AlmaLinux 10.3 machine, on the owner's computer and in CI. Two things were open: whether a
GitHub runner of a private repository can start a virtual machine at all (ADR 0007), and how
QEMU gets onto the owner's Fedora Atomic, where nothing is layered onto the host.

## Options

- QEMU from a container, the same one in both places: the host only needs podman and
  `/dev/kvm`.
- QEMU as a package of the host: `apt` on the runner, layering or Homebrew on the owner's
  computer. Two different QEMU builds, and a change to the owner's host.
- A container instead of a virtual machine: fast, but no kernel, firewall, SELinux or partitions
  of its own, so most of the CIS rules could not be measured.

## Decision

A virtual machine, started by QEMU/KVM inside a container. Tried on 2026-11-26 in both places:

| | Owner's computer (Fedora Atomic, podman 6.2.0) | GitHub runner `ubuntu-26.04`, private repository (podman 5.7.0) |
|---|---|---|
| `/dev/kvm` | present, open to every user | present, group `kvm` only; a udev rule opens it |
| SSH login after start | 12 s | 12 s |
| The whole try | – | 40 s, with the image download and the container build |

- The container is AlmaLinux 10.3 (`quay.io/almalinuxorg/almalinux:10.3`, digest
  `sha256:498b0b31dab82c3be22ac50efb8bf865adce85576495da20de8cedc48b29eec6`) with
  `qemu-kvm-core`, `qemu-img`, `mtools` and `openssh-clients`. QEMU was 10.1.0.
- The machine is `AlmaLinux-10-GenericCloud-10.3-20261116.0.x86_64.qcow2`, SHA-256
  `845d3a4e41fde973bdbf9763b62a88538c1a1fadc2332a89f6ea01e2c17c78ee` (AlmaLinux's `CHECKSUM`
  file). Each run gets a copy-on-write disk on top of it, so the image is never changed.
- cloud-init reads its data from a small FAT disk labelled `CIDATA`, made with `mtools`. It
  lets root log in with a key made for that run, the way a provider hands over a server.
- The machine's SSH port is published on `127.0.0.1` only, on a port podman picks.

## Consequences

- The machine test runs in CI on every push; the fallback in the spec is not needed.
- The runner has 2 CPUs, 7 GB of memory and 14 GB of free disk. The machine gets 2 GB by
  default; `hardening-1` measures what a scan needs.
- The packages inside the container are not pinned beyond the image's digest: `dnf` installs
  what AlmaLinux 10.3 offers that day. The container is a tool, not part of the server.
- The CI job needs the udev rule that opens `/dev/kvm`; it runs as root on the runner and
  changes nothing on the owner's computer.
- Found on the same machine: AlmaLinux's `scap-security-guide` 0.1.82 has the profile "CIS
  AlmaLinux OS 10 Benchmark for Level 2 - Server"
  (`xccdf_org.ssgproject.content_profile_cis`) and ships an Ansible playbook for it
  (`almalinux10-playbook-cis.yml`). ADR 0006 stands.

## Sources

All read or run on 2026-11-26.

- https://repo.almalinux.org/almalinux/10/cloud/x86_64/images/CHECKSUM
- https://quay.io/repository/almalinuxorg/almalinux?tab=tags
- https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2604-Readme.md
- The spike's workflow run 45854322496 in this repository (branch `spike/kvm`, deleted)

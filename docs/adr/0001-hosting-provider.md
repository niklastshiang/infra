# ADR 0001: Hosting provider

- Status: accepted
- Date: 2026-11-26, decided on 2026-11-28
- Decided by: owner

## Context

The server only delivers static sites, so the smallest VPS of any provider is enough. The owner
wants a European provider, and it matters to him that everything runs on green electricity and
that the provider commits itself to the environment. The repository sets up any fresh VPS with
one command, so changing the provider later costs a DNS record.

## Options

Prices include 19 % German VAT. Each provider's own pages were read on 2026-11-26, Windcloud's on
2026-11-28.

| Provider | Smallest plan | Per month | Term | Electricity and environment |
|---|---|---|---|---|
| Hetzner CPX02 | 1 vCPU, 1 GB, 20 GB | about 7.13 € (Helsinki) or 8.32 € (Nuremberg, Falkenstein), with IPv4 | none, billed by the hour | "100% green electricity" with hydropower certificates, PUE 1.10 to 1.16, outside-air cooling, EMAS for the German sites, servers run eight years on average. States "not yet climate-neutral", no target year. |
| OVHcloud VPS-1 | 2 vCores, 4 GB, 40 GB | from 4.53 € | not stated | ISO 50001, water cooling, reused components, Scope 1 and 2 down 73.4 % by 2030. The share of renewable electricity is only in an image; "100 % green" was not confirmed. |
| netcup VPS 500 G12.5 | 2 vCores, 4 GB, 64 GB | 7.03 € for 24 months, 9.50 € monthly | 1, 12 or 24 months | "Strom aus Wasserkraft", own hydro plant and solar park of the parent company (mainly Vienna), ISO 14001. No statement for Nuremberg, no PUE, no targets. |
| Scaleway Stardust | not verified | not verified (the pricing page refused the request) | – | Self-reported 100 % renewable since 2017 through guarantees of origin, average PUE 1.37, yearly impact report. |
| Windcloud VPS XS | 1 vCPU, 4 GB, 80 GB | 8.33 € (7.00 € net), or 7.50 € with 12 months paid ahead | 1, 3 or 12 months | Says it runs on "direkt vor Ort erzeugter, erneuerbarer Energie", mainly wind, with solar and biogas, over its own local grid since 2024. The waste heat has warmed an algae farm since 2021. Calls its operation "klimaneutral" without evidence: no PUE, no certification, no target year. |

Hetzner's prices are its net prices (5.49 € and 6.49 € plus 0.50 € for IPv4) with VAT added.
On 2026-11-26 Hetzner's site marked CPX02, CX23 and CAX11 as "currently unavailable". Infomaniak
could not be read.

Windcloud, read on 2026-11-28 and seen on the rented server the same day:

- The order form offers Rocky Linux 10, not AlmaLinux, and takes a root password and an SSH
  public key. Its data centre is in Enge-Sande, North Frisia.
- The server came as Rocky Linux 10.2 with one partition for everything, updated itself to 10.3
  through cloud-init and restarted once. It has 1 vCPU, 3.6 GB of memory and 85 GB.
- It has one IPv4 and one IPv6 address, and both carry traffic in both directions. Windcloud's
  pages do not mention IPv6.
- As delivered, no firewall runs and Cockpit listens on port 9090. SSH takes keys only.
- The IPv4 address still had a reverse record of an earlier customer.
- The shop serves its certificate without the intermediate one, so some clients refuse it.

## Rocky Linux 10.3, measured

Windcloud means Rocky Linux instead of AlmaLinux (ADR 0002 holds both as equal). The machine
test ran against the Rocky Linux 10.3 cloud image on 2026-11-28. Three things differ:

- The CIS content is `ssg-rl10-ds.xml`, not `ssg-almalinux10-ds.xml`. It has the same profile,
  so ADR 0006 stands. The role has to choose the file by distribution.
- `grub2_audit_argument` and `grub2_audit_backlog_limit_argument` fail after the remediation.
  The kernel options are in force, but the rule also wants them in `GRUB_CMDLINE_LINUX` of
  `/etc/default/grub`, a line Rocky's image does not have. The role can set it.
- `ensure_redhat_gpgkey_installed` cannot pass: the content asks for the key
  45a8b0f7-65d94130, and Rocky Linux 10.3 ships 6fedfc85-682ae1a9 and 2ebba43f-6a7b0932. The
  owner approved it as the seventh exception on 2026-11-28 (`hardening/exceptions.yml`).

With the datastream chosen by hand, the grub line added by hand and that one rule switched off,
the whole command ended without a failure on Rocky Linux 10.3, the audit included: no failing
CIS rule, Lynis without a warning at index 83, ssh-audit without a warning, every site as
specified. A second run changed nothing, and all 49 checks of `tests/vm/verify.sh` passed. That
machine was not fresh: it had been through the failed run before. The rented server has the same
`/etc/default/grub` and the same key situation as the test machine.

## Memory, measured

Measured on 2026-11-26 on test machines set up by this repository (task `hardening-1`), as the
peak of the process group:

| Machine | CIS scan (OpenSCAP) | AIDE, building its database | Result |
|---|---|---|---|
| 2 GB | 558 MB | 557 MB | both ran; about 1.4 GB stayed available |
| 1 GB | 344 MB | 449 MB | both ran, nothing was killed for lack of memory; about 530 MB stayed available |

The peaks include file cache, which is why they are lower on the smaller machine. A plan with
1 GB, such as Hetzner's CPX02, is enough for the setup, the scan and AIDE. 4 GB was not
measured: 1 GB already works.

## Decision

Windcloud, a VPS XS with Rocky Linux 10.3, rented on 2026-11-28 and cancellable monthly. The
owner confirmed it the same day. Claude recommended it: electricity made on the spot and reused
waste heat meet the owner's wish better than certificates, at Hetzner's price. What speaks for
Hetzner is the evidence (PUE, EMAS); Windcloud's claims are its own.

The test machine follows the server to Rocky Linux ([ADR 0009](0009-test-machine-rocky.md)).

## Consequences

Nothing in the repository may depend on one provider: it starts from an address and SSH access.
The plan must offer the operating system from the stack decision.

## Sources

Read on 2026-11-26, Windcloud's own pages on 2026-11-28.

- https://www.hetzner.com/cloud/regular-performance
- https://www.hetzner.com/cloud/cost-optimized
- https://docs.hetzner.com/cloud/servers/overview/
- https://www.hetzner.com/unternehmen/nachhaltigkeit/
- https://www.ovhcloud.com/de/vps/
- https://corporate.ovhcloud.com/en/sustainability/environment/
- https://www.netcup.com/de/server/vps
- https://www.netcup.com/de/server/vps/vps-500-g12.5-24m-eu
- https://www.netcup.com/de/ueber-netcup/oekostrom
- https://www.netcup.com/de/ueber-netcup/zertifizierungen
- https://www.scaleway.com/environmental-leadership
- https://www.datacenter-insider.de/vps-pakete-aus-dem-co2-freien-rechenzentrum-von-windcloud-a-1044487/
- https://klimaneutral.sh/de/best-practices-windcloud
- https://windcloud.de/
- https://windcloud.de/produkte
- https://windcloud.de/uber-uns
- https://windcloud.de/oekosystem
- https://shop.windcloud.de/store/virtual-private-server
- https://dl.rockylinux.org/pub/rocky/10/images/x86_64/

# ADR 0001: Hosting provider

- Status: open
- Date: 2026-11-26
- Decided by: not decided yet (owner)

## Context

The server only delivers static sites, so the smallest VPS of any provider is enough. The owner
wants a European provider, and it matters to him that everything runs on green electricity and
that the provider commits itself to the environment. The repository sets up any fresh VPS with
one command, so changing the provider later costs a DNS record.

## Options

Prices include 19 % German VAT. Each provider's own pages were read on 2026-11-26.

| Provider | Smallest plan | Per month | Term | Electricity and environment |
|---|---|---|---|---|
| Hetzner CPX02 | 1 vCPU, 1 GB, 20 GB | about 7.13 € (Helsinki) or 8.32 € (Nuremberg, Falkenstein), with IPv4 | none, billed by the hour | "100% green electricity" with hydropower certificates, PUE 1.10 to 1.16, outside-air cooling, EMAS for the German sites, servers run eight years on average. States "not yet climate-neutral", no target year. |
| OVHcloud VPS-1 | 2 vCores, 4 GB, 40 GB | from 4.53 € | not stated | ISO 50001, water cooling, reused components, Scope 1 and 2 down 73.4 % by 2030. The share of renewable electricity is only in an image; "100 % green" was not confirmed. |
| netcup VPS 500 G12.5 | 2 vCores, 4 GB, 64 GB | 7.03 € for 24 months, 9.50 € monthly | 1, 12 or 24 months | "Strom aus Wasserkraft", own hydro plant and solar park of the parent company (mainly Vienna), ISO 14001. No statement for Nuremberg, no PUE, no targets. |
| Scaleway Stardust | not verified | not verified (the pricing page refused the request) | – | Self-reported 100 % renewable since 2017 through guarantees of origin, average PUE 1.37, yearly impact report. |
| Windcloud | not verified | not verified (the only figure, from 10 €, is from 2021) | – | Reported to run on local wind power only and to reuse its waste heat. Not checked on the provider's own pages. |

Hetzner's prices are its net prices (5.49 € and 6.49 € plus 0.50 € for IPv4) with VAT added.
On 2026-11-26 Hetzner's site marked CPX02, CX23 and CAX11 as "currently unavailable". Infomaniak
could not be read.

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

Open. Claude recommends Hetzner: its green electricity is the best documented. Its commitment is
weaker (no climate target). If commitment counts more than price, Windcloud is the candidate to
check next.

## Consequences

Nothing in the repository may depend on one provider: it starts from an address and SSH access.
The plan must offer the operating system from the stack decision.

## Sources

All read on 2026-11-26.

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

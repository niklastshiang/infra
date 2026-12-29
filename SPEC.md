# Spec: infra, the web server for tshia.ng (V1)

Status: approved by the owner on 2026-11-26, with the open questions at the end.

Sources: the confirmed intent ([docs/intent/webserver.md](docs/intent/webserver.md)), ADR 0001 to
0007 in [docs/adr/](docs/adr/), and three files of the website repository `tshia.ng`:
`docs/security-headers.md`, `docs/redirects.md` and the deploy job in
`.github/workflows/site.yml`.

Where this spec states something about an outside tool that was not checked on its own pages
yet, it says "to verify". Each of these is settled in the plan or in the task that needs it,
with a source and a date.

## Objective

One command turns a freshly rented VPS into the finished web server for tshia.ng, and the same
command brings an existing server back in line. The owner is the only operator. Claude writes
and maintains the configuration; the owner reads it, decides, and starts every run against the
real server.

V1 is done when tshia.ng is online over HTTPS from this server, the website repository deploys
to it on every push to `main`, and every check in *Success Criteria* is green.

What the owner can do with V1:

1. **Set up:** rent a server, enter its address, run the command.
2. **Rebuild:** do the same on another server and move DNS. Nothing on the old server is needed.
3. **Add a site:** add one entry to the list of sites and a DNS record, run the command.
4. **Know:** get a message when a site is down, a certificate is about to expire, or the server
   needs attention.

## Tech Stack

Decided in ADR 0002, 0003 and 0010, checked on 2026-11-26 and 2026-11-28.

| Component | Version |
|---|---|
| Rocky Linux (ADR 0010) | 10.3 |
| Caddy, from the COPR `@caddy/caddy` | 2.11.9 |
| ansible-core | 2.22.0 |
| Collection `ansible.posix` | 2.2.2, from its GitHub repository, pinned to the commit (ADR 0003) |
| ansible-lint | 26.11.1 |
| Python on the control computer, uv | 3.15, 0.13.14 |
| OpenSCAP with `scap-security-guide` (from Rocky Linux) | 1.4.6, 0.1.82 |
| ssh-audit, Lynis | 3.9.0, 3.1.7 |

The test machine (ADR 0008, ADR 0009, ADR 0010): QEMU in a Rocky Linux 10.3 container pinned by
digest, and the official Rocky Linux 10.3 "GenericCloud-Base" image of 2026-11-12, pinned by its
checksum.

## Modules

One spec, nine modules. A task is named by its module and a number (`web-3`).

| Module | Responsibility | Depends on |
|---|---|---|
| `harness` | A throwaway Rocky Linux 10.3 machine to run the command against, on the owner's computer and in CI | – |
| `base` | The admin user, SSH, firewall, time, automatic updates with a reboot at night | harness |
| `web` | Caddy, the list of sites, TLS, headers, redirects, compression, caching, error pages | base |
| `deploy` | One restricted upload account per site, and what the site's repository needs to use it | web |
| `hardening` | CIS Level 2 Server: remediation, the scan, the written exceptions | base |
| `audit` | The checks after every run: CIS scan, ssh-audit, Lynis, the HTTP and TLS checks | web, hardening |
| `watch` | Messages about outages, certificates and the server's state | web |
| `golive` | The runbook, the first real server, tshia.ng online, release 1 | all |
| `taaada` | The relay service of the owner's project Taaada (added 2026-12-11, see its section) | base, hardening, watch |

Build order: harness → base → web → deploy → hardening → audit → watch → golive; then
`taaada` (2026-12-11).

## What the server does

### The command

`uv run ansible-playbook site.yml` is the whole interface. It asks for the admin's password,
sets the server up, runs the audit, and ends red when a check fails. On a fresh server the
password typed is the one the admin gets; on every later run it is the one `sudo` asks for.

- The first run on a fresh server and every later run are the same command. On a fresh server
  it logs in the way the provider set the server up (root with the owner's SSH key), creates
  the admin user and closes the root login. Later runs log in as the admin.
- A second run directly after a first one changes nothing (`changed=0`).
- The servers are listed in `inventory/hosts.yml`. A server's address is public through DNS
  anyway and is committed.

### base

- **Admin user:** one user for the owner, login by SSH key only. `sudo` asks for the user's
  password; there is no `NOPASSWD` (CIS). The password is the owner's and is typed at each run.
- **SSH:** port 22, keys only, no root login, only the admin and the upload accounts may log
  in, only current algorithms (measured by ssh-audit).
- **Firewall:** `firewalld` lets in SSH (22/tcp), HTTP (80/tcp) and HTTPS (443/tcp and
  443/udp for HTTP/3), over IPv4 and IPv6. Everything else is dropped.
- **SELinux** stays enforcing.
- **Time:** `chrony`, the server's clock in UTC.
- **Journal:** keeps nothing older than 14 days (`MaxRetentionSec=14day` in a drop-in of its
  own, `/etc/systemd/journald.conf.d/60-infra-retention.conf`). Decided by the owner on
  2026-11-29, because the website's privacy statement says that error messages in the system
  log may in single cases contain an IP address and are deleted after 14 days. This covers
  sshd's log lines as well.
- **Updates:** `dnf-automatic` installs all updates daily, Caddy's from the COPR included
  (decided by the owner on 2026-11-26: a security fix does not wait for a commit). The version
  in ADR 0003 is the one the server starts with; the audit records the one that runs.
  When an update needs a reboot, the server reboots between 02:00 and 03:00 UTC. Minor
  releases of the distribution (10.4 and later) arrive the same way.

### web

The sites are a list in `inventory/group_vars/webservers/sites.yml`. One entry:

```yaml
sites:
  - domain: tshia.ng
    aliases: [www.tshia.ng]          # answer with a 301 to the domain
    deploy_key: "ssh-ed25519 AAAA… deploy@tshia.ng"   # a public key, not a secret
    redirects:
      - { from: /now, to: /jetzt/ }
      - { from: /tools, to: /werkzeuge/ }
      - { from: /book, to: /projekte/ }
      - { from: /de, to: / }
      - { from: /blog, to: /, status: 302 }   # optional status: 301 (default) or 302
    error_pages:
      - { path: /en/, page: /en/404.html }
      - { path: /, page: /404.html }
    csp: "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    immutable: ["/css/site.min.*.css", "*_hu_*"]   # a year, immutable
    short_cache: ["/fonts/*"]                       # a few days
    mta_sts:                         # optional: serve the site's MTA-STS policy (below)
      mode: testing                  # enforce, testing or none
      mx: ["*.mailbox.org"]          # the hosts that may receive the site's mail
      max_age: 86400                 # seconds, 0 to 31557600
    teapot: true                     # optional: /teapot answers 418 (below)
    curl: {"/": "/terminal.txt", "/en/": "/en/terminal.txt"}   # optional: a text for curl (below)
```

For every site Caddy does the following.

- **TLS:** certificates come from Let's Encrypt (ZeroSSL as Caddy's fallback) and renew
  themselves. TLS 1.2 and 1.3 only, with the cipher suites and curves of Mozilla's
  "intermediate" profile set explicitly (guidelines 6.0, read on 2026-11-26).
- **A change of the ACME service restarts Caddy** (found on 2026-11-29, web-5): setting,
  changing or removing `web_acme_ca` restarts it, because a reload keeps serving a certificate
  that came from the old service. The role keeps the chosen service in
  `/etc/infra/caddy-acme-ca`; its change is what restarts Caddy. A run that changes neither it
  nor the sandbox only reloads.
- **HTTP** answers with a 301 to HTTPS.
- **Headers** on every answer, error pages and redirects included: the headers of
  `docs/security-headers.md` in `tshia.ng`, with two changes the owner decided on 2026-11-29:
  `Referrer-Policy: no-referrer` (instead of `strict-origin-when-cross-origin`) and, as an
  eighth header, `X-Frame-Options: DENY`. `frame-ancestors 'none'` in the policy already
  forbids framing; the header is for older clients and the scanners that ask for it
  (internet.nl). They are the default for every site. A site may replace the
  `Content-Security-Policy` with its own, and nothing else.
- **Scripts:** the default policy allows none. A site's own policy may allow scripts from the
  site itself (`script-src 'self'`) and nothing wider: no inline script, no `eval`, no other
  host. The owner, on 2026-11-26: tshia.ng gets one script, the tab prank of
  disable-javascript.org, which shows visitors who have JavaScript on what a script can do.
  The owner, on 2026-12-02: Stickler's site keeps its one script (`site.js`: the copy buttons,
  and the overview video holds still when the system asks for less motion; the site works
  without it). A site's own policy also covers audio or video, which the default forbids.
- **HSTS in two stages,** because `includeSubDomains` and `preload` bind every subdomain:
  `hsts: trial` sends `max-age=300`, `hsts: full` sends
  `max-age=63072000; includeSubDomains; preload`. V1 goes online with `trial` and moves to
  `full` in the `golive` module once the owner has confirmed that every subdomain serves HTTPS.
- **Redirects:** each `from` matches with and without a trailing slash and answers with a 301,
  or with a 302 when its entry says `status: 302`: for an address that comes back, so that no
  browser remembers the detour (web-9; the owner, 2026-12-28: tshia.ng hides its blog for now).
  The role refuses every other status.
- **Error pages:** a missing path answers with status 404 and the page of the longest matching
  `path`.
- **Compression:** zstd and gzip for HTML, CSS, SVG, XML and JSON.
- **Caching:** `Cache-Control: public, max-age=31536000, immutable` for `immutable`, a few
  days for `short_cache`, no long cache for HTML.
- **No listing, no version:** no directory listing, no `Server` header.
- **No dotfiles:** a path with a part that starts with a dot (`.env`, `.git/`) answers 404,
  whatever was uploaded; `/.well-known/` is served (security review, 2026-11-28).
- Each alias carries the headers of its own site.
- **MTA-STS** (web-6; the owner, 2026-11-29): a site with an `mta_sts` entry publishes the
  policy that tells other mail servers to deliver its mail only over verified TLS. The mail
  itself is hosted elsewhere (tshia.ng: mailbox.org); this server only serves the policy.
  Caddy answers `https://mta-sts.<domain>/.well-known/mta-sts.txt` with status 200 and no
  redirect, `Content-Type: text/plain; charset=utf-8`, the site's default security headers and
  exactly this body, lines ended by CRLF, the last one too: `version: STSv1`, `mode: <mode>`,
  one `mx: <pattern>` line per entry of `mx`, `max_age: <max_age>`. Every other path on that
  host answers 404 with the same headers. HTTP on that host answers a 301 to HTTPS like the
  others, and the certificate for `mta-sts.<domain>` comes like the others (the DNS name has
  to exist before the run, runbook step 7). The role refuses a `mode` other than the three, an
  empty `mx`, an `mx` entry that is not a host name or `*.` and a host name, and a `max_age`
  outside 0 to 31557600. The role writes the policy to
  `/srv/www/mta-sts.<domain>/.well-known/mta-sts.txt`, and the audit expects the same text
  (`roles/audit` and `scripts/site_check.py` build it on their own). The owner's DNS records
  (`_mta-sts` TXT with a new `id` for every changed policy, `_smtp._tls` TXT for TLS reports)
  are in the runbook. tshia.ng starts with `testing` and moves to `enforce` after one or two
  weeks without a TLS report of a failure.
  Facts the above rests on, read on 2026-11-29: RFC 8461 (MTA-STS,
  https://www.rfc-editor.org/rfc/rfc8461) section 3.1: the TXT record `_mta-sts.<domain>`
  holds `v=STSv1; id=<1 to 32 letters or digits>`; section 3.2: the policy is fetched from
  `https://mta-sts.<domain>/.well-known/mta-sts.txt`, senders should check the media type
  `text/plain`, the body is CRLF-separated `key: value` pairs `version` (only `STSv1`), `mode`
  (`enforce`, `testing`, `none`), `mx` (one per line, a host name or `*.` and a domain name;
  section 4.1: the wildcard matches exactly the left-most label, so `*.mailbox.org` matches
  `mxext1.mailbox.org` and not `mailbox.org`) and `max_age` (seconds, at most 31557600);
  section 3.3: the certificate must be valid for the `mta-sts` host and chain to a trusted
  root, only status 200 counts, and 3xx redirects must not be followed. RFC 8460 (TLS-RPT,
  https://www.rfc-editor.org/rfc/rfc8460): the TXT record `_smtp._tls.<domain>` holds
  `v=TLSRPTv1; rua=mailto:<address>`.
- **`/.well-known/security.txt`** is served as `text/plain; charset=utf-8`.
- **Teapot** (web-7; the owner, 2026-11-29): a site with `teapot: true` answers `/teapot` and
  `/teapot/` with status 418, `Content-Type: text/plain; charset=utf-8`, the site's headers and
  a short body: a small ASCII-art teapot, the line `418 I'm a teapot` and the RFCs (RFC 2324;
  RFC 9110, section 15.5.19). The body is `web_teapot` in the role's defaults. A site without
  it answers `/teapot` like any other path (404 unless it has such a page). tshia.ng sets it.
- **A text for curl** (web-7; the owner, 2026-11-29): a site's `curl` entry maps exact paths
  to files of the site. When a request's `User-Agent` starts with `curl/`, its path is exactly
  one of the keys and the file exists, Caddy answers with that file instead of the page:
  status 200, `Content-Type: text/plain; charset=utf-8`, the site's headers. When the file is
  missing, curl gets the page like everyone else. A browser always gets the page. Every answer
  on a mapped path, curl's or not, says `Vary: User-Agent`, so that no cache hands the one to
  the other. The same holds over plain HTTP, for the domain and its aliases, so that
  `curl tshia.ng` shows the text: curl on a mapped path whose file exists gets it there with
  status 200 and the site's headers; every other request on HTTP (another path, another
  client, a missing file) is redirected to HTTPS as before, with `Vary: User-Agent` on the
  mapped paths. HSTS stays as it is; browsers never ask tshia.ng over plain HTTP once they
  know it. tshia.ng maps `/` to `/terminal.txt` and `/en/` to `/en/terminal.txt`: plain text
  with ANSI colour codes that the website's Hugo builds. The role refuses a `teapot` that is
  not true or false, a `curl` that is not a mapping, and a path or file that is not an
  absolute path of letters, digits, `.`, `_`, `~` and `-` with no part that starts with a dot,
  or a file that ends with `/`. `scripts/site_check.py` asks with a curl and a browser
  `User-Agent` over HTTPS and HTTP; its other requests send none, so its check that plain
  HTTP redirects is unchanged.
- **Logs:** Caddy writes no access log (decided by the owner on 2026-11-26). Errors go to the
  journal. The server therefore stores no visitor's IP address, and nobody can look up later
  who requested what. The hosting section of the website's privacy statement says so. An error
  message in the journal may in single cases contain an IP address; the journal keeps 14 days
  (see "base", Journal; decided by the owner on 2026-11-29), and the privacy statement names it.

The configuration is checked with `caddy validate` before Caddy reloads it; an invalid
configuration never replaces a working one. On the test machine, Caddy issues its certificates
from its own internal CA, so the tests never ask Let's Encrypt.

A site's files live in `/srv/www/<domain>/`, labelled `httpd_sys_content_t`, which Caddy may
read. SELinux confines Caddy as `httpd_t`, but only because the role installs the tool that
sets SELinux labels before it installs Caddy: the COPR package labels its files in its install
script and skips that silently when the tool is missing (found on 2026-11-26; without it Caddy
ran unconfined). The machine test checks the domain. Before the first deploy a site answers
with 404.

### deploy

- Each site has its own account, `deploy-<domain with dashes>`, an ordinary user without a
  password and with its home in `/home` (there SELinux lets sshd read its key). Its key in
  `authorized_keys` carries `restrict` and a forced `rrsync -wo -munge /srv/www/<domain>/`: it
  can write its own web root with rsync and do nothing else. `-munge` stores an uploaded
  symlink so that it leads nowhere; Caddy would otherwise follow it out of the web root.
- The upload's target is the account and the server with an empty path, `deploy-…@host:`.
  `rrsync` (rsync 3.5) refuses an absolute path, also `/`.
- The private key exists only as a secret of the site's repository. The owner creates the pair
  with one documented command; the public key goes into the site's entry.
- The runbook says what to set in the site's repository: `DEPLOY_SSH_KEY`,
  `DEPLOY_KNOWN_HOSTS`, `DEPLOY_TARGET` and the variable `DEPLOY_ENABLED`, as
  `tshia.ng/.github/workflows/site.yml` expects them.

### hardening

- The measure is the CIS Red Hat Enterprise Linux 10 Benchmark, Level 2 Server, as the profile
  `xccdf_org.ssgproject.content_profile_cis` of the `scap-security-guide` that Rocky Linux ships
  (`ssg-rl10-ds.xml`; read on the server on 2026-11-28, ADR 0010). On any other distribution the
  role stops.
- Where `/etc/default/grub` has no `GRUB_CMDLINE_LINUX` line (Rocky's image), the role adds it
  with the audit options CIS asks for; the remediation cannot add the line, only fix it.
- Remediation comes from that same content, so the rules that are applied and the rules that
  are measured cannot drift apart. Own tasks only where the content cannot do it: `/tmp` is
  kept in memory and nothing can be executed from it, the second log service (rsyslog) is
  removed because the journal keeps the logs, and the package with the audit tools is
  installed, which the remediation needs and does not install itself.
- A fresh server gets two rounds of remediation, because some fixes undo part of an earlier
  one, and then restarts once: part of what the rules set only holds after a restart. A server
  that is in line is only measured; a later run that finds a failing rule applies it and
  restarts the server as well.
- **Exceptions** live in one file, `hardening/exceptions.yml`: the rule's id, the reason, the
  date and "approved by the owner". The scan runs with exactly these rules switched off. A rule
  that fails and has no exception fails the run. The role refuses an entry without a reason
  or an approval.
- The exceptions the owner approved on 2026-11-27, six of 439 rules: the separate partitions
  for `/var`, `/var/tmp`, `/var/log`, `/var/log/audit` and `/home` (the provider's image has
  one), and sending logs to a remote log host (there is none).
- A seventh exception, approved by the owner on 2026-11-28: the rule that asks for the
  distribution's package key. Rocky's content names a key that Rocky Linux 10.3 does not ship,
  so the rule cannot pass.
- **root and the boot menu** get the admin's password once, the first time the role finds them
  without one (CIS; the owner, 2026-11-27). Both only matter at the provider's console: root
  cannot log in over SSH, and starting the server needs no password, only changing a boot
  entry does. Afterwards both are the owner's to change.
- A root password the provider set with a weak hash (sha512crypt or sha256crypt without more
  rounds, MD5 and older) counts as none: the role replaces it with the admin's password
  (the owner, 2026-11-28). Windcloud's order form sets one with 5000 rounds, and Lynis takes
  points off for it (AUTH-9229). A password changed later with `passwd` is hashed with
  yescrypt and stays.
- **USB** lets no device in: every USB controller is set to `authorized_default=0` and
  `authorized=0`, by a udev rule at every start and at once by the run (Lynis USB-2000). The
  server has no USB device; the provider's console uses PS/2 (seen on 2026-11-28).
- `base` and `hardening` must agree: nothing in `hardening` may lock the admin out or close a
  port that `base` opens.

### audit

The last part of the command. Each check ends the run red when it fails.

| Check | Runs on | Passes when |
|---|---|---|
| CIS scan (OpenSCAP) | the server | no rule fails outside `hardening/exceptions.yml` |
| ssh-audit | the control computer | no failure and no warning |
| Lynis | the server | no warning; the hardening index is recorded and must not fall |
| HTTP and TLS check (`scripts/site_check.py`) | the control computer | for every site: the headers exactly as specified on a page, a 404 and a redirect; no script allowed beyond the site's own files (no inline script, no `eval`, no other host); every redirect of the list; the 404 pages; for a site with `mta_sts`, the policy on `mta-sts.<domain>` (status 200, `text/plain`, the exact body, the headers) and a 404 for another path there; TLS 1.0 and 1.1 refused, 1.2 and 1.3 accepted; HTTP answers 301; compression; cache headers; no `Server` header |

- The checks from outside ask the server at its own address, not at what DNS says, so a
  server is measured before a domain points to it.
- A site nobody has uploaded yet is checked for everything but its pages: TLS, the headers on
  its 404 and every redirect. The run says so for each such site.
- What the check expects is written down in `roles/audit` once more and not read from the
  settings of `roles/web`, so a mistake there cannot pass as its own measure.
- Lynis comes from the 3.1.7 tag of its project's repository, pinned by checksum. Its
  hardening index on the finished test machine is 87 (2026-11-28, after `hardening-6`; 83
  before).
- After ssh-audit the run waits until the server lets the control computer in again: sshd
  keeps an address out for a short while after that many connections.

The reports go to `reports/<host>/<date>/` on the control computer. They describe the server
in detail and are not committed.

Two checks need the public server and outside services, and belong to `golive`: Mozilla
Observatory (its API from a script: to verify) and securityheaders.com (by hand, the result
recorded). Goal for both: A+.

### watch

Two watchers, because a server cannot report its own outage.

- **From outside:** a scheduled GitHub Actions workflow in this repository (`watch.yml`; its
  last state in the Actions cache, ADR 0011) runs `scripts/site_check.py` against every site
  once an hour and fails when a site does not
  answer as specified or a certificate has fewer than 14 days left.
- **On the server:** a timer checks once an hour for failed systemd units, a failed update
  run, a reboot that is pending for more than a day, a report of changed system files (AIDE),
  and a disk more than 80 % full.

- **AIDE around the nightly update** (the owner, 2026-11-28): before the update, `aide --check`
  compares the system files with the database of the night before, and the watcher reports
  every change since then; after a successful update the database is written anew, so the
  update's own changes are not reported. The gap is the few minutes of the update itself.
- **auditd's rotated logs are not a change** (the owner, 2026-12-01): auditd keeps every log
  (`keep_logs`, CIS) and starts a new `/var/log/audit/audit.log.<n>` several times a day.
  AIDE does not report these files (a rule in `/etc/aide.d/`, which Rocky Linux's
  `/etc/aide.conf` reads). Otherwise the same line would be reported every night, it would
  never be "over", and a real change would never get a message of its own (seen on the real
  server on 2026-11-30). The price: a rotated log that is deleted is not reported either.
- **Without the bot's token** (no `~/.config/infra/secrets.yml` on the computer that runs the
  command) the watcher is installed but stays off, and the run says so. A secrets file that
  others can read stops the run.

Both send one message per new problem and one when it is over, to the owner's Telegram through
a bot (decided by the owner on 2026-11-26). The messages are in German with a Geldspeicher
theme (Entenhausen): two lines, the first a randomly chosen opener from a few, with a Taler 🪙
(💰 when it is over) as the symbol and no alarm or siren emoji; the second names the server
and the problem exactly, `<name>: <problem>` or `<name>, wieder gut: <problem>` (decided by the
owner on 2026-11-29). The bot's token and the chat id are secrets (see below). GitHub's own mail about a
failed scheduled workflow is the fallback when Telegram itself fails.

### taaada

Added after V1, with the owner's word on 2026-12-11. It is the first service on this server
that is not a static site and the first that holds credentials of other services; the intent's
"nothing that is not static" is widened for this one service and no other. What the role does
is specified in the Taaada repository, `SPEC-rollout.md` (approved by the owner on
2026-12-11); this section is its summary and wins nowhere over it.

- It installs one named release of Taaada: Rocky Linux's `python3.14`, a system user
  `taaada` without login or home, the release's wheel and `requirements.txt` checked against
  SHA-256 sums written here, in a virtual environment `/opt/taaada/<release>` with
  `/opt/taaada/current` pointing to it.
- `taaada.service` runs `taaada relay` as `taaada`, its state in `/var/lib/taaada`, with the
  systemd limits of SPEC-rollout; `systemd-analyze security` rates it "OK" or better.
  `taaada-dry-run.service` runs the dry run once, on demand.
- It opens no port; it needs outbound HTTPS to Telegram, Mastodon and Bluesky only.
- A switch `taaada_enabled`, off by default: off, everything is installed and the service does
  not run. Without the `taaada_*` secrets it stays off whatever the switch says, and the run says
  so, as the watcher does.
- The watcher's existing check for failed units covers the service.
- A new release is three values here (the release and two sums) and a run of the command. From
  release 3 on the state file has version 3, which release 2 cannot read: going back to release 2
  needs the copy of the state file made before the update (docs/runbook.md, section 12).

### Secrets

The repository holds none. V1 has three kinds; `taaada` adds a fourth.

| Secret | Lives |
|---|---|
| The admin's password | in the owner's head or password manager; typed at each run |
| The Telegram bot's token and the chat id | `~/.config/infra/secrets.yml` on the owner's computer (mode 600), read by the command; on the server in a file only root can read; as secrets of this repository for the outside watcher |
| Each site's private deploy key | as a secret of the site's repository, nowhere else |
| Taaada's credentials: the bot token of `@taaada_bot`, the owner's Telegram id, the Mastodon token, the Bluesky app password | `~/.config/infra/secrets.yml` as `taaada_*` keys; on the server in `/etc/taaada/env` (root, 0600), read by systemd |

Nothing needs a backup: the sites come from their repositories, the certificates are issued
again, and the configuration is this repository. Taaada's state file neither (but the update to
release 3 is the one time it is copied, by hand, so that release 2 can come back): without it the
relay starts afresh, and Telegram hands over again what it has not confirmed; a post that
was half relayed at that moment may appear twice on Mastodon.

## Commands

```sh
uv sync --locked                                                       # the pinned tools
uv run --locked ansible-galaxy collection install -r requirements.yml  # the collection
uv run ansible-playbook site.yml                                       # set up and audit the servers
uv run ansible-playbook site.yml --limit <host>                        # one server
scripts/check.sh fast                                                  # after every change
scripts/check.sh task                                                  # before every commit
scripts/check.sh full                                                  # CI: task plus the run against a fresh machine
scripts/vm.sh up | run | down                                          # the test machine by hand (harness)
uv run python scripts/site_check.py <url>…                             # the HTTP and TLS check alone
```

## Project Structure

```
site.yml                   → the one playbook: base, web, deploy, hardening, watch, audit
inventory/hosts.yml        → the servers
inventory/group_vars/webservers/
                           → sites.yml (the list of sites), and the settings of each role
roles/<module>/            → one role per module: tasks/, templates/, handlers/, defaults/
hardening/exceptions.yml   → the CIS exceptions with their reasons
scripts/                   → check.sh, floor_guard.py, vm.sh, site_check.py, ai_usage.py
tests/                     → pytest: the Python in scripts/, and tests/vm/ for the test machine
reports/                   → scan reports of real runs, not in git
docs/adr/, docs/intent/    → decisions and the intent
docs/runbook.md            → rent a server, DNS, first run, rebuild, add a site
.github/workflows/         → check.yml (the tiers), watch.yml (the outside watcher)
```

## Code Style

Ansible: every module by its full name, every task named as a sentence that says what is true
afterwards, `state` always written out, a module instead of `command` wherever one exists, and
a role's variables carry the role's name. A configuration file is checked before it replaces a
working one.

```yaml
- name: Caddy's configuration lists every site
  ansible.builtin.template:
    src: Caddyfile.j2
    dest: /etc/caddy/Caddyfile
    owner: root
    group: caddy
    mode: "0640"
    validate: caddy validate --adapter caddyfile --config %s
  notify: Reload Caddy
```

Python: as in `scripts/floor_guard.py`, ruff's rules from `pyproject.toml`, types on every
function, no dependency beyond the standard library unless the owner agrees.

Comments say why, in English. Commit messages in English.

## Testing Strategy

| Level | What | Tier |
|---|---|---|
| Lint | ruff, ansible-lint (profile `production`), the floor guard | fast, task, full |
| Unit | pytest for the Python in `scripts/`, 85 % line coverage (ADR 0012) | task, full |
| Mutation | mutmut over the Python in `scripts/`: the tests catch 95 % of the mutants (ADR 0012) | full |
| Syntax | `ansible-playbook --syntax-check site.yml` | task, full |
| Machine | The command runs twice against a fresh Rocky Linux 10.3 machine: the first run ends green, the second changes nothing, the audit passes, and a fixture site uploaded through its deploy account is served with the right headers, redirects and error pages | full |

- The machine test is the proof that "one command, and the server stands" still holds. It runs
  in CI on every push, and on the owner's computer with the same script.
- GitHub's runners can start the machine for this private repository (`harness-1`, tried on
  2026-11-26, ADR 0008): QEMU/KVM in a container, the same on the owner's computer.
- A role is written test first: the check that fails on the fresh machine comes before the
  task that makes it pass.
- Nothing is tried on the real server that did not pass on the test machine.

## Boundaries

**Always**

- `scripts/check.sh task` before every commit; the machine test before a run against the real
  server.
- Every fact about an outside tool from its own pages, with the date.
- Every commit written as if the repository were public.

**Ask first**

- A new CIS exception, or any other rule switched off.
- A run against the real server: the owner starts it, or says so each time.
- A new dependency, collection or outside service.
- A change to the ports, the users, or who may log in.
- Moving HSTS from `trial` to `full`.

**Never**

- A secret in the repository, encrypted or not.
- `NOPASSWD`, a root login, SELinux switched off or permissive.
- A setting made by hand on the server that is not in the repository.
- A check weakened or an exception added to get a run green.

## Success Criteria

1. On a fresh Rocky Linux 10.3 machine, `uv run ansible-playbook site.yml` ends green, and a
   second run reports `changed=0`.
2. The CIS scan reports no failing rule outside `hardening/exceptions.yml`, and the owner has
   approved every exception in that file.
3. ssh-audit reports no failure and no warning; Lynis reports no warning.
4. `scripts/site_check.py` passes for tshia.ng: the eight headers on a page, on a 404 and on a
   redirect; every redirect of the list with and without a trailing slash; `/de/` to `/`; the
   German and the English 404 page; TLS 1.2 and 1.3 only; HTTP to HTTPS with a 301.
5. The deploy job of `tshia.ng` uploads the site on a push to `main`, and the deploy key can do
   nothing but write its web root (a login and a write elsewhere are refused; tested).
6. https://tshia.ng is online from this server. Mozilla Observatory and securityheaders.com
   show A+.
7. A site switched off on the test machine produces one Telegram message, and one more when it
   is back. A certificate with fewer than 14 days left produces one.
8. The rebuild is proven once: a second fresh test machine, the same command, the same green
   audit.
9. `docs/runbook.md` covers renting a server, the DNS records (A, AAAA, `www`, CAA), the first
   run, a rebuild and adding a site, and the owner has followed it once.
10. CI is green, release 1 is tagged, and the README says how it was made.

## Out of Scope (Deferred)

- Moving Stickler's site was no part of V1, which only made sure a second site with its own
  Content-Security-Policy is possible. It moves with golive-6 (tasks/todo.md), with its script
  ("Scripts" above; the owner, 2026-12-02, instead of "it has to work without one before it
  moves here").
- Entering tshia.ng in the HSTS preload list: by hand, after HSTS is `full` and has run for a
  while. Hard to undo.
- Renting the server and setting DNS through a provider's API: by hand, the runbook says what.
- DNSSEC: depends on the registrar; the runbook notes it, V1 does not require it.
- Atomic deploys (a new version becomes visible in one step): rsync writes file by file.
- fail2ban or a web application firewall: with keys only and static files, they add little.
- The BSI profile as a second report (ADR 0006).
- Dashboards, visitor statistics, mail, databases, anything that is not static (the intent).
- A second server, a CDN, failover.

## Decided with this spec

The owner, on 2026-11-26:

- Every message goes to Telegram.
- Caddy writes no access log.
- Caddy updates itself with the system.
- The outside watcher checks once an hour. That is about 720 CI minutes a month for a private
  repository; the owner expects the repository to be public by then, where they cost nothing.
- Scripts only from a site's own files, and only where its entry says so: tshia.ng for the tab
  prank of disable-javascript.org, Stickler's site for its `site.js`.

## Open Questions

1. **The provider** is Windcloud, a VPS XS with Rocky Linux 10.3 (the owner, 2026-11-28,
   ADR 0001). Measured on the test machine (2026-11-26): 1 GB of memory is enough for the
   setup, the OpenSCAP scan and AIDE.
2. **The admin** is `phantomias` (the owner, 2026-11-27), with the owner's key
   `~/.ssh/id_ed25519_windcloud.pub` (the owner, 2026-11-28). Still open: whether the password
   is typed at each run (built) or read from the password manager.
3. **Headers and redirects live here,** in the site's entry, copied from the website
   repository's docs. A change to them is then a change in two repositories. Assumed; the
   owner wants to settle the headers later (2026-11-26), before `web` builds them. The titles
   and icons of the tab prank are settled in the website repository, not here.

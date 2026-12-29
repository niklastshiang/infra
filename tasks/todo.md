# Tasks: infra V1

Plan: [plan.md](plan.md) · Spec: [SPEC.md](../SPEC.md)

For every task: `scripts/check.sh task` is green, the change is committed, and what the task
learned about an outside tool is written down with its source and date. Sizes: S is one or two
files, M three to five.

## Phase 1: harness

- [x] **harness-1: Can CI start a virtual machine? (spike)** (2026-11-26: yes, ADR 0008)
  - Acceptance: A throwaway workflow shows whether a GitHub runner of a private repository has
    `/dev/kvm` and boots the AlmaLinux 10.3 cloud image far enough to log in over SSH. The same
    is tried on the owner's Fedora Atomic. The result, and how QEMU is provided in both places,
    is ADR 0008.
  - Verify: the workflow run's log; `ssh` into the machine on the owner's computer.
  - Files: `docs/adr/0008-test-machine.md`, a workflow on a branch that is deleted afterwards
  - Size: S · Depends on: –

- [x] **harness-2: `scripts/vm.sh` starts and removes a fresh machine** (2026-11-26)
  - Acceptance: `scripts/vm.sh up` downloads the image once, checks its checksum, boots a
    machine with a key made for this run and waits until SSH answers; `down` leaves no process
    and no disk behind. `oscap info` on the machine names the CIS Level 2 Server profile, or
    ADR 0006 is reopened.
  - Verify: `scripts/vm.sh up && scripts/vm.sh down`; a wrong checksum is refused.
  - Files: `scripts/vm.sh`, `tests/vm/`, `.gitignore`, `docs/adr/0006-security-baseline.md`
  - Size: M · Depends on: harness-1

- [x] **harness-3: The machine test in the `full` tier** (2026-11-26; the counter-proof turned
  the run red)
  - Acceptance: `scripts/vm.sh run` runs `site.yml` twice against a fresh machine and fails when
    the first run fails or the second reports a change. `scripts/check.sh full` and CI run it.
    The part that reads Ansible's result is Python with tests.
  - Verify: a task added on purpose that always reports "changed" turns the run red.
  - Files: `scripts/vm.sh`, `scripts/run_result.py`, `tests/test_run_result.py`,
    `scripts/check.sh`, `.github/workflows/check.yml`
  - Size: M · Depends on: harness-2

- [x] **harness-4: The checks without deprecation warnings** (the owner, 2026-12-01; 2026-12-29: two
  warnings are left, both name ansible-core's own callbacks)
  - State (2026-12-01): every `ansible-lint` run (ansible-lint 26.11.1, ansible-core 2.22.0)
    warns that the callbacks `oneline` and `tree` are removed in ansible-core 2.23. Nothing in
    this repository uses them: `ansible-playbook` does not warn, and `ansible.cfg` names no
    callback. ansible-lint loads every plugin of ansible-core when it starts.
  - Acceptance: with the next version update of ansible-core or ansible-lint (CLAUDE.md, ADR
    0003), `scripts/check.sh task` shows no deprecation warning, or each one left names
    something outside this repository and is written down here. Nothing is silenced in
    `ansible.cfg` to get there.
  - Verify: `scripts/check.sh task 2>&1 | grep -c DEPRECATION`
  - Files: `pyproject.toml`, `uv.lock` (the update itself)
  - Size: S · Depends on: the next version update
  - Result (2026-12-29): the next update was ansible-core 2.22.1 (ADR 0003); ansible-lint
    26.11.1 is still the newest. `scripts/check.sh task` shows the same two warnings as before,
    and both name something outside this repository: the callbacks `oneline` and `tree` of
    ansible-core itself ("This feature will be removed from ansible-core version 2.23",
    `Origin: <unknown>`). They are printed while ansible-lint loads ansible-core's plugins;
    nothing here names either callback, and nothing is silenced in `ansible.cfg`. They end
    with the update to ansible-core 2.23, which removes both; count again then.

### Checkpoint: harness
- [x] The machine test is green in CI, or the owner has decided the fallback (2026-12-01: every
  push runs `scripts/check.sh full` with the machine test, green since watch-4)
- [x] ADR 0006 and 0007 confirmed or changed (confirmed by the owner, 2026-12-01)
- [x] Review with the owner (2026-12-01)

## Phase 2: base

- [x] **base-1: The admin user, and the same command for the first and every later run**
  (2026-11-26; the admin's real name and keys are still the owner's to set)
  - Acceptance: On a fresh machine the run logs in as root, creates the admin with the owner's
    key and password, and closes the root login. A later run logs in as the admin and uses
    `sudo` with the password. Neither needs a different command.
  - Verify: machine test; `ssh root@…` is refused afterwards; `sudo -n true` fails.
  - Files: `site.yml`, `roles/base/`, `inventory/group_vars/webservers/base.yml`
  - Size: M · Depends on: harness-3 · Needs from the owner: the admin's name, how the password
    is given

- [x] **base-2: SSH with keys and current algorithms only** (2026-11-26; the key exchanges
  are post-quantum only, so a client needs OpenSSH 9.0 or newer)
  - Acceptance: Password login is off, only the admin may log in, and ssh-audit reports no
    failure and no warning against the machine.
  - Verify: machine test with ssh-audit 3.9.0; a password login attempt is refused.
  - Files: `roles/base/`, `pyproject.toml`, `uv.lock`, `scripts/vm.sh`
  - Size: S · Depends on: base-1

- [x] **base-3: Firewall, SELinux and time** (2026-11-26; checked on the machine itself, as the
  test machine's network shows only its SSH port to the outside)
  - Acceptance: Only 22/tcp, 80/tcp, 443/tcp and 443/udp answer, over IPv4 and IPv6; SELinux
    is enforcing; `chrony` runs and the clock is UTC.
  - Verify: machine test: a port scan from outside, `getenforce`, `timedatectl`.
  - Files: `roles/base/`, `requirements.yml`
  - Size: S · Depends on: base-1

- [x] **base-4: Automatic updates with a reboot at night** (2026-11-26; by hand: a triggered
  run installed all 17 pending updates and rebooted the machine)
  - Acceptance: `dnf-automatic` installs all updates daily and reboots between 02:00 and 03:00
    UTC only when an update needs it. How `dnf-automatic` does this is read on its own pages
    first.
  - Verify: machine test: an outdated package is updated by a triggered run; the timer and the
    reboot setting are in place.
  - Files: `roles/base/`
  - Size: S · Depends on: base-1

- [x] **base-5: The journal keeps 14 days** (owner's decision, 2026-11-29; machine test green)
  - Acceptance: The journal keeps nothing older than 14 days (`MaxRetentionSec=14day`, a
    drop-in of its own); journald restarts through a handler when it changes. The CIS
    remediation does not write the same file; the second run changes nothing.
  - Verify: machine test: the running journald's merged configuration has
    `MaxRetentionSec=14day`; second run changed=0; CIS without a failing rule.
  - Files: `roles/base/`, `SPEC.md`, `tests/vm/verify.sh`
  - Size: XS · Depends on: base-1
  - On the real server (2026-11-29): the owner's run changed 2 things, the drop-in and the
    journal's restart; the privacy statement of tshia.ng names the 14 days since then.

### Checkpoint: base
- [x] A fresh machine ends with an admin, closed root login, firewall and updates; the second
      run changes nothing
- [x] Review with the owner (2026-12-01)

## Phase 3: web

- [x] **web-1: `scripts/site_check.py`, the HTTP part** (2026-11-26; the TLS part of web-3 is
  in it already)
  - Acceptance: Given a URL and what to expect, it checks status, the headers exactly as
    specified, that no script is allowed beyond the site's own files, redirects with and
    without a trailing slash, the 404 pages, compression, cache headers and the missing `Server`
    header. It names every difference and exits non-zero.
  - Verify: `uv run pytest tests/test_site_check.py` against a local test server that is right
    once and wrong in each way once.
  - Files: `scripts/site_check.py`, `tests/test_site_check.py`
  - Size: M · Depends on: –

- [x] **web-2: Caddy serves one site of the list** (2026-11-26; Caddy runs as `httpd_t`; a
  configuration Caddy rejects left the old one in place, tried by hand)
  - Acceptance: Caddy 2.11.9 comes from the COPR with its key checked. A fixture site in
    `/srv/www/<domain>/` is served over HTTPS with a certificate of Caddy's internal CA. SELinux
    stays enforcing; Caddy can read the web root and nothing in it can be executed. The SELinux
    domain Caddy runs in is written down.
  - Verify: machine test fetches the fixture's start page; `caddy validate` runs before a
    reload; a broken template leaves the old configuration in place.
  - Files: `roles/web/`, `inventory/group_vars/webservers/sites.yml`, `tests/vm/site/`
  - Size: M · Depends on: base-3

- [x] **web-3: Headers, HSTS stages and TLS** (2026-11-26, built on the spec's assumption that
  a site's headers live in its entry here; the owner still wants to settle that)
  - Acceptance: Every answer carries the seven headers, a site's own Content-Security-Policy
    replaces the default, `hsts: trial` and `hsts: full` send what the spec says, HTTP answers
    with a 301, and only TLS 1.2 and 1.3 with the suites of Mozilla's "intermediate" profile are
    accepted. The profile's current values are read on its own pages first.
  - Verify: machine test with `site_check.py`, its TLS part added and tested.
  - Files: `roles/web/`, `scripts/site_check.py`, `tests/test_site_check.py`
  - Size: M · Depends on: web-1, web-2 · Needs from the owner: where a site's headers are kept

- [x] **web-4: Redirects, error pages, compression, caching, aliases** (2026-11-26, with the
  fixture sites; tshia.ng's real entry comes with `golive`, it needs the deploy key)
  - Acceptance: The fixture site answers every redirect of its entry with a 301, a missing path
    with status 404 and the right page, `www` with a 301 to the domain, `security.txt` as
    `text/plain; charset=utf-8`, and sends the compression and cache headers of the spec. No
    directory is listed.
  - Verify: machine test with `site_check.py`; tshia.ng's real entry is in `sites.yml`.
  - Files: `roles/web/`, `inventory/group_vars/webservers/sites.yml`, `tests/vm/site/`
  - Size: M · Depends on: web-3

- [x] **web-5: A change of the ACME service restarts Caddy** (2026-11-29)
  - Why (2026-11-29, golive-3): with DNS in place Caddy took a certificate from Let's
    Encrypt's staging service; after `web_acme_ca` was removed, the role's reload kept serving
    it, and the audit ended red ("unable to get local issuer certificate"). A restart by hand
    made Caddy take a real certificate at once.
  - Acceptance: changing `web_acme_ca` (set, changed or removed) restarts Caddy instead of
    reloading it; a run that changes nothing else does not restart it.
  - Verify: machine test (a second run changes nothing); the runbook's step "real
    certificates" names no restart by hand.
  - Files: `roles/web/`, `docs/runbook.md`
  - Size: S · Depends on: –
  - Done (2026-11-29): the role writes the chosen ACME service to `/etc/infra/caddy-acme-ca`
    after the Caddyfile (and its `caddy validate`); a change of that file notifies "Restart
    Caddy", so setting, changing or removing `web_acme_ca` restarts Caddy. The first run after
    this change restarts it once on an existing server (the file is new). Runbook step 6 names
    no restart by hand.

- [x] **web-6: MTA-STS for a site's mail** (the owner, 2026-11-29; on the real server the same
  day: the owner's DNS records, a run, the policy served in testing mode; `enforce` is open)
  - Acceptance: a site's optional `mta_sts` entry (mode, mx, max_age) makes Caddy serve
    `https://mta-sts.<domain>/.well-known/mta-sts.txt` as `text/plain` with the site's default
    headers, and 404 for any other path. tshia.ng starts with `mode: testing`, `mx:
    *.mailbox.org` (its MX are `mxext1` to `mxext4.mailbox.org`; mailbox.org's own policy
    names `*.mailbox.org` too), `max_age: 86400`, and moves to `enforce` after one or two weeks
    without a TLS report of a failure. SPEC.md ("web") is updated first. The runbook names the
    DNS records: `mta-sts` (A/AAAA or CNAME), TXT `_mta-sts` with `v=STSv1; id=…`, and TXT
    `_smtp._tls` with `v=TLSRPTv1; rua=mailto:postmaster@<domain>`.
  - Verify: machine test with `site_check.py`; on the server, the policy fetched over HTTPS.
  - Files: `SPEC.md`, `roles/web/`, `roles/audit/`, `scripts/site_check.py`, `tests/`,
    `docs/runbook.md`
  - Size: M · Depends on: golive-3 · Needs from the owner: the DNS records
  - Done (2026-11-29): SPEC.md, the role (an assert on the entry, the policy as a file with
    CRLF under `/srv/www/mta-sts.<domain>/.well-known/`, a Caddy block that serves only that
    path and answers 404 elsewhere), the audit and `site_check.py` (exact body, content type,
    headers, 404), the machine test (`site.test` has an entry) and tshia.ng's entry
    (`testing`, `*.mailbox.org`, 86400) are in. On the real server since 2026-12-01: the DNS
    records are set, the run is done, the policy answers over HTTPS. Open: `enforce` after
    one or two weeks without a TLS report of a failure.

- [x] **web-7: Stricter headers, a teapot and a text for curl** (the owner, 2026-11-29)
  - Acceptance: every answer of every site sends `Referrer-Policy: no-referrer` and
    `X-Frame-Options: DENY`. A site with `teapot: true` answers `/teapot` and `/teapot/` with
    418, `text/plain; charset=utf-8`, its headers and a teapot with the line `418 I'm a
    teapot`; a site without it does not. A site's `curl` entry (exact path to file) gives a
    `User-Agent` starting with `curl/` that file as `text/plain; charset=utf-8` with the
    site's headers, over HTTPS and over plain HTTP (domain and aliases), only when the file
    exists; otherwise the page (on HTTP the 301 to HTTPS, as for everyone else). Every answer
    on a mapped path says `Vary: User-Agent`. The role refuses an invalid `teapot` or `curl`
    with a clear message. tshia.ng sets `teapot: true` and
    `curl: {"/": "/terminal.txt", "/en/": "/en/terminal.txt"}`. SPEC.md ("web") first.
  - Verify: `tests/test_site_check.py` (each fault of teapot and curl named); machine test:
    `site_check.py` with `tests/vm/expect.json` and the real curl in `tests/vm/verify.sh`
    (headers on a page and a 404, 418 with headers and body, 404 on `other.test`, curl and a
    browser on `/` over HTTPS and HTTP, curl on `/en/` without its file gets the page).
  - Files: `SPEC.md`, `roles/web/`, `roles/audit/`, `scripts/site_check.py`, `tests/`,
    `inventory/group_vars/webservers/sites.yml`
  - Size: M · Depends on: web-6
  - Done (2026-11-29): headers in `web_headers` and `audit_headers`; the Caddyfile has a
    `handle @teapot` with `respond … 418` per site that sets it, `@curlN` matchers (path,
    `User-Agent curl/*`, `file`) that rewrite to the file, and for a site with `curl` an
    `http://<domain>, http://<alias>` block that serves the text to curl and redirects
    everything else; an assert checks both entries. `site_check.py` checks the teapot (or its
    absence) and every `curl` path with a curl and a browser `User-Agent` over HTTPS and HTTP;
    its other requests send no `User-Agent`, so the HTTP redirect check stays. The machine
    test's site sets both. On the real server since 2026-12-01: the owner's run; the website
    builds `/terminal.txt` and `/en/terminal.txt` itself (Hugo's `terminal` output of the
    home page) and had them up already. The outside watcher's check passes from this computer.

- [ ] **web-8: An onion address for the sites** (the owner, 2026-11-29: "für die Zukunft")
  - Acceptance: tshia.ng is also reachable as a Tor onion service (v3) on the same server:
    Tor from the distribution's or the Tor Project's pinned repository, the service's key made
    on the server and kept out of the repository, Caddy answering the onion name over HTTP with
    the site's headers, and an `Onion-Location` header on the HTTPS site. The audit still
    passes (CIS, Lynis, ssh-audit); the hardening role's values hold for Tor's files. The
    privacy page of the website names it if it changes what the server processes.
  - Open before it starts: whether the onion key is backed up (a rebuild otherwise gives a new
    address), and which sites get one.
  - Open before it starts (the owner, 2026-12-02, from
    https://マリウス.com/how-i-publish-this-website/, published 2026-12-02, read that day):
    - Windcloud confirms in writing that a Tor onion service may run on the server (a hidden
      service only, no relay, no exit). The author of that article asked his data centre the
      same before he started.
    - Whether the onion site gets a build of its own. The pages of tshia.ng link relatively,
      but the Atom feed, the sitemap and the canonical links hold absolute URLs: served
      unchanged, they send a Tor visitor to https://tshia.ng. A build of its own is a second
      Hugo run with the onion address as `baseURL` in the website's repository and a second
      upload; without it the task says which links leave Tor.
  - Verify: the machine test reaches the onion service through Tor inside the machine;
    `scripts/check.sh full`.
  - Files: `roles/web`, a new role or tasks for Tor, `SPEC.md`, `docs/runbook.md`
  - Size: M · Depends on: web-7

- [x] **web-9: Temporary redirects for the hidden blog** (the owner, 2026-12-28)
  - Acceptance: a redirect's entry may say `status: 302`; without it the answer stays 301, and
    the role refuses every other status. tshia.ng sends `/blog`, `/blog/wie-stickler-entstand`,
    `/en/blog` and `/en/blog/how-stickler-came-about` on with a 302, with and without a trailing
    slash, as `docs/redirects.md` of the website says; `/rss.xml` and `/atom.xml` no longer
    redirect. SPEC.md ("web") first.
  - Verify: `tests/test_site_check.py`; the machine test's site has a 302 with a fragment.
  - Files: `SPEC.md`, `roles/web/`, `scripts/site_check.py`, `tests/`,
    `inventory/group_vars/webservers/sites.yml`
  - Size: S · Depends on: web-4
  - Order on the real server: the owner's run of the command from this branch, then the merge
    here (the outside watcher reads `main`), then the website without the blog (its PR 5).
  - Result (2026-12-29): merged first (PR 1), then the owner's run from `main` (`changed=3`,
    no failure). The eight paths answer 302 to the targets of the entry, with and without the
    trailing slash; `/rss.xml` and `/atom.xml` answer 404. The outside watcher, started by hand
    on `main` (3630554), is green. No scheduled run of the watcher fell between the merge and
    the owner's run. Left for the owner: the website without the blog (its PR 5).

## Phase 4: deploy

- [x] **deploy-1: One upload account per site** (2026-11-26; the package is `rsync-rrsync`; a
  port forward is not tried on its own, the key carries `restrict`)
  - Acceptance: `deploy-<domain>` can write its own web root with rsync through its key and do
    nothing else. The name of the package that ships `rrsync` is read first.
  - Verify: machine test: an rsync upload with a test key is served; a shell login, a port
    forward and a write outside the web root are each refused.
  - Files: `roles/deploy/`, `scripts/vm.sh`, `tests/vm/`
  - Size: M · Depends on: web-2

### Checkpoint: web and deploy
- [x] A fixture site uploaded through its deploy account passes `site_check.py`
- [x] The owner has read the Caddyfile the role writes and finds it readable (2026-12-01)
- [x] Review with the owner (2026-12-01)

## Phase 5: hardening

- [x] **hardening-1: The first scan, without remediation** (2026-11-26: 203 rules pass, 202
  fail, 34 do not apply; 1 GB of memory is enough, the figures are in ADR 0001; 4 GB was not
  measured)
  - Acceptance: A scan of the machine as it stands after phase 4 gives the number of failing
    rules and its report. The memory a scan and an AIDE run need is measured on machines with
    1, 2 and 4 GB and written into ADR 0001.
  - Verify: the report exists; the three measurements are in the ADR.
  - Files: `roles/hardening/`, `docs/adr/0001-hosting-provider.md`
  - Size: S · Depends on: deploy-1

- [x] **hardening-2: Exceptions as one file** (2026-11-26; the tailoring file is an Ansible
  template and the role checks each entry, so there is no `scripts/tailoring.py`)
  - Acceptance: `hardening/exceptions.yml` lists rule, reason, date and approval. A script
    turns it into the tailoring file of the scan and refuses an entry without a reason or an
    approval. The scan runs with it and fails the run on any other failing rule.
  - Verify: `uv run pytest tests/test_tailoring.py`; a made-up failing rule turns the machine
    test red.
  - Files: `hardening/exceptions.yml`, `scripts/tailoring.py`, `tests/test_tailoring.py`,
    `roles/hardening/`
  - Size: M · Depends on: hardening-1

- [x] **hardening-3: Remediation from the distribution's content** (2026-11-26, tried on test
  machines with eight exceptions that are NOT approved and not in the repository: a first run
  takes about 7.5 minutes and ends green, a second changes nothing, and every check of
  `tests/vm/verify.sh` still passes. The role is not in `site.yml` yet: without approved
  exceptions it ends red, as it must.)
  - Acceptance: The role applies the CIS Level 2 Server rules from `scap-security-guide`.
    Afterwards the admin still logs in, an upload still works and the fixture site still
    passes `site_check.py`. The time the run takes is measured and the CI limit set from it.
  - Verify: machine test, twice (the second run changes nothing).
  - Files: `roles/hardening/`, `.github/workflows/check.yml`
  - Size: M · Depends on: hardening-2

- [x] **hardening-4: Every remaining rule passes or is an approved exception** (2026-11-27;
  six exceptions approved by the owner, root and the boot menu get the admin's password,
  the role is part of `site.yml`)
  - Acceptance: Each rule that still fails is either fixed by a task in the role or put to the
    owner with its reason. The scan reports no failing rule outside the file.
  - Verify: machine test; the owner's approval is in each entry.
  - Files: `hardening/exceptions.yml`, `roles/hardening/`, `CONSTRAINTS.md`
  - Size: M · Depends on: hardening-3 · Needs from the owner: a decision on each exception
  - What is left after remediation (2026-11-26), 8 of 439 rules:
    - `partition_for_home`, `partition_for_var`, `partition_for_var_tmp`,
      `partition_for_var_log`, `partition_for_var_log_audit`: the cloud image has one
      partition. Proposed: exception.
    - `service_systemd-journal-upload_enabled`: wants the logs sent to a log host; there is
      none. Proposed: exception.
    - `ensure_root_password_configured`: root has no password. To decide: set it (from the
      password the command asks for anyway), or exception.
    - `grub2_password`: the boot menu can be edited without a password. To decide: set it the
      same way, or exception.
  - Then: add `hardening` to `site.yml`, raise the CI time limit (a full machine test takes
    about ten minutes with it), and put the hardening checks into `tests/vm/verify.sh`.

- [x] **hardening-5: The security review's fixes** (security review of 2026-11-28; done the same day)
  - Acceptance: an alias domain gets its own site's headers (the template counted the aliases,
    not the sites); a deploy account cannot upload a symlink that Caddy follows (`rrsync
    -munge`); dotfiles such as `.env` and `.git` answer 404, `/.well-known/` still works; dnf
    checks Caddy's packages against the pinned key as a local file, not against a URL; CI
    checks gitleaks against a pinned checksum.
  - Verify: machine test: a second site with an alias, an uploaded symlink and an uploaded
    `.env` each answer as expected.
  - Files: `roles/web/`, `roles/deploy/`, `tests/vm/`, `scripts/site_check.py`,
    `.github/workflows/check.yml`
  - Size: S · Depends on: –

- [x] **hardening-6: Lynis' easy wins** (2026-11-28)
  - Acceptance: the Lynis suggestions the security review named are applied or answered: the
    kernel settings of KRNL-6000 (`kernel.kptr_restrict`, `fs.protected_fifos`,
    `fs.protected_regular`, `kernel.sysrq`, `kernel.unprivileged_bpf_disabled`,
    `net.core.bpf_jit_harden`, `dev.tty.ldisc_autoload`), a systemd sandbox for Caddy
    (BOOT-5264), the rounds in `/etc/login.defs` (AUTH-9230), the services the server does not
    need (gssproxy, udisks2, fwupd; the provider's guest agent stays if it needs it). Each only
    where CIS and the remediation agree. The Lynis floor in CONSTRAINTS.md rises to what the
    machine test then measures.
  - Verify: machine test and a run against the server, Lynis' index.
  - Files: `roles/hardening/`, `CONSTRAINTS.md`
  - Size: M · Depends on: hardening-5
  - Done (2026-11-28): the seven sysctls, the rounds in `/etc/login.defs`, `TCPKeepAlive no`,
    a systemd sandbox for Caddy, and cockpit, nfs-utils, gssproxy and udisks2 removed. Left as
    they are: MaxAuthTries and MaxSessions (CIS wants its exact values), fwupd (shim needs its
    dbxtool), kernel.modules_disabled (it forbids every module until the next boot). Machine
    test: Lynis 87 instead of 83, CIS still without a failing rule, 72 of 72 checks. The
    owner's next run against the server has to reach 87 too.
  - The owner's run against the server (2026-11-29): `failed=0`, `changed=18` (hardening-5,
    hardening-6 and watch-2 arriving), Lynis without a warning at index 87, CIS 400 rules
    pass and none fails, ssh-audit without a failure or warning. Reports in
    `reports/windcloud/2026-11-29/` (not in git). The second run right after: `changed=0`.

### Checkpoint: hardening
- [x] Success criterion 2: no failing rule outside the approved exceptions
- [x] The provider question has its memory figures
- [x] Review with the owner (2026-12-01)

## Phase 6: audit

- [x] **audit-1: Lynis as the second opinion** (2026-11-27; index 83)
  - Acceptance: Lynis 3.1.7, fetched by its checksum, runs on the server at the end of the
    command. A warning fails the run; the hardening index is recorded in `CONSTRAINTS.md` and
    must not fall.
  - Verify: machine test; a setting loosened on purpose produces a warning and a red run.
  - Files: `roles/audit/`, `CONSTRAINTS.md`
  - Size: S · Depends on: hardening-4

- [x] **audit-2: The audit is the last part of the command** (2026-11-27)
  - Acceptance: After the roles, the run does the CIS scan, Lynis, ssh-audit and
    `site_check.py` for every site of the list, writes the reports to `reports/<host>/<date>/`
    and ends red when one fails.
  - Verify: machine test; each of the four checks broken once on purpose.
  - Files: `site.yml`, `roles/audit/`, `scripts/vm.sh`
  - Size: M · Depends on: audit-1, web-4, base-2

### Checkpoint: audit
- [x] Success criteria 1 to 5 hold on the test machine (2026-12-01, machine test of watch-4:
  second run `changed=0`, CIS no failing rule, Lynis 87 without a warning, ssh-audit clean,
  `site_check.py` for the test sites, the upload account's twelve checks)
- [x] Review with the owner (2026-12-01)

## Phase 7: watch

- [x] **watch-1: One message per new problem, one when it is over** (2026-11-26; token and chat
  come from the environment)
  - Acceptance: A script takes the list of current problems, remembers the last one, and sends
    a Telegram message only for a problem that is new or gone. The token never appears in its
    output.
  - Verify: `uv run pytest tests/test_notify.py` against a fake Telegram endpoint.
  - Files: `scripts/notify.py`, `tests/test_notify.py`
  - Size: M · Depends on: –

- [x] **watch-2: The watcher on the server** (2026-11-28)
  - Acceptance: An hourly timer reports failed units, a failed update run, a reboot pending for
    more than a day, a report of changed system files and a disk more than 80 % full, through
    `watch-1`. The token lies in a file only root can read.
  - Verify: machine test: a unit stopped on purpose produces one message, its restart another.
  - Files: `roles/watch/`, `scripts/vm.sh`
  - Size: M · Depends on: watch-1, hardening-3
  - Done (2026-11-28): `roles/watch`, an hourly timer, `scripts/notify.py` on the server, the
    token in `/etc/infra/telegram.env` (root only), from `~/.config/infra/secrets.yml` on the
    owner's computer; without it the watcher stays off and the run says so. AIDE checks before
    the nightly update and renews after it (the owner, 2026-11-28). Machine test against a
    stand-in for Telegram: a failed unit told once, its end once, AIDE told and solved;
    87 of 87 checks.

- [x] **watch-3: The watcher from outside** (2026-11-28; the real message is open)
  - Acceptance: `watch.yml` runs `site_check.py` for every site once an hour and reports a site
    that does not answer as specified or a certificate with fewer than 14 days left. How it
    remembers the last state between runs is decided here.
  - Verify: machine test for both cases; one real message to the owner's Telegram.
  - Note: never `pull_request_target`; once the repository is public, a fork's pull request
    must not reach the secrets (security review, 2026-11-28).
  - Done (2026-11-28): `watch.yml` and `.github/workflows/watch.yml`, hourly; the expected
    answers come from the same tasks as the audit's (`roles/audit/tasks/expect.yml`); the last
    state lives in the Actions cache (ADR 0011). Machine test from this computer against a
    stand-in for Telegram: a site that does not answer told once, its return once, a
    certificate with fewer than 14 days told; 95 of 95 checks. Open: the owner's bot token and
    chat id as repository secrets, and one real message (checkpoint watch).
  - 2026-11-29: the owner made the bot, wrote `~/.config/infra/secrets.yml` (mode 600) and set
    `TELEGRAM_TOKEN` and `TELEGRAM_CHAT` as repository secrets; a test message sent with the
    file's values from the owner's computer arrived. The server's watcher, tried on the real
    server the same day: a transient unit failed on purpose (`systemd-run --unit=
    infra-watch-test /bin/false`) was told once, its `reset-failed` once; both arrived. Open:
    a real message from the outside watcher, which has nothing to check until golive-3 puts
    tshia.ng into `sites.yml`.
  - Files: `.github/workflows/watch.yml`, `scripts/site_check.py`, `tests/test_site_check.py`
  - Size: M · Depends on: watch-1, web-4 · Needs from the owner: the bot's token and the chat id

- [x] **watch-4: AIDE ignores auditd's rotated logs** (the owner, 2026-12-01)
  - Why: on 2026-11-30 at 04:03 the server's watcher told "AIDE: system files changed since
    the night before". AIDE's report named only six new files, `/var/log/audit/audit.log.17`
    to `.22`: auditd keeps every log (`keep_logs`, CIS) and rotates at 8 MB, several times a
    day. So the same line would come every night, never be over, and swallow a real change.
  - Acceptance: AIDE's configuration leaves out `/var/log/audit/audit.log.<n>`; every other
    file is checked as before, `audit.log` itself included. The CIS remediation's settings in
    `/etc/aide.conf` stay as they are, and the second run changes nothing.
  - Verify: machine test: a database, a forced rotation (`auditctl --signal rotate`), then
    `aide-check` reports nothing; a new file under `/etc` is still reported.
  - Files: `roles/watch/`, `tests/vm/verify.sh`, `SPEC.md`
  - Size: S · Depends on: watch-2
  - Done (2026-12-01): the rule `!/var/log/audit/audit\.log\.[0-9]+$` in
    `/etc/aide.d/infra-audit-logs.conf`, which Rocky Linux's `/etc/aide.conf` reads; the CIS
    remediation's file is not touched. `aide -p` shows `audit.log` still under the rule
    `/var/log/audit PERMS`. The machine test's new check was red before the rule. Machine test
    green: second run `changed=0`, CIS no failing rule, Lynis 87, 125 of 125 checks. On the
    real server the first night after the run still reports once (the new rule file, and the
    rotated logs leave the database); the night after, the "wieder gut" message comes.
    Run on the real server on 2026-12-01 (the owner). Still to see: the "wieder gut" message
    on the second morning after it.

### Checkpoint: watch
- [x] Success criterion 7 holds on the test machine (2026-12-01, machine test of watch-4: a
  site down told once, its return once, a certificate with fewer than 14 days told)
- [x] A real Telegram message has arrived (2026-11-29, from the server's watcher)
- [x] Review with the owner (2026-12-01)

## Phase 8: golive

- [x] **golive-1: The runbook** (2026-12-01; followed in golive-2 to golive-4)
  - Note: the website's workflow names `user@host:/path/to/webroot/` as `DEPLOY_TARGET`; with
    `rrsync` it has to be `deploy-tshia-ng@<host>:`, with nothing after the colon.
  - Acceptance: `docs/runbook.md` covers renting a server, the DNS records (A, AAAA, `www`,
    CAA), the secrets file, the first run, a rebuild, adding a site, and the deploy secrets of a
    site's repository. The first run compares the server's SSH host key with the one the
    provider's console shows before answering "yes" (security review, 2026-11-28).
  - Verify: the owner follows it in golive-2 and golive-3; what was unclear is fixed.
  - Files: `docs/runbook.md`, `README.md`
  - Size: S · Depends on: audit-2, watch-3
  - Written (2026-11-28), linked from the README. Open: the owner follows it (golive-3). CAA
    allows Let's Encrypt and Sectigo (ZeroSSL, Caddy's fallback) and forbids wildcards; the
    host key is compared before the first run, since a login that fails counts as a fresh
    server.

- [x] **golive-2: The first real server** (2026-11-28)
  - Note (2026-11-28): the owner rented a Windcloud VPS XS with Rocky Linux 10.3, at
    37.230.128.87 and 2a0c:d480:c1c1:1286::1c; root logs in with the key
    `~/.ssh/id_ed25519_windcloud`. Nothing has been run against it yet. Done the same day:
    - `roles/hardening` chooses the CIS datastream by distribution and adds
      `GRUB_CMDLINE_LINUX="audit=1 audit_backlog_limit=8192"` where the line is missing.
    - Fresh machine tests against Rocky Linux 10.3 and AlmaLinux 10.3, nothing set by hand:
      both green, the second run `changed=0`, all 49 checks of `tests/vm/verify.sh`, Lynis
      without a warning at index 83. AlmaLinux's scan accepts the seventh exception.
    - The owner chose Rocky Linux for the machine test and CI (ADR 0009) and confirmed
      Windcloud (ADR 0001). The admin's key is `~/.ssh/id_ed25519_windcloud.pub`; the server is
      in `inventory/hosts.yml`, with Let's Encrypt's staging service.
    - The owner's first run against the server (2026-11-28) ended only at Lynis: index 81, not
      83. Two points for root's password, which Windcloud's order form hashes as sha512crypt
      with 5000 rounds (AUTH-9229), three for a USB controller that lets devices in (USB-2000).
      The test machine had neither. Now it has both, the role replaces a weak root hash with
      the admin's password (the owner, 2026-11-28) and closes USB. Machine tests on Rocky and
      AlmaLinux green again, Lynis 83, 52 checks.
    - The owner's second run (2026-11-28): `failed=0`, `changed=3` (the two USB tasks and root's
      hash), no failing CIS rule, Lynis without a warning at index 83, ssh-audit without a
      failure or warning. Reports in `reports/windcloud/2026-11-28/` (not in git).
  - Acceptance: ADR 0001 is decided, the owner has rented the server and started the command,
    and the audit is green. Certificates come from Let's Encrypt's staging service until then.
  - Verify: the run's reports.
  - Files: `inventory/hosts.yml`, `docs/adr/0001-hosting-provider.md`
  - Size: S · Depends on: golive-1 · Needs from the owner: the provider, the server, the run

- [x] **golive-3: tshia.ng online** (2026-11-29)
  - Acceptance: The website's deploy job uploads the site, DNS points to the server, the
    certificates are real, `site_check.py` passes for https://tshia.ng, and Mozilla Observatory
    and securityheaders.com show A+.
  - Verify: the checks' results, recorded with their date.
  - Files: `scripts/observatory.py`, `tests/test_observatory.py`, `docs/runbook.md`
  - Size: M · Depends on: golive-2 · Needs from the owner: DNS, the deploy secrets, the check on
    securityheaders.com
  - So far (2026-11-29): the entry is in `sites.yml` (its headers live there, the owner); the
    deploy secrets are set in the website's repository and its deploy job uploaded the site
    (1.6 MB, to the server's address); DNS points to the server, with CAA. A run against the
    server without DNS ended red (Caddy has no certificate; the runbook now puts DNS first),
    and after `web_acme_ca` was removed Caddy kept serving a staging certificate until it was
    restarted by hand (web-5). Since then real certificates from Let's Encrypt. Observatory:
    A+, score 130, only `strict-transport-security` failing (`max-age=300`).
    securityheaders.com: A, the one warning HSTS' `max-age`. So the owner confirmed every
    subdomain and moved tshia.ng to `hsts: full` now, not in golive-5; the registrar's CNAME
    `mail.tshia.ng`, not needed by mailbox.org, was deleted first.
  - Done (2026-11-29): the run with `hsts: full` green (`changed=2`, the Caddyfile and its
    reload), the one before it `changed=0`; `site_check.py` passes for https://tshia.ng, Lynis
    87. HSTS `max-age=63072000; includeSubDomains; preload` on the domain and on `www`'s 301.
    Observatory: A+, score 140, no failing test (`scripts/observatory.py`). securityheaders.com:
    A+ (the owner). The domain is not submitted to the HSTS preload list; that is the owner's
    to decide, and hard to undo.

- [x] **golive-6: Stickler's site on this server** (2026-12-04; the owner, 2026-11-29)
  - Acceptance: `stickler.tshia.ng` is an entry in `sites.yml` with its own deploy key; the
    Stickler repository's own deploy job uploads the built site (only the files, no git on the
    server); the site is uploaded to the server's address while GitHub Pages still serves it;
    then the CNAME `stickler` points to `tshia.ng`, a run gets the certificate, the audit is
    green, and GitHub Pages is switched off.
  - Verify: `site_check.py` for https://stickler.tshia.ng; the old Pages URL no longer serves.
  - Files: `inventory/group_vars/webservers/sites.yml`, `docs/runbook.md`
  - Size: S · Depends on: golive-3 · Needs from the owner: the DNS change, the deploy secrets
    in the Stickler repository, switching Pages off
  - State (2026-12-03): the entry is in `sites.yml` with a policy of its own (`script-src
    'self'` for the site's one script, `media-src 'self'`; SPEC.md, "Scripts", the owner,
    2026-12-02). The Stickler repository's deploy job (branch `claude/site-own-server`, started
    by hand) uploaded the site on 2026-12-02 while GitHub Pages served it. The owner changed
    the CNAME on 2026-12-03; the run after it still ended red, the certificate came after a
    restart of Caddy (docs/runbook.md, "Moving a site that is live somewhere else"). The run
    after that: green, `changed=0`; `site_check.py` passes for both sites; pages, the script
    and the 404 answer with the site's headers.
  - Done (2026-12-04): the owner switched GitHub Pages off and `claude/site-own-server` is in
    the Stickler repository's `main`. GitHub's API answers 404 for the repository's Pages
    site; the old URL `niklastshiang.github.io/stickler` answers 404 without the slash and for
    `/index.html`, `/site.js` and `/404.html`. Only `/stickler/` still answered from the
    CDN's store (Frankfurt, thirteen minutes old, no `Cache-Control`, so how long it stays is
    not known) with the 301 to https://stickler.tshia.ng/ that Pages sent while the custom
    domain was set. `watch.yml`, run by hand without Telegram: `site_check.py` passes for
    tshia.ng and stickler.tshia.ng.

- [ ] **golive-8: The demo of the theme säksiboii on this server** (the owner, 2026-12-04)
  - Acceptance: `saeksiboii.tshia.ng` is an entry in `sites.yml` with its own deploy key; the
    theme repository's workflow uploads the built demo instead of publishing it to GitHub
    Pages; the demo is built for the root of its own domain, not for `/saeksiboii/`; the
    theme's release 3 names the new address; then GitHub Pages is switched off.
  - Verify: `site_check.py` for https://saeksiboii.tshia.ng; the pages, the stylesheet, a
    font and both 404 pages answer with the site's headers.
  - Files: `inventory/group_vars/webservers/sites.yml`; in the theme's repository
    `exampleSite/hugo.toml`, `theme.toml`, `README.md`, `scripts/`, `.htmltest.yml`,
    `.github/workflows/theme.yml`
  - Size: M · Depends on: golive-6 · Needs from the owner: the DNS record, the run, the
    deploy secrets in the theme's repository, switching Pages off
  - State (2026-12-04): the owner set the CNAME `saeksiboii` to `tshia.ng` (both name servers
    answer with it). The entry is in `sites.yml`; the owner's two runs: `changed=10`, then
    `changed=0`, both without a failure, and https://saeksiboii.tshia.ng/ answers with its
    certificate, the site's headers and 404 until the first upload. The key pair is in `~/.ssh/deploy-saeksiboii.tshia.ng`.
    The theme repository's branch `claude/demo-own-server` (6c09491) builds the demo for the
    new address and replaces the Pages jobs with an upload job, off until `DEPLOY_ENABLED`
    is `true`; `scripts/check` passes and still builds below a subpath, for a made-up
    address.
    The owner set the three secrets and `DEPLOY_ENABLED`; the branch is in the theme's `main`
    (6c09491) and its run uploaded the demo. `site_check.py` passes for the three sites
    (asked at the server's address: this computer's resolver still held the answer from
    before the record); both languages, both 404 pages, a font and the counter's picture
    answer with the headers and cache times of the entry.
  - Decided (the owner, 2026-12-04): no release of the theme only for the demo's address.
    Release 3 comes with the theme's next real change; until then GitHub Pages stays on and
    shows the demo as of 2026-12-04, because the workflow no longer publishes there. The
    theme's pull request at themes.gohugo.io (gohugoio/hugoThemesSiteBuilder#864) is open;
    whether that site reads `demosite` from the newest tag (v2.0.0, the old address) or from
    `main` is not checked.
  - Open, with the theme's next real change: release 3, the website's submodule, then Pages
    off in the theme's repository (the owner) and the old Pages URL asked once.

- [ ] **golive-7: DNSSEC for tshia.ng** (the owner, 2026-12-01; waiting for a registrar)
  - State (2026-12-01): the .ng zone is signed (DS for `ng.` in the root zone); tshia.ng is not
    (registry RDAP: registrar HostAfrica, `delegationSigned: false`; DNS on HostAfrica's
    `ns1/ns2.host-ww.net`, no DNSKEY). HostAfrica's support says it cannot do DNSSEC for .ng.
    NiRA reported in July 2026 that 15 of 164 accredited registrars offer it; `nira.org.ng` and
    `nic.net.ng` have DS records and validate. The owner asked HostAfrica for its plans and
    NiRA for the list of registrars.
  - For now (2026-12-01): no move of the domain or its DNS for this alone; HSTS preload, CAA
    and MTA-STS already cover most of what DNSSEC would add, and a move risks every record of
    the zone. Look again in June 2027, or earlier when HostAfrica or NiRA answer.
  - Acceptance: `dig +dnssec tshia.ng` at a validating resolver returns the AD flag; every
    record of the zone (A, AAAA, `www`, CAA, MX, `mta-sts`, `_mta-sts`, `_smtp._tls`) resolves
    as before; the outside watcher stays green.
  - Verify: `dig +short DS tshia.ng`, `dig +dnssec tshia.ng A @1.1.1.1`, a DNSSEC analyzer.
  - Files: `docs/runbook.md` (a section on DNSSEC), an ADR if the DNS or the domain moves
  - Size: S · Depends on: golive-3 · Needs from the owner: a registrar that can do it

- [x] **golive-4: The rebuild, proven once** (2026-11-29)
  - Acceptance: A second fresh test machine (owner, 2026-11-26: a rented server is not
    needed), the same command, the same green audit, without anything from the first server.
  - Verify: the second run's reports.
  - Files: `docs/runbook.md`
  - Size: S · Depends on: golive-3
  - Prepared (2026-11-29): `scripts/vm.sh` takes `VM_KEY`, so root of the fresh machine gets
    the owner's key and the real admin can log in after the first run; the machine's inventory
    sets `web_tls_internal`. The runbook's "A rebuild on the test machine" says how: the real
    inventory next to the machine's, `--limit golive-4`. Differences from the real server,
    written there: Caddy's own CA, no host key comparison, empty sites.
  - Done (2026-11-29): the owner followed the runbook on a fresh machine `golive-4`, with
    nothing from the first server. First run `failed=0`, `changed=68`; second run `changed=0`.
    The audit equals the real server's of the same day: CIS 400 rules passed, none failing;
    Lynis without a warning at index 87; ssh-audit without a failure or warning; tshia.ng
    answers as specified (nothing uploaded, pages not checked). Reports in
    `reports/golive-4/2026-11-29/` (not in git). The machine is removed.

- [x] **golive-5: Release 1** (2026-11-29)
  - Acceptance: HSTS is `full` if the owner has confirmed every subdomain; the README says how
    the project was made, with the usage of every device; CI is green; the tag `1` exists. If
    the owner wants the repository public now, its whole history is scanned first, and the owner
    decides what of the server's addresses, the admin's name, the owner's name in
    `hardening/exceptions.yml` and the commits' author address may be public (security review,
    2026-11-28); the README follows Stickler's (the owner, 2026-11-28), with a description and
    topics for the repository.
  - Verify: `scripts/check.sh full`, `gh run list --branch main --limit 1`.
  - Files: `README.md`, `pyproject.toml`, `uv.lock`, `docs/lessons.md`
  - Size: M · Depends on: golive-4
  - Already done (2026-11-29): HSTS `full` (golive-3). The repository is public since
    2026-11-29, before the release (the owner): gitleaks over the whole history of every branch
    found nothing, twice; the owner let the server's addresses, the admin's name and his own
    name be public, and the history was rewritten so that every commit carries his GitHub
    noreply address; description and topics are set. Left for the release: the README's
    origin section with every device's usage, CI green, the tag `1`.
  - Done (2026-11-29): every pinned version checked again, all still the newest (ansible-core
    2.22.0, ansible-lint 26.11.1, ansible.posix 2.2.2, uv 0.13.10, Caddy 2.11.9, Rocky Linux
    10.3 20261112.0, Lynis 3.1.7, the actions). Lessons read through f37e39c, four entries in
    `docs/lessons.md`; the one seen three times (a new task against the hardening's values)
    is a rule in CLAUDE.md. Usage recorded (`bluefin`, 950 responses, 160 M tokens, about 56
    USD at API prices), the README's origin section says it with what is missing and what is
    counted too. `pyproject.toml` version 1. `scripts/check.sh full` green; the tag `1` is on
    the commit that marks this task done, set after CI was green on it.

### Checkpoint: complete
- [x] All ten success criteria of the spec hold (2026-12-01: 1-3, 5, 7 in the machine test;
  4 by `watch.yml` against tshia.ng; 5 also by the website's deploy job, green; 6 Observatory
  A+ score 140 again today, securityheaders.com A+ by the owner on 2026-11-29, headers only
  added since; 8 golive-4; 9 golive-2 to golive-4; 10 CI green, tag `1`, README origin)
- [x] Release 1 approved by the owner (2026-12-01)

## After V1: `taaada` (2026-12-11)

The relay service of the owner's project Taaada; what it must do is in Taaada's
`SPEC-rollout.md` (approved by the owner on 2026-12-11), summarised in SPEC.md, `taaada`.

- [x] **taaada-1: The role** (M): `roles/taaada` as SPEC.md `taaada` says; the release and its
  two sums as role defaults, waiting for Taaada's release 2 (the first with a wheel); the
  secrets from `~/.config/infra/secrets.yml` as `taaada_*` keys, as `watch` reads its own.
  Every file it writes passes the hardening's values from the start (CLAUDE.md).
  - Verify: the machine test (`scripts/vm.sh run`): without secrets installed and off; with
    dummy secrets and the switch on, active as `taaada`, writes only `/var/lib/taaada`,
    `/etc/taaada/env` 0600 root; a wrong sum stops the run first; `systemd-analyze security`
    "OK" or better; the CIS scan as green as before; the second run changes nothing.
  - Done 2026-12-11 by a subagent, reviewed: `scripts/check.sh full` green in 36 min 31 s (second
    run `changed=0`, CIS, Lynis and ssh-audit green, mutation score 95.4 % as before);
    `systemd-analyze security` rates `taaada.service` 1.7 OK. With made-up secrets the service
    polls the real Telegram, is refused and logs "poll failed": that shows it running under
    every limit. Not tested on the machine: a secrets file others can read (only its assert is
    tested, as for `watch`). The environment file's values are unquoted: a secret with a space
    or `#` would need quoting.
- [ ] **taaada-2: Turning it on** (the owner, on the real server): the secrets, the command,
  `systemctl start taaada-dry-run` and its journal, the switch on, the command again, one real
  post on both networks.
- [ ] **taaada-3: Tag and wheel version apart** (S): due when Taaada's next release is tagged
  `v<major>.<minor>` (its ADR 0007). `roles/taaada` must stop using `taaada_release` as both tag
  (download URL) and wheel version (file name, directories): `roles/taaada/defaults/main.yml`,
  `roles/taaada/tasks/main.yml`, `tests/test_site_yml.py`, `tests/vm/verify.sh`.

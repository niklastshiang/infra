# Lessons

Read through: f37e39c (2026-11-29)

<!-- Before every release, read the commits since the one named above and look for work that
was done twice: a fix of a fix, a check that was red for a reason seen before, a correction by
the owner. Write one entry per finding, then move the line above to the newest commit read.
A lesson seen a second time becomes a rule in CLAUDE.md, and its entry says so. A lesson that
names nothing of this project is proposed to the owner for `house-rules`. -->

## A new task must match what the hardening role later sets, or the second run changes it back

- **Seen:** 2026-11-26, 6eae55a (sshd limits: base and the CIS remediation rewrote each other's setting); and again 2026-11-29, 08ef3ba (`/etc/infra` was 0755 in web, 0700 in hardening) and 902b62f (the CIS remediation appended three settings to the new journal drop-in, so the second run changed the file back and forth; changed=4)
- **What happened:** A role wrote a file or setting that the hardening role, or the CIS remediation, later sets to other values. The first run was green, the second run was not `changed=0`. Each time it was found by the machine test's second run, and each time the fix was a later commit. Three times in four days.
- **Next time:** Before a task writes a file, a mode or a setting, look for it in `roles/hardening/` and in the CIS remediation's output. Write the value they enforce, or put their settings into the file, from the first commit.
- **Became a rule:** 2026-11-29, CLAUDE.md (before release 1).

## The test machine must look like what the provider hands over

- **Seen:** 2026-11-28, 88c8fa0 (the real server's first run: Lynis 81, not 83; the provider's root hash with 5000 rounds and a USB controller were missing on the test machine)
- **What happened:** The test machine was green at 83, the real server was not. The cause was in the provider's image, which the test machine did not have. It cost one extra run on the real server and one more fix round. The test machine now has both (a UHCI controller and a root hash like Windcloud's), seen red first.
- **Next time:** When the real server differs from the test machine, change the test machine to show it, see it red, then fix the role.
- **Became a rule:** not yet.

## DNS must point to the server before the run that adds a site

- **Seen:** 2026-11-29, 68c519b, 3c13e64 (first tshia.ng run)
- **What happened:** The run added tshia.ng before DNS existed. Caddy could get no certificate, not even from the staging service, and the audit ended red with a TLS internal error. The same run had applied CIS rules once and restarted the server, so the run was costly. The runbook now puts DNS first.
- **Next time:** Follow the runbook order: DNS, then the run. For a new site, check with `dig` before the command.
- **Became a rule:** not yet.

## A change of the ACME service needs a restart of Caddy, not a reload

- **Seen:** 2026-11-29, d23505e, a42613b (web-5; todo.md golive-3)
- **What happened:** After `web_acme_ca` was removed, the role only reloaded Caddy. Caddy kept the staging certificate, and the audit ended red ("unable to get local issuer certificate") until a restart by hand. The role now keeps the chosen service in `/etc/infra/caddy-acme-ca`, and a change of that file restarts Caddy.
- **Next time:** When a setting changes what Caddy has already loaded or fetched (certificates, issuer), ask whether a reload is enough. If a state is hidden in the running process, give it a marker file and a handler.
- **Became a rule:** not yet.

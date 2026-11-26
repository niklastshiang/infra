# Intent: the web server for tshia.ng

Confirmed by the owner on 2026-11-26 (interview). The spec is not written yet.

- **Outcome:** One command turns a freshly rented VPS into the finished web server: TLS that
  renews itself, the response headers and redirects the website repository specifies
  (`docs/security-headers.md` and `docs/redirects.md` in `tshia.ng`), hardening, and automatic
  security updates with a reboot at night when one is needed.
- **User:** The owner, as the only operator. Claude picks the tools, writes and maintains the
  configuration; the owner can read it but does not have to operate it.
- **First version:** tshia.ng is online over HTTPS, and the deploy job of the website
  repository uploads the site on every push to `main`.
- **Afterwards:** Further static sites, each from its own repository under its own
  (sub)domain; a new site is one entry in a list plus a DNS record. Stickler's site moves here
  later, as a step of its own.
- **Distribution:** None. The repository is cloned and its command is run against the server.
- **Success:** The old URLs redirect. securityheaders.com and Mozilla Observatory show A+. The
  same command rebuilds the server on a new VPS. An outage or a certificate about to expire
  sends a message by mail or Telegram.
- **Constraint:** Security comes first. The owner, on 2026-11-26: "Es ist mir extrem wichtig,
  alle relevanten Sicherheitsstandards zu nutzen." Which standards, and how they are checked, is
  [ADR 0006](../adr/0006-security-baseline.md).
- **Out of scope:** Renting the server and setting DNS records (done by hand; the repository
  says what to enter). Moving Stickler. Dashboards, visitor statistics, mail, databases,
  anything that is not static. Nothing is configured by hand on the server that is not in the
  repository, and the repository holds no secrets.
- **Open:** The hosting provider ([ADR 0001](../adr/0001-hosting-provider.md)). Whether a
  message goes by mail or by Telegram.

# Runbook

How to set up, rebuild and extend the server. Written for the owner, who is the only operator.
What the server does is in [SPEC.md](../SPEC.md); this file only says what to type.

Every command starts in the repository's folder. Never paste a token or a private key into a
chat or into a file of this repository.

## 1. What you need

- `uv`, and the repository set up as in the README, "Build it yourself":

  ```console
  uv sync --locked
  uv run --locked ansible-galaxy collection install -r requirements.yml
  ```

- An SSH key pair (`ssh-keygen -t ed25519`). The public half goes to the provider and into the
  inventory; the private half stays on this computer.
- `gh`, logged in (`gh auth login`), for the GitHub secrets.
- Only for the test machine: `podman` and `/dev/kvm`. The real server does not need them.

## 2. Renting a server

1. Rent any VPS with Rocky Linux 10 (ADR 0010). The current server is a Windcloud VPS XS
   (ADR 0001). 1 GB of memory is enough.
2. At the order, let root log in with your SSH public key. The provider may also ask for a root
   password; the first run replaces a weak one.
3. Note the IPv4 and IPv6 address the provider shows.
4. Keep the provider's web console open. Step 5 needs it.

## 3. Entering it

1. In `inventory/hosts.yml`, under `webservers`, give the server a name and set:
   - `ansible_host`: its IPv4 address,
   - `ansible_ssh_private_key_file`: the private key whose public half you gave the provider.
2. In `inventory/group_vars/webservers/base.yml`, set:
   - `base_admin_user`: the admin's user name (not `root`),
   - `base_admin_keys`: the list of public keys that may log in as the admin.
3. Let's Encrypt limits failed requests. For the first runs, keep this line under the host in
   `inventory/hosts.yml`, so that certificates come from the staging service:

   ```yaml
   web_acme_ca: https://acme-staging-v02.api.letsencrypt.org/directory
   ```

   Staging certificates are not trusted by browsers. That is expected until step 6.

## 4. Telegram (optional, recommended)

Without it the watchers stay off and the run says so. With it, you get a message when a site is
down, a certificate runs out, or the server needs you.

1. In Telegram, write to `@BotFather`: `/newbot`, and follow the questions. It gives you a
   token. Do not copy it anywhere else.
2. Open a chat with your new bot and send it any message.
3. Read the token into a shell variable, so that it appears in no file and no history:

   ```console
   read -rs TOKEN
   curl -s "https://api.telegram.org/bot$TOKEN/getUpdates"
   ```

   In the answer, find `"chat":{"id":<number>`. That number is the chat id.
4. Write the secrets file. It is read by the command and has to be readable by you only:

   ```console
   mkdir -p ~/.config/infra
   (umask 077; printf 'telegram_token: "%s"\ntelegram_chat: "%s"\n' "$TOKEN" "<chat id>" > ~/.config/infra/secrets.yml)
   chmod 600 ~/.config/infra/secrets.yml
   ```

   A secrets file that others can read stops the run.
5. Give the same two values to this repository's outside watcher. `gh` prompts, and the value
   is hidden:

   ```console
   gh secret set TELEGRAM_TOKEN
   gh secret set TELEGRAM_CHAT
   unset TOKEN
   ```

   Paste the token at the first prompt and the chat id at the second.

## 5. The first run

1. Choose the admin's password: at least 14 characters (CIS). It becomes the admin's `sudo`
   password, and, once, root's password and the boot menu's password at the provider's
   console (SPEC, "hardening"). Keep it in your password manager. The command refuses a
   shorter one.
2. Before the first run, trust the server's host key, and only after comparing it. The command
   cannot ask you in the middle of a run: a login it cannot make counts as a fresh server.
   - In the provider's console, log in as root and run
     `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
   - On your computer, log in once by hand, with the private key from section 3:

     ```console
     ssh -i <private key> root@<address> true
     ```

   - SSH shows a fingerprint (`SHA256:…`) and asks. Answer `yes` only when it is the one from
     the console. If they differ, answer `no` and ask the provider; someone may sit between
     you and the server.
3. Start the command:

   ```console
   uv run ansible-playbook site.yml
   ```

4. Type the admin's password when asked.
5. What to expect:
   - The run logs in as root, creates the admin and closes the root login.
   - It sets up the firewall, Caddy, the upload accounts, the CIS hardening and the watcher.
   - The server **reboots once** during the hardening. This is normal.
   - The audit comes last: the CIS scan, ssh-audit, Lynis (index 87 or more) and the check of
     every site. Each ends the run red when it fails.
6. The reports are on your computer in `reports/<host>/<date>/`. They are not committed.
7. Run the command a second time. It has to report `changed=0`. Later runs log in as the admin
   and `sudo` asks for the password from step 1.

## 6. DNS and real certificates

Do this at your registrar or DNS provider, for each domain:

| Name | Type | Value |
|---|---|---|
| `example.org` | A | the server's IPv4 address |
| `example.org` | AAAA | the server's IPv6 address |
| `www.example.org` | A and AAAA, or CNAME to `example.org` | the same |
| `example.org` | CAA | `0 issue "letsencrypt.org"` |
| `example.org` | CAA | `0 issue "sectigo.com"` |
| `example.org` | CAA | `0 issuewild ";"` |

`www` is only an alias: the server answers it with a 301 to the domain. The CAA records let
only Let's Encrypt and ZeroSSL issue certificates: Caddy turns to ZeroSSL when Let's Encrypt
fails (SPEC, "web"), and ZeroSSL issues through Sectigo (ZeroSSL's help, "Invalid CAA
Records", found on 2026-11-28). The third record forbids wildcard certificates; no site needs
one. Check:

```console
dig +short A example.org
dig +short AAAA example.org
dig +short A www.example.org
dig +short CAA example.org
```

DNSSEC is up to your registrar; V1 does not need it.

When the audit is green and DNS points to the server:

1. Delete the `web_acme_ca` line from `inventory/hosts.yml`.
2. Run `uv run ansible-playbook site.yml` again. The run restarts Caddy (a change of
   `web_acme_ca` always does), and Caddy asks Let's Encrypt for real certificates at once. No
   restart by hand.
3. Open `https://example.org` in a browser.

HSTS starts as `trial` (five minutes). Moving a site to `hsts: full` binds every subdomain; do
it only when each one serves HTTPS.

## 7. Adding a site

1. Create the site's deploy key pair, one command, outside the repository:

   ```console
   ssh-keygen -t ed25519 -N "" -C deploy-example.org -f ~/.ssh/deploy-example.org
   ```

2. Add an entry to `inventory/group_vars/webservers/sites.yml`; SPEC.md, "web", shows every
   field. Put the **public** half (`~/.ssh/deploy-example.org.pub`, one line) into
   `deploy_key`. A public key is not a secret.
3. Set up DNS for the new domain as in step 6, and wait until `dig` shows it. **Before the
   run:** Caddy gets the site's certificate only through DNS, also from the staging service.
   Without one it ends every TLS handshake with an "internal error", and the audit ends the
   run red with "TLS 1.2 is refused" (found on 2026-11-29 with tshia.ng).
4. A site with mail needs the records of "MTA-STS" below in DNS as well, **before** the run.
5. Run `uv run ansible-playbook site.yml`. It creates the site's account and folder, and the
   audit checks the site (until the first upload only TLS, headers, redirects and the 404).
   Adding a site made the CIS scan find failing rules once, so that run applied them and
   **restarted the server** (seen on 2026-11-29, tshia.ng). Run the command a second time;
   it has to report `changed=0`.
6. Give the private half to the site's repository (step 8) and delete the local copy when it
   is stored there. The upload needs no DNS: it can go to the server's address before.

### Moving a site that is live somewhere else

A site that another host still serves (Stickler on GitHub Pages, 2026-12-02) moves in a
different order, so that its visitors see the old host until the new one has the files:

1. Steps 1 and 2, then the run. It makes the account and the folder and ends red at the audit
   with "TLS 1.2 is refused" for the new site, as step 3 says: DNS still names the old host.
   Do not push the entry yet; the outside watcher reads `sites.yml` from `main` and would tell
   the same every hour.
2. Step 8 with the server's address in `DEPLOY_TARGET`, then the site's deploy job. The files
   are on the server now.
3. Change the DNS record and wait until the domain's own name servers answer with it
   (`dig +short <domain> CNAME @<name server>`); the certificate authority asks them, not a
   public resolver.
4. Restart Caddy on the server: `sudo systemctl restart caddy`. Caddy has asked for the
   certificate in vain since step 1 and waits longer after every failure, up to hours; the
   run does not restart it, because its configuration did not change (seen on 2026-12-03:
   a run after the DNS change still ended red, the certificate came seconds after the
   restart). `sudo journalctl -u caddy --since "2 min ago" | grep "certificate obtained"`
   shows it.
5. The run, twice; the second reports `changed=0`. Then push the entry.
6. Switch the old host off when the old record's TTL has passed.

Between step 3 and step 4 a visitor with the new record gets a TLS error. Keep it short.

### MTA-STS

A site's `mta_sts` entry (SPEC.md, "web") makes this server publish the policy at
`https://mta-sts.<domain>/.well-known/mta-sts.txt`; the mail itself stays with the mail
provider. Set these records **before the run**: Caddy needs the DNS name `mta-sts.<domain>` to
get its certificate, and without it the audit ends red.

| Name | Type | Value |
|---|---|---|
| `mta-sts.example.org` | A and AAAA, or CNAME to `example.org` | the server's address |
| `_mta-sts.example.org` | TXT | `v=STSv1; id=20261129T1200` |
| `_smtp._tls.example.org` | TXT | `v=TLSRPTv1; rua=mailto:postmaster@example.org` |

The `id` is 1 to 32 letters or digits and has to be **new whenever the policy changes**:
senders fetch the policy again only when it differs (RFC 8461, section 3.1). The second record
asks senders to mail reports of TLS failures to the address (RFC 8460); the address must exist.
Check with `dig +short TXT _mta-sts.example.org`, then
`curl -i https://mta-sts.example.org/.well-known/mta-sts.txt` after the run.

From `testing` to `enforce`, after one or two weeks without a report of a TLS failure:
change `mode` in the site's `mta_sts` entry to `enforce`, run the command, check the policy
with `curl`, and only then put a new `id` into the TXT record, so that senders
fetch the new mode.

## 8. The deploy secrets of a site's repository

In the site's repository, set the following. `OWNER/REPO` is the site's repository.

1. The target. The account is `deploy-` plus the domain with dashes for dots, then `@`, the
   server, a colon, and **nothing after the colon** (`rrsync` refuses a path):

   ```console
   gh secret set DEPLOY_TARGET --repo OWNER/REPO --body "deploy-example-org@<server>:"
   ```

   `<server>` is the domain once DNS points to the server, or the address from
   `inventory/hosts.yml` before.
2. The private key:

   ```console
   gh secret set DEPLOY_SSH_KEY --repo OWNER/REPO < ~/.ssh/deploy-example.org
   ```

3. The server's host key line for `known_hosts`. Take it, then compare its fingerprint with
   the one from step 5 before you store it:

   ```console
   ssh-keyscan -t ed25519 <server> > /tmp/hostkey
   ssh-keygen -lf /tmp/hostkey
   gh secret set DEPLOY_KNOWN_HOSTS --repo OWNER/REPO < /tmp/hostkey
   rm /tmp/hostkey
   ```

4. The switch that turns the deploy job on:

   ```console
   gh variable set DEPLOY_ENABLED --repo OWNER/REPO --body true
   ```

The next push to `main` uploads the site. The key can write its own web root and do nothing
else.

## 9. A rebuild

Nothing on the old server needs a backup (SPEC, "Secrets"): the sites come from their
repositories, certificates are issued again, and the configuration is this repository.

1. Rent a fresh server (or reinstall the old one), as in step 2.
2. Change `ansible_host` in `inventory/hosts.yml`. Put the staging line back if you want to
   test first.
3. Run the same command as in step 5, with the same host key check before it. If the address
   is the same as before, remove the old line first: `ssh-keygen -R <address>`.
4. Move the DNS records (A and AAAA) to the new address. Lower their TTL beforehand if you
   want a quick switch.
5. A site is empty until its repository deploys again. Re-run its deploy job. The host key
   changed, so update `DEPLOY_KNOWN_HOSTS` (step 8, item 3).

### A rebuild on the test machine

Proves the rebuild without renting a server (golive-4): a fresh machine on this computer, the
real configuration of `inventory/group_vars/webservers/` and your own key, the same command.
What differs from the real server: certificates come from Caddy's own CA (Let's Encrypt cannot
reach the machine), the host key is not compared (the machine is new each time and only
reachable from this computer), and the sites stay empty, since only their repositories hold
the deploy keys.

1. Start the machine with the key whose public half is in `base_admin_keys`:

   ```console
   VM_NAME=golive-4 VM_KEY=~/.ssh/id_ed25519_windcloud scripts/vm.sh up
   ```

2. Run the same command against it, with the real inventory next to the machine's:

   ```console
   uv run ansible-playbook -i inventory/hosts.yml -i .vm/golive-4/inventory.yml --limit golive-4 site.yml
   ```

   Type the admin's password, as in step 5. The machine reboots once; the audit comes last.
3. Run it a second time: `changed=0`.
4. The reports are in `reports/golive-4/<date>/`. The watcher reports to Telegram under the
   name `golive-4`.
5. Remove the machine: `VM_NAME=golive-4 scripts/vm.sh down`.

## 10. When something is red

- The run stops at the first failure and names the task. Read the message first.
- Look at `reports/<host>/<date>/` for the scan, ssh-audit, Lynis and site check.
- To reproduce a problem without touching the server, use the test machine:

  ```console
  scripts/vm.sh run
  ```

  `scripts/vm.sh up`, `play`, `ssh` and `down` do the steps by hand.
- A failing CIS rule is fixed in the configuration. Never add an exception to get green:
  `hardening/exceptions.yml` takes an entry only with a reason and your approval.
- Never fix the server by hand. A change that is not in the repository is lost at the next
  run.

## 11. The watchers

Two watchers send one message per new problem and one when it is over (SPEC, "watch").

- On the server, once an hour: failed systemd units, a failed update, a reboot pending for
  more than a day, changed system files (AIDE), a disk more than 80 % full.
- From outside, once an hour: `.github/workflows/watch.yml` checks every site and tells you
  when one does not answer as specified or a certificate has fewer than 14 days left. It
  needs the secrets `TELEGRAM_TOKEN` and `TELEGRAM_CHAT` (step 4). Without them a problem
  fails the workflow and GitHub mails you.

In a private repository the hourly run uses Actions minutes: GitHub rounds every run up to a
whole minute, so it is at least 720 a month, likely nearer 1,500, on top of the checks of every
push. In a public repository it is free.

## 12. Taaada, the relay

The role `taaada` installs the relay of the owner's project Taaada (SPEC.md, "taaada"). It is
installed on every run and runs only when its switch `taaada_enabled` is on and its four
secrets are in `~/.config/infra/secrets.yml`. Without them the run says that the relay stays
off.

1. Add the four secrets to the secrets file, each typed hidden, nothing printed:

   ```console
   read -rs T1; read -rs T2; read -rs T3; read -rs T4
   (umask 077; printf 'taaada_telegram_token: '"'"'%s'"'"'\ntaaada_owner_id: '"'"'%s'"'"'\ntaaada_mastodon_token: '"'"'%s'"'"'\ntaaada_bluesky_app_password: '"'"'%s'"'"'\n' "$T1" "$T2" "$T3" "$T4" >> ~/.config/infra/secrets.yml)
   unset T1 T2 T3 T4
   ```

   They are the token of `@taaada_bot`, your Telegram user id, the Mastodon token of the
   application "Taaada" and a Bluesky app password. The Mastodon token needs the scope
   `write:media` besides `write:statuses` (release 3 uploads pictures). Without it Mastodon
   refuses the upload with a 403, which counts as a refusal for good (SPEC-pictures.md of
   Taaada, rule 15): the text goes out on Mastodon without the picture, a picture without text
   is not posted there, and the bot reports it. On the server they end up in `/etc/taaada/env`,
   which only root reads.
2. Run the command (step 5) with the switch off, as it is by default.
3. On the server, see what the relay would post, without posting anything:

   ```console
   sudo systemctl start taaada-dry-run
   sudo journalctl -u taaada-dry-run --no-pager
   ```

4. Switch it on: `taaada_enabled: true` in `inventory/group_vars/webservers/base.yml`, then run the
   command again.
   `systemctl status taaada` shows it running; `journalctl -u taaada` shows what it does.

A new release of Taaada is three values in `roles/taaada/defaults/main.yml` (the release and the
sums of its wheel and `requirements.txt`) and a run of the command. Going back is the same with
the earlier values.

**Release 3 changes the state file.** The relay's state `/var/lib/taaada/state.json` (the
service's `StateDirectory=taaada`, mode 0700, owned by `taaada`) gets version 3 on the first start
of release 3, and release 2 refuses a version-3 file. So update like this:

1. Stop the service and keep a copy of the state that only root can read:

   ```console
   sudo systemctl stop taaada
   sudo install -m 0600 -o root -g root /var/lib/taaada/state.json /root/taaada-state-release-2.json
   ```

2. Run the command (section 5, step 3) and type the admin's password:

   ```console
   uv run ansible-playbook site.yml
   ```

   With the switch on and the secrets present, it installs release 3 next to release 2
   (`/opt/taaada/3`), points `/opt/taaada/current` at it and starts the stopped service. Then
   check on the server:

   ```console
   systemctl status taaada
   /opt/taaada/current/bin/taaada --version
   sudo journalctl -u taaada --no-pager -n 30
   ```

   The Mastodon token must have `write:media` besides `write:statuses` (see above).

To go back to release 2, put its three earlier values into the defaults, then:

```console
sudo systemctl stop taaada
sudo install -m 0600 -o taaada -g taaada /root/taaada-state-release-2.json /var/lib/taaada/state.json
```

and run the command (as above). The state file must be owned by `taaada` with mode 0600, and
the service must be stopped while it is put back. Everything relayed since the copy is missing
from that state, so a post that came after it may be relayed a second time.

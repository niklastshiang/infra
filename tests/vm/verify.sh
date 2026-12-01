# What must be true on the test machine after the command ran twice. Sourced by scripts/vm.sh
# (machine_test), which provides on_machine and fail. One block per module of SPEC.md; a check
# is written before the role that makes it pass.

admin="$(sed -n 's/^base_admin_user: //p' tests/vm/vars.yml)"
password="$(sed -n 's/^base_admin_password: //p' tests/vm/vars.yml)"

as_admin() {
  VM_USER="$admin" on_machine "$@"
}

as_root() { # one shell command, as root
  as_admin "echo '$password' | sudo -S -p '' sh -c \"$1\""
}
says() { # says "<expected output>" <shell command as root>
  [[ "$(as_root "$2" 2> /dev/null)" == "$1" ]]
}

must() { # must "<what is expected>" <command>…
  local what="$1"
  shift
  "$@" > /dev/null 2>&1 || fail "verify: $what"
  echo "ok   $what" >&2
}

upload_back() { # tries to copy the site from the server; a write-only account must refuse
  local to
  to="$(mktemp -d)"
  rsync --archive -e "ssh -i $run/key -p $(port) ${ssh_options[*]}" \
    deploy-site-test@127.0.0.1: "$to/" && [[ -n "$(ls -A "$to")" ]]
}

must_not() { # must_not "<what is expected>" <command>…
  local what="$1"
  shift
  if "$@" > /dev/null 2>&1; then fail "verify: $what"; fi
  echo "ok   $what" >&2
}

# base: the admin user
must "the admin logs in with the key" as_admin true
must_not "root cannot log in" on_machine true
must "the admin is in the group wheel" as_admin "id -nG | grep -qw wheel"
must_not "sudo without a password is refused" as_admin "sudo -n true"
must "sudo with the admin's password works" as_admin "echo '$password' | sudo -S -p '' true"

# base: SSH
sshd_setting() { # the value sshd really uses, whatever file it came from
  as_admin "echo '$password' | sudo -S -p '' sshd -T 2>/dev/null | grep -ix '$1'"
}
must "SSH takes no passwords" sshd_setting "passwordauthentication no"
must "SSH takes keys only" sshd_setting "authenticationmethods publickey"
must "SSH sends no TCP keepalives, its own ClientAlive messages do the work" sshd_setting "tcpkeepalive no"
must "SSH lets the admin in" sshd_setting "allowusers $admin"
must "SSH lets each site's upload account in" sshd_setting "allowusers deploy-site-test"
must "SSH lets nobody else in" says "3" "sshd -T 2>/dev/null | grep -ci '^allowusers '"
must "SSH forwards nothing" sshd_setting "allowtcpforwarding no"

# base: the journal keeps 14 days (the merged configuration of the running systemd, any file)
must "the journal keeps 14 days" as_root "systemd-analyze cat-config systemd/journald.conf | grep -qx 'MaxRetentionSec=14day'"

# base: firewall, SELinux, time
must "the firewall runs and starts with the server" as_root "systemctl is-active -q firewalld && systemctl is-enabled -q firewalld"
must "the firewall drops what is not allowed" says "drop" "firewall-cmd --get-default-zone"
must "the firewall lets in SSH, HTTP and HTTPS (TCP and UDP) only" says "http http3 https ssh" "firewall-cmd --zone=drop --list-services"
must "the firewall has no further open port" says "" "firewall-cmd --zone=drop --list-ports"
must "SELinux is enforcing" says "Enforcing" "getenforce"
must "SELinux stays enforcing after a reboot" as_root "grep -qx SELINUX=enforcing /etc/selinux/config"
must "the clock is kept by chrony" as_root "systemctl is-active -q chronyd && systemctl is-enabled -q chronyd"
must "the clock is UTC" says "UTC" "timedatectl show -p Timezone --value"

# base: automatic updates
must "the update timer runs and starts with the server" as_root "systemctl is-active -q dnf-automatic.timer && systemctl is-enabled -q dnf-automatic.timer"
must "updates start at 02:00 UTC" as_root "systemctl show dnf-automatic.timer -p TimersCalendar | grep -q 'OnCalendar=\\*-\\*-\\* 02:00:00 UTC'"
must "updates are installed, not only downloaded" as_root "grep -qx 'apply_updates = yes' /etc/dnf/automatic.conf"
must "all updates are installed, not only security fixes" as_root "grep -qx 'upgrade_type = default' /etc/dnf/automatic.conf"
must "the server reboots when an update needs it" as_root "grep -qx 'reboot = when-needed' /etc/dnf/automatic.conf"

# deploy: one upload account per site
must "the upload account writes its site with rsync" upload tests/vm/site/ deploy-site-test ""
must "the upload reached the site's folder" as_root "test -f /srv/www/site.test/index.html"
must "the second site has an upload account of its own" upload tests/vm/site/ deploy-other-test ""
must "every uploaded file has the SELinux label Caddy may read" says "" "find /srv/www ! -type l ! -context '*:httpd_sys_content_t:*'"
must_not "the upload account gets no shell" VM_USER=deploy-site-test on_machine true
must_not "the upload account cannot write outside its folder" upload tests/vm/site/404.html deploy-site-test ../other.test/escaped.html
must "nothing arrived outside its folder" as_root "test ! -e /srv/www/other.test/escaped.html"
must_not "the upload account cannot read its folder back" upload_back
must "the key carries restrict and the forced command" as_root "grep -q '^command=\\\"/usr/bin/rrsync -wo -munge /srv/www/site.test/\\\",restrict ' /home/deploy-site-test/.ssh/authorized_keys"
# A symlink from a site's key must not lead Caddy out of the folder, to the TLS keys in
# /var/lib/caddy for one (security review, 2026-11-28). It is asked for below, under web.
# The folder is readable, as a site's are: rsync keeps mktemp's 0700, and Caddy would answer 403
# for the folder before it ever looked at the link (seen on 2026-11-28).
leak="$(mktemp -d)"
chmod 755 "$leak"
ln -s /etc/caddy/Caddyfile "$leak/leak.txt"
must "the upload account may upload a symlink" upload "$leak/" deploy-site-test "leak/"

# web: Caddy and the sites
must "Caddy runs and starts with the server" as_root "systemctl is-active -q caddy && systemctl is-enabled -q caddy"
must "SELinux confines Caddy" says "httpd_t" "ps -o label= -C caddy | cut -d: -f3"
must "Caddy is the version of ADR 0003 or newer" as_root "rpm -q caddy | grep -Eq '^caddy-2\\.(1[1-9]|[2-9][0-9])\\.'"
as_root "cat /var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt" > "$run/root.crt"
site_check() {
  uv run --locked python scripts/site_check.py tests/vm/expect.json --connect 127.0.0.1 \
    --http-port "$(port 80)" --https-port "$(port 443)" --cafile "$run/root.crt" --min-cert-days 0
}
if ! site_check >&2; then fail "verify: a site does not answer as tests/vm/expect.json says"; fi
echo "ok   both sites answer as tests/vm/expect.json says" >&2
listing="$(curl --silent --cacert "$run/root.crt" --resolve "site.test:$(port 443):127.0.0.1" \
  --output /dev/null --write-out '%{http_code}' "https://site.test:$(port 443)/listing/")"
[[ "$listing" == 404 ]] || fail "verify: a folder without an index page answers $listing, expected 404"
echo "ok   a folder without an index page is not listed" >&2
status_of() { # status_of <path on site.test>
  curl --silent --cacert "$run/root.crt" --resolve "site.test:$(port 443):127.0.0.1" \
    --output /dev/null --write-out '%{http_code}' "https://site.test:$(port 443)$1"
}
must "an uploaded symlink does not lead out of the site's folder" test "$(status_of /leak/leak.txt)" = 404
must "an uploaded dotfile is not served" test "$(status_of /.env)" = 404
# MTA-STS (web-6): the policy's lines end with CRLF, byte for byte, and another path is 404
policy="$(curl --silent --cacert "$run/root.crt" --resolve "mta-sts.site.test:$(port 443):127.0.0.1" \
  "https://mta-sts.site.test:$(port 443)/.well-known/mta-sts.txt" | od -An -c | tr -d ' \n')"
must "the MTA-STS policy ends its lines with CRLF" test "$policy" = 'version:STSv1\r\nmode:testing\r\nmx:*.mail.test\r\nmx:mx.other.test\r\nmax_age:86400\r\n'
must "the MTA-STS host answers 404 for another path" test "$(curl --silent --cacert "$run/root.crt" --resolve "mta-sts.site.test:$(port 443):127.0.0.1" --output /dev/null --write-out '%{http_code}' "https://mta-sts.site.test:$(port 443)/")" = 404
must "/.well-known/ is still served" test "$(status_of /.well-known/security.txt)" = 200
# Headers, teapot and the text for curl (web-7), asked with the real curl. site_check.py checks
# the same with its own agents; here the User-Agent is curl's own.
ask() { # ask <scheme> <host> <path> [curl options…]: the answer's head and body
  local scheme="$1" host="$2" path="$3" port
  shift 3
  port="$(port "$([[ "$scheme" == https ]] && echo 443 || echo 80)")"
  curl --silent --include --cacert "$run/root.crt" --resolve "$host:$port:127.0.0.1" "$@" \
    "$scheme://$host:$port$path" | tr -d '\r'
}
browser=(--user-agent "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0")
for path in / /this-path-does-not-exist; do
  must "$path sends Referrer-Policy: no-referrer" grep -qix 'referrer-policy: no-referrer' <<< "$(ask https site.test "$path")"
  must "$path sends X-Frame-Options: DENY" grep -qix 'x-frame-options: deny' <<< "$(ask https site.test "$path")"
done
teapot="$(ask https site.test /teapot)"
must "/teapot answers 418" grep -q '^HTTP/[0-9.]* 418' <<< "$teapot"
must "/teapot is text" grep -qix 'content-type: text/plain; charset=utf-8' <<< "$teapot"
must "/teapot says what it is" grep -qx "418 I'm a teapot" <<< "$teapot"
must "/teapot carries the site's headers" grep -qix 'x-frame-options: deny' <<< "$teapot"
must "/teapot/ answers 418 too" grep -q '^HTTP/[0-9.]* 418' <<< "$(ask https site.test /teapot/)"
must "/teapot is 404 on a site without the teapot" grep -q '^HTTP/[0-9.]* 404' <<< "$(ask https other.test /teapot)"
text="$(cat tests/vm/site/terminal.txt)"
by_curl="$(ask https site.test /)"
must "curl gets the text on /" test "${by_curl#*$'\n\n'}" = "$text"
must "curl's text is plain text" grep -qix 'content-type: text/plain; charset=utf-8' <<< "$by_curl"
must "curl's text says Vary: User-Agent" grep -qix 'vary: user-agent' <<< "$by_curl"
by_browser="$(ask https site.test / "${browser[@]}")"
must "a browser gets the page on /" grep -q '<title>Testseite</title>' <<< "$by_browser"
must "the page says Vary: User-Agent" grep -qix 'vary: user-agent' <<< "$by_browser"
must "curl gets the page on /en/, where the text is missing" grep -q 'The English start page' <<< "$(ask https site.test /en/)"
plain_curl="$(ask http site.test /)"
must "curl over HTTP gets the text on / with 200" grep -q '^HTTP/[0-9.]* 200' <<< "$plain_curl"
must "and it is the text" test "${plain_curl#*$'\n\n'}" = "$text"
must "and it carries the site's headers" grep -qix 'x-frame-options: deny' <<< "$plain_curl"
must "curl over HTTP on the alias gets the text too" test "$(ask http www.site.test / | sed '1,/^$/d')" = "$text"
must "a browser over HTTP on / is still sent to HTTPS" grep -qix 'location: https://site.test/' <<< "$(ask http site.test / "${browser[@]}")"
must "curl over HTTP on another path is still sent to HTTPS" grep -qix 'location: https://site.test/jetzt/' <<< "$(ask http site.test /jetzt/)"
must "curl over HTTP on /en/, without its text, is sent to HTTPS" grep -qix 'location: https://site.test/en/' <<< "$(ask http site.test /en/)"

# hardening: CIS Level 2 Server
exceptions="$(grep -c '^  - rule: ' hardening/exceptions.yml || true)"
must "the last CIS scan found no failing rule" says "0" "grep -c '<result>fail</result>' /var/lib/infra/cis/results.xml"
passed="$(as_root "grep -c '<result>pass</result>' /var/lib/infra/cis/results.xml" 2> /dev/null)"
must "the scan measured the rules, not nothing" test "$passed" -ge 250
must "the scan switches off exactly the rules of hardening/exceptions.yml" says "$exceptions" "grep -c 'selected=.false.' /etc/infra/cis-tailoring.xml"
must "/tmp is a file system of its own" says "tmpfs" "findmnt -no FSTYPE /tmp"
must "nothing can be executed from /tmp" as_root "findmnt -no OPTIONS /tmp | grep -qw noexec"
must "the audit service runs and starts with the server" as_root "systemctl is-active -q auditd && systemctl is-enabled -q auditd"
must_not "the second log service is not installed" as_root "rpm -q rsyslog"
must "root has a password" as_root "passwd --status root | cut -d' ' -f2 | grep -q '^P'"
must "root's password is hashed strongly, not as the provider set it" as_root "getent shadow root | cut -d: -f2 | grep -Eq '^.(y|gy|2[aby]|[56].rounds=)'"
must "the machine has a USB controller, as the server has" as_root "test -e /sys/bus/usb/devices/usb1"
must "no USB controller lets a device in" says "0" "cat /sys/bus/usb/devices/usb*/authorized_default /sys/bus/usb/devices/usb*/authorized | grep -c 1"

# hardening: Lynis' easy wins (hardening-6), where CIS and its remediation agree
for setting in kernel.kptr_restrict=2 fs.protected_fifos=2 fs.protected_regular=2 kernel.sysrq=0 \
  kernel.unprivileged_bpf_disabled=1 net.core.bpf_jit_harden=2 dev.tty.ldisc_autoload=0; do
  must "the kernel setting ${setting%%=*} is ${setting#*=}" says "${setting#*=}" "sysctl -n ${setting%%=*}"
done
must "password hashes with sha512crypt get at least 656000 rounds" as_root "grep -qx 'SHA_CRYPT_MIN_ROUNDS 656000' /etc/login.defs"
for package in cockpit-ws cockpit-system cockpit-bridge gssproxy nfs-utils udisks2; do
  must_not "the package $package is not installed" as_root "rpm -q $package"
done
must "Caddy runs in a sandbox (systemd's exposure below 5.0)" as_root "systemd-analyze security caddy.service 2>/dev/null | grep -Eq 'Overall exposure level for caddy.service: [0-4]\\.'"
must "the boot menu has a password" as_root "grep -q '^GRUB2_PASSWORD=grub\.pbkdf2\.sha512\.' /boot/grub2/user.cfg"
must "only root reads the boot menu's password" says "600 root" "stat -c '%a %U' /boot/grub2/user.cfg"

# watch: the watcher on the server, against a stand-in for Telegram (tests/vm/fake_telegram.py)
must "the watcher runs once an hour" as_root "systemctl is-enabled -q infra-watch.timer && systemctl is-active -q infra-watch.timer"
must "only root reads the bot's token" says "600 root" "stat -c '%a %U' /etc/infra/telegram.env"
must "AIDE checks before the nightly update and renews after it" as_root "systemctl cat dnf-automatic.service | grep -q '^ExecStartPre=/usr/local/libexec/infra/aide-check' && systemctl cat dnf-automatic.service | grep -q '^ExecStartPost=/usr/local/libexec/infra/aide-update'"
as_admin "cat > /tmp/fake_telegram.py" < tests/vm/fake_telegram.py
as_root "rm -f /root/telegram.log; systemd-run --quiet --unit=fake-telegram python3 /tmp/fake_telegram.py /root/telegram.log"
sleep 1
watch_now() { as_root "systemctl start infra-watch.service"; }
told() { says "$1" "grep -c '$2' /root/telegram.log"; } # told <how often> <pattern>
as_root "systemd-run --quiet --unit=infra-test-failure /bin/false"
sleep 1
must "the watcher runs without an error" watch_now
must "a failed unit is told once" told 1 "^$name: failed: infra-test-failure.service"
must "the message opens with a Taler line" told 1 "^🪙 "
must "the next hour tells nothing new" watch_now
must "the failed unit is still told only once" told 1 "^$name: failed: infra-test-failure.service"
as_root "systemctl reset-failed infra-test-failure.service"
must "the watcher runs after the unit is reset" watch_now
must "its end is told once" told 1 "^$name, wieder gut: failed: infra-test-failure.service"
# AIDE: the machine changed after the database was made (the run wrote sites and settings), so
# the check before the update finds something; after the renewal it finds nothing.
must "the nightly AIDE check runs" as_root "/usr/local/libexec/infra/aide-check"
must "the watcher runs after the AIDE check" watch_now
must "changed system files are told" told 1 "^$name: AIDE: system files changed"
must "the database is renewed after the update" as_root "/usr/local/libexec/infra/aide-update && /usr/local/libexec/infra/aide-check"
must "the watcher runs after the renewal" watch_now
must "the renewal is told as solved" told 1 "^$name, wieder gut: AIDE: system files changed"
# auditd keeps every log and starts a new audit.log.<n> several times a day (watch-4).
aide_finds() { as_root "/usr/local/libexec/infra/aide-check && test -s /var/lib/infra/watch/aide-problem"; }
# A fresh database first: the stand-in for Telegram and this list have just written to /root.
as_root "ls /var/log/audit > /root/audit-before; /usr/local/libexec/infra/aide-update"
as_root "auditctl --signal rotate; sleep 2"
must "auditd starts a new log" as_root "ls /var/log/audit | grep -qvxFf /root/audit-before"
must_not "AIDE does not report auditd's rotated logs" aide_finds
as_root "echo watch-4 > /etc/infra-aide-test"
must "AIDE still reports a new file under /etc" aide_finds
as_root "rm -f /etc/infra-aide-test /root/audit-before; /usr/local/libexec/infra/aide-check"
as_root "systemctl stop fake-telegram"

# watch: the outside watcher (watch.yml) from this computer, against a stand-in for Telegram here
outside() { # outside [-e …]: one hour of the outside watcher
  TELEGRAM_TOKEN=only-for-the-test-machine TELEGRAM_CHAT=1 uv run --locked ansible-playbook \
    -i "$run/inventory.yml" watch.yml -e @tests/vm/vars.yml -e vm_key=unused \
    -e watch_connect=127.0.0.1 -e "watch_cafile=$PWD/$run/root.crt" -e "watch_out=$PWD/$run/watch" \
    "$@" > "$run/outside.txt" 2>&1
}
heard() { [[ "$(grep -c -- "$2" "$run/outside.log" 2> /dev/null)" == "$1" ]]; } # heard <how often> <pattern>
# It stops by itself after five minutes, so a check that fails here leaves nothing running.
timeout 300 python3 tests/vm/fake_telegram.py "$run/outside.log" &
fake_outside=$!
sleep 1
must "the outside watcher finds nothing on a healthy server" outside -e watch_min_cert_days=0
must "and tells nothing" test ! -s "$run/outside.log"
as_root "systemctl stop caddy"
must "the outside watcher runs while the sites are down" outside -e watch_min_cert_days=0
must "a site that does not answer is told once" heard 1 "^$name, seen from outside: https://site.test: does not answer$"
as_root "systemctl start caddy"
sleep 2
must "the outside watcher runs when the sites are back" outside -e watch_min_cert_days=0
must "their return is told once" heard 1 "^$name, seen from outside, wieder gut: https://site.test: does not answer$"
# Caddy's own CA signs for twelve hours, so 14 days are always too few here.
must "the outside watcher runs with the real limit of 14 days" outside
must "a certificate with fewer than 14 days left is told" heard 1 "^$name, seen from outside: https://site.test.*fewer than 14 days left"
kill "$fake_outside" 2> /dev/null || true

# base: SSH, measured from outside. Last of all checks: ssh-audit opens many connections, and
# sshd then keeps this address out for a short while (PerSourcePenalties).
ssh_audit="$(uv run --locked ssh-audit --no-colors -p "$(port)" 127.0.0.1 2>&1 || true)"
if grep -E '\[(fail|warn)\]' <<< "$ssh_audit" >&2; then fail "verify: ssh-audit reports a failure or a warning"; fi
grep -q '^(gen) software: OpenSSH' <<< "$ssh_audit" || fail "verify: ssh-audit did not reach the server"
echo "ok   ssh-audit reports no failure and no warning" >&2

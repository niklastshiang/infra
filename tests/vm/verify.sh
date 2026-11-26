# What must be true on the test machine after the command ran twice. Sourced by scripts/vm.sh
# (machine_test), which provides on_machine and fail. One block per module of SPEC.md; a check
# is written before the role that makes it pass.

admin="$(sed -n 's/^base_admin_user: //p' tests/vm/vars.yml)"
password="$(sed -n 's/^base_admin_password: //p' tests/vm/vars.yml)"

as_admin() {
  VM_USER="$admin" on_machine "$@"
}

must() { # must "<what is expected>" <command>…
  local what="$1"
  shift
  "$@" > /dev/null 2>&1 || fail "verify: $what"
  echo "ok   $what" >&2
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
must "SSH lets only the listed users in" sshd_setting "allowusers $admin"
must "SSH forwards nothing" sshd_setting "allowtcpforwarding no"

# base: SSH, measured from outside. Last of all checks: ssh-audit opens many connections, and
# sshd then keeps this address out for a short while (PerSourcePenalties).
ssh_audit="$(uv run --locked ssh-audit --no-colors -p "$(port)" 127.0.0.1 2>&1 || true)"
if grep -E '\[(fail|warn)\]' <<< "$ssh_audit" >&2; then fail "verify: ssh-audit reports a failure or a warning"; fi
grep -q '^(gen) software: OpenSSH' <<< "$ssh_audit" || fail "verify: ssh-audit did not reach the server"
echo "ok   ssh-audit reports no failure and no warning" >&2

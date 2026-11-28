#!/usr/bin/env bash
# The test machine (ADR 0008, ADR 0009): a fresh Rocky Linux 10.3 machine to run the command
# against, or AlmaLinux 10.3 with VM_DISTRO=almalinux.
#
#   scripts/vm.sh up      start a fresh machine and wait until SSH answers
#   scripts/vm.sh ssh     log in, or run a command on it: scripts/vm.sh ssh getenforce
#                         (as root on a fresh machine; VM_USER=admin after the command ran)
#   scripts/vm.sh run     the machine test: a fresh machine, the command twice, the checks of
#                         tests/vm/verify.sh, machine removed
#   scripts/vm.sh play    the command once against the machine that is up; further words go
#                         to ansible-playbook: scripts/vm.sh play -e audit_lynis_min_index=99
#   scripts/vm.sh verify  the checks alone, against the machine that is up
#   scripts/vm.sh down    remove the machine and everything it wrote
#
# Needs podman and /dev/kvm. The image is downloaded once into .vm/cache/ and checked against
# its checksum before every start. VM_NAME (default "infra-vm") names the machine, so a second
# one can stand next to the first; VM_MEMORY is its memory in MB (default 2048); VM_DISTRO is
# rocky (default, the distribution of the server) or almalinux (its equal replacement).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

# The images and their checksums from each project's own CHECKSUM file: Rocky Linux's read on
# 2026-11-28 (ADR 0009), AlmaLinux's on 2026-11-26 (ADR 0008). An update is its own commit.
distro="${VM_DISTRO:-rocky}"
case "$distro" in
  rocky)
    image_label="Rocky Linux 10.3"
    image_url="https://dl.rockylinux.org/pub/rocky/10/images/x86_64/Rocky-10-GenericCloud-Base-10.3-20261112.0.x86_64.qcow2"
    image_sha256="68eae06d402c8b19e7dca06e85bdc43a3476089afa3ee20d93d0d43cf9871e9e"
    ;;
  almalinux)
    image_label="AlmaLinux 10.3"
    image_url="https://repo.almalinux.org/almalinux/10/cloud/x86_64/images/AlmaLinux-10-GenericCloud-10.3-20261116.0.x86_64.qcow2"
    image_sha256="845d3a4e41fde973bdbf9763b62a88538c1a1fadc2332a89f6ea01e2c17c78ee"
    ;;
  *)
    echo "vm.sh: VM_DISTRO is rocky or almalinux, not '$distro'" >&2
    exit 1
    ;;
esac

name="${VM_NAME:-infra-vm}"
memory="${VM_MEMORY:-2048}"
cache=".vm/cache"
run=".vm/$name"
image="$cache/$distro.qcow2"
ssh_options=(-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes
  -o ConnectTimeout=3 -o LogLevel=ERROR)

fail() {
  echo "vm.sh: $*" >&2
  exit 1
}

fetch_image() {
  mkdir -p "$cache"
  if [[ ! -f "$image" ]]; then
    echo "vm.sh: downloading the $image_label cloud image (about 550 MB)" >&2
    curl --fail --silent --show-error --location --output "$image.part" "$image_url"
    mv "$image.part" "$image"
  fi
  if ! echo "$image_sha256  $image" | sha256sum --check --status; then
    fail "checksum mismatch for $image, refusing to start it (delete the file to download it again)"
  fi
}

port() { # the port on this computer that leads to a port of the machine (22, 80 or 443)
  local inside=2222
  case "${1:-22}" in 80) inside=8080 ;; 443) inside=8443 ;; esac
  podman port "$name" "$inside/tcp" | sed 's/.*://'
}

on_machine() {
  ssh -i "$run/key" -p "$(port)" "${ssh_options[@]}" "${VM_USER:-root}@127.0.0.1" "$@"
}

up() {
  [[ -e /dev/kvm ]] || fail "no /dev/kvm on this computer"
  down
  fetch_image
  podman build --quiet --tag infra-vm-qemu --file tests/vm/Containerfile tests/vm > /dev/null
  mkdir -p "$run"
  ssh-keygen -q -t ed25519 -N "" -C "$name" -f "$run/key"
  # The way a provider hands a server over: root, with the owner's key and a password hashed
  # as Windcloud's order form does it (sha512crypt, 5000 rounds; seen on 2026-11-28).
  printf '#cloud-config\ndisable_root: false\nusers:\n  - name: root\n    ssh_authorized_keys:\n      - %s\nchpasswd:\n  expire: false\n  users:\n    - name: root\n      type: hash\n      password: '"'"'%s'"'"'\n' \
    "$(cat "$run/key.pub")" "$(openssl passwd -6 "$(openssl rand -hex 16)")" > "$run/user-data"
  printf 'instance-id: %s\nlocal-hostname: %s\n' "$name" "$name" > "$run/meta-data"
  podman run --detach --name "$name" --device /dev/kvm --security-opt label=disable \
    --env VM_MEMORY="$memory" --env VM_IMAGE="/cache/$distro.qcow2" \
    --publish 127.0.0.1::2222 --publish 127.0.0.1::8080 --publish 127.0.0.1::8443 \
    --volume "$PWD/$cache:/cache:ro" --volume "$PWD/$run:/run/vm" \
    --volume "$PWD/tests/vm/start.sh:/start.sh:ro" infra-vm-qemu /start.sh > /dev/null
  for _ in $(seq 1 100); do
    if on_machine true 2> /dev/null; then
      cat > "$run/inventory.yml" <<INVENTORY
---
webservers:
  hosts:
    $name:
      ansible_host: 127.0.0.1
      ansible_port: $(port)
      ansible_ssh_private_key_file: $PWD/$run/key
      ansible_ssh_common_args: -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null
      audit_http_port: $(port 80)
      audit_https_port: $(port 443)
INVENTORY
      echo "vm.sh: $name is up, SSH on 127.0.0.1:$(port)" >&2
      return
    fi
    sleep 3
  done
  podman logs "$name" 2>&1 | tail -20 >&2 || true
  tail -30 "$run/console.log" >&2 || true
  fail "$name did not answer on SSH within five minutes"
}

upload() { # upload <folder> <account> <path on the server>, the way a site's CI does it
  rsync --archive --delete --checksum \
    -e "ssh -i $run/key -p $(port) ${ssh_options[*]}" "$1" "$2@127.0.0.1:$3"
}

down() {
  podman rm --force --ignore "$name" > /dev/null
  rm -rf "$run"
}

# The machine test: the command against a fresh machine, twice. The first run has to end
# green, the second must change nothing (scripts/run_result.py reads Ansible's recap).
machine_test() {
  up
  trap down EXIT
  local pass
  for pass in first second; do
    echo "vm.sh: the $pass run" >&2
    play | tee "$run/$pass.log"
    uv run --locked python scripts/run_result.py "--$pass" "$run/$pass.log"
    # The first run audits sites nobody has uploaded yet, the second one sites with their files.
    if [[ "$pass" == first ]]; then
      upload tests/vm/site/ deploy-site-test ""
      upload tests/vm/site/ deploy-other-test ""
    fi
  done
  verify
}

play() {
  uv run --locked ansible-playbook -i "$run/inventory.yml" site.yml \
    -e @tests/vm/vars.yml -e "vm_key='$(cat "$run/key.pub")'" "$@"
}

verify() {
  echo "vm.sh: checking the machine" >&2
  # shellcheck source=tests/vm/verify.sh
  source tests/vm/verify.sh
}

case "${1:-}" in
  up) up ;;
  ssh) shift; on_machine "$@" ;;
  run) machine_test ;;
  play) shift; play "$@" ;;
  verify) verify ;;
  down) down ;;
  *) fail "use up, ssh, run, play, verify or down" ;;
esac

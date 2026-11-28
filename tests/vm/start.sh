#!/bin/sh
# Runs inside the container: a fresh disk on top of the pinned image, cloud-init's data on a
# small FAT disk labelled CIDATA, then QEMU in the foreground. The image itself is never changed.
# A USB controller without devices, as Windcloud's server has one (seen on 2026-11-28).
set -eu
cd /run/vm
qemu-img create -q -f qcow2 -b "$VM_IMAGE" -F qcow2 disk.qcow2 20G
truncate -s 1M seed.img
mformat -i seed.img -v CIDATA ::
mcopy -i seed.img user-data meta-data ::
exec /usr/libexec/qemu-kvm -machine q35,accel=kvm -cpu host -m "$VM_MEMORY" -smp 2 -display none \
  -serial file:/run/vm/console.log \
  -drive file=disk.qcow2,if=virtio -drive file=seed.img,if=virtio,format=raw \
  -device ich9-usb-uhci1 \
  -nic user,model=virtio-net-pci,hostfwd=tcp:0.0.0.0:2222-:22,hostfwd=tcp:0.0.0.0:8080-:80,hostfwd=tcp:0.0.0.0:8443-:443

#!/bin/bash
# Executed in a private mount namespace only for locally built, pinned bases.
set -euo pipefail
root=$PWD/chroot
rel=$1
mount --make-rprivate /
mount -t proc proc "$root/proc"
mount --bind /sys "$root/sys"
mount --bind /dev "$root/dev"
export DEBIAN_FRONTEND=noninteractive
mapfile -t old < <(chroot "$root" dpkg-query -W -f='${Package} ${db:Status-Status}\n' | awk '$2=="installed" && $1~/^linux-image-([0-9]|amd64$)/{print $1}')
(( ${#old[@]} )) || { echo '基础镜像缺少官方内核'; exit 1; }
chroot "$root" dpkg --purge "${old[@]}"
chroot "$root" dpkg -i /tmp/pxe-kernel.deb
rm "$root/tmp/pxe-kernel.deb"
chroot "$root" /bin/sh -s <config/hooks/live/0999-pxe-kernel.hook.chroot
chroot "$root" dpkg --audit > audit
if [[ -s audit ]]; then cat audit; exit 1; fi
test -s "$root/boot/initrd.img-$rel"

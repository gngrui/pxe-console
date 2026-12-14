#!/bin/bash
# Test version rejection with a synthetic boot header. No mounts, root or real images.
set -euo pipefail
source "$(dirname "$0")/kernel-live.sh"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cd "$WORK"
KREL=6.12.0-pxe-3
KDIR=$WORK/input
mkdir -p "$KDIR" chroot/boot "chroot/usr/lib/modules/$KREL"
touch "chroot/usr/lib/modules/$KREL/modules.builtin"
echo config >"$KDIR/final.config"
cp "$KDIR/final.config" "chroot/boot/config-$KREL"
echo fixture >"chroot/boot/initrd.img-$KREL"
lb(){ :; }
lsinitramfs(){
    printf '%s\n' "usr/lib/modules/$KREL/kernel/drivers/net/test.ko" scripts/live "usr/lib/modules/$KREL/kernel/drivers/scsi/sd_mod.ko" "usr/lib/modules/$KREL/kernel/drivers/scsi/megaraid_sas.ko"
}
mksquashfs(){ touch "$2"; }
unsquashfs(){ echo "$KREL"; }
header(){
    python3 - "$KREL" "$1" <<'PY'
import sys
data=bytearray(2048)
data[0x202:0x206]=b'HdrS'
data[0x20e:0x210]=(256).to_bytes(2,'little')
data[768:800]=(sys.argv[2]+' (builder)').encode()
open('chroot/boot/vmlinuz-'+sys.argv[1],'wb').write(data)
PY
}
header "$KREL"
custom_live
header wrong
set +e
( set -e; custom_live )
rc=$?
set -e
test "$rc" != 0
echo 'PASS synthetic bzImage version check'

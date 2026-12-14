# Sourced by build-image.sh only after validating the selected build.
prepare_custom_kernel() {
    printf '%s\n' live-boot live-boot-initramfs-tools initramfs-tools busybox kmod linux-base >> config/package-lists/custom.list.chroot
    local version
    version=$(dpkg-deb -f "$KDIR/image.deb" Version)
    [[ "$version" =~ ^1\.[0-9]+$ ]]
    [[ "$(dpkg-deb -f "$KDIR/image.deb" Architecture)" == amd64 ]]
    install -m 644 "$KDIR/image.deb" "config/packages.chroot/linux-image-${KREL,,}_${version}_amd64.deb"
    printf 'linux-image-%s\n' "${KREL,,}" >>local-packages.txt
    printf '%s\n' "$KREL" >config/includes.chroot/etc/pxe-kernel-release
    cat >config/hooks/live/0999-pxe-kernel.hook.chroot <<'HOOK'
#!/bin/sh
set -eu
rel=$(cat /etc/pxe-kernel-release)
test -s "/boot/vmlinuz-$rel"
test -f "/lib/modules/$rel/modules.order"
depmod -a "$rel"
mkdir -p /etc/initramfs-tools/conf.d
printf 'MODULES=most\nCOMPRESS=gzip\n' >/etc/initramfs-tools/conf.d/pxe-kernel
for mod in sd_mod megaraid_sas; do
    if grep -Eq "/$mod\\.ko$" "/lib/modules/$rel/modules.builtin"; then continue; fi
    test "$(modinfo -k "$rel" -F vermagic "$mod" | cut -d' ' -f1)" = "$rel"
    echo "$mod" >>/etc/initramfs-tools/modules
done
mkinitramfs -o "/boot/initrd.img-$rel" "$rel"
HOOK
    chmod +x config/hooks/live/0999-pxe-kernel.hook.chroot
}
custom_live() {
    lb bootstrap
    lb chroot
    pack_kernel
}
pack_kernel() {
    local k="$KREL"
    test -s "chroot/boot/vmlinuz-$k"
    test -s "chroot/boot/initrd.img-$k"
    cmp "$KDIR/final.config" "chroot/boot/config-$k"
    # Check the x86 boot protocol version string in the actual kernel binary.
    python3 - "$k" "chroot/boot/vmlinuz-$k" <<'PY'
import sys
with open(sys.argv[2],'rb') as f: data=f.read(65536)
pos=0x200+int.from_bytes(data[0x20e:0x210],'little')
if data[0x202:0x206]!=b'HdrS' or data[pos:].split(b'\0',1)[0].split(b' ',1)[0]!=sys.argv[1].encode():
    raise SystemExit('bzImage version mismatch')
PY
    lsinitramfs "chroot/boot/initrd.img-$k" >initrd-files.txt
    grep -Fq "lib/modules/$k/" initrd-files.txt
    for module in sd_mod megaraid_sas; do
        if ! grep -Eq "/$module\\.ko$" "chroot/usr/lib/modules/$k/modules.builtin"; then
            grep -Eq "/$module\\.ko(\\.|$)" initrd-files.txt
        fi
    done
    grep -Eq '(^|/)scripts/live$' initrd-files.txt
    grep -Eq '/drivers/net/.*\.ko(\.|$)' initrd-files.txt || { echo 'initramfs 缺少网卡模块'; return 1; }
    if findmnt -rn -o TARGET | awk -v p="$WORK/chroot/" 'index($0,p)==1{found=1} END{exit !found}'; then
        echo 'chroot 内仍有挂载点，停止打包'; return 1
    fi
    mkdir -p binary/live
    cp "chroot/boot/vmlinuz-$k" "binary/live/vmlinuz-$k"
    cp "chroot/boot/initrd.img-$k" "binary/live/initrd.img-$k"
    mksquashfs chroot binary/live/filesystem.squashfs -noappend -comp gzip -processors 2 -no-progress -e "boot/initrd.img-$k" "boot/vmlinuz-$k" "boot/System.map-$k" var/cache/apt/archives
    unsquashfs -cat binary/live/filesystem.squashfs etc/pxe-kernel-release | grep -Fxq "$k"
    unsquashfs -cat binary/live/filesystem.squashfs "usr/lib/modules/$k/modules.dep" >modules.dep.check
    test -s modules.dep.check
}

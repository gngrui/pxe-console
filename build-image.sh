#!/bin/bash
set -euo pipefail
umask 022
ARCH=$1
VERSION=$2
PKGFILE=$3
BASE=$(cd "$(dirname "$0")"; pwd)
APT_BASE="$BASE/base-packages.txt"
DEB_DIR="$BASE/packages/$ARCH"
if [[ -n "${4:-}" ]]; then
    APT_BASE=/dev/null
    DEB_DIR=$4
fi
KDIR=${5:-}
KOPTS=()
if [[ -n "$KDIR" ]]; then
    [[ $ARCH == amd64 ]]
    KREL=$(cat "$KDIR/release")
    [[ $KREL =~ ^[a-zA-Z0-9.+_-]+-pxe-[0-9]+$ ]]
    KOPTS=(--linux-packages none)
    source "$BASE/kernel-live.sh"
fi
source /etc/pxe-console/settings
case "$ARCH" in amd64) WEB=x86_64;; arm64) WEB=arm64;; *) exit 2;; esac
[[ "$VERSION" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$ ]] || exit 2
WORK=$(mktemp -d "$BUILD_ROOT/build-${ARCH}-${VERSION}-XXXXXX")
cd "$WORK"
echo "$WORK" > "$DEB_DIR/work.path"
PARENT=${6:-}
if [[ -n "$PARENT" ]]; then
    echo '[1/4] 解压冻结基础镜像'
    mkdir -p config/{packages.chroot,package-lists,includes.chroot/etc,hooks/live}
    unsquashfs -no-progress -processors 2 -d chroot "$PARENT/filesystem.squashfs"
    prepare_custom_kernel
    cp "$KDIR/image.deb" chroot/tmp/pxe-kernel.deb
    echo "$VERSION" >chroot/etc/pxe-image-version
    echo "$KREL" >chroot/etc/pxe-kernel-release
    echo '[2/4] 离线替换内核及模块'
    unshare --mount --net --fork --pid bash "$BASE/derive.sh" "$KREL"
    echo '[3/4] 检查 initramfs 并压缩'
    pack_kernel
else
QEMU=()
if [[ "$ARCH" == arm64 && "$(uname -m)" != aarch64 ]]; then
 QEMU=(--bootstrap-qemu-arch arm64 --bootstrap-qemu-static /usr/bin/qemu-aarch64-static)
fi
# Keep the published APT mirror independent of the build-only cache.
BUILD_MIRROR=$MIRROR
if [[ ${PXE_PACKAGE_CACHE:-on} == on && $MIRROR == http://* ]]; then
    candidate="http://127.0.0.1:3142/${MIRROR#http://}"
    if systemctl is-active --quiet apt-cacher-ng &&
       curl --noproxy '*' -fsS --max-time 15 "${candidate%/}/dists/trixie/InRelease" -o cache-probe &&
       grep -q '^-----BEGIN PGP SIGNED MESSAGE-----' cache-probe; then
        BUILD_MIRROR=$candidate
        echo "PXE package cache: enabled (127.0.0.1:3142)"
    else
        echo "PXE package cache: unavailable, using direct mirror"
    fi
fi
lb config "${KOPTS[@]}" -a "$ARCH" --distribution trixie "${QEMU[@]}" --mirror-bootstrap "$BUILD_MIRROR" --mirror-chroot "$BUILD_MIRROR" --mirror-binary "$MIRROR" --security false --updates true --binary-images iso-hybrid --debian-installer none --apt-recommends false --apt-indices false --bootappend-live "boot=live components"
mkdir -p config/package-lists config/includes.chroot/{etc/modules-load.d,etc/systemd/system/multi-user.target.wants,etc/network/interfaces.d,usr/local/sbin,root/.ssh} config/hooks/live
tr ' ' '\n' < "$APT_BASE" > config/package-lists/custom.list.chroot
cat "$PKGFILE" >> config/package-lists/custom.list.chroot
# Only install trusted vendor DEBs supplied for the target architecture.
if [[ ${7:-} == base ]]; then
    printf '\ninitramfs-tools\nlive-boot-initramfs-tools\nkmod\nbusybox\n' >>config/package-lists/custom.list.chroot
fi
mkdir -p config/packages.chroot
: > local-packages.txt
shopt -s nullglob
DEBS=("$DEB_DIR/"*.deb)
storcli_found=0
storcli2_found=0
for deb in "${DEBS[@]}"; do
    debarch=$(dpkg-deb -f "$deb" Architecture)
    pkg=$(dpkg-deb -f "$deb" Package)
    [[ "$debarch" == "$ARCH" || "$debarch" == all ]] || { echo "错误：$deb 架构 $debarch 不匹配 $ARCH"; exit 1; }
    if [[ "${pkg,,}" == *storcli* ]]; then
        python3 "$BASE/validate_storcli.py" "$deb" "$ARCH"
        if [[ "${pkg,,}" == storcli2* ]]; then storcli2_found=1; else storcli_found=1; fi
    fi
    printf '%s\n' "$pkg" >> local-packages.txt
    # Frozen inputs are named <package>.deb. Stage conventional DEB names
    # and request each package explicitly, independently of lb filename parsing.
    ver=$(dpkg-deb -f "$deb" Version)
    [[ "$pkg" =~ ^[a-z0-9][a-z0-9+.-]*$ && "$ver" =~ ^[0-9A-Za-z.+:~-]+$ ]] || exit 2
    install -m 0644 "$deb" "config/packages.chroot/${pkg}_${ver#*:}_${debarch}.deb"
    printf 'Local DEB: %s %s (%s)\n' "$pkg" "$ver" "$debarch"
done

if grep -qx pxe-stream config/package-lists/custom.list.chroot; then
    bash "$BASE/agent/package-stream.sh" config/packages.chroot/pxe-stream_5.10-1_all.deb
fi
shopt -u nullglob
printf '\n' >> config/package-lists/custom.list.chroot
cat local-packages.txt >> config/package-lists/custom.list.chroot
printf 'ipmi_devintf\nipmi_si\n' > config/includes.chroot/etc/modules-load.d/ipmi.conf
# systemd-networkd matches all physical Ethernet interfaces, including eth* and en*.
mkdir -p config/includes.chroot/etc/systemd/network
cat > config/includes.chroot/etc/systemd/network/20-pxe.network <<'NET'
[Match]
Type=ether
[Network]
DHCP=ipv4
NET
cp "$BASE/agent/agent.py" config/includes.chroot/usr/local/sbin/pxe-agent
cp "$BASE/agent/redfish.py" config/includes.chroot/usr/local/sbin/
if [[ "$ARCH" == amd64 && -f /etc/pxe-console/SCELNX_64 ]]; then
    install -m755 /etc/pxe-console/SCELNX_64 config/includes.chroot/usr/local/sbin/
fi
cp /etc/pxe-console/fleet.crt config/includes.chroot/etc/pxe-fleet.crt
cp "$BASE/agent/pxe-agent.service" config/includes.chroot/etc/systemd/system/
cp /etc/pxe-console/agent.json config/includes.chroot/etc/pxe-agent.json
chmod 600 config/includes.chroot/etc/pxe-agent.json
cp /etc/pxe-console/ssh_key.pub config/includes.chroot/root/.ssh/authorized_keys
chmod 700 config/includes.chroot/root/.ssh
chmod 600 config/includes.chroot/root/.ssh/authorized_keys
echo "$VERSION" > config/includes.chroot/etc/pxe-image-version
cat > config/hooks/live/0100-pxe.hook.chroot <<'HOOK'
#!/bin/sh
set -e
getent group sudo >/dev/null || groupadd --system sudo
id user >/dev/null 2>&1 || useradd -m -s /bin/bash -G sudo user
usermod -aG sudo -s /bin/bash user
echo 'user:live' | chpasswd
echo 'root:live123' | chpasswd
mkdir -p /etc/ssh/sshd_config.d
printf 'PermitRootLogin yes\nPasswordAuthentication yes\n' > /etc/ssh/sshd_config.d/00-pxe.conf
# Vendor packages may install under /opt, outside PATH.
mkdir -p /usr/local/bin /opt
legacy=0
modern=0
for cli in storcli64 storcli storcli2; do
    path=$(find /opt /usr -type f -name "$cli" -executable -print -quit)
    if [ -n "$path" ]; then
        if [ "$cli" = storcli2 ]; then modern=1; else legacy=1; fi
        echo "PXE: $cli -> $path"
        if [ "$path" != "/usr/local/bin/$cli" ]; then ln -sf "$path" "/usr/local/bin/$cli"; fi
    fi
done
if [ "$legacy" -lt @OLD@ ] || [ "$modern" -lt @NEW@ ]; then
    echo "StorCLI executable missing (classic=$legacy, storcli2=$modern)"
    dpkg-query -l 'storcli*' || true
    exit 1
fi
command -v python3

if [ -x /usr/sbin/sshd ]; then systemctl enable ssh; fi
systemctl enable systemd-networkd pxe-agent
# Generate distinct host keys at each live boot.
rm -f /etc/ssh/ssh_host_*
mkdir -p /etc/systemd/system/ssh.service.d
printf '[Service]\nExecStartPre=/usr/bin/ssh-keygen -A\n' > /etc/systemd/system/ssh.service.d/keys.conf
HOOK
sed -i "s/@OLD@/$storcli_found/g;s/@NEW@/$storcli2_found/g" config/hooks/live/0100-pxe.hook.chroot
chmod +x config/hooks/live/0100-pxe.hook.chroot
if [[ -n "$KDIR" ]]; then
    prepare_custom_kernel
    custom_live
else
    lb build
fi
fi
echo '[4/4] 验证发布文件'
test -f chroot/etc/pxe-agent.json
grep -q '^user:' chroot/etc/passwd
test -f chroot/etc/ssh/sshd_config.d/00-pxe.conf
# Validate final squashfs, not merely the build tree.
for account in user root; do
    unsquashfs -cat binary/live/filesystem.squashfs etc/shadow | awk -F: -v name="$account" '$1==name && $2 ~ /^\$/ {ok=1} END {exit !ok}'
done
unsquashfs -cat binary/live/filesystem.squashfs etc/ssh/sshd_config.d/00-pxe.conf | grep -qx 'PasswordAuthentication yes'
unsquashfs -cat binary/live/filesystem.squashfs etc/pxe-image-version | grep -Fxq "$VERSION"
test -f binary/live/filesystem.squashfs
if [[ ${7:-} == base ]]; then
    unsquashfs -l binary/live/filesystem.squashfs >base-files.txt
    for f in sbin/mkinitramfs sbin/depmod var/lib/dpkg/status; do
        grep -Fq "/$f" base-files.txt || { echo "缺少派生依赖 $f"; exit 1; }
    done
fi
DEST="$WEBROOT/live/$WEB/versions/$VERSION"
mkdir -p "$(dirname "$DEST")"
chmod 755 "$WEBROOT/live/$WEB" "$(dirname "$DEST")"
test ! -e "$DEST"
STAGE=$(mktemp -d "$(dirname "$DEST")/.stage.XXXXXX")
trap 'rm -rf "$STAGE"' EXIT
if [[ -n "$KDIR" ]]; then
    cp "binary/live/vmlinuz-$KREL" "$STAGE/vmlinuz"
    cp "binary/live/initrd.img-$KREL" "$STAGE/initrd.img"
    cp "$DEB_DIR/kernel.json" "$STAGE/"
else
    cp binary/live/vmlinuz-* "$STAGE/vmlinuz"
    cp binary/live/initrd.img-* "$STAGE/initrd.img"
fi
cp binary/live/filesystem.squashfs "$STAGE/"
python3 "$BASE/package_manifest.py" "$STAGE/filesystem.squashfs" "$APT_BASE" "$PKGFILE" local-packages.txt "$ARCH" "$DEB_DIR/local.json" > "$STAGE/packages.json"
if [[ -n "$PARENT" ]]; then
    python3 "$BASE/fleet_ops.py" "$PARENT/packages.json" "$STAGE/packages.json"
fi
unsquashfs -l "$STAGE/filesystem.squashfs" > image-files.txt
if grep -Eq '^storcli(64)?$' local-packages.txt; then grep -Eq '/usr/local/bin/(storcli64|storcli)$' image-files.txt; fi
if grep -qx storcli2 local-packages.txt; then grep -q '/usr/local/bin/storcli2$' image-files.txt; fi
grep -q '/usr/bin/python3$' image-files.txt
grep -q '/usr/local/sbin/pxe-agent$' image-files.txt
if [[ -z "$PARENT" ]]; then
    grep -q '/usr/local/sbin/redfish.py$' image-files.txt
    grep -q '/etc/pxe-fleet.crt$' image-files.txt
    if grep -qx pxe-stream config/package-lists/custom.list.chroot; then
        grep -q '/usr/bin/stream$' image-files.txt
        grep -q '/usr/share/pxe-stream/stream.c$' image-files.txt
    fi
fi
(cd "$STAGE"; sha256sum vmlinuz initrd.img filesystem.squashfs > SHA256SUMS)
chmod -R a+rX "$STAGE"
mv -T "$STAGE" "$DEST"
echo "Published $DEST"

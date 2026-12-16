#!/bin/bash
# Optional NFSv4 exports, isolated lab only. Never invoked by upgrade.
set -euo pipefail
[[ $EUID = 0 ]] || exit 1
network=$(python3 - "${1:?Usage: sudo bash setup-imaging.sh 192.168.254.0/24}" <<'PY'
import ipaddress,sys
n=ipaddress.IPv4Network(sys.argv[1])
if not n.is_private or n.prefixlen<24 or n.is_loopback or n.is_link_local: sys.exit("Use a private test subnet /24 or smaller")
print(n)
PY
)
command -v exportfs >/dev/null || { echo 'Install nfs-kernel-server first'; exit 1; }
root=/var/lib/pxe-console/disk-images
mkdir -p "$root"/{records,export} /etc/exports.d
install -d -m 0755 "$root/vault"
install -d -m 0750 -o nobody -g nogroup "$root/incoming"
file=/etc/exports.d/pxe-fleet.exports
if [[ -e $file ]]; then cp -a "$file" "$file.bak"; fi
cat > "$file" <<EOF
$root/incoming $network(rw,sync,all_squash,anonuid=65534,anongid=65534,subtree_check)
$root/vault $network(ro,sync,all_squash,anonuid=65534,anongid=65534,subtree_check)
EOF
chmod 644 "$file"
systemctl enable --now nfs-kernel-server
exportfs -ra
exportfs -v

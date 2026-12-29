#!/bin/bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo "Run as root"; exit 1; }
IP=${1:?Usage: ./install.sh 192.168.254.10}
python3 - "$IP" <<'PY'
import ipaddress,sys
ipaddress.IPv4Address(sys.argv[1])
PY
SRC=$(cd "$(dirname "$0")";pwd)
apt-get update
apt-get install -y git xz-utils live-build debootstrap openssh-client python3 python3-websockets nginx qemu-user-static binfmt-support squashfs-tools
bash "$SRC/setup-compiler.sh"
install -d -m 700 /etc/pxe-console /var/lib/pxe-console
install -d /opt/pxe-console /var/www/html/live /root/live/managed
cp -a --no-preserve=ownership "$SRC"/{server.py,bios_baseline.py,install-vendor-packages.sh,image_support.py,depot.py,imaging.py,bmc.py,fleet_ops.py,terminal.py,compiler.py,kworker.py,kernel-live.sh,kernel.py,catalog.py,live_output.py,build-image.sh,package_manifest.py,validate_storcli.py,base-packages.txt,static,agent} /opt/pxe-console/
bash "$SRC/install-vendor-packages.sh" "$SRC" /opt/pxe-console
chmod +x /opt/pxe-console/build-image.sh
chmod 755 /opt/pxe-console
chmod 644 /opt/pxe-console/kworker.py
umask 077
if [[ ! -f /etc/pxe-console/admin.token ]]; then
 python3 -c 'import secrets; print(secrets.token_urlsafe(32))' >/etc/pxe-console/admin.token
fi
if [[ ! -f /etc/pxe-console/agent.json ]]; then
 python3 - "$IP" <<'PY'
import json,secrets,sys
with open('/etc/pxe-console/agent.json','w') as f: json.dump({'url':'http://'+sys.argv[1]+':8088','token':secrets.token_urlsafe(32)},f)
PY
fi
bash "$SRC/setup-redfish.sh"
test -f /etc/pxe-console/ssh_key || ssh-keygen -q -t ed25519 -N '' -f /etc/pxe-console/ssh_key
cat > /etc/pxe-console/settings <<'SET'
BUILD_ROOT=/root/live/managed
WEBROOT=/var/www/html
MIRROR=http://mirrors.tuna.tsinghua.edu.cn/debian/
SET
cat > /etc/systemd/system/pxe-console.service <<UNIT
[Unit]
Description=PXE Fleet management server
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
Environment=PXE_BIND=$IP
Environment=PXE_PORT=8088
Environment=PXE_URL=http://$IP
ExecStart=/usr/bin/python3 /opt/pxe-console/server.py
Restart=on-failure
UMask=0077
[Install]
WantedBy=multi-user.target
UNIT
chmod 644 /etc/systemd/system/pxe-console.service
cat > /var/www/html/boot-managed.ipxe <<BOOT
#!ipxe
iseq \${buildarch} arm64 && chain http://$IP:8088/boot/arm64?mac=\${net0/mac}&uuid=\${uuid} ||
iseq \${buildarch} aarch64 && chain http://$IP:8088/boot/arm64?mac=\${net0/mac}&uuid=\${uuid} ||
iseq \${buildarch} x86_64 && chain http://$IP:8088/boot/amd64?mac=\${net0/mac}&uuid=\${uuid} ||
iseq \${buildarch} i386 && chain http://$IP:8088/boot/amd64?mac=\${net0/mac}&uuid=\${uuid} ||
echo Unsupported architecture
shell
BOOT
chmod 644 /var/www/html/boot-managed.ipxe
systemctl daemon-reload
systemctl enable --now pxe-console.service
systemctl restart pxe-console.service
echo "Console: http://$IP:8088/"
echo "Web console: passwordless lab access. Isolate port 8088."
echo "Existing boot.ipxe unchanged. After activating an image, back up boot.ipxe and copy boot-managed.ipxe over it."

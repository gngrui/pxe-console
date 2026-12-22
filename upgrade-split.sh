#!/bin/bash
# v0.18.0: existing Debian installation, no changes to NICs, DHCP or images.
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo "Run with sudo"; exit 1; }
host=${1:-192.168.253.1}
mgmt=192.168.253.10
deploy=192.168.254.10
dir=/etc/systemd/system/pxe-console.service.d
file=$dir/18-management.conf
[[ ! -e "$file" ]] || { echo "Split config already exists. Check $file"; exit 1; }
ip -4 -o addr show dev ens38 | grep -Fq " $mgmt/24 " || { echo "Expected $mgmt/24 on ens38"; exit 1; }
ip -4 -o addr show dev ens37 | grep -Fq " $deploy/24 " || { echo "Expected $deploy/24 on ens37"; exit 1; }
/usr/bin/python3 - "$host" <<'PY'
import sys,ipaddress
ip=ipaddress.IPv4Address(sys.argv[1])
if ip not in ipaddress.ip_network("192.168.253.0/24") or int(ip)%256 in (0,10,255):
    sys.exit("Invalid Windows VMnet1 IP")
PY
ip route get "$host" | grep -q 'dev ens38 '
if [[ -n ${SSH_CONNECTION:-} && ${SSH_CONNECTION%% *} != "$host" ]]; then
    echo "Connect via Host-only from $host first"; exit 1
fi
if [[ -e /etc/pxe-console/management-ips ]]; then
    grep -Fxq "$host" /etc/pxe-console/management-ips || { echo "Add $host to management-ips first"; exit 1; }
fi
systemctl show -p Environment --value pxe-console | tr ' ' '\n' | grep -Fx "PXE_BIND=$deploy" || { echo "Unexpected deployment bind"; exit 1; }
systemctl is-active --quiet pxe-console
mkdir -p "$dir"
undo() {
    trap - ERR
    rm -f "$file"
    systemctl daemon-reload
    if [[ -s "$marker" ]]; then systemctl restart pxe-console; fi
    echo "Restored previous listener configuration"
    exit 1
}
marker=$(mktemp)
trap 'rm -f "$marker"' EXIT
trap undo ERR
printf '[Service]\nEnvironment=PXE_MANAGEMENT_BIND=%s\nEnvironment=PXE_MANAGER_IP=%s\n' "$mgmt" "$host" >"$file"
systemctl daemon-reload
bash upgrade-offline.sh
echo installed >"$marker"
/usr/bin/python3 - "$mgmt" "$deploy" <<'PY'
import http.client,sys
for ip,path,expected in [(sys.argv[1],"/",200),(sys.argv[1],"/boot/amd64",403),
                         (sys.argv[2],"/",403),(sys.argv[2],"/boot/amd64",200)]:
    conn=http.client.HTTPConnection(ip,8088,timeout=5)
    conn.request("GET",path)
    res=conn.getresponse()
    if res.status!=expected: sys.exit(f"{ip} {path}: {res.status}")
    conn.close()
PY
trap - ERR
echo "Management: http://$mgmt:8088/  Deployment: $deploy"

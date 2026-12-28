#!/bin/bash
# v0.19.5: existing Debian installation, no changes to NICs, DHCP or images.
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo "Run with sudo"; exit 1; }
mgmt=192.168.253.10
deploy=192.168.254.10
dir=/etc/systemd/system/pxe-console.service.d
file=$dir/18-management.conf
if [[ -f "$file" ]]; then
    grep -Fxq "Environment=PXE_MANAGEMENT_BIND=$mgmt" "$file" || { echo "Check $file"; exit 1; }
    exec bash upgrade-offline.sh
fi
ip -4 -o addr show dev ens38 | grep -Fq " $mgmt/24 " || { echo "Expected $mgmt/24 on ens38"; exit 1; }
ip -4 -o addr show dev ens37 | grep -Fq " $deploy/24 " || { echo "Expected $deploy/24 on ens37"; exit 1; }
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
printf '[Service]\nEnvironment=PXE_MANAGEMENT_BIND=%s\n' "$mgmt" >"$file"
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

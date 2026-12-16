#!/bin/bash
# Existing 0.11.x / 0.12.x management host. No apt, image, DHCP, boot or certificate changes.
set -euo pipefail
cd "$(dirname "$0")"
dst=/opt/pxe-console
db=/var/lib/pxe-console/db.sqlite
[[ $EUID == 0 && -f "$db" && -f "$dst/server.py" ]] || { echo "Run as root on existing Fleet 0.11.x / 0.12.x"; exit 1; }
grep -Eq 'PXE Fleet 0\.(11|12)\.' "$dst/static/index.html" || { echo 'Requires 0.11.x / 0.12.x'; exit 1; }
for f in fleet.crt fleet.key vault.key agent.json; do test -s "/etc/pxe-console/$f"; done
/usr/bin/python3 -c 'import websockets.server, cryptography.fernet,terminal;import ast;ast.parse(open("server.py").read());ast.parse(open("agent/redfish.py").read())'
/usr/bin/python3 - "$db" <<'PY'
import sys,sqlite3
with sqlite3.connect(sys.argv[1]) as c:
    for table in ('images','jobs','kernels'):
        if c.execute("SELECT 1 FROM "+table+" WHERE status IN ('building','queued','running','canceling')").fetchone():
            sys.exit("Wait for queued/running jobs and builds to finish")
PY
backup=$(mktemp -d /root/pxe-console-0160-XXXXXXXX)
echo "Backup: $backup"
cp -a "$dst" "$backup/program"
systemctl stop pxe-console
rollback() {
    trap - ERR
    systemctl stop pxe-console || true
    cp -a "$backup/program/." "$dst/"
    systemctl start pxe-console
    exit 1
}
trap rollback ERR
/usr/bin/python3 - "$db" "$backup/db.sqlite" <<'PY'
import sys,sqlite3
with sqlite3.connect(sys.argv[1]) as src, sqlite3.connect(sys.argv[2]) as dest:
    src.backup(dest)
PY
install -m644 depot.py imaging.py terminal.py fleet_ops.py server.py kernel.py catalog.py base-packages.txt "$dst/"
install -m755 build-image.sh "$dst/"
for arch in amd64 arm64; do
    install -Dm644 "packages/$arch/pxe-stream_5.10-1_all.deb" "$dst/packages/$arch/pxe-stream_5.10-1_all.deb"
done
install -m644 agent/{transfer.py,fleet_disk.py,agent.py,pxe-agent.service,stream.c,stream.sh,package-stream.sh} "$dst/agent/"
install -m644 agent/{redfish,suma_task}.py "$dst/agent/"
install -m644 static/{imaging.js,depot.js,index.html,app.js,fleet.js,hardware.js,console.js,extensions.js,style.css} "$dst/static/"
systemctl start pxe-console
sleep 3
systemctl is-active --quiet pxe-console
trap - ERR
echo '0.16.0 installed. Refresh browser. No client tasks dispatched.'

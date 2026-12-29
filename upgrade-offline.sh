#!/bin/bash
# Existing 0.11.x, 0.12.x, 0.16.x, 0.17.x, 0.18.x, 0.19.x, 0.20.x management host. No apt, image, DHCP, boot or certificate changes.
set -euo pipefail
cd "$(dirname "$0")"
dst=/opt/pxe-console
db=/var/lib/pxe-console/db.sqlite
[[ $EUID == 0 && -f "$db" && -f "$dst/server.py" ]] || { echo "Run as root on existing Fleet 0.11.x, 0.12.x, 0.16.x, 0.17.x, 0.18.x, 0.19.x, 0.20.x"; exit 1; }
grep -Eq 'PXE Fleet 0\.(11|12|16|17|18|19|20)\.' "$dst/static/index.html" || { echo 'Requires 0.11.x, 0.12.x, 0.16.x, 0.17.x, 0.18.x, 0.19.x, 0.20.x'; exit 1; }
for f in fleet.crt fleet.key vault.key agent.json; do test -s "/etc/pxe-console/$f"; done
/usr/bin/python3 -c 'import websockets.server, cryptography.fernet,terminal;import ast;ast.parse(open("server.py").read());ast.parse(open("agent/redfish.py").read())'
/usr/bin/python3 - "$db" <<'PY'
import sys,sqlite3
with sqlite3.connect(sys.argv[1]) as c:
    for table in ('images','jobs','kernels'):
        if c.execute("SELECT 1 FROM "+table+" WHERE status IN ('building','queued','running','canceling')").fetchone():
            sys.exit("Wait for queued/running jobs and builds to finish")
PY
backup=$(mktemp -d /root/pxe-console-0195-XXXXXXXX)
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
bash ./install-vendor-packages.sh "$PWD" "$dst"
install -m644 bios_baseline.py compiler.py image_support.py kworker.py kernel-live.sh depot.py imaging.py terminal.py validate_storcli.py fleet_ops.py server.py kernel.py catalog.py base-packages.txt "$dst/"
install -m755 install-vendor-packages.sh build-image.sh "$dst/"
install -m644 agent/{profiles.py,archive_ops.py,transfer.py,fleet_disk.py,agent.py,pxe-agent.service,stream.c,stream.sh,stream_bench.sh} "$dst/agent/"
install -m644 agent/{redfish,suma_task}.py "$dst/agent/"
install -m644 static/{inspection.js,editor.js,compile.js,imaging.js,depot.js,index.html,app.js,fleet.js,hardware.js,console.js,extensions.js,style.css} "$dst/static/"
systemctl start pxe-console
sleep 3
systemctl is-active --quiet pxe-console
trap - ERR
echo '0.19.6 installed. Refresh browser. No client tasks dispatched.'

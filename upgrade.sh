#!/bin/bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Run as root'; exit 1; }
SRC=$(cd "$(dirname "$0")";pwd)
DEST=/opt/pxe-console
test -f "$DEST/server.py"
test -f /etc/pxe-console/agent.json
if ! command -v git >/dev/null; then apt-get update; apt-get install -y git; fi
if ! /usr/bin/python3 -c "import websockets.server" 2>/dev/null; then apt-get update; apt-get install -y python3-websockets; fi
/usr/bin/python3 -c "import sys; sys.path.insert(0,sys.argv[1]); import terminal" "$SRC"
# Never interrupt live-build or an executing workflow.
python3 - <<'PY'
import sqlite3
with sqlite3.connect('/var/lib/pxe-console/db.sqlite') as c:
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='kernels'").fetchone() and c.execute("SELECT 1 FROM kernels WHERE status IN ('building','canceling','queued')").fetchone(): raise SystemExit("Wait for kernel build")
    if c.execute("SELECT 1 FROM images WHERE status IN ('queued','building')").fetchone() or c.execute("SELECT 1 FROM jobs WHERE status='running'").fetchone():
        raise SystemExit('Wait for all builds and running jobs to finish before upgrading.')
PY
bash "$SRC/setup-compiler.sh"
bash "$SRC/setup-redfish.sh"
BACKUP=/root/pxe-console-backup-$(date +%Y%m%d-%H%M%S)
mkdir -m 700 "$BACKUP"
systemctl stop pxe-console
trap 'systemctl start pxe-console' EXIT
cp -a "$DEST" "$BACKUP/program"
python3 - "$BACKUP" <<'PY'
import sqlite3,sys
with sqlite3.connect('/var/lib/pxe-console/db.sqlite') as source, sqlite3.connect(sys.argv[1]+'/db.sqlite') as target: source.backup(target)
PY
restore_program() {
    trap - EXIT
    systemctl stop pxe-console || true
    cp -a "$BACKUP/program/." "$DEST/"
    systemctl start pxe-console
    echo "Upgrade failed. Previous program restored from $BACKUP" >&2
}
trap restore_program EXIT
cp -a --no-preserve=ownership "$SRC"/{server.py,bios_baseline.py,install-vendor-packages.sh,image_support.py,depot.py,imaging.py,bmc.py,fleet_ops.py,terminal.py,compiler.py,kworker.py,kernel-live.sh,kernel.py,catalog.py,live_output.py,build-image.sh,package_manifest.py,validate_storcli.py,base-packages.txt,static,agent} "$DEST/"
bash "$SRC/install-vendor-packages.sh" "$SRC" "$DEST"
chmod +x "$DEST/build-image.sh"
chmod 755 /opt/pxe-console
chmod 644 /opt/pxe-console/kworker.py
systemctl start pxe-console
sleep 2
systemctl is-active --quiet pxe-console
trap - EXIT
echo "Upgrade complete. Backup: $BACKUP"

# Update only simple existing Fleet chain targets. Back up before changing.
python3 - "$BACKUP" <<'PYBOOT'
from pathlib import Path
import re,shutil,sys
for name in ['boot-managed.ipxe','boot.ipxe']:
    f=Path('/var/www/html')/name
    if f.is_symlink() or not f.is_file(): continue
    old=f.read_text()
    new=re.sub(r'(chain\s+http://[^\s/]+:8088/boot/(?:amd64|arm64))(?=\s|$)',lambda m:m[1]+'?mac=${net0/mac}&uuid=${uuid}',old)
    if new!=old:
        shutil.copy2(f,Path(sys.argv[1])/name)
        tmp=f.with_suffix('.ipxe.new')
        tmp.write_text(new)
        tmp.chmod(0o644)
        tmp.replace(f)
        print('Updated',f)
PYBOOT

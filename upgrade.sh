#!/bin/bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Run as root'; exit 1; }
SRC=$(cd "$(dirname "$0")";pwd)
DEST=/opt/pxe-console
test -f "$DEST/server.py"
test -f /etc/pxe-console/agent.json
# Never interrupt live-build or an executing workflow.
python3 - <<'PY'
import sqlite3
with sqlite3.connect('/var/lib/pxe-console/db.sqlite') as c:
    if c.execute("SELECT 1 FROM images WHERE status='building'").fetchone() or c.execute("SELECT 1 FROM jobs WHERE status='running'").fetchone():
        raise SystemExit('Wait for all builds and running jobs to finish before upgrading.')
PY
BACKUP=/root/pxe-console-backup-$(date +%Y%m%d-%H%M%S)
mkdir -m 700 "$BACKUP"
systemctl stop pxe-console
trap 'systemctl start pxe-console' EXIT
cp -a "$DEST" "$BACKUP/program"
python3 - "$BACKUP" <<'PY'
import sqlite3,sys
with sqlite3.connect('/var/lib/pxe-console/db.sqlite') as source, sqlite3.connect(sys.argv[1]+'/db.sqlite') as target: source.backup(target)
PY
cp -a "$SRC"/{server.py,build-image.sh,package_manifest.py,validate_storcli.py,base-packages.txt,static,agent} "$DEST/"
bash "$SRC/install-vendor-packages.sh" "$SRC" "$DEST"
chmod +x "$DEST/build-image.sh"
systemctl start pxe-console
trap - EXIT
echo "Upgrade complete. Backup: $BACKUP"

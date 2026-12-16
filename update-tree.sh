#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
dest=/opt/pxe-console/static
[[ $EUID == 0 ]] || { echo '请使用 sudo bash update-tree.sh'; exit 1; }
grep -Eq 'PXE Fleet 0\.16\.[01]<' "$dest/index.html" || { echo '仅适用于 v0.16.0 / v0.16.1'; exit 1; }
files=(app.js console.js depot.js style.css index.html)
for f in "${files[@]}"; do test -s "static/$f"; test -f "$dest/$f"; done
backup=$(mktemp -d /root/pxe-tree-backup-XXXXXXXX)
for f in "${files[@]}";do cp -p "$dest/$f" "$backup/";done
trap 'cp -p "$backup"/* "$dest/"' ERR
for f in "${files[@]}";do install -m644 "static/$f" "$dest/$f";done
trap - ERR
echo "v0.16.1 安装完成，请 Ctrl+F5 刷新。备份 $backup"

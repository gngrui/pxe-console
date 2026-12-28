#!/bin/bash
set -euo pipefail
arch=${1:?amd64 or arm64}
case "$arch" in amd64|arm64) ;; *) exit 2;; esac
base=/opt/pxe-console
test -f "$base/validate_storcli.py"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/packages/$arch"
for file in "$arch"/*.deb; do
  [[ -f "$file" && ! -L "$file" ]] || exit 1
  install -m644 "$file" "$work/packages/$arch/"
done
install -m644 "$base/validate_storcli.py" "$work/"
bash "$base/install-vendor-packages.sh" "$work" "$base"

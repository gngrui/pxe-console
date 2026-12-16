#!/bin/bash
# Build an architecture-independent package for live-build's local APT repository.
set -euo pipefail
umask 022
src=$(dirname "$0")
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
root=$tmp/root
mkdir -p "$root/DEBIAN"
cat > "$root/DEBIAN/control" <<'CONTROL'
Package: pxe-stream
Version: 5.10-1
Architecture: all
Maintainer: PXE Fleet <fleet@localhost>
Depends: bash, gcc, libc6-dev, libgomp1, coreutils, mawk | awk
Description: STREAM memory bandwidth benchmark for PXE Fleet
 Builds the bundled STREAM source on the target with OpenMP.
CONTROL
install -Dm755 "$src/stream.sh" "$root/usr/bin/stream"
install -Dm644 "$src/stream.c" "$root/usr/share/pxe-stream/stream.c"
dpkg-deb --root-owner-group --build "$root" "$1"

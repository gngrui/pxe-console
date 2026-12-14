#!/bin/bash
# Exercise the actual staging block with the same filenames as catalog.freeze.
set -euo pipefail
BASE=$(cd "$(dirname "$0")"; pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for ARCH in amd64 arm64; do
    DEB_DIR="$tmp/$ARCH/inputs"
    mkdir -p "$DEB_DIR" "$tmp/$ARCH/config/package-lists"
    cd "$tmp/$ARCH"
    for deb in "$BASE/packages/$ARCH/"*.deb; do
        cp "$deb" "$DEB_DIR/$(dpkg-deb -f "$deb" Package).deb"
    done
    sed -n '/^mkdir -p config\/packages.chroot$/,/^cat local-packages.txt >>/p' "$BASE/build-image.sh" > stage
    source stage
    (cd config/packages.chroot; dpkg-scanpackages . /dev/null > Packages)
    for deb in config/packages.chroot/*.deb; do
        pkg=$(dpkg-deb -f "$deb" Package)
        grep -Fxq "$pkg" config/package-lists/custom.list.chroot
        grep -Fxq "Package: $pkg" config/packages.chroot/Packages
        dpkg-deb -x "$deb" root
    done
    test -x root/opt/MegaRAID/storcli2/storcli2
    find root/opt -type f -executable | grep -E '/storcli(64)?$'
done

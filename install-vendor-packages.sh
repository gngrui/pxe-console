#!/bin/bash
# Copy bundled DEBs without overwriting existing administrator-supplied packages.
set -euo pipefail
SRC=${1:?source directory}
DEST=${2:?destination directory}
if [[ -f "$SRC/packages/SHA256SUMS" ]]; then (cd "$SRC/packages" && sha256sum -c SHA256SUMS); fi
for arch in amd64 arm64; do
    install -d -m 755 "$DEST/packages/$arch"
    shopt -s nullglob
    for deb in "$SRC/packages/$arch/"*.deb; do
        python3 "$SRC/validate_storcli.py" "$deb" "$arch"
        pkg=$(dpkg-deb -f "$deb" Package)
        existing=0
        for old in "$DEST/packages/$arch/"*.deb; do
            if [[ "$(dpkg-deb -f "$old" Package)" == "$pkg" ]]; then
                echo "Preserving existing $pkg ($arch): $old"
                existing=1
                break
            fi
        done
        if (( ! existing )); then
            install -m 644 "$deb" "$DEST/packages/$arch/$(basename "$deb")"
        fi
    done
done
if [[ -d "$SRC/packages/vendor-notices" ]]; then
    mkdir -p "$DEST/packages/vendor-notices"
    cp -a "$SRC/packages/vendor-notices/." "$DEST/packages/vendor-notices/"
fi

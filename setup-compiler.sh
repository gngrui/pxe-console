#!/bin/bash
set -euo pipefail
packages=(build-essential bc bison flex libssl-dev libelf-dev libncurses-dev dwarves cpio rsync kmod initramfs-tools-core zstd xz-utils git dpkg-dev)
for package in "${packages[@]}"; do
    if ! dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null | grep -qx installed; then
        apt-get update
        apt-get install -y "${packages[@]}"
        break
    fi
done
if ! id pxe-builder >/dev/null 2>&1; then
    useradd --system --no-create-home --home-dir /var/cache/pxe-compiler --shell /usr/sbin/nologin pxe-builder
fi

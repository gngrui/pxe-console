#!/bin/bash
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
cd "$(dirname "$0")"
dest=/opt/pxe-console/build-image.sh
bash -n build-image.sh
if ! cmp -s build-image.sh "$dest" && ! echo "76408bd3d79ec35291eecedeaf7ef0083be5771b5dfdb2395676df8b3ee6257f  $dest" | sha256sum -c -; then
    echo '脚本与已验证的 v0.6 StorCLI 修复版不同，未覆盖，请核对差异。'
    exit 1
fi
cfg=/etc/apt-cacher-ng/zz-pxe.conf
if [[ ! -f "$cfg" ]]; then
    if [[ -e /etc/apt-cacher-ng/acng.conf ]] || dpkg-query -W -f='${Status}' apt-cacher-ng 2>/dev/null | grep -q 'ok installed'; then
        echo '已有缓存服务配置，保留原配置并退出。'
        exit 1
    fi
    install -d /etc/apt-cacher-ng
    printf 'BindAddress: 127.0.0.1\nPort: 3142\n' > "$cfg"
fi
apt-get update
apt-get install -y apt-cacher-ng curl
systemctl enable --now apt-cacher-ng
systemctl restart apt-cacher-ng
source /etc/pxe-console/settings
MIRROR=${MIRROR%/}/
[[ $MIRROR == http://* ]] || { echo '仅支持 HTTP 镜像源'; exit 1; }
sleep 1
curl --noproxy '*' -fsS --max-time 30 "http://127.0.0.1:3142/${MIRROR#http://}dists/trixie/InRelease" | grep '^-----BEGIN PGP SIGNED MESSAGE-----'
if ! cmp -s build-image.sh "$dest"; then
    cp -a "$dest" "$dest.before-cache"
    install -o root -g root -m755 build-image.sh "$dest.new"
    mv -f "$dest.new" "$dest"
fi
echo '缓存服务及镜像源检查通过'

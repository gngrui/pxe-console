# PXE Fleet 运维与配置记录（2026-12-11）

本文根据会话中实际提供的配置、历史截图和 v0.3.2 交付源码复原，未连接实机。examples/ 下为参考样例，不自动覆盖现有配置。

## 参数
| 项目 | 值 |
|---|---|
| PXE VM | 192.168.254.10 |
| DHCP 接口 | ens37 |
| 地址池 | 192.168.254.100–200，租期 12h |
| Windows 下载目录 | C:\Users\gengrui\Downloads |
| SSH/SCP 登录 | geng，上传 /home/geng，sudo 提权 |
| 管理端 | http://192.168.254.10:8088/ |
| Debian | trixie (13)，amd64 / arm64 |
| 软件源 | http://mirrors.tuna.tsinghua.edu.cn/debian/ |
| 服务 | dnsmasq、nginx、pxe-console |
| 数据库 | /var/lib/pxe-console/db.sqlite |
| 程序 | /opt/pxe-console |
| 配置/认证 | /etc/pxe-console/ |
| 构建缓存/工作目录 | /root/live/managed |
| TFTP 根 | /srv/tftp |
| HTTP 根 | /var/www/html |

## DHCP 与 TFTP
配置文件 /etc/dnsmasq.d/pxe.conf，详见 examples/pxe.conf。dnsmasq port=0 禁用 DNS，只提供 DHCP/TFTP。DHCP Option 93 架构 0=传统 BIOS、7/9=x64 EFI（7 实际表示 EFI BC，本实验按 x64 处理）、11=ARM64 EFI。已运行 iPXE 的客户端按 userclass=iPXE 分发 HTTP 脚本而非再次加载 iPXE，防止循环。此地址池仅用于隔离实验网，避免与现有 DHCP 冲突。
TFTP 文件 undionly.kpxe、ipxe-amd64.efi、ipxe-arm64.efi、snponly.efi，来源于 /usr/lib/ipxe/，snponly.efi 当前未被 DHCP 规则引用。

## iPXE 与 Nginx
旧 boot.ipxe 直接访问 /live/${buildarch}/，i386 -> x86_64 链接为旧 BIOS iPXE 兼容。新 boot.ipxe 应与 boot-managed.ipxe 一致（examples/boot-managed.ipxe），通过 :8088/boot/amd64 或 /boot/arm64 返回当前启用版本动态脚本。i386 iPXE 默认引导 64 位内核，客户端 CPU 必须支持。Nginx 使用已有静态根 /var/www/html；实际 server block 以 nginx -T 为准。
版本路径 /var/www/html/live/{x86_64,arm64}/versions/<version>/，含 vmlinuz、initrd.img、filesystem.squashfs、SHA256SUMS，新版本另有 packages.json。内核参数 boot=live components ip=dhcp fetch=http://192.168.254.10/live/.../filesystem.squashfs。TFTP 不传大镜像，HTTP 传送。

## Debian Live
live-build、debootstrap，目标架构独立，跨架构 ARM64 配置 qemu-aarch64-static/binfmt（尚未实机验证）。默认包清单见 base-packages.txt，本地 DEB 包在 packages/{amd64,arm64}/，构建时验证 ELF。传统 StorCLI MR7.38 与 StorCLI2 MR8.18 均默认安装；x86 传统包虽标 Architecture: all，ELF 是 x86-64。Live OS 中 user/root 账号按实验室配置，固定密码仅限隔离网；Agent 注册令牌和 SSH 公钥内嵌到镜像。Python Agent systemd 服务每 3 秒签到，12 秒离线阈值（旧 Agent 24 秒）；硬件采集约 5 分钟。管理端通过 SQLite 管理镜像/任务/设备。SSH TCP22 管理端使用密钥转发。
构建/发布前校验软件包和账号、镜像版本；原有已下发版本不被覆盖。

## 实机核对
```bash
ip -br addr
sudo cat /etc/dnsmasq.d/pxe.conf
sudo dnsmasq --test
sudo ls -l /srv/tftp
sudo nginx -T
cat /var/www/html/boot.ipxe
curl -fsS http://192.168.254.10:8088/boot/amd64
curl -fsS http://192.168.254.10:8088/boot/arm64
sudo systemctl status dnsmasq nginx pxe-console --no-pager
sudo ss -lntup
sudo ls -l /var/www/html/live/{x86_64,arm64}/versions/
sudo cat /etc/pxe-console/settings
sudo cat /etc/pxe-console/admin.token
```
在 Client 执行 cat /proc/cmdline、cat /etc/pxe-image-version、systemctl status pxe-agent、uname -m、python3 --version、storcli64 -v、storcli2 -v；实际 RAID 查询 storcli64 /call show all。
管理服务启动 sudo systemctl start pxe-console；日志 sudo journalctl -u pxe-console -n 100 --no-pager。
管理端 HTTP 明文、共享 Agent token、root 后端及固定实验密码，不得暴露到不可信网络。不要把 token、私钥、SQLite 运行数据、真实配置中的凭据提交 Git。

## Git 工作流
Git 历史由历史交付 ZIP 的源码快照复原（并非当时开发过程的逐次提交），main 保存最新源码和文档；标签 v0.1、v0.2、v0.3、v0.3.1、v0.3.2 对应历史发行源码。厂商原始 DEB 与通知文件属于独立构建输入，未纳入 Git。当前源码需配套 v0.3.2 ZIP 的 packages/，在 Git clone 后从既有安装目录复制：
```bash
cd ~/pxe-fleet
sudo cp -a /opt/pxe-console/packages .
sudo chown -R "$(id -u):$(id -g)" packages
```
尚未安装时可从原发行 ZIP 提取 packages/，例如在 /tmp 独立目录中 unzip 后复制 pxe-console/packages 至源码根。
运行 python3 test_manifest.py、python3 test_api.py、node test_hardware.js（Node 仅测试需要）。
修改后 git diff、git add 指定文件、git commit；发布时创建新标签（不要移动旧标签），sudo bash upgrade.sh 后浏览器 Ctrl+F5。旧镜像不受升级影响。建议先运行测试，备份部署现有程序及数据库，再升级。git checkout 旧标签只切换源码，不自动回滚数据库或运行镜像。
Git bundle 可离线 clone，后续可以自行添加私有远端。禁止公开上传专有厂商安装包和真实凭据；本次未设置远端。

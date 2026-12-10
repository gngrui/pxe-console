# PXE Fleet 管理控制台 0.2

面向隔离的硬件实验网。Python 3 标准库 + SQLite + 原生 HTML/CSS/JS；管理端需要 root（运行 live-build），无 Node/npm 或 Python pip 运行依赖。现有 DHCP/TFTP/Nginx 不需重建。

## 部署（Debian Trixie）

将压缩包解压至 PXE 服务器，进入目录：

```bash
sudo ./install.sh 192.168.254.10
```

浏览器打开 http://192.168.254.10:8088/，输入安装时生成的访问令牌（也可 sudo cat /etc/pxe-console/admin.token）。请务必从实验网访问。安装依赖时需要 Debian 软件源可用；管理端端口为 8088。

1. 镜像管理 → 构建版本 → amd64 → 例如 lab-001。等待 ready（可查看日志）。
2. 设为下发版本。arm64 有独立版本和默认路由；先在当前设备上验证 amd64。
3. 安装只生成 /var/www/html/boot-managed.ipxe，不改现有 boot.ipxe。做好备份、确认镜像之后，手工切换：
```bash
sudo cp -a /var/www/html/boot.ipxe /var/www/html/boot.ipxe.backup
sudo cp /var/www/html/boot-managed.ipxe /var/www/html/boot.ipxe
```
如原文件不存在，跳过备份行。回滚则复制 .backup 回原路径。dnsmasq 继续传递现有 http://192.168.254.10/boot.ipxe，无需重启。客户端重新网络启动后，Agent 自动注册。默认不强行重启运行中的机器。
4. 若希望导入旧镜像，将 vmlinuz、initrd.img、filesystem.squashfs 放入版本目录再点击导入；旧镜像未集成 Agent，不会自动注册，也没有本项目 SSH 公钥。建议重新构建。
5. 网页设备管理 → 选择设备 → 下发功能；在脚本库和功能编排先创建功能。

## 设计

- Nginx 80：静态 iPXE 引导文件、版本化镜像。8088：控制台 API，Agent 主动签到、动态引导脚本。
- 镜像目录 /var/www/html/live/{x86_64,arm64}/versions/<version>。发布通过同文件系统目录 rename，构建不覆盖旧版本，生成 SHA256SUMS。SQLite 分架构保存当前下发版本。构建目录 /root/live/managed，日志和数据库 /var/lib/pxe-console。构建目录会积累，占用较多磁盘，管理员需在确认无挂载且构建结束后清理。
- 设备以来源 IP + 整机 DMI SN 的 SHA256 识别，同 SN 不同 IP 留独立记录。无有效 SN 时退化 UUID / boot ID。重启识别 boot ID，在线依据最近签到（90 秒）。Agent 每 8 秒签到、约每 5 分钟采集；初次采集完成才注册。单机顺序执行，脚本成功才继续，失败即停止。任务下发时固化脚本内容快照，修改脚本不影响既有任务。
- SQLite 表：images、routes、devices、scripts、workflows、jobs。
- 硬盘：lsblk JSON（设备路径、SN、型号、固件、容量、HCTL、WWN、接口、旋转属性）、smartctl -x -j、nvme list；网卡：MAC、速率、ethtool 驱动/固件；内存：dmidecode type 17 含插槽、容量、SN、料号；CPU、PCI、DMI、BMC；BIOS 参数：Linux firmware-attributes 中可读的 current_value；RAID：检测已安装的 storcli/perccli/ssacli/arcconf，并采集物理盘、逻辑盘和控制器（具体支持依赖厂商工具）。
- 厂商 RAID CLI 不在默认 Debian 包中，需自行取得合法的 amd64/arm64 包，修改 build-image.sh 在 live-build 的 config/packages.chroot 放入对应 deb，或在构建内添加厂商软件源。硬件 RAID 下 lsblk 通常只呈现逻辑盘，不能把逻辑盘 SN 当物理盘 SN。BIOS 完整参数/网卡 SN 依硬件、驱动及厂商接口而异；无法读取的字段不伪造。
- SSH：生成管理服务器独立密钥，镜像注入公钥，v0.2 同时启用实验室密码登录；每次启动生成独立 SSH host key，Agent 上报其公钥，管理 server 校验该公钥后建立 PTY。网页提供文本命令输入、实时输出、Ctrl+C；不实现全屏 vim/top 的终端仿真。
- 本版本只面向可信隔离实验网：HTTP 明文，镜像内嵌共享 Agent token（能访问 squashfs 的人可以提取），管理端为单管理员并可执行任意 root 命令。不得暴露公网或不可信网络，使用防火墙限制 8088；生产化应拆分 root 构建服务与 web 用户，HTTPS、每设备凭据、RBAC、审计和任务恢复。
- 没有取消/自动重试已运行任务；重启管理服务标记中断；网络故障后可能出现实际命令已经成功但结果未保存的情况，请人工核实，避免自动重跑危险命令。
- 未验证真实 live-build、ARM64、iPXE/UEFI、物理 RAID 工具及真实 SSH。x86→arm64 使用用户原脚本 QEMU 参数，需在实体构建机验证 binfmt 注册及 arm64 镜像支持情况。旧 BIOS i386 iPXE 默认分配 amd64 内核，要求目标 CPU 为 64 位。

## 测试

```bash
python3 test_api.py
```

本地已验证 API 未授权拒绝、模拟注册去重、脚本与功能编排、任务下发和结果、镜像导入及独立架构切换。可运行 PXE_DEMO=1 PXE_DATA=/tmp/pxe-demo python3 server.py，浏览器访问 127.0.0.1:8088，令牌 demo；演示模式禁用真实构建及 SSH。此模式不是带预置设备的演示，需模拟 Agent 注册。

## v0.2 升级

已部署 v0.1 的服务器，解压新版后执行 `sudo ./upgrade.sh`，不要重新安装。
升级保存程序和 SQLite 备份到 /root/pxe-console-backup-*，保留配置、密钥、现有镜像、boot.ipxe 与数据库记录。运行中任务/构建应先全部完成。
浏览器 Ctrl+F5 刷新。硬件详情和导出可直接用于旧 Agent 上报的数据。

- 明确区分管理端版本和镜像版本。为修复登录，请在升级后新构建一个镜像版本（例如 v0.2），切换为下发版本并重新 PXE 启动。已构建 v0.1 不会被修改。
- 按用户提供的实验室脚本预创建 user（密码 live，sudo 组）和 root（密码 live123），开启 SSH 密码登录，仍保留管理端公钥。仅限隔离测试网，固定密码不得用于生产。
- 磁盘只呈现 TYPE=disk，内存按已安装 DIMM，网卡和固件通过现有原始记录解析，RAID JSON 展平，JSON 导出保留完整原始数据，CSV 导出适合 Excel。
- 镜像删除移除版本化发布目录及记录，不删除构建工作目录或日志；当前下发、构建中或有在线设备报告正在使用的版本不允许删除。停用后该架构无默认启动镜像。离线设备或尚未注册的启动中客户端无法自动判定，删除前应确认。
- 新镜像发布前验证最终 squashfs 的账号密码哈希、SSH 密码配置及版本标记。真实启动和登录仍需在你的 PXE 环境验证。

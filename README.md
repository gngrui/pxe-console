# PXE Fleet 0.19.6 · 分机型硬件巡检与 BIOS 基线（可控 R6240H0 / 曙光 H620-G30）

后端与 Agent 引入按机型隔离的硬件参数采集架构（`agent/profiles.py`），当前仅针对 **中科可控 R6240H0** 与 **曙光 H620-G30** 启用深度硬件与 `SCELNX_64` BIOS 参数抓取，其他机型仅保留基础 PXE 签到登记（后续按独立机型逐个扩展）。

- **巡检报告界面与同款离线 HTML**：硬件详情重构为单页吸顶导航巡检视图，按「系统概览、每路处理器与缓存、内存明细、RAID 三级拓扑（控制器 / 逻辑卷内联物理盘与 OS 盘符 / 物理盘健康）、物理网卡与光模块、带内 IPMI 免密抓取的带外管理口与 BMC 用户、BIOS 设置」聚合展示，支持单机导出同款独立 HTML 或多机导出按序列号命名的 HTML ZIP。
- **SCELNX_64 深度解析与机型词典**：提取 `Setup Question`、`BIOS Default`、`Options`、`Help String`、`Map String`、`Token`，置顶海光/AMI 核心参数并附中文释义，支持搜索、分类过滤、「仅看非出厂默认」及 UEFI 启动序列拆分。
- **BIOS 黄金基线与多机对比**：支持将已扫描的 R6240H0 或 H620-G30 保存为对应机型的默认/备选 BIOS 基线，单机巡检自动高亮偏离项，设备列表可勾选多台执行固件与 BIOS 差异矩阵对比并导出 CSV。

# PXE Fleet 0.19.5 · 双栏配置编辑器

在内核编译页选择基准后可展开 CodeMirror 编辑配置。Ctrl+F 查找替换，Ctrl+G 跳行。只升级编辑器无需重新编译。

# PXE Fleet 0.19.3 · 自定义内核与启动驱动

等待队列清空后在管理机运行 `sudo bash upgrade-split.sh`，刷新浏览器。升级保留原镜像和启动分配，取消冻结与派生操作。

1. 在 amd64 内核编译页选择源码快照和基准配置。默认启用网迅 ngbe、txgbe 和 Mellanox mlx4、mlx5 以太网，保留已有内建选项。灵达仅在选定源码的 SCSI Makefile 可识别 ps3stor 构建选项时自动启用，包内不含厂商驱动源码。
2. 可编辑完整 .config，恢复基准也会撤销自动预设。提交前检查差异，提交后从编译记录查看基准、提交和最终配置。使用增量编译即可。没有编译的驱动须先重新编译。
3. 从成功记录进入构建镜像，使用新版本号。默认提前加载列出的模块，取消勾选仍包含在 initramfs 中，允许按需加载。内建项随内核生效。直接选择 Debian 内核不应用自定义配置。
4. 查看构建日志和镜像驱动检查结果。先分配给测试机，启动后用 `lspci -nnk` 核实设备绑定，确认后再更换默认镜像。

## 0.19.2 · 精简升级

从 v0.19.1 分支维护，保留原内核构建逻辑和 0.19.0 Agent。等待编译及任务结束，运行 `sudo bash upgrade-split.sh`。如从 0.20.x 切回，本次保留已有数据库和镜像，停用硬件与兼容性栏目。新构建不再自动加入 0.20.3 启动诊断。旧诊断镜像的专用上报接口不在此分支。

- 硬件详情 → RAID。按工具、控制器和机箱槽位合并 StorCLI / PERCCLI JSON。支持常见英文 SSA CLI 和 ARCCONF 文本。旧 Agent 上报被截断时可能无法显示。物理盘由控制器管理，不按 /dev/sdX 猜测槽位。
- PCIe / 驱动。显示物理槽位、lspci 设备名、绑定状态，给少量已知 ID 提示候选模块，不自动装载。
- 镜像管理 → 软件包 / 驱动。检查常见模块所在位置和镜像实际安装的工具。模块存在不能证明已绑定，也无法仅凭包名确认硬件。
- 升级包不含大型厂商 DEB。使用已解压的旧完整包，Windows PowerShell 在新版 pxe-console 文件夹执行：
  `.\Upload-PXE-Tools.cmd "D:\PXE-Fleet-v0.19.1\pxe-console\packages" geng@192.168.253.10 amd64`
  只上传指定架构。需要系统自带的 tar、PowerShell、SSH 和 SCP。虚拟机须先升级到本版。工具会校验传输哈希和 DEB 架构，保留同名已装包，导入 /opt/pxe-console/packages/<arch>/，不执行 DEB。仅使用可信软件包。若需更换同名包请在软件包管理中处理。新增工具后重新构建 Live 镜像才对 Client 生效。

## 历史版本 0.19.0

## 本地 DEB 与硬件采集

在现有三网卡管理机上，等待构建和任务队列清空，在解压后的 pxe-console 目录执行 `sudo bash upgrade-split.sh`。已有 0.18.x 分离配置时会直接调用离线升级脚本。安装将检查 packages/SHA256SUMS，保留管理机同名 DEB。如存在旧版或上传的同名包，先在软件包管理中核对版本并处理重复项。

在「软件包管理」检查本地 DEB。完整构建新镜像，确认选中适用的工具。将镜像分发给测试机后重新 PXE 启动。只有替换内核的增量构建不会更新 Agent 或工具。先在一台服务器查看硬件详情中的 Agent 版本和以下页面。

| 本地包 | 架构 | 采集与查看位置 |
|---|---|---|
| pxe-scelnx | amd64 | Agent 首次完整扫描运行 SCELNX_64 /o /s，解析过滤后的 Setup 选项并在进程中缓存，查看 BIOS / BMC。包版本 1.0 是本地封装版本。 |
| pxe-wxtool | amd64、arm64 | 网迅 8088 网络类 PCI 物理功能，wxtool --show -s BDF -i，查看网卡页的参数、输出和状态。 |
| mft | amd64、arm64 SBSA | Mellanox 15b3 网络类 PCI 物理功能，flint -d BDF query 和 mlxlink -d BDF --show_module，查看网卡页的固件、PSID、链路及模块信息。 |

网卡按 PCI 功能采集，跳过识别到的 VF。PCI 功能与实际物理端口不一定一一对应。单项最多 12 秒，网卡总预算 60 秒，最多 64 条查询。工具缺失、驱动限制、无光模块或平台不兼容时，保留可用数据和诊断。未安装或未检测到厂商网卡时仍保留原 ethtool 采集。网卡信息随完整扫描更新，SCELNX 可通过文件库原有手动操作覆盖缓存。BIOS 导出最多 45 秒，临时文件在解析后删除。没有添加厂商内核模块，不执行固件写入、配置修改、端口重置或 mst start。工具自身具有写入功能，镜像仅供可信实验网使用。

NVIDIA MFT 4.38.0-134 由 NVIDIA DOCA Debian 13 仓库下载，架构目录 x86_64、arm64-sbsa，原包 SHA256 已与 Packages 索引核对。详见 https://linux.mellanox.com/public/repo/doca/latest/debian13/ 。遵守厂商许可，附件和二进制仅随本次私有 ZIP 提供，Git 不跟踪 packages/。如需从源码重新准备这三种工具，在源码根目录运行 `python3 package-collectors.py /path/SCELNX_64 /path/wxtool-4.0.0.zip`。若上游 latest 已切换，可提供第三个目录参数，内含已固定版本的 x86_64.deb 和 arm64-sbsa.deb。StorCLI 沿用既有本地包。


## 0.18.1 三网卡部署（从 0.17.5 或 0.18.0 升级）

Windows 通过 VMnet1 连接 ens38（192.168.253.10/24），桥接网卡 ens37 保留 192.168.254.10/24，ens33 使用 NAT。从 Host-only SSH 会话进入解压后的 pxe-console 目录，等待队列清空，执行以下命令。

```bash
sudo bash upgrade-split.sh
```

脚本调用 upgrade-offline.sh，无需再单独运行。配置文件为 /etc/systemd/system/pxe-console.service.d/18-management.conf。8088 管理入口使用 http://192.168.253.10:8088 ，分离模式忽略旧 PXE_MANAGER_IP 和 management-ips。任何可达管理地址的主机均可操作管理 API、终端和磁盘功能。单地址兼容模式仍保留原来源限制。部署入口保留 /boot/ 和 /agent/，继续使用原证书。部署入口无法访问 Web 管理。仅限隔离实验网。脚本不修改系统 SSH、Nginx、dnsmasq 或网卡配置。管理入口仍使用 HTTP，不能将 VMnet1 接到不可信网络。

如需恢复原监听模式，移除上述新增的 18-management.conf 后执行 sudo systemctl daemon-reload 和 sudo systemctl restart pxe-console。原部署地址会重新开放管理功能。单独运行 upgrade-offline.sh 会保留原监听模式。

## 0.17.5 本地终端与文件移动

首次展开终端默认进入管理机 geng 的 main 会话。未配置 management-ips 时，能访问配置地址的用户可直接打开本地终端，仅限隔离网络。已配置清单时继续限制来源。磁盘操作权限不变。

点击「移动」，输入已有目录、相对文件库根目录的新路径、..（上级）或 /（根目录）。将 tools/stream-bench/stream-bench 移至 tools 或 .. 时自动合并一层。若外层已有同名条目，保留原状并提示冲突。

## 0.17.4 文件库

文件或目录行点击「压缩」，输入 .zip 或 .tar.gz 文件名。压缩包点击「解压」，输入同级新目录名，保留包内路径。支持 ZIP、TAR、TAR.GZ、TGZ、TAR.XZ 和 TAR.BZ2。源文件保留。

目录行点击「发送文件夹」，输入包含目录名的 Client 绝对路径，例如 /root/tools。选择在线设备后发送，也可存为编排脚本。每台 Client 执行时获取当时的目录内容，经 HTTPS 下载和 SHA256 校验后解包。请避免传输中修改源目录。目标必须不存在。管理端需预留临时压缩包空间，Client 需要压缩包、展开内容及 64 MiB 余量。无需重建镜像。

解包最多 10 万条目，保留空目录和文件可执行标志，文件权限设为 0600 或 0700。隐藏条目、链接、特殊文件和加密包不支持。不会自动运行脚本。

## 0.17.3

升级前清空任务队列，确认不同机器整机 SN 不重复。首次启动按 SN 合并旧设备，采用最近签到信息并迁移任务引用。旧 UUID 占位记录保留供查阅。Agent 仍用 0.17.2。

文件库 → 我的脚本新增 stream_bench.sh（单文件，超时 3600 秒）。默认结果在 Client 的 /root/results/ 下。原始说明见 stream-bench/README.md。仅首次导入，不自动执行。

仅限隔离实验网络。能访问控制台的设备可直接管理镜像、发起 SSH 和下发 root 任务。请勿将 8088 暴露到办公网或公共网络。旧管理令牌仍兼容命令行 API，Agent 认证独立保留。

## 从 0.11.x、0.12.x、0.16.x 或 0.17.x 升级

等待任务队列清空。使用 geng 上传 ZIP，再以普通用户解压并通过绝对路径运行。脚本会备份程序和数据库，重启服务将断开网页终端。

```powershell
scp "C:\Users\gengrui\Downloads\PXE-Fleet-v0.19.0.zip" geng@192.168.254.10:/home/geng/
```

```bash
unzip -o /home/geng/PXE-Fleet-v0.19.0.zip -d /home/geng/PXE-Fleet-v0.19.0
sudo bash /home/geng/PXE-Fleet-v0.19.0/pxe-console/upgrade-offline.sh
```

按 Ctrl+F5 直接进入管理端。旧 Agent 下次签到会收到关闭 Redfish 的策略，已启动的旧扫描可能仍会完成。已有 BMC 配置保留，旧脚本不自动下发。新版镜像不启动内部管理网卡服务。IPMI 保留 mc info、fru print、lan print 和 sensor list。

## v0.17.2 现场验证指南

构建窗口已移除预设管理，保留历史数据库记录。磁盘克隆、网络测试、存储测试、内存测试、CPU 测试、性能分析可多选。手动输入和默认选择独立保留，增量构建仍继承基础镜像。新上传的本地 DEB 要求直接包含可识别的 amd64 或 arm64 ELF，按包声明及实际载荷交叉校验。脚本、无 ELF 或架构不明的包请放入文件库。校验不涵盖嵌套压缩包或安装时下载的内容。

升级首次启动会初始化 tools/STREAM 和 tools/BIOS，已有 /etc/pxe-console/SCELNX_64 普通文件将复制到文件库，不覆盖同名文件。不会改写旧镜像。

先用两台可丢弃的虚拟机做一次完整演练。当前版本的 NFS 挂载、真实 Clonezilla 镜像和还原后的启动尚未实机验证。不要用唯一副本测试。升级不创建共享，不会抓取或写入磁盘。

### 1. 管理来源与终端

在 Windows 用 geng 直接 SSH 登录虚拟机，在执行 sudo 前运行以下命令。第一条将当前 SSH 客户端地址追加到 Web 管理清单，立即生效。只在 SSH 和浏览器使用相同来源地址时这样操作。

```bash
if [ -n "$SSH_CONNECTION" ]; then echo "${SSH_CONNECTION%% *}" | sudo tee -a /etc/pxe-console/management-ips; fi
sudo apt-get install -y tmux
```

使用 http://192.168.254.10:8088 ，按 Ctrl+F5。地址清单存在时，免口令 Web API 限制为清单内的 IP，旧管理令牌和 Agent 认证独立。IP 限制不能加密流量，也不能识别具体用户。只在隔离网络启用。不要把整个 PXE 网段加入管理清单。更换笔记本 IP 后通过 SSH 修改清单。

推荐从 PowerShell 建立加密通道，保持窗口打开并访问 http://127.0.0.1:8088 。此方式无需为本地终端及磁盘操作添加来源地址。

```powershell
ssh -N -L 127.0.0.1:8088:192.168.254.10:8088 geng@192.168.254.10
```

首次展开面板打开 geng 的 main 会话。双击标签改名。tmux 为可选依赖，安装后可通过「＋ 本地」输入原会话名恢复，标签显示名不改变会话名。关闭标签仅断开 tmux，退出 shell 请执行 exit。未装 tmux 时刷新会丢失本地会话。自定义 SSH 从 geng 环境发起，按提示核对主机指纹。已注册设备沿用原来的独立 SSH 会话。

### 2. 文件库

真实目录 /var/lib/pxe-console/repository 在首次访问时创建。通过 SCP 上传至 /home/geng 后，可 sudo cp 文件至 repository/tools/，再点刷新。脚本仍在 SQLite，原 ID 和编排引用保持不变。「我的脚本 → 存为文件」与「转为脚本」产生独立副本，后续修改不会联动。

浏览器分块上传支持同浏览器重新选择同一文件继续。未完成分块暂存在 /var/lib/pxe-console/upload-staging 。文件分发和回收选择在线设备及 Client 绝对路径，发送支持单文件或整目录，回收支持单文件，可多台。回收路径为 results/序列号/随机批次/文件名，缺少 DMI 序列号时用 client。文件传输使用 Agent HTTPS 与 SHA256，拒绝覆盖，收到的文件默认不执行。点击另存为编排脚本即可加入功能编排。引用按路径解析，移动文件后需修改步骤。单次传输超时 1 小时。浏览器下载会占用浏览器内存，大文件建议通过 SSH 复制。

### 3. 启用磁盘克隆

以下操作会启用 NFS 服务，仅在隔离测试网络执行。示例网段按现场修改，建议优先限为单台测试机的 /32。NFS 数据不使用 Agent TLS，需限制服务网卡与防火墙。只向测试机开放 NFSv4 TCP 2049，检查已有 NFS 导出及其他 RPC 服务。脚本会写入 /etc/exports.d/pxe-fleet.exports，重载共享。incoming 允许指定网段写入，vault 只读。

```bash
cd /home/geng/PXE-Fleet-v0.19.0/pxe-console
sudo apt-get update
sudo apt-get install -y nfs-kernel-server
sudo bash setup-imaging.sh 192.168.254.0/24
```

1. 镜像管理 → 启动镜像 → 构建版本 → 完整构建 → 勾选「磁盘克隆工具」。使用默认 Debian 内核或确保自定义内核包含 NFSv4 客户端。旧镜像增量构建不会替换 Agent。分发后等待完整扫描，确认磁盘镜像页显示工具就绪。
2. 启动 Live OS 前正常关闭源系统。抓取限一台、一块未占用的整盘，源设备必须具有唯一 WWN 或 SN。硬件 RAID 只处理 OS 可见逻辑盘，不重建 RAID，不支持正在使用的 LVM、软件阵列、共享存储及多盘系统。抓取前保守要求可用空间至少为源盘容量两倍加 1 GiB。
3. 镜像管理 → 磁盘镜像 → 抓取整盘 → 执行记录。成功后点校验入库。外部镜像请将完整的可信原生目录放到 /var/lib/pxe-console/disk-images/incoming/ 下一级。名称只用英文数字、点、横线和下划线。当前只识别单盘 disk、parts、设备名-pt.parted（扇区数和逻辑扇区大小）以及 .aa 分卷。外部镜像需手动指定架构和启动模式。不要导入不可信或还在写入的目录。
4. 校验入库复制到 vault 并建立 SHA256 清单。保留 incoming 原件，导出在同级 export 下另建原生目录。校验只证明文件一致，不能证明系统能启动。注意三个目录的额外空间。任务期间不要重启服务。管理端不会自动清理原件或失败目录。
5. 先在一台空白虚拟机还原。还原覆盖整盘所有数据。核对整机 SN、磁盘 WWN/SN 及容量后输入 RESTORE 加空格和镜像名。目标不得小于源盘，逻辑扇区、架构、UEFI/BIOS 模式必须一致。异机型需人工检查存储驱动、引导、授权、网络配置及机器标识。确认任务成功后手动从本地盘启动验证。默认保留原分区大小。
6. 单机验证后再多选设备。批次最多 32 台，每台一盘，并发默认 1，上限 4。入队前整批检查，运行期独立执行，已写入的磁盘无法回滚。还原前校验全量文件、重新定位目标盘。断电或中途失败可能留下不可启动的系统，需重新检查后再还原。服务重启会中断队列记录，不能用作停止已经执行的磁盘操作。重试前确认 Client 进程已退出。

## Client 与本地 BIOS

完整构建新镜像并重新 PXE 启动以更新 Agent。旧基础镜像增量构建只替换内核。服务启动不再依赖 network-online.target 或 SSH 就绪，登记成功后才启动完整采集，网络未通每秒重试。实际时延还取决于 DHCP、TLS 和启动顺序。

保留 efibootmgr 和 Linux Firmware Attributes。除内置采集外，还可手动采集。把可信且适配目标主板的 SCELNX 单文件 ELF 上传到文件库 tools/BIOS，文件名以 SCELNX 或 AMISCE 开头。点击「采集 BIOS」选择一台 v0.17.2 或 v0.19.0 在线设备。Agent 核验架构及 SHA256 后临时执行 /o /s 导出，清理临时文件并触发完整扫描。到执行记录查看结果，待扫描完成后刷新硬件详情。仅保留过滤后的选项，重启后需重新采集。未提供专用驱动。


## STREAM 5.10 内存带宽

STREAM 不再随镜像安装。文件库 tools/STREAM 中的 stream.sh 是独立脚本，包含原版源码。目标机需要 gcc libc6-dev libgomp1。将脚本发送至 /root/stream.sh 或转为脚本使用。


在终端运行 bash /root/stream.sh 0 256 10，参数为线程数（0 为全部）、单数组 MiB、轮数。每次测试本机临时编译，结束删除。执行前检查三个数组总量小于可用内存一半。请按末级缓存总量、NUMA、物理核与 SMT 配置选择参数，避免并行负载。对比结果请记录线程、编译器、数组容量和绑定策略。

## 内核管理 → 暂存区

在分支上修改文件，点击「暂存文件」写入服务器工作区及 Git 索引。可逐个暂存多个文件。打开「暂存区」查看差异，输入说明后一次提交。暂存后继续编辑的内容不会自动加入，需再次暂存。取消暂存保留磁盘内容，未再次暂存的浏览器修改刷新后会丢失。

暂存区由管理端用户共享。工作区或索引存在修改时请使用暂存区提交，再切换分支。编译只使用已提交版本。工作区干净时仍可按原方式直接提交。

## 内核管理 → Git 树

- 单击选中提交，右侧仍是工作区。双击看作者、父提交、改动文件和关联内核。选中后可直接编译，构建任务固定完整提交 ID。
- 「切换到提交」使用 git switch --detach，保留所有原分支。要继续修改可以从该点新建分支，或在首次提交时按提示创建。要回到原分支，从左上角选择 main 或之前的分支。
- 「取出当前文件」只把所选提交中的文件内容放入已打开的编辑器。关闭并放弃可撤销，提交后才生成新哈希。旧的恢复记录保留。
- 「更多操作」可标记比较起点、切换选中行与起点比较，也可以管理标签、重命名分支、删除已合并的分支、合并、拣选或反向提交。合并冲突自动中止。合并提交的详情按第一父提交比较。
- 管理端共用一个工作区。未暂存的浏览器编辑仅保存在当前页面，切换前请处理。仅提供本地 Git 常用操作。远程同步、变基、冲突手动解决等请在没有后台任务且服务已停止时通过服务器 Git CLI 操作。保留 baseline 标签及历史构建依赖的提交。


## v0.9 硬件采集与验收

1. 在镜像管理中新建一次完整构建，选择 Debian 默认内核即可，无需重新编译。保留适配目标架构的 StorCLI、smartmontools、dmidecode、ipmitool、ethtool、nvme-cli 等工具。发布并让测试机重新 PXE 启动。旧镜像仍可用，基于旧镜像增量构建会沿用旧 Agent。
2. 设备管理查看扫描状态。Agent 启动即登记，每 3 秒心跳，完整采集结束约 5 分钟后再次扫描。时间以服务端收到新快照为准，断网延迟会影响它，心跳不会刷新这个时间。勾选在线新 Agent 设备可手动扫描，单次最多 100 台。详情中刷新查看新快照。
3. 核对 RAID 页的控制器、槽位、磁盘组、虚拟盘和 Linux 设备。检查映射依据，未匹配时请核对厂商原始输出及 lsblk 的 WWN。不同固件和命令版本可能缺字段，采集诊断中可查看工具异常。受命令超时与上报大小限制，原始输出可能截断或省略。
4. 勾选多台设备，按类别或全部导出 Excel、CSV、离线 HTML、JSON，或下载原始采集 ZIP。离线设备使用最近上报的数据。报告可能包含序列号和 BMC 网络信息，请限制访问。
5. 用模拟数据运行 test_v09.py 验证接口、浏览器与导出，需要 Python Playwright、Chromium 和 openpyxl。厂商实机仍需单独验收。浏览器压缩使用本地 fflate，许可见 static/LICENSE-fflate。

## 使用与验证

- 派生关系仅对存在子节点的版本显示箭头。历史镜像没有来源记录时独立显示，定时刷新保留折叠状态。
- 存储统计与工作目录统一留白。清理仍为逐目录手动确认。
- 资源管理器按功能分组。支持筛选、折叠、拖动右下角调宽，分组与宽度偏好保存在浏览器。
- 在内核管理同时打开多个文件，切换标签保留编辑、选区、滚动和撤销历史。圆点代表尚未提交。关闭标签、退出和刷新时注意未提交内容，草稿不会跨刷新保存。
- Ctrl+S 提交当前文件，Ctrl+Shift+S 选择多个文件合并为一个 Git 快照。提交后可打开编译窗口，仍需确认编译配置。每批最多 64 个文件，每个文件 2 MiB，整个请求上限 16 MiB。Git HEAD 变化会拒绝过期提交。
- Ctrl+P 查文件、Ctrl+Shift+F 搜索已提交源码，输入后回车。Ctrl+F / Ctrl+H 打开查找替换面板，Ctrl+G 跳行。符号列表使用当前文件的 C/C++ 语法树，复杂预处理宏可能无法识别。最近与收藏按浏览器保存文件路径。
- 比较支持统一或左右并排、全部文件或当前文件。最多展示 2 MiB。操作前请先处理未提交修改。
- 其余镜像和分发功能见 [v0.7 验证指南](docs/v0.7.md)。以下为历史版本说明，升级请以上述 v0.8 命令为准。

面向隔离的硬件实验网。Python 3 + python3-websockets + SQLite + 原生 HTML/CSS/JS；管理端需要 root（运行 live-build），无 Node/npm 或 Python pip 运行依赖。现有 DHCP/TFTP/Nginx 不需重建。

## v0.6 · 内核管理与软件包管理

升级前先确认使用标准安装目录，退出正在执行的 SSH 任务，等待所有镜像构建完成。如果手工修改了 build-image.sh 等程序文件，另外保存这些变动。解压至独立目录，执行以下操作。

```bash
cd ~/PXE-Fleet-v0.6/pxe-console
sudo bash upgrade.sh
sudo systemctl is-active pxe-console
```

升级会通过 APT 补齐编译依赖并创建 pxe-builder 账号。保留数据库、令牌、静态引导及已发布镜像。浏览器按 Ctrl+F5。现有客户端无需更新。

### v0.6 首次编译与回退

使用 Debian 13 amd64 虚拟机和 systemd。4 核、8 GB 内存建议用默认 3 线程，编译服务内存上限 6 GB。40 GB 磁盘需先用 `df -h /var /root` 核对余量，建议至少留出 16 GiB，实际用量取决于配置和镜像数量。编译和镜像构建互斥，忙时请稍后提交。只使用可信源码和配置，自编内核未签名。保留一个已验证能启动的旧镜像。

1. 在「内核管理」导入源码。建议先编译未修改的基线，再编辑并保存。每次任务固定 Git 提交，后续编辑不影响该任务。
2. 打开「内核编译」，选择同系列 amd64 配置。可选虚拟机的 /boot/config-* 或上传目标系统的配置。首次完整编译，后续可增量编译。清除缓存后下一次需要重新完整编译。查看日志确认实际 release 和任务状态。
3. 在「镜像管理」新建 amd64 版本，选择成功的自编内核。保留 Debian 默认选项即可沿用原流程。arm64 暂仅支持默认内核。已关联镜像的内核不能直接删除。产物仅供 PXE 打包，请勿安装到管理虚拟机。
4. 构建成功后手动切换当前下发版本。所有通过管理入口引导的同架构机器下次 PXE 启动都会使用它。请在维护窗口操作，先重启一台有远程控制台的机器。客户端执行以下命令。

```bash
uname -r
cat /etc/pxe-kernel-release
cat /etc/pxe-image-version
cat /proc/cmdline
systemctl is-active pxe-agent
```

前两行应相同并带有 -pxe-编号。检查 fetch 路径指向新版本，Agent 应显示 active。若启动失败，在镜像管理中切回旧版本，再通过 BMC 或本地控制台重新 PXE 启动。切换不会重启运行中的机器。

验证范围：test_v06.py 使用小型 C 工程和模拟的服务管理器，test_live.sh 使用合成的启动文件检查版本。它们不能代替完整 Linux 编译、真实 live-build、网卡和 RAID 启动测试。

### 选择源码基线

先在目标 Live 的 SSH 终端查看实际运行版本。在 PXE 虚拟机上执行这些查询只会显示虚拟机内核。

```bash
uname -r
dpkg-query -W -f='${Package} ${Version} ${source:Package} ${source:Version}\n' "linux-image-$(uname -r)"
```

在 PXE 虚拟机执行 `sudo apt-get update`。打开「内核管理」→「查询可用版本」，核对 Debian 候选版本后选择「下载并创建基线」。该操作只下载源码 DEB，提取源码，不会安装或切换虚拟机内核。候选版本来自虚拟机的 APT 索引，同一 6.12 系列的补丁版本仍可能不同。签名内核可能显示签名包装包，核对实际编译源版本后再选择。

离线时可先将可信 Debian 的 linux-source-*.tar.xz 放在 /usr/src，文件名应与解压后顶层目录同名（不含 .tar.xz）。例如安装 linux-source-6.12 后选择该归档并导入。工作区只允许首次初始化，导入前建议至少预留 4 GiB，不含 Live 构建用量。Git 工作区在 /var/lib/pxe-console/kernel。Git 基线标签为 baseline，基线提交记录归档的 SHA256。需要换基线时，先停管理服务，在别处完整备份并移走工作区，再启动服务。不要在后台导入或编辑期间操作仓库。

- 文件搜索可输入 sd.c，代码搜索可输入 sd_probe。最多列出 100 个匹配。支持树形目录浏览、行号、查找、跳行、Ctrl+S 保存。只编辑已有普通 UTF-8 文本文件，单文件至多 2 MiB。跳过符号链接和 Git 内部目录。
- 保存时创建 Git 提交。切换应用内部页面保留编辑器，刷新网页或退出前务必保存。多人操作发生冲突时，先复制自己的内容再打开最新文件。
- 「仅改动」以原始基线为准。Git 树默认加载 150 条，可追加至 5000 条。
- 编辑器 JavaScript 已本地打包，不依赖 CDN。重建时进入 editor 运行 npm ci 和 npm run build，第三方许可在 static/LICENSE-editor。

### 按架构维护构建清单

1. 在「软件包管理」选择 amd64 或 arm64。添加 APT 包名，例如 fio htop sysstat。仅保存名称，最终可用性和依赖由构建时的目标源决定。
2. 上传可信本地 DEB（每个不超过 64 MiB），解析包名、版本、架构和依赖。安装脚本有 root 权限。标为 all 的包也按当前目标单独保存；StorCLI 另核对 ELF 架构。更新自传包时先删除旧条目，再上传新版本。预置厂商包受保护。
3. 勾选默认安装。管理 Agent 和常用硬件工具依赖项锁定，新增包初始可选。在「镜像管理 → 构建版本」可单独调整当次选择。不要同时选择同名 APT 和本地包。取消默认安装并不阻止其作为其他包的依赖被安装。
4. 构建前固定本次的 APT 名单和本地 DEB 副本，完成后核对最终 SquashFS。新 packages.json 的 local_inputs 包含本地包版本及输入哈希。旧镜像清单保持原格式。
5. 默认策略在 /var/lib/pxe-console/catalog.json，上传文件在 /var/lib/pxe-console/uploads。请在备份时包含这些路径及 kernel 仓库。回退程序不会自动删除这些数据。Git Bundle 不含厂商包和运行时数据，若仅克隆 Git，请使用相同版本 ZIP 的 packages/。

开发验证可运行 python3 test_v05.py。设置 CHROMIUM 为 Chromium 的绝对路径并安装 Playwright 可附加浏览器测试。测试用小型源码树，模拟 APT 联网操作，真实执行 DEB 解包与 Git 操作。实际发行镜像构建需要独立验证。


## v0.4.1 · 任务输出和设备清理

- 设备管理 → 下发任务。可以直接选单个脚本或选一个功能。默认只保存执行记录。可为每台机器新建只读输出终端，单机也可关联同一设备空闲的 SSH 标签，在右侧查看输出。脚本由 Agent 执行一次，SSH 的当前目录、环境变量、交互输入及 Ctrl+C 不会传给任务。关闭面板、断开 SSH 不取消任务。
- 关联时自动给 Bash 步骤附加临时输出转发器。沿用 v0.4 标准镜像内的 Python 3 和 /etc/pxe-agent.json，无需重建。正常网络下约每秒更新，程序自身缓冲仍可能延迟输出。运行时预览最后 16000 字符，最终按原 Agent 每步保存末尾 60000 字符。刷新整个网页后从执行记录查看结果。输出经过 Agent 通道，仅在可信隔离网使用。
- 执行记录支持删除历史和取消排队，运行中禁止删除。功能删除保留已下发步骤快照。脚本被引用时需先编辑或删除对应功能。
- 设备列表每 2 秒独立刷新心跳，服务端计算签到时间差。3 秒心跳的 Agent 在 6 秒未签到时显示延迟，10 秒离线，旧版分别为 15 和 24 秒。浏览器持续拿不到新状态时显示未知。此处反映 Agent 签到，不测试 ICMP 或 SSH。
- 离线行可手动删除。仍有排队或运行中任务时阻止删除，超出原有 3800 秒超时的运行记录可标记为中断。保留历史记录，客户端再上线时重新注册。删除仅清理数据库，不操作机器。
- 升级自动新增 previews、job_counter 两张表。推荐从 v0.4 升级，步骤与下文相同。

## 升级指南

适用于 v0.3.2、v0.4 和 v0.4.1 标准安装。解压到独立目录，在解压出的 pxe-console 目录运行 `sudo bash upgrade.sh`。提前结束终端并等待编译、任务完成。升级会重启服务，先检查 Debian python3-websockets 依赖，缺少时需要能访问 APT 源。备份程序与数据库至 /root/pxe-console-backup-时间戳。保留 /etc/pxe-console、数据库、厂商包和已发布镜像。若自行改过 /opt/pxe-console 中的程序或构建脚本，请先核对本地修改，程序文件将被替换。

升级后强制刷新页面。已有配置管理公钥且能上报 SSH 主机公钥的 Agent 镜像可直接连接。若客户端来自旧的静态 boot.ipxe，请先核对 /proc/cmdline、pxe-agent 服务及实际镜像版本。无需为本次升级修改 DHCP、TFTP 或当前下发路由。

- 工具栏按当前行打开 SSH，双击设备查看硬件，右键菜单仅操作该行。批量下发前核对弹窗列出的 IP 和序列号。
- 同一设备可多次打开终端，拖动分隔条调整高度。切换管理页和收起面板保留会话。点击重连新建 Shell，不重放上次输入。刷新、关闭页面或退出会断开连接。
- 选中文字后点击复制，粘贴可用浏览器粘贴菜单。终端 Ctrl+C 发送中断。服务限制 24 个活动会话，连接票据有效 20 秒、单次使用。连续一小时无键盘输入会断开，即使任务仍在输出。长任务建议使用 tmux（需自行安装）。
- 现有 HTTP 8088 对应 ws 明文链路，仅用于隔离网。Windows 可使用 `ssh -N -L 127.0.0.1:18088:192.168.254.10:8088 geng@192.168.254.10` 后访问 http://127.0.0.1:18088/。可选 HTTPS 反代见 examples/console-tls.conf，配置受信证书与域名后启用，前端自动使用 WSS。原 HTTP 入口仍须限制访问。不要把令牌写入 URL。
- 手动回退程序时先停止服务，将备份 program/ 的内容复制回 /opt/pxe-console/，再启动服务。旧版不使用新增的两张表。
- 本地静态依赖为 @xterm/xterm 6.0.0 和 @xterm/addon-fit 0.11.0，授权文件位于 static/LICENSE-*。运行不依赖 CDN 或 npm。
- 测试命令为 python3 test_api.py、python3 test_manifest.py、node test_hardware.js。可选 python3 test_terminal.py 需要普通用户、Chromium、Playwright、AsyncSSH、websockets 14.2+ 和 OpenSSH 客户端，测试仅监听回环地址，使用临时密钥和独立数据库。可设置 CHROMIUM 指定浏览器路径。

## 部署（Debian Trixie）

将压缩包解压至 PXE 服务器，进入目录：

```bash
sudo ./install.sh 192.168.254.10
```

浏览器打开 http://192.168.254.10:8088/，直接进入管理界面。请务必从实验网访问。安装依赖时需要 Debian 软件源可用；管理端端口为 8088。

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
- 设备仅按整机 DMI SN 识别，IP 随签到更新。无有效 SN 时拒绝登记。重启识别 boot ID，在线依据最近签到（90 秒）。Agent 每 8 秒签到、约每 5 分钟采集；先注册再采集。单机顺序执行，脚本成功才继续，失败即停止。任务下发时固化脚本内容快照，修改脚本不影响既有任务。
- SQLite 表：images、routes、devices、scripts、workflows、jobs。
- 硬盘：lsblk JSON（设备路径、SN、型号、固件、容量、HCTL、WWN、接口、旋转属性）、smartctl -x -j、nvme list；网卡：MAC、速率、ethtool 驱动/固件；内存：dmidecode type 17 含插槽、容量、SN、料号；CPU、PCI、DMI、BMC；BIOS 参数：Linux firmware-attributes 中可读的 current_value；RAID：检测已安装的 storcli/perccli/ssacli/arcconf，并采集物理盘、逻辑盘和控制器（具体支持依赖厂商工具）。
- 厂商 RAID CLI 不在默认 Debian 包中，需自行取得合法的 amd64/arm64 包，修改 build-image.sh 在 live-build 的 config/packages.chroot 放入对应 deb，或在构建内添加厂商软件源。硬件 RAID 下 lsblk 通常只呈现逻辑盘，不能把逻辑盘 SN 当物理盘 SN。BIOS 完整参数/网卡 SN 依硬件、驱动及厂商接口而异；无法读取的字段不伪造。
- SSH：生成管理服务器独立密钥，镜像注入公钥，v0.2 同时启用实验室密码登录；每次启动生成独立 SSH host key，Agent 上报其公钥，管理 server 校验该公钥后建立 PTY。网页通过 xterm.js 和 WebSocket 逐键收发，支持 ANSI、窗口调整和全屏应用。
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

## v0.3 软件包及心跳

已有环境执行 `sudo bash upgrade.sh`，然后 Ctrl+F5。新构建必须提供可信的厂商原生 StorCLI DEB：
- /opt/pxe-console/packages/amd64/：amd64 版
- /opt/pxe-console/packages/arm64/：arm64 版
- 目录中的其他 DEB 也会自动安装。文件名不限，包名需包含 storcli，Architecture 必须与目标匹配（其他包可为 all）。
- 不随本项目分发厂商二进制；缺少匹配的 StorCLI 会禁止构建。已安装的 Python3、ipmitool、StorCLI、其他基础工具与用户额外包必须在最终 squashfs 中存在，否则不发布。构建脚本在镜像内创建 PATH 别名 /usr/local/bin/storcli64，Agent 自动采集。
- 构建窗口展示默认包及本地 DEB；额外包示例 htop fio sysstat tcpdump iperf3，空格或换行分隔。额外软件包为具体 Debian 软件包名，不支持逗号、apt install 命令、虚拟包或本地文件路径。
- 镜像列表“软件包”查看版本、架构和来源，以及完整 dpkg 清单；新镜像保存 packages.json，可导出 JSON。旧镜像按需读取 squashfs 的 dpkg 状态，无法还原未记录的历史默认软件包选择。
- 新 Agent 启动先登记身份，后台采集硬件；3 秒轻量心跳，12 秒判离线，网页 3 秒刷新（通常 12–15 秒显示离线，网络异常或弹窗打开时可能延迟）。旧 Agent 8 秒心跳，24 秒阈值；镜像删除保留更保守 90 秒保护。硬件清单仍约每 5 分钟刷新。
- 真实 ARM64 / AMD64 构建、厂商 StorCLI 运行和登录需在实体环境验证。测试：python3 test_manifest.py；python3 test_api.py；node test_hardware.js。

## v0.3.1 内置 StorCLI2（覆盖上文 v0.3 手动准备安装包的说明）

本版本包含用户提供的 Broadcom Avenger StorCLI2 08.018.000.0014 原始 DEB：
- packages/amd64/storcli2_08.018.000.0014_amd64.deb
- packages/arm64/storcli2_08.018.000.0014_arm64.deb

install.sh 和 upgrade.sh 均自动复制对应包至 /opt/pxe-console/packages/，保留已有同名软件包及其他自定义包。构建时根据目标架构选取对应目录，不需要再手动上传。原始软件包 SHA256SUMS 与厂商说明保留在 packages/。
镜像内暴露真实命令 storcli2；若另外提供传统 StorCLI 包，则也暴露 storcli64 或 storcli。Agent 自动检测并避免同一个二进制重复采集。
厂商本次发布说明只列出 Avenger 9600 系列及 Avenger2 9700 系列等控制器，并未列出 MegaRAID 9560。若需 9560，另行提供支持该控制器的传统 StorCLI 软件包，两者可以同时纳入构建（以厂商包文件不冲突为前提）。实际控制器识别须实机验证。
升级后新构建镜像才包含新增工具，既有镜像不变。本次验证 DEB 元数据、ELF 架构及复制流程，未运行厂商二进制或实际构建镜像。

## v0.3.2 同时内置传统 StorCLI 与 StorCLI2

新增用户提供的 MR 7.38 传统 StorCLI 007.3811.0000；原 StorCLI2 08.018.000.0014 保留。
两套工具默认安装，分别位于 /opt/MegaRAID/storcli/ 与 /opt/MegaRAID/storcli2/，命令为 storcli64、storcli2，Agent 分别执行只读查询。
- amd64: 厂商原始 storcli_007.3811.0000_all.deb 的 Architecture 字段为 all，但 ELF 实际为 x86-64。
- arm64: storcli64_007.3811.0000_arm64.deb 的 ELF 为 AArch64。
- 新增 ELF 校验，不允许只凭 all 标签将 x86 包放入 ARM 镜像。构建界面、升级复制、构建脚本均进行校验。
- 两套命令和安装包均需通过最终镜像校验。升级保留已有自定义包、数据库、令牌和镜像。旧镜像不变，需新建版本。
- 已检查四个 DEB 的元数据、ELF、安装目录及维护脚本互不覆盖；实际 Debian Live 构建与物理 RAID 卡识别未验证。

## 源码版本管理
本仓库为历史发行源码快照复原。第三方 DEB 独立管理，未跟踪 packages/；需从现有 v0.3.2 安装目录或原发行 ZIP 恢复。详细 PXE 配置、部署与 Git 维护见 [运维文档](docs/operations.md)。

### 0.19.1 网迅 WX1860A2 启动测试

在内核编译页面用带有 drivers/net/ethernet/wangxun/ngbe 的 Linux 6.12 源码重新编译 amd64 内核。构建程序启用 CONFIG_NGBE=m。选择此次生成的自定义内核构建新 Live 镜像。构建时核实 ngbe 的 PCI 别名 8088:0101、版本和 initramfs 中的 ngbe、libwx，缺少时停止。若原始内核已将 libwx 内建，允许省略对应模块。默认 Debian 内核和已发布镜像不受此次编译选项影响。先用单台机器试启动并保留原镜像。Agent 沿用 0.19.0。

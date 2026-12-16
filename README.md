# PXE Fleet 管理控制台 0.11.3

## v0.11.3 · 曙光本机 Redfish 采集

适配 R6240H0、R6240A0、R6440H0，依据《BMC Redfish 接口说明文档 V1.3》。保留原有管理机和 Agent 通信方式，BMC 请求从 Client 的内部网络接口发出。无需外接 BMC 网线，但固件必须已向操作系统提供可用的内部网络接口。KCS 不能直接承载本版的 HTTPS 请求。文档没有给出用 IPMI KCS 打开该网卡的指令。

### 先检测，可跳过管理机升级

将包内 Suma-Redfish-check.sh 全文粘贴到原控制台脚本库，超时设为 60 秒，单独下发到目标 Client。也可在 Client 上以 root 运行 bash Suma-Redfish-check.sh。查看执行记录正文。代码只检查 DMI、USB、路由和本机 HTTPS 根资源，不填写凭据，不修改网络。任务成功只代表检测结束。

- suma_no_usb 表示缺少可用的 USB 主机接口。检查 BIOS → Advanced → Redfish Host Interface Settings，记录 Redfish Select Switch、实际 IP、掩码及端口（如有），并请厂商确认 BMC 是否在 Linux 运行阶段开放内部 USB 网卡。
- suma_no_link 表示现有 USB 路由不能确认服务地址。第 73 页 169.254.0.17:443 是示例。优先使用 Type 42 的实际 USB 描述，仅在没有描述时对已有独立 USB 直连链路使用示例地址。经业务网关的请求会被跳过。不要手工把地址加到 PXE 业务口。
- 看到本机接口、HTTP 200/401/403 和证书指纹后再安装。根资源应答不能保证 BIOS 一定可读。证书请通过可信渠道核对。

### 已有 v0.11.x 的离线升级

等待构建和任务全部结束，在管理机解压后的 pxe-console 目录执行 sudo bash upgrade-offline.sh。只使用已有依赖，自动备份程序和数据库到 /root，重启控制台会断开网页 SSH。保留镜像、DHCP、证书、厂商包和现有配置。该脚本针对标准安装路径。已有自定义代码请先另存。

1. 用 HTTPS 打开控制台，核对管理机证书后使用原管理员令牌登录，强制刷新。脚本库自动加入只读检测和临时安装两个任务。不会自动下发。
2. 仅在检测通过后，选择目标设备，单独运行「曙光 Redfish v1.3 · 临时安装采集模块（重启 Agent）」。需要带 redfish.broker 的在线 Agent（例如 0.10.1、0.11.2）。脚本复查连接，替换当前 Live 环境中的 /usr/local/sbin/redfish.py，20 秒后重启 pxe-agent。等待重新签到，期间不要下发其他任务。原文件备份在 /run/pxe-redfish-pre-0113.py。普通无持久化 Live 重启即还原，需再次下发。手动还原可执行 sudo cp /run/pxe-redfish-pre-0113.py /usr/local/sbin/redfish.py && sudo systemctl restart pxe-agent。
3. 在「设备管理 → Redfish 设置」启用采集。在「硬件详情 → Redfish → 凭据与授权」保存单机只读账号，核对指纹后信任设备，重新扫描并刷新详情。沿用原管理端加密凭据库，脚本中没有密码。Agent 版本号保留原镜像值，在 Redfish 诊断中查看 Suma V1.3。
4. 「BIOS / BMC」和硬件导出分别列出当前值、SD 设置资源、可能未生效的设置。缺少某组时查 Redfish 诊断中的 HTTP 状态。401 检查认证，403 检查权限，404 检查固件是否提供该资源，0 表示请求或解析失败。不会用 SD 或 Settings 冒充当前值。

### 文档对应关系

| 章节 | 请求 | 用途 |
|---|---|---|
| 3.1.1 | POST /redfish/v1/SessionService/Sessions | 获取临时会话并在结束时注销 |
| 3.3.16 | GET /redfish/v1/Systems/1/Bios | 当前 Attributes |
| 3.3.17 | GET /redfish/v1/Systems/1/Bios/SD | SD 设置资源 |
| 3.3.18 | GET /redfish/v1/Systems/1/Bios/Settings | 修改的设置 |
| 3.5.56 | GET /redfish/v1/Managers/1/HostInterfaces | 主机接口类型和启用状态，须先能访问 Redfish |

以下是历史版本说明。使用上面的在线模块更新流程无需重新构建镜像。

## v0.11.2 带外 BIOS 采集

「硬件详情 → BIOS / BMC」显示 BMC 当前属性、BMC 设置区及 Linux 本地值，三者独立导出。设置区可能包含未生效的配置或与当前值相同的配置。旧版 Agent 已采集的 Redfish BIOS 数据可直接显示。要启用新的路径回退，需完整构建包含新版 Agent 的镜像，重新 PXE 启动，完成设备信任后重新扫描。

Agent 经本机 USB 管理接口访问 BMC，无需给 PXE VM 新增网卡。优先读取首个返回可用 BIOS 属性的系统，支持内嵌数据、BMC 提供的链接及实际系统路径下的 Bios 资源。仅在 BMC 显式提供 SettingsObject 时读取设置区。每个资源最多处理前 4096 项，排除敏感名称和非标量值。未获取数据时检查 Redfish 诊断和 HTTP 状态。脱敏诊断不包含参数值。

## 内核管理 → 暂存区

在分支上修改文件，点击「暂存文件」写入服务器工作区及 Git 索引。可逐个暂存多个文件。打开「暂存区」查看差异，输入说明后一次提交。暂存后继续编辑的内容不会自动加入，需再次暂存。取消暂存保留磁盘内容，未再次暂存的浏览器修改刷新后会丢失。

暂存区由管理端用户共享。工作区或索引存在修改时请使用暂存区提交，再切换分支。编译只使用已提交版本。工作区干净时仍可按原方式直接提交。

## 内核管理 → Git 树

- 单击选中提交，右侧仍是工作区。双击看作者、父提交、改动文件和关联内核。选中后可直接编译，构建任务固定完整提交 ID。
- 「切换到提交」使用 git switch --detach，保留所有原分支。要继续修改可以从该点新建分支，或在首次提交时按提示创建。要回到原分支，从左上角选择 main 或之前的分支。
- 「取出当前文件」只把所选提交中的文件内容放入已打开的编辑器。关闭并放弃可撤销，提交后才生成新哈希。旧的恢复记录保留。
- 「更多操作」可标记比较起点、切换选中行与起点比较，也可以管理标签、重命名分支、删除已合并的分支、合并、拣选或反向提交。合并冲突自动中止。合并提交的详情按第一父提交比较。
- 管理端共用一个工作区。未暂存的浏览器编辑仅保存在当前页面，切换前请处理。仅提供本地 Git 常用操作。远程同步、变基、冲突手动解决等请在没有后台任务且服务已停止时通过服务器 Git CLI 操作。保留 baseline 标签及历史构建依赖的提交。


## 从 v0.10.x 或 v0.11.0 / v0.11.1 升级

先提交编辑内容，等待构建及远程任务结束。服务重启会断开现有网页 SSH 会话。Windows PowerShell 执行

```powershell
scp "C:\Users\gengrui\Downloads\PXE-Fleet-v0.11.3.zip" geng@192.168.254.10:/home/geng/
ssh geng@192.168.254.10
```

PXE 虚拟机执行

```bash
unzip -o /home/geng/PXE-Fleet-v0.11.3.zip -d /home/geng/PXE-Fleet-v0.11.3 &&
sudo bash /home/geng/PXE-Fleet-v0.11.3/pxe-console/upgrade.sh &&
sudo systemctl is-active pxe-console
```

升级后 Ctrl+F5。升级会备份程序及数据库，手工改动请先另存。Git bundle 不包含厂商 DEB。

## v0.11.2 使用与实机验收

**旧镜像兼容性**　v0.10.0 Agent 固定使用 8443。升级后此端口关闭，旧版 v0.10.0 镜像无法上报。请先结束任务，并准备一次完整构建。v0.9.x 原 HTTP 上报仍可用。升级保留原有证书、密钥和凭据库，原 bmc.token 不再使用。不要删除 /etc/pxe-console 中的 vault.key、fleet.key、fleet.crt。

### 访问与构建

1. 用 http://192.168.254.10:8088/ 打开控制台并按 Ctrl+F5。用原管理员令牌登录。无需手动导入证书。端口 8088 同时接受浏览器 HTTP/WS、iPXE HTTP 和新版 Agent HTTPS。镜像中的管理端公钥证书由构建脚本复制。需确保服务器 IP 和证书匹配、时钟准确。更换管理端证书或 IP 后需重新构建。
2. 在镜像管理新建 v0.11.2-base，完整构建、冻结基础镜像，选 Debian 默认内核与对应架构的工具。旧基础镜像派生会保留旧版 Agent。成功后指定测试机使用新镜像，重新 PXE 启动。
3. 管理端自动持有 BMC 凭据并在验证已登记的证书指纹后通过 Agent 转发的加密连接登录。Agent 只获得临时会话，直接从本机内部网卡执行 Redfish 读取。首次信任前应核对设备身份。仅在隔离实验网使用专用只读账号。浏览器 HTTP 和 WS 中的管理令牌、输入的密码、终端内容均为明文。信任登记和加密无法替代对 PXE 启动链及客户端的保护。

### Redfish

1. 在「设备管理 → Redfish 设置」保存全局默认只读账号。单台例外可在设备「硬件详情 → Redfish → 凭据与授权」保存单机凭据，优先于默认。删除单机凭据后恢复默认。
2. 首次扫描完成后选中已发现 BMC 的在线设备，进入「Redfish 设置 → 信任选中设备」。每次最多 100 台，全部满足条件才会写入。也可在单机界面信任或撤销。首次信任不要求本机操作或配对码。重启后默认自动恢复，IP、整机 SN 或 BMC 证书改变时重新核对授权。信任期限按新登记时设置，0 表示长期，若设置时限则到期后重新信任。关闭自动授权则新启动实例须重新确认。撤销不打断已开始的扫描。
3. 策略默认开启，完整扫描默认 300 秒，可选 60–86400 秒，间隔从上一次扫描结束起算，影响新版 Agent 的整个硬件扫描。心跳仍为 3 秒。关闭 Redfish 后其余硬件采集仍继续。认证返回 400、401、403 或 429 时自动暂停，修正凭据后再扫描。
4. 在「硬件详情 → Redfish」查看结果、导出脱敏诊断。仅需分享 redfish-diagnostic.json 和机型、BMC 版本，发送前检查。原始 ZIP、完整 JSON 可能含序列号、IP、日志和 BIOS 参数。
5. 内部管理口支持能唯一匹配的 USB Host Interface、SMBIOS Type 42、静态 IPv4 或 DHCP。没有标准描述、VLAN、IPv6 和仅 PCI 接口的机型需实测适配。失败时仍保留原 IPMI、StorCLI 和 SMART 采集。可检查 sudo dmidecode -t 42、ip route、systemctl status bmc-network pxe-agent。Redfish 使用标准会话接口，单次最多 180 个资源，单响应 1 MiB，约 65 秒请求预算。

### 本次修复

登录点击仅由对应处理器处理，镜像操作会先检查操作类型与加载状态。统一差异视图改用代码区域内的独立滚动条，左右视图继续同步滚动。回归覆盖 HTTP 登录、同端口 HTTPS、模拟 BMC、信任和暂停、长差异滚动及 Web SSH。尚未在具体物理服务器上验收。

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

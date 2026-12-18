# STREAM 内存带宽自动化测试包

一键完成: 识别拓扑与 L3 → 计算数组大小 → 编译 → 线程扫描 → 各 NUMA 节点本地带宽 →
跨节点带宽矩阵 → 整机(first-touch / 交错 / 超线程)→ 生成 `results.csv` 与 `summary.md`。

## 内容

| 文件 | 说明 |
|---|---|
| `stream_bench.sh` | 主脚本 (bash) |
| `src/stream.c` | STREAM 官方源码,版本 5.10 (2013-01-17,目前最新发布版),未修改 |

`stream.c` 取自 GitHub 镜像 <https://github.com/jeffhammond/STREAM> (内容与 Univ. of Virginia 官方站发布的 5.10 一致)。
许可条款见 `stream.c` 文件头,分发时需保留该文件头。

## 依赖

- Linux,x86_64 或 aarch64 (含鲲鹏)
- `gcc` (需支持 OpenMP,即带 libgomp)、`lscpu`、bash 4+
- 强烈建议: `numactl` (没有它就无法做节点绑定、跨节点和交错测试)
- 可选: root (读取 `dmidecode`、设置调频策略)、`cpupower`

Debian/Ubuntu: `apt install gcc numactl linux-cpupower dmidecode`
openEuler/CentOS: `yum install gcc numactl kernel-tools dmidecode`

## 快速开始

```bash
chmod +x stream_bench.sh
sudo ./stream_bench.sh --channels 8 --mts 3200      # 完整测试 (推荐 root)
./stream_bench.sh --quick                           # 几分钟的快速版
```

`--channels` 是**每个 NUMA 节点**的内存通道数,`--mts` 是内存速率。两者都给时才会计算理论带宽和效率;
`--mts` 在 root 下会尝试用 dmidecode 自动读取实际配置速率。

理论带宽 = 通道数 × MT/s × 8 B,例如 DDR4-3200 每通道 25.6 GB/s。

## 选项

```
-o, --out DIR        结果目录 (默认 ./results/<主机名>_<时间>)
--channels N         每个 NUMA 节点的内存通道数
--mts N              内存速率 MT/s
--quick              快速模式: 重复1次, NTIMES=10, 线程点减少, 跳过跨节点和超线程测试
--no-cross           跳过跨节点矩阵测试
--no-smt             跳过超线程补充测试
--set-governor       尝试设为 performance 调频策略 (root + cpupower, 结束后恢复)
-r, --repeat N       每个配置重复次数 (默认 3, 取各内核最大值)
-n, --ntimes N       STREAM 内部迭代次数 (默认 20)
--size-mult N        数组大小 = N × L3 总容量 (默认 4)
--elems N            直接指定数组元素数
--threads "1,2,4"    自定义线程扫描点
--summarize DIR      只用已有结果目录重新生成 summary.md
```

## 测试内容

1. **线程扫描**: 在第一个 NUMA 节点上用 1,2,4,… 直到该节点满物理核,绑定 CPU 与内存到同一节点,找带宽平台。
2. **各节点本地带宽**: 每个节点用满物理核,本地访问。
3. **跨节点矩阵**: 逐对测试 CPU 在节点 i、内存在节点 j (超过 8 个节点时只测节点 0 一行)。
4. **整机**: 不绑定 (first-touch) 的线程扫描、`numactl --interleave=all`、以及开启全部逻辑核 (有超线程时)。

线程用 `OMP_PROC_BIND=spread OMP_PLACES=cores` 分散到各物理核;超线程测试用 `OMP_PLACES=threads`。

## 输出

```
results/<主机>_<时间>/
├── summary.md          汇总报告 (表格 + 自动判定)
├── results.csv         全部结果 (GB/s)
├── sysinfo.txt         lscpu / numactl -H / 调频 / THP 等
├── dmidecode_memory.txt (root 时)
├── compile.log, meta.env
└── logs/               每次运行的 STREAM 原始输出
```

## 自动判定的含义

- **校验**: 每次运行需出现 `Solution Validates`,否则标记。
- **节点间差异 > 10%**: 提示某节点 DIMM 配置不对称、未插满、降频或故障。
- **效率**: 通常 70%~90% 正常;< 60% 排查通道/频率/绑核;> 100% 说明仍在测缓存或参数有误。
- **带宽平台**: 线程数增加但带宽不再上升的位置;直到满核仍在增长说明未见平台。
- **整机 vs 各节点本地之和**: 明显偏低说明线程或内存分布不均。
- **超线程**: 相对满物理核通常在 ±5% 内。

## 注意事项

- 请在**物理机**上测,测试期间不要跑其他负载;虚拟机和容器里 numactl 绑定常被限制,结果也不可靠。
- 数组默认 ≥ 4 × L3 总容量且 ≥ 8000 万元素,并限制在最小节点空闲内存的 70% 内。若因内存不足被缩小,脚本会警告。
- 超过 2 GB 的静态数组需要 `-mcmodel=medium`;脚本会依次尝试 medium / large / 不加,aarch64 不支持 medium 时自动回退。
- 想看更细的通道级数据,可补充 Intel MLC (x86) 或 `perf` 的内存控制器事件。

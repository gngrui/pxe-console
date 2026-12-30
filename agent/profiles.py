"""Per-model hardware & BIOS collector profiles.

Backend deep hardware inspection and SCELNX_64 BIOS scraping are strictly
scoped to explicitly adapted server models:
  1. 中科可控 R6240H0 (Suma R6240H0)
  2. 曙光 H620-G30   (Sugon / Dawning H620-G30)

To add a new server model later, subclass BaseModelCollector and register it
in COLLECTORS.
"""

from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time

BIOS_LOCK = threading.Lock()

SENSITIVE_RE = re.compile(
    r"password|secret|credential|passphrase|\bpwd\b|chap|community|"
    r"private[._ -]?key|auth[._ -]?token|api[._ -]?key",
    re.I,
)

# Canonical key BIOS items for Hygon C86 + AMI Aptio V platforms (R6240H0 & H620-G30).
# Each entry: (canonical_id, zh_label, category, aliases_tuple, tip)
HYGON_AMI_KEY_BIOS = (
    (
        "smt",
        "SMT 超线程控制",
        "处理器与海光 CBS",
        ("smtcontrol", "smtmode", "cbscpusmtctrl", "cbscmncpugensmten", "smt"),
        "控制每物理核心是否启用双硬件线程（Enabled/Auto 开启超线程）",
    ),
    (
        "cpb",
        "核心性能加速 (CPB/Turbo)",
        "处理器与海光 CBS",
        ("coreperformanceboost", "cbscmncoreperformanceboost", "turbomode"),
        "控制海光处理器动态睿频加速",
    ),
    (
        "cstate",
        "全局 C-State 节能控制",
        "处理器与海光 CBS",
        ("globalcstatecontrol", "cbscmncpuglobalcstatectrl", "cpucc6state", "cstate"),
        "低延迟/高性能场景通常设为 Disabled，节能场景设为 Enabled/Auto",
    ),
    (
        "determinism",
        "性能/功耗确定性策略",
        "处理器与海光 CBS",
        ("determinismslider", "cbscmndeterminismslider", "determinismcontrol"),
        "选择 Power（功耗一致性）或 Performance（多机性能一致性）",
    ),
    (
        "ctdp",
        "可配置热设计功耗 (cTDP)",
        "处理器与海光 CBS",
        ("ctdpcontrol", "cbscmnctdpcontrol", "cbsctdpvalue"),
        "限制或释放处理器插槽封装 TDP 功耗上限",
    ),
    (
        "smee",
        "内存加密 (SME / SMEE)",
        "处理器与海光 CBS",
        ("smeecontrol", "cbscmnsmeecontrol", "smecontrol", "sevcontrol", "cbscmnsevesasidspacelimit"),
        "海光安全内存加密（SME/CSV/SEV）相关开关",
    ),
    (
        "numa",
        "NUMA 模式 / NPS 节点划分",
        "内存与交织",
        ("numamode", "numanodespersocket", "cbsdfcmndramnps", "nps"),
        "控制每路 CPU 划分的 NUMA 节点数量（NPS1/NPS2/NPS4/Auto）",
    ),
    (
        "mem_clock",
        "内存工作频率",
        "内存与交织",
        ("memoryclockspeed", "cbscmnmemspd", "dramfrequency", "memclockspeed"),
        "DDR4 内存目标运行频率或 Auto 自动协商",
    ),
    (
        "mem_interleave",
        "内存通道/Bank 交织",
        "内存与交织",
        ("memoryinterleaving", "cbscmnmemoryinterleaving", "channelinterleaving", "bankinterleaving"),
        "控制内存通道与 Bank 交织以优化访存带宽",
    ),
    (
        "iommu",
        "IOMMU 硬件虚拟化直通",
        "PCIe 与虚拟化 IO",
        ("iommu", "cbscmniommu", "cbscmngnbnbiommu"),
        "VFIO / PCIe 设备直通与 SR-IOV 虚拟化建议开启 Enabled",
    ),
    (
        "sriov",
        "SR-IOV 单根虚拟化支持",
        "PCIe 与虚拟化 IO",
        ("sriovsupport", "sr-iovsupport", "pciesriov", "sriov"),
        "网卡/GPU 硬件虚拟功能（VF）切分开关",
    ),
    (
        "above4g",
        "Above 4G Decoding (64位 BAR)",
        "PCIe 与虚拟化 IO",
        ("above4gdecoding", "pci64bitresourcesupport"),
        "大容量显存 GPU、高速网卡及多 NVMe 扩展卡需保持 Enabled",
    ),
    (
        "nvme_boot",
        "NVMe 启动支持",
        "存储与 SATA/NVMe",
        ("nvmeboot", "nvmedevicesupport"),
        "允许 UEFI 从 NVMe SSD 引导操作系统",
    ),
    (
        "sata_mode",
        "板载 SATA 模式",
        "存储与 SATA/NVMe",
        ("onchipsatatype", "satamode", "onchipsatachannel"),
        "板载 SATA 控制器工作模式（常见为 AHCI）",
    ),
    (
        "pxe_ipv4",
        "IPv4 PXE 网络启动",
        "网络与 PXE 启动",
        ("ipv4pxesupport", "pxeipv4support", "networkstack", "uefinetworkstack"),
        "UEFI IPv4 PXE 网络装机引导开关",
    ),
    (
        "pxe_ipv6",
        "IPv6 PXE 网络启动",
        "网络与 PXE 启动",
        ("ipv6pxesupport", "pxeipv6support"),
        "UEFI IPv6 PXE 网络引导开关",
    ),
    (
        "boot_mode",
        "启动模式过滤 / CSM",
        "安全与启动",
        ("bootoptionfilter", "bootmodeselect", "bootmode", "csmsupport"),
        "控制纯 UEFI（UEFI only）或兼容传统 Legacy（CSM）",
    ),
    (
        "secure_boot",
        "Secure Boot 安全启动",
        "安全与启动",
        ("secureboot", "securebootenable"),
        "加载未签名自编内核或 PXE Live 镜像时通常需设为 Disabled",
    ),
    (
        "quiet_boot",
        "Quiet Boot 静默启动",
        "安全与启动",
        ("quietboot",),
        "开启时显示厂商 Logo，关闭时显示详细 POST 自检过程",
    ),
    (
        "ac_loss",
        "断电恢复策略 (AC Power Loss)",
        "带外串口与电源",
        ("restoreonacpowerloss", "acpowerloss", "restoreacpowerloss", "stateafterg3"),
        "市电恢复后的开机动作（Power On / Last State / Power Off）",
    ),
    (
        "serial_redirect",
        "SOL 串口控制台重定向",
        "带外串口与电源",
        ("consoleredirectionnormal", "consoleredirection", "serialportconsoleredirection", "serialport"),
        "配合 BMC IPMI SOL 查看 BIOS 与内核串口输出",
    ),
)


def _norm_key(s):
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


def _build_alias_lookup(specs):
    table = {}
    for cid, zh, cat, aliases, tip in specs:
        for alias in aliases:
            table[_norm_key(alias)] = (cid, zh, cat, tip)
    return table


KEY_LOOKUP = _build_alias_lookup(HYGON_AMI_KEY_BIOS)


def classify_bios_item(question, map_string="", help_text="", lookup=None):
    """Classify a BIOS item into category and match key parameter metadata."""
    lookup = lookup or KEY_LOOKUP
    for candidate in (question, map_string):
        nk = _norm_key(candidate)
        if nk and nk in lookup:
            cid, zh, cat, tip = lookup[nk]
            return {
                "key_id": cid,
                "zh_label": zh,
                "category": cat,
                "tip": tip,
                "is_key": True,
            }
    blob = f"{question} {map_string} {help_text}".lower()
    if any(w in blob for w in ("pxe", "network stack", "ipv4", "ipv6", "http boot", "vlan", "mac")):
        cat = "网络与 PXE 启动"
    elif any(w in blob for w in ("dram", "dimm", "ddr", "memory", "interleav", "numa", "nps", "ecc", "rcd", "scrub")):
        cat = "内存与交织"
    elif any(w in blob for w in ("pcie", "pci ", "iommu", "sr-iov", "sriov", "4g", "aspm", "ari", "ten bit", "link training", "riser")):
        cat = "PCIe 与虚拟化 IO"
    elif any(w in blob for w in ("sata", "nvme", "ahci", "raid", "esata", "xhci", "ehci", "usb", "sdmode")):
        cat = "存储与 SATA/NVMe"
    elif any(w in blob for w in ("secureboot", "secure boot", "csm", "quietboot", "quiet boot", "bootup", "boot ", "setup0", "password", "locktime")):
        cat = "安全与启动"
    elif any(w in blob for w in ("uart", "serial", "console", "bmc", "ipmi", "frb", "watchdog", "acpower", "ac power", "smbios", "event log", "power-up")):
        cat = "带外串口与电源"
    elif any(w in blob for w in ("cpu", "cbs", "core", "smt", "c-state", "cstate", "boost", "tdp", "sev", "sme", "prefetch", "tlb", "df ", "infinity")):
        cat = "处理器与海光 CBS"
    else:
        cat = "其他固件项"
    return {
        "key_id": "",
        "zh_label": "",
        "category": cat,
        "tip": "",
        "is_key": False,
    }


def _strip_scelnx_comment(raw):
    # SCELNX uses '//' for inline comments; never split on a single '/'.
    return re.split(r"\s*//", str(raw or ""), maxsplit=1)[0].strip()


def _clean_option_label(raw):
    text = _strip_scelnx_comment(raw)
    text = re.sub(r"^\*\s*", "", text)
    text = re.sub(r"^\[[0-9A-Fa-f]+\]\s*\*?\s*", "", text)
    if len(text) >= 2 and (
        (text[0] == "<" and text[-1] == ">")
        or (text[0] == '"' and text[-1] == '"')
    ):
        text = text[1:-1].strip()
    return text.strip()[:240]


def _clean_default_value(raw):
    text = _strip_scelnx_comment(raw)
    # Handle formats like "[01]Enabled" or "<5>" or "0005"
    if "/" in text and "[" in text:
        parts = [p.strip() for p in text.split("/") if p.strip()]
        bracketed = next((p for p in parts if p.startswith("[")), parts[-1])
        return _clean_option_label(bracketed)
    return _clean_option_label(text)


def parse_boot_sequence_value(value):
    """Split AMI semicolon-packed boot order strings (like SETUP006) into structured rows."""
    s = str(value or "").strip()
    if s.count(";") < 2 or ("UEFI:" not in s and "PXE" not in s and ",0x" not in s):
        return []
    entries = []
    for idx, part in enumerate(s.split(";"), 1):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(.*?),\s*(0x[0-9A-Fa-f]+)\s*,\s*(true|false)$", part, re.I)
        if m:
            entries.append(
                {
                    "order": idx,
                    "label": m.group(1).strip(),
                    "boot_id": m.group(2),
                    "enabled": m.group(3).lower() == "true",
                }
            )
        else:
            entries.append({"order": idx, "label": part, "boot_id": "", "enabled": True})
    return entries


def parse_scelnx_nvram(text, key_lookup=None):
    """Parse AMI SCELNX_64 /o /s NVRAM dump into both legacy flat values and rich metadata."""
    values = {}
    items = []
    boot_entries = []
    current = None
    mode = ""

    def flush():
        nonlocal current, mode
        if not current:
            return
        q = current["question"]
        ms = current["map_string"]
        if not q or SENSITIVE_RE.search(f"{q} {ms}"):
            current = None
            mode = ""
            return
        val = current["value"]
        if val is None:
            current = None
            mode = ""
            return
        # Deduplicate display key while preserving Map String / Token context
        label = q
        if label in values:
            if ms and f"{q} [{ms}]" not in values:
                label = f"{q} [{ms}]"
            else:
                idx = 2
                while f"{q} ({idx})" in values:
                    idx += 1
                label = f"{q} ({idx})"
        values[label] = val[:240]
        default_val = current["default"]
        non_default = bool(
            default_val
            and val
            and _norm_key(default_val) != _norm_key(val)
        )
        meta = classify_bios_item(q, ms, current["help"], key_lookup)
        seq = parse_boot_sequence_value(val)
        if seq and not boot_entries:
            boot_entries.extend(seq)
        items.append(
            {
                "key": label,
                "question": q,
                "map_string": ms,
                "token": current["token"],
                "value": val[:240] if not seq else f"共 {len(seq)} 个启动项（详见启动序列）",
                "raw_value": val[:2000],
                "default": default_val[:160],
                "options": current["options"][:32],
                "help": current["help"][:400],
                "non_default": non_default,
                "is_boot_seq": bool(seq),
                **meta,
            }
        )
        current = None
        mode = ""

    for raw_line in (text or "").splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        m_q = re.match(r"^\s*Setup\s+Question\s*=\s*(.*)$", line, re.I)
        if m_q:
            flush()
            if len(values) >= 4096:
                break
            current = {
                "question": _strip_scelnx_comment(m_q.group(1))[:160],
                "map_string": "",
                "token": "",
                "default": "",
                "options": [],
                "value": None,
                "help": "",
            }
            mode = ""
            continue
        if not current:
            continue
        m_help = re.match(r"^\s*Help\s+String\s*=\s*(.*)$", line, re.I)
        if m_help:
            current["help"] = _strip_scelnx_comment(m_help.group(1))
            mode = "help"
            continue
        m_map = re.match(r"^\s*Map\s+String\s*=\s*(.*)$", line, re.I)
        if m_map:
            current["map_string"] = _strip_scelnx_comment(m_map.group(1))[:120]
            mode = ""
            continue
        m_tok = re.match(r"^\s*Token\s*=\s*(.*)$", line, re.I)
        if m_tok:
            current["token"] = _strip_scelnx_comment(m_tok.group(1))[:40]
            mode = ""
            continue
        if re.match(r"^\s*(?:Offset|Width)\s*=", line, re.I):
            mode = ""
            continue
        m_def = re.match(r"^\s*BIOS\s+Default\s*=\s*(.*)$", line, re.I)
        if m_def:
            current["default"] = _clean_default_value(m_def.group(1))
            mode = ""
            continue
        m_opt = re.match(r"^\s*Options\s*=\s*(.*)$", line, re.I)
        if m_opt:
            mode = "options"
            body = _strip_scelnx_comment(m_opt.group(1))
            if body:
                is_sel = "*" in body.split("]")[0] or body.lstrip().startswith("*")
                opt_clean = _clean_option_label(body)
                if opt_clean:
                    current["options"].append(opt_clean)
                if is_sel:
                    current["value"] = opt_clean
            continue
        m_val = re.match(r"^\s*Value\s*=\s*(.*)$", line, re.I)
        if m_val:
            mode = ""
            current["value"] = _clean_option_label(m_val.group(1))
            continue
        if mode == "options" and (
            re.match(r"^\s*\*?\s*\[[0-9A-Fa-f]+\]", line)
            or stripped.startswith("*")
        ):
            body = _strip_scelnx_comment(stripped)
            is_sel = "*" in body.split("]")[0] or body.startswith("*")
            opt_clean = _clean_option_label(body)
            if opt_clean:
                current["options"].append(opt_clean)
            if is_sel:
                current["value"] = opt_clean
            continue
        if mode == "help" and line.startswith((" ", "\t")) and "=" not in stripped:
            extra = _strip_scelnx_comment(stripped)
            if extra:
                current["help"] = (current["help"] + " " + extra).strip()
    flush()
    return {
        "values": values,
        "items": items,
        "boot_entries": boot_entries,
    }


def diagnose_scelnx_environment(rc=None, stderr_text=""):
    """Provide actionable Linux environment hints when SCELNX_64 fails."""
    notes = []
    try:
        lockdown = Path("/sys/kernel/security/lockdown").read_text().strip()
        if "[integrity]" in lockdown or "[confidentiality]" in lockdown:
            notes.append("内核启用了 Lockdown，可能阻止访问物理内存 /dev/mem")
    except OSError:
        pass
    try:
        cmdline = Path("/proc/cmdline").read_text()
        if rc and "iomem=relaxed" not in cmdline:
            notes.append("若报驱动或内存映射失败，可在内核引导参数加入 iomem=relaxed")
    except OSError:
        pass
    if not Path("/sys/firmware/efi").exists():
        notes.append("当前未处于 UEFI 启动模式，部分 AMI EFI 变量不可见")
    if stderr_text:
        clean_err = " ".join(stderr_text.strip().splitlines()[-2:])[:160]
        if clean_err:
            notes.append(clean_err)
    return "；".join(notes)


def _kv_lines(text):
    out = {}
    for line in (text or "").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            k = k.strip()
            if k and k not in out:
                out[k] = v.strip()
    return out


def parse_cpu_sockets(dmi_type4_text, lscpu_text="", dmi_type7_text="", cpuinfo_text=""):
    """Extract per-socket structured processor cards matching the inspection report."""
    lscpu = _kv_lines(lscpu_text)
    caches_by_socket = {}
    for block in re.split(r"\n(?=Handle )", dmi_type7_text or ""):
        kv = _kv_lines(block)
        desig = kv.get("Socket Designation", "")
        size_raw = kv.get("Installed Size") or kv.get("Maximum Size") or ""
        m_lvl = re.search(r"L([123])", desig, re.I)
        if not m_lvl:
            m_lvl = re.search(r"Level\s*([123])", kv.get("Configuration", ""), re.I)
        m_sz = re.match(r"^(\d+)\s*(KB|KiB|MB|MiB|GB|GiB)", size_raw, re.I)
        if m_lvl and m_sz:
            lvl = "L" + m_lvl.group(1)
            num = int(m_sz.group(1))
            unit = m_sz.group(2).lower()
            kib = num * (1024 if unit.startswith("m") else 1048576 if unit.startswith("g") else 1)
            sock_prefix = desig.split()[0].split("-")[0].upper() if desig else "ALL"
            bucket = caches_by_socket.setdefault(sock_prefix, {})
            bucket[lvl] = bucket.get(lvl, 0) + kib

    # Fallback cache totals from lscpu
    lscpu_caches = {}
    for lvl in ("L1d", "L1i", "L2", "L3"):
        for k, v in lscpu.items():
            if k.startswith(lvl + " cache") or k == lvl:
                m = re.search(r"([\d.]+)\s*(KiB|MiB|GiB|KB|MB|GB)", v, re.I)
                if m:
                    val = float(m.group(1))
                    u = m.group(2).lower()
                    kib = int(round(val * (1024 if u.startswith("m") else 1048576 if u.startswith("g") else 1)))
                    target = "L1" if lvl.startswith("L1") else lvl
                    lscpu_caches[target] = lscpu_caches.get(target, 0) + kib

    fms = ""
    if lscpu.get("CPU family") and lscpu.get("Model"):
        fms = "/".join(
            [
                lscpu.get("CPU family", "—"),
                lscpu.get("Model", "—"),
                lscpu.get("Stepping", "—"),
            ]
        )
    elif cpuinfo_text:
        cf = _kv_lines(cpuinfo_text)
        if cf.get("cpu family") and cf.get("model"):
            fms = f"{cf.get('cpu family')}/{cf.get('model')}/{cf.get('stepping', '—')}"

    sockets = []
    blocks = [b for b in re.split(r"\n(?=Handle )", dmi_type4_text or "") if "Processor Information" in b or "Socket Designation:" in b]
    total_sockets = max(1, len(blocks))
    for idx, block in enumerate(blocks):
        kv = _kv_lines(block)
        status_raw = kv.get("Status", "")
        if "Unpopulated" in status_raw:
            continue
        socket_name = kv.get("Socket Designation") or f"Socket {idx}"
        version = kv.get("Version") or lscpu.get("Model name") or "—"
        if version.lower() in ("not specified", "unknown", "none"):
            version = lscpu.get("Model name") or "—"
        manufacturer = kv.get("Manufacturer") or lscpu.get("Vendor ID") or "—"
        cores = kv.get("Core Count") or kv.get("Core Enabled") or lscpu.get("Core(s) per socket") or "—"
        threads = kv.get("Thread Count") or (
            str(int(cores) * int(lscpu["Thread(s) per core"]))
            if str(cores).isdigit() and str(lscpu.get("Thread(s) per core", "")).isdigit()
            else "—"
        )
        cur_mhz = re.sub(r"\s*MHz$", "", kv.get("Current Speed", ""), flags=re.I) or "—"
        max_mhz = re.sub(r"\s*MHz$", "", kv.get("Max Speed", ""), flags=re.I) or "—"
        ext_clk = re.sub(r"\s*MHz$", "", kv.get("External Clock", ""), flags=re.I) or "—"
        ident_id = kv.get("ID", "").replace(" ", "-") or "—"
        sock_key = socket_name.split()[0].split("-")[0].upper()
        c_map = caches_by_socket.get(sock_key) or {}
        l1 = c_map.get("L1") or (lscpu_caches.get("L1", 0) // total_sockets or None)
        l2 = c_map.get("L2") or (lscpu_caches.get("L2", 0) // total_sockets or None)
        l3 = c_map.get("L3") or (lscpu_caches.get("L3", 0) // total_sockets or None)
        enabled = "Enabled" in status_raw or status_raw == ""
        sockets.append(
            {
                "id": f"CPU{idx}",
                "socket": socket_name,
                "health": "OK" if enabled else status_raw,
                "model": version,
                "manufacturer": manufacturer,
                "architecture": lscpu.get("Architecture") or "x86_64",
                "instruction_set": "x86-64" if "64" in (lscpu.get("Architecture") or "x86_64") else lscpu.get("Architecture", "—"),
                "total_cores": cores,
                "total_threads": threads,
                "current_cores": kv.get("Core Enabled") or cores,
                "frequency_mhz": cur_mhz,
                "max_speed_mhz": max_mhz,
                "system_clock_mhz": ext_clk,
                "l1_cache_kib": str(l1) if l1 else "—",
                "l2_cache_kib": str(l2) if l2 else "—",
                "l3_cache_kib": str(l3) if l3 else "—",
                "family_model_step": fms or "—",
                "ident_registers": ident_id,
                "voltage": kv.get("Voltage") or "—",
                "state": "Enabled" if enabled else status_raw,
            }
        )
    if not sockets and lscpu:
        sockets.append(
            {
                "id": "CPU0",
                "socket": "Socket 0",
                "health": "OK",
                "model": lscpu.get("Model name") or "—",
                "manufacturer": lscpu.get("Vendor ID") or "—",
                "architecture": lscpu.get("Architecture") or "—",
                "instruction_set": "x86-64",
                "total_cores": lscpu.get("Core(s) per socket") or lscpu.get("CPU(s)") or "—",
                "total_threads": lscpu.get("CPU(s)") or "—",
                "current_cores": lscpu.get("Core(s) per socket") or "—",
                "frequency_mhz": lscpu.get("CPU MHz") or "—",
                "max_speed_mhz": lscpu.get("CPU max MHz") or "—",
                "system_clock_mhz": "—",
                "l1_cache_kib": str(lscpu_caches.get("L1") or "—"),
                "l2_cache_kib": str(lscpu_caches.get("L2") or "—"),
                "l3_cache_kib": str(lscpu_caches.get("L3") or "—"),
                "family_model_step": fms or "—",
                "ident_registers": "—",
                "voltage": "—",
                "state": "Enabled",
            }
        )
    return sockets


def parse_ipmi_lan_channel(channel, text):
    """Parse `ipmitool lan print <ch>` output into an OOB Ethernet interface record."""
    kv = _kv_lines(text)
    mac = (kv.get("MAC Address") or "").strip().upper()
    ip = (kv.get("IP Address") or "").strip()
    if not mac and not ip:
        return None
    mask = (kv.get("Subnet Mask") or "—").strip()
    gw = (kv.get("Default Gateway IP") or "—").strip()
    src = (kv.get("IP Address Source") or "—").strip()
    vlan = (kv.get("802.1q VLAN ID") or "Disabled").strip()
    iface_id = re.sub(r"[^0-9A-F]", "", mac) or f"LAN{channel}"
    is_internal = ip.startswith("169.254.")
    has_ip = bool(ip and ip not in ("0.0.0.0", "—"))
    return {
        "channel": channel,
        "id": iface_id,
        "name": "Host-BMC USB Interface" if is_internal else f"Manager Ethernet (Ch {channel})",
        "mac": mac or "—",
        "ipv4": ip if has_ip else "—",
        "netmask": mask if has_ip else "—",
        "gateway": gw if has_ip else "—",
        "source": src,
        "vlan": vlan,
        "link_status": "LinkUp" if has_ip else "NoLink",
        "is_internal": is_internal,
    }


def parse_ipmi_users(text):
    """Parse `ipmitool user list <ch>` table without touching credentials."""
    users = []
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or s.lower().startswith("id ") or s.startswith("--"):
            continue
        # ID  Name  Callin  Link Auth  IPMI Msg  Channel Priv Limit
        m = re.match(
            r"^(\d+)\s+(.*?)\s+(true|false)\s+(true|false)\s+(true|false)\s+([A-Z][A-Z0-9 _.-]+)$",
            s,
            re.I,
        )
        if not m:
            # Handle empty name slot: "1   true   false   false   NO ACCESS"
            m_empty = re.match(
                r"^(\d+)\s+(true|false)\s+(true|false)\s+(true|false)\s+([A-Z][A-Z0-9 _.-]+)$",
                s,
                re.I,
            )
            if not m_empty:
                continue
            continue
        uid, name, _callin, link_auth, ipmi_msg, priv = m.groups()
        name = name.strip()
        if not name or name.lower() in ("(Empty User)".lower(), "null"):
            continue
        priv_clean = priv.strip().upper()
        role_map = {
            "ADMINISTRATOR": "Administrator",
            "OPERATOR": "Operator",
            "USER": "User",
            "CALLBACK": "Callback",
            "OEM PROPRIETARY": "OEM",
            "NO ACCESS": "NoAccess",
        }
        enabled = ipmi_msg.lower() == "true" and priv_clean != "NO ACCESS"
        users.append(
            {
                "id": uid,
                "username": name,
                "role": role_map.get(priv_clean, priv.strip().title()),
                "ipmi_msg": ipmi_msg.lower() == "true",
                "link_auth": link_auth.lower() == "true",
                "enabled": enabled,
            }
        )
    return users


def _read_int(path):
    try:
        return int(Path(path).read_text(encoding="utf-8", errors="replace").strip())
    except Exception:
        return None


def _read_str(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        return ""


def collect_edac_memory(root=Path("/sys/devices/system/edac/mc")):
    """Collect in-band Linux EDAC memory controller & DIMM CE/UE counters (no BMC credentials needed)."""
    root = Path(root)
    result = {
        "available": False,
        "total_ce": 0,
        "total_ue": 0,
        "controllers": [],
        "dimms": [],
    }
    if not root.is_dir():
        return result
    mcs = sorted(p for p in root.glob("mc*") if p.is_dir() and re.match(r"^mc\d+$", p.name))
    if not mcs:
        return result
    result["available"] = True
    for mc in mcs:
        ce = _read_int(mc / "ce_count") or 0
        ue = _read_int(mc / "ue_count") or 0
        ce_noinfo = _read_int(mc / "ce_noinfo_count") or 0
        ue_noinfo = _read_int(mc / "ue_noinfo_count") or 0
        result["total_ce"] += ce
        result["total_ue"] += ue
        result["controllers"].append(
            {
                "mc": mc.name,
                "name": _read_str(mc / "mc_name"),
                "ce": ce,
                "ue": ue,
                "ce_noinfo": ce_noinfo,
                "ue_noinfo": ue_noinfo,
            }
        )
        # Modern EDAC exposes dimm* / rank* subdirectories with per-DIMM labels and counts
        for dimm in sorted(p for p in mc.iterdir() if p.is_dir() and re.match(r"^(dimm|rank)\d+$", p.name)):
            label = _read_str(dimm / "dimm_label")
            d_ce = _read_int(dimm / "dimm_ce_count")
            d_ue = _read_int(dimm / "dimm_ue_count")
            if d_ce is None and d_ue is None and not label:
                continue
            result["dimms"].append(
                {
                    "mc": mc.name,
                    "node": dimm.name,
                    "label": label,
                    "ce": d_ce or 0,
                    "ue": d_ue or 0,
                }
            )
    return result


def parse_ipmi_sel_memory(text):
    """Parse `ipmitool sel elist` output and extract Memory / ECC events."""
    events = []
    ce_events = 0
    ue_events = 0
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or "|" not in s:
            continue
        if not re.search(r"memory|ecc|dimm", s, re.I):
            continue
        parts = [p.strip() for p in s.split("|")]
        rec_id = parts[0] if len(parts) > 0 else ""
        date_str = parts[1] if len(parts) > 1 else ""
        time_str = parts[2] if len(parts) > 2 else ""
        sensor = parts[3] if len(parts) > 3 else ""
        desc = parts[4] if len(parts) > 4 else ""
        assertion = parts[5] if len(parts) > 5 else ""
        blob = f"{sensor} {desc} {assertion}".lower()
        if any(w in blob for w in ("uncorrectable", "multi-bit", "multibit", "fatal", "disabled")):
            level = "ue"
            ue_events += 1
        elif any(w in blob for w in ("correctable", "single-bit", "singlebit", "scrub", "ecc")):
            level = "ce"
            ce_events += 1
        else:
            level = "info"
        # Extract DIMM locator hint if present in sensor or description
        m_loc = re.search(r"\b((?:CPU\d+_)?(?:P\d+[-_])?DIMM[A-Z0-9_-]*)\b", f"{sensor} {desc}", re.I)
        events.append(
            {
                "id": rec_id,
                "time": f"{date_str} {time_str}".strip(),
                "sensor": sensor,
                "event": desc,
                "state": assertion,
                "level": level,
                "locator": m_loc.group(1) if m_loc else "",
            }
        )
    return {
        "available": True,
        "ce_events": ce_events,
        "ue_events": ue_events,
        "total_events": len(events),
        "events": events[-50:],
    }



def parse_bmc_summary(mc_text, fru_text="", oob_interfaces=()):
    kv = _kv_lines(mc_text)
    fw = kv.get("Firmware Revision") or ""
    # Extract auxiliary firmware lines following "Aux Firmware Rev Info"
    aux = []
    in_aux = False
    for line in (mc_text or "").splitlines():
        if "Aux Firmware Rev Info" in line:
            in_aux = True
            after = line.split(":", 1)[1].strip() if ":" in line else ""
            if after:
                aux.append(after)
            continue
        if in_aux:
            if ":" in line:
                break
            s = line.strip()
            if s:
                aux.append(s)
    bmc_ver = fw
    if fw and aux:
        bmc_ver = f"{fw} ({' '.join(aux[:2])})"
    cpld = ""
    for line in (fru_text or "").splitlines():
        m = re.search(r"CPLD[^:]*:\s*(\S+)", line, re.I)
        if m:
            cpld = m.group(1).strip()
            break
    primary_ip = ""
    for iface in oob_interfaces or ():
        ip = iface.get("ipv4") or ""
        if ip and ip != "—" and not iface.get("is_internal"):
            primary_ip = ip
            break
    if not primary_ip:
        for iface in oob_interfaces or ():
            ip = iface.get("ipv4") or ""
            if ip and ip != "—":
                primary_ip = ip
                break
    return {
        "bmc_ip": primary_ip or "—",
        "bmc_version": bmc_ver or "—",
        "cpld_version": cpld or "—",
        "ipmi_version": kv.get("IPMI Version") or "—",
        "manufacturer_id": kv.get("Manufacturer Name") or kv.get("Manufacturer ID") or "—",
        "product_id": kv.get("Product Name") or kv.get("Product ID") or "—",
        "device_available": kv.get("Device Available") or "",
    }


def export_scelnx_tool(tool_path, key_lookup=None):
    """Execute SCELNX_64 /o /s safely and return parsed NVRAM items + diagnostics."""
    tool = Path(tool_path)
    result = {
        "vendor_time": time.time(),
        "values": {},
        "items": [],
        "boot_entries": [],
    }
    with BIOS_LOCK, tempfile.TemporaryDirectory() as folder:
        out_file = Path(folder) / "setup.txt"
        proc = subprocess.run(
            [str(tool), "/o", "/s", str(out_file)],
            cwd=folder,
            timeout=45,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
        result["rc"] = proc.returncode
        if (
            proc.returncode
            or not out_file.is_file()
            or out_file.is_symlink()
            or out_file.stat().st_size > 32 * 1024**2
        ):
            hint = diagnose_scelnx_environment(proc.returncode, proc.stdout)
            msg = f"SCELNX 导出失败 (rc={proc.returncode})"
            if hint:
                msg += f" · {hint}"
            raise ValueError(msg[:240])
        data = out_file.read_bytes()
        encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
        parsed = parse_scelnx_nvram(data.decode(encoding, errors="replace"), key_lookup)
        if not parsed["values"]:
            raise ValueError("SCELNX 未解析到有效 Setup 参数")
        result["values"] = parsed["values"]
        result["items"] = parsed["items"]
        if parsed["boot_entries"]:
            result["boot_entries"] = parsed["boot_entries"]
        non_def = sum(1 for x in parsed["items"] if x.get("non_default"))
        key_cnt = sum(1 for x in parsed["items"] if x.get("is_key"))
        result["status"] = f"SCELNX 已解析 {len(parsed['values'])} 项（关键项 {key_cnt}，非默认 {non_def}）"
    return result


class BaseModelCollector:
    """Base collector class for an individual adapted server model."""

    profile_id = ""
    vendor_label = ""
    model_label = ""
    display_name = ""
    scelnx_candidates = ("/usr/sbin/SCELNX_64",)
    ipmi_lan_channels = (1, 8, 2)
    ipmi_user_channels = (1, 2)
    key_bios_specs = HYGON_AMI_KEY_BIOS

    @classmethod
    def matches(cls, vendor="", model="", board=""):
        raise NotImplementedError

    @classmethod
    def metadata(cls):
        return {
            "profile_id": cls.profile_id,
            "vendor_label": cls.vendor_label,
            "model_label": cls.model_label,
            "display_name": cls.display_name,
            "key_bios": [
                {"id": cid, "label": zh, "category": cat, "tip": tip}
                for cid, zh, cat, _aliases, tip in cls.key_bios_specs
            ],
        }

    def key_lookup(self):
        return _build_alias_lookup(self.key_bios_specs)

    def resolve_scelnx_binary(self):
        for candidate in self.scelnx_candidates:
            p = Path(candidate)
            if p.is_file() and not p.is_symlink():
                return p
            if p.is_file():
                return p
        return Path(self.scelnx_candidates[-1])

    def collect_bundled_bios(self):
        tool = self.resolve_scelnx_binary()
        res = {
            "vendor_time": time.time(),
            "values": {},
            "items": [],
            "source": f"pxe-scelnx ({self.display_name})",
            "profile_id": self.profile_id,
        }
        try:
            if os.uname().machine != "x86_64" or not tool.is_file():
                raise ValueError("当前架构或镜像未内置 SCELNX_64")
            res["vendor_sha256"] = hashlib.sha256(tool.read_bytes()).hexdigest()
            exported = export_scelnx_tool(tool, self.key_lookup())
            res.update(exported)
        except Exception as e:
            res["status"] = str(e)[:240]
        return res

    def collect_ipmi_oob(self, run_fn, mc_info=None, fru_info=None):
        oob = []
        seen = set()
        working_lan_ch = None
        for ch in self.ipmi_lan_channels:
            reply = run_fn(["ipmitool", "lan", "print", str(ch)], 6)
            if reply.get("rc") != 0:
                continue
            parsed = parse_ipmi_lan_channel(ch, reply.get("text", ""))
            if not parsed:
                continue
            dedup_key = (parsed["mac"], parsed["ipv4"])
            if dedup_key in seen and parsed["ipv4"] == "—":
                continue
            seen.add(dedup_key)
            oob.append(parsed)
            if working_lan_ch is None and not parsed["is_internal"]:
                working_lan_ch = ch
        users = []
        user_channel = None
        user_channels = (
            (working_lan_ch,) + tuple(c for c in self.ipmi_user_channels if c != working_lan_ch)
            if working_lan_ch
            else self.ipmi_user_channels
        )
        for ch in user_channels + tuple(c for c in (8,) if c not in user_channels):
            reply = run_fn(["ipmitool", "user", "list", str(ch)], 6)
            if reply.get("rc") == 0:
                users = parse_ipmi_users(reply.get("text", ""))
                if users:
                    user_channel = ch
                    break
        summary = parse_bmc_summary(
            (mc_info or {}).get("text", ""),
            (fru_info or {}).get("text", ""),
            oob,
        )
        if user_channel is not None:
            summary["user_channel"] = user_channel
        summary["configured_users"] = [u["username"] for u in users]
        return {
            "oob_interfaces": oob,
            "bmc_users": users,
            "bmc_summary": summary,
        }

    def collect_memory_ecc(self, run_fn, edac_root=Path("/sys/devices/system/edac/mc")):
        """Collect in-band passwordless memory ECC health via Linux EDAC + IPMI SEL."""
        edac = collect_edac_memory(edac_root)
        sel = {
            "available": False,
            "ce_events": 0,
            "ue_events": 0,
            "total_events": 0,
            "events": [],
        }
        reply = run_fn(["ipmitool", "sel", "elist"], 8)
        if reply.get("rc") == 0:
            sel = parse_ipmi_sel_memory(reply.get("text", ""))
        total_ue = edac["total_ue"] + sel["ue_events"]
        total_ce = edac["total_ce"] + sel["ce_events"]
        if total_ue > 0:
            status = "error"
        elif total_ce > 0:
            status = "warn"
        elif edac["available"] or sel["available"]:
            status = "ok"
        else:
            status = "unknown"
        return {
            "memory_ecc": {
                "status": status,
                "total_ce": total_ce,
                "total_ue": total_ue,
                "edac": edac,
                "sel": sel,
            }
        }

    def collect_raid_props(self, run_fn, raid_raw):
        """Query extra RAID controller configuration properties (BootDrive, FDO, JBOD, ForeignAutoImport, Personality)."""
        props = {}
        if not isinstance(raid_raw, dict):
            return {"raid_props": props}
        for tool in ("storcli64", "storcli", "storcli2", "perccli64", "perccli"):
            base_reply = raid_raw.get(tool)
            if not base_reply:
                continue
            try:
                parsed = json.loads(_cmd_text(base_reply))
            except Exception:
                continue
            has_ctrl = any(
                (c.get("Command Status") or {}).get("Status") == "Success"
                and (
                    (c.get("Command Status") or {}).get("Controller") is not None
                    or ((c.get("Response Data") or {}).get("Basics") or {}).get("Controller") is not None
                )
                for c in (parsed.get("Controllers") or [])
                if isinstance(c, dict)
            )
            if not has_ctrl:
                continue
            t_props = {}
            for key, subcmd in (
                ("bootdrive", ["show", "bootdrive", "J"]),
                ("fdo", ["show", "deviceorderbyfirmware", "J"]),
                ("jbod", ["show", "jbod", "J"]),
                ("foreignautoimport", ["show", "foreignautoimport", "J"]),
                ("personality", ["show", "personality", "J"]),
            ):
                rep = run_fn([tool, "/call"] + subcmd, 15)
                if key == "fdo":
                    txt_low = _cmd_text(rep).lower()
                    if rep.get("rc") != 0 and "un-supported" not in txt_low and "unsupported" not in txt_low:
                        alt = run_fn([tool, "/call", "show", "fdo", "J"], 15)
                        if alt.get("rc") == 0 or "ctrl_prop" in _cmd_text(alt).lower():
                            rep = alt
                t_props[key] = rep
            t_props["fall"] = run_fn([tool, "/call/fall", "show", "J"], 15)
            props[tool] = t_props
        return {"raid_props": props}


def _cmd_text(val):
    if isinstance(val, dict):
        return str(val.get("text") or val.get("stdout") or "")
    return str(val or "")


def decode_raid_cache_policy(cache_str="", read_pol="", write_pol="", io_pol=""):
    """Decode MegaRAID VD Cache shorthand (e.g. RWBD, NRWTD, AWBC) and explicit VD properties."""
    code = str(cache_str or "").strip()
    up = code.upper()
    rp = str(read_pol or "").strip()
    wp = str(write_pol or "").strip()
    iop = str(io_pol or "").strip()
    if not rp and up:
        if "NORA" in up or up.startswith("NR"):
            rp = "NoReadAhead (NR)"
        elif "ARA" in up or up.startswith("AR"):
            rp = "AdaptiveReadAhead (ARA)"
        elif up.startswith("R"):
            rp = "ReadAhead (RA)"
    if not wp and up:
        if "AWB" in up or "FWB" in up:
            wp = "AlwaysWriteBack (AWB)"
        elif "WB" in up:
            wp = "WriteBack (WB)"
        elif "WT" in up:
            wp = "WriteThrough (WT)"
    if not iop and up:
        if up.endswith("C"):
            iop = "CachedIO (C)"
        elif up.endswith("D"):
            iop = "DirectIO (D)"
    parts = [x for x in (rp, wp, iop) if x]
    if code and parts:
        summary = f"{code} ({' / '.join(parts)})"
    elif code:
        summary = code
    elif parts:
        summary = " / ".join(parts)
    else:
        summary = "—"
    return {
        "code": code or "—",
        "read_policy": rp or "—",
        "write_policy": wp or "—",
        "io_policy": iop or "—",
        "summary": summary,
    }


def _parse_storcli_prop_reply(reply, prop_kind):
    """Extract {controller_id_str: value_str} from a `storcli /call show <prop> J` response."""
    out = {}
    txt = _cmd_text(reply).strip()
    if not txt:
        return out
    try:
        raw = json.loads(txt)
    except Exception:
        return out
    for c in raw.get("Controllers") or []:
        if not isinstance(c, dict):
            continue
        st = c.get("Command Status") or {}
        rd = c.get("Response Data") or {}
        cid = st.get("Controller")
        if cid is None:
            cid = (rd.get("Basics") or {}).get("Controller")
        if cid is None:
            continue
        ckey = str(cid)
        status_str = str(st.get("Status") or "")
        desc = str(st.get("Description") or "").strip()
        desc_low = desc.lower()

        if prop_kind == "fall":
            fcfg = rd.get("FOREIGN CONFIGURATION") or rd.get("Foreign Configuration")
            if isinstance(fcfg, list) and fcfg:
                out[ckey] = f"存在外部配置 ({len(fcfg)} 盘)"
            elif status_str == "Success" or "no foreign" in desc_low or "0 foreign" in desc_low:
                out[ckey] = "无"
            continue

        val = ""
        cprops = rd.get("Controller Properties")
        if isinstance(cprops, list):
            vals = []
            for item in cprops:
                if not isinstance(item, dict):
                    continue
                v = item.get("Value")
                if v is None:
                    v = item.get("Status")
                if v is not None and str(v).strip() != "":
                    vals.append(str(v).strip())
            if vals:
                val = vals[0]
        elif isinstance(cprops, dict):
            for k, v in cprops.items():
                if v is not None and str(v).strip() != "":
                    val = str(v).strip()
                    break

        if not val and isinstance(rd, dict):
            for k, v in rd.items():
                if k == "Controller Properties":
                    continue
                if isinstance(v, (str, int, float)) and str(v).strip():
                    val = str(v).strip()
                    break
                if isinstance(v, dict):
                    for sk in ("Current Personality", "Boot Drive", "BootDrive", "Value", "Mode", "Status"):
                        if v.get(sk) is not None and str(v.get(sk)).strip():
                            val = str(v.get(sk)).strip()
                            break
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    first = v[0]
                    for sk in ("Value", "Boot Drive", "VD", "PD", "Drive", "Current Personality"):
                        if first.get(sk) is not None and str(first.get(sk)).strip():
                            val = f"{sk}:{first[sk]}" if sk in ("VD", "PD") else str(first[sk]).strip()
                            break

        if not val:
            if prop_kind == "bootdrive" and status_str == "Success" and (
                "not set" in desc_low or "no boot" in desc_low or "none" in desc_low
            ):
                val = "未设置 (None)"
            elif status_str == "Failure" and (
                "un-supported" in desc_low or "unsupported" in desc_low or "not supported" in desc_low
            ):
                val = "不支持"

        if val:
            out[ckey] = val
    return out


def parse_raid_details(inv):
    """Parse RAID controller firmware, configuration (BootDrive, FDO, JBOD, policies), VDs, and PDs."""
    if not isinstance(inv, dict):
        return {"controllers": [], "volumes": [], "physical_drives": []}
    raid_raw = inv.get("raid") or {}
    raid_props = inv.get("raid_props") or {}

    prop_maps = {}
    for tool, tdict in raid_props.items():
        if not isinstance(tdict, dict):
            continue
        prop_maps[tool] = {
            kind: _parse_storcli_prop_reply(rep, kind)
            for kind, rep in tdict.items()
        }

    ctrls = {}
    vds = {}
    pds = {}

    for key, res in raid_raw.items():
        if key in ("ssacli", "arcconf"):
            label = key + (" /c1" if key == "arcconf" else "")
            slot = ""
            flds = {}

            def flush_legacy():
                if not slot or not flds:
                    return
                dtype = flds.get("device type", "")
                if dtype and not re.search(r"hard drive|disk|ssd", dtype, re.I):
                    return
                pos = flds.get("reported location") or slot
                model = (flds.get("model") or "").strip()
                fw = (
                    flds.get("firmware revision")
                    or flds.get("firmware")
                    or flds.get("firmware version")
                    or ""
                ).strip()
                sn = (flds.get("serial number") or "").strip()
                pds[f"{label} {pos}"] = {
                    "ctrl": label,
                    "slot": pos,
                    "model": re.sub(r"\s+", " ", model),
                    "serial": sn,
                    "firmware": fw,
                    "protocol": (flds.get("interface type") or "").strip(),
                    "media": (flds.get("media type") or "").strip(),
                    "size": (flds.get("size") or flds.get("total size") or "").strip(),
                    "state": (flds.get("status") or flds.get("state") or "").strip(),
                }

            for line in _cmd_text(res).splitlines():
                m_ad = re.match(r"^\s*(.*Smart Array.*? in Slot \S+)", line, re.I)
                m_st = re.match(r"^\s*(?:physicaldrive\s+|Device\s*#)(\S+)", line, re.I)
                if m_ad or m_st or re.match(r"^\s*(?:logicaldrive|array\s+\S+|unassigned|Enclosure\s+\d+)", line, re.I):
                    flush_legacy()
                    flds = {}
                    slot = m_st.group(1) if m_st else ""
                    if m_ad:
                        label = f"{key} {m_ad.group(1)}"
                elif slot and ":" in line:
                    k, v = line.split(":", 1)
                    flds[k.strip().lower()] = v.strip()
            flush_legacy()
            continue

        try:
            raw = json.loads(_cmd_text(res))
        except Exception:
            continue
        tool_base = key.split("_")[0]
        t_pmap = prop_maps.get(tool_base) or {}

        for c in raw.get("Controllers") or []:
            if not isinstance(c, dict):
                continue
            st = c.get("Command Status") or {}
            rd = c.get("Response Data") or {}
            cid = st.get("Controller")
            if cid is None:
                cid = (rd.get("Basics") or {}).get("Controller")
            if cid is None or st.get("Status") == "Failure":
                continue
            cid_str = str(cid)
            short_ctrl = f"/c{cid_str}"
            ctrl_key = f"{tool_base} {short_ctrl}"

            if ctrl_key not in ctrls:
                ctrls[ctrl_key] = {
                    "key": ctrl_key,
                    "ctrl": short_ctrl,
                    "tool": tool_base,
                    "model": "",
                    "serial": "",
                    "pci": "",
                    "fw_package": "",
                    "fw_version": "",
                    "bios_version": "",
                    "nvdata_version": "",
                    "driver": "",
                    "personality": "",
                    "bootdrive": "",
                    "fdo": "",
                    "jbod": "",
                    "foreign_auto_import": "",
                    "foreign_state": "",
                    "autoconfig": "",
                    "default_write_policy": "",
                    "default_read_policy": "",
                    "default_strip_size": "",
                    "cache_when_bbu_bad": "",
                    "enable_bios": "",
                    "stop_bios_on_error": "",
                    "boot_pinned_cache": "",
                    "auto_rebuild": "",
                    "rebuild_rate": "",
                    "bgi_rate": "",
                    "patrol_read": "",
                    "consistency_check": "",
                    "coercion_mode": "",
                    "direct_pd_mapping": "",
                    "uncertified_drives": "",
                    "secure_boot": "",
                    "cachevault": "",
                }
            entry = ctrls[ctrl_key]

            basics = rd.get("Basics") or {}
            ver = rd.get("Version") or {}
            status_blk = rd.get("Status") or {}
            defaults = rd.get("Defaults") or {}
            boot_blk = rd.get("Boot") or {}
            policies = rd.get("Policies") or {}
            sched = rd.get("Scheduled Tasks") or {}
            autocfg = rd.get("AutoConfig Information") or {}
            sec_boot = rd.get("Secure Boot") or {}
            hwcfg = rd.get("HwCfg") or {}
            cv_list = rd.get("Cachevault_Info") or []

            def set_if(field, val):
                s = str(val).strip() if val is not None else ""
                if s and not entry.get(field):
                    entry[field] = s

            set_if("model", basics.get("Model"))
            set_if("serial", basics.get("Serial Number"))
            set_if("pci", basics.get("PCI Address"))
            set_if("fw_package", ver.get("Firmware Package Build") or ver.get("FW Package Build"))
            set_if("fw_version", ver.get("Firmware Version"))
            set_if("bios_version", ver.get("Bios Version"))
            set_if("nvdata_version", ver.get("NVDATA Version"))
            drv = " ".join(x for x in (str(ver.get("Driver Name") or "").strip(), str(ver.get("Driver Version") or "").strip()) if x)
            set_if("driver", drv)

            set_if("personality", (t_pmap.get("personality") or {}).get(cid_str) or status_blk.get("Current Personality") or basics.get("Current Personality"))
            set_if("bootdrive", (t_pmap.get("bootdrive") or {}).get(cid_str))
            set_if("fdo", (t_pmap.get("fdo") or {}).get(cid_str))
            set_if("jbod", (t_pmap.get("jbod") or {}).get(cid_str))
            set_if("foreign_auto_import", (t_pmap.get("foreignautoimport") or {}).get(cid_str) or defaults.get("Auto Enhanced Import"))
            set_if("foreign_state", (t_pmap.get("fall") or {}).get(cid_str))
            set_if("autoconfig", autocfg.get("AutoConfig"))
            set_if("default_write_policy", defaults.get("Write Policy"))
            set_if("default_read_policy", defaults.get("Read Policy"))
            set_if("default_strip_size", defaults.get("Strip Size"))
            set_if("cache_when_bbu_bad", defaults.get("Cache When BBU Bad"))
            set_if("enable_bios", boot_blk.get("Enable BIOS"))
            set_if("stop_bios_on_error", boot_blk.get("Stop BIOS on Error"))
            set_if("boot_pinned_cache", boot_blk.get("Allow Boot with Preserved Cache"))
            set_if("auto_rebuild", policies.get("Auto Rebuild"))
            for p_row in policies.get("Policies Table") or []:
                if not isinstance(p_row, dict):
                    continue
                pname = str(p_row.get("Policy") or "").strip().lower()
                pcur = str(p_row.get("Current") or "").strip()
                if pname == "rebuild rate":
                    set_if("rebuild_rate", pcur)
                elif pname == "bgi rate":
                    set_if("bgi_rate", pcur)
            set_if("patrol_read", sched.get("Patrol Read Reoccurrence"))
            set_if("consistency_check", sched.get("Consistency Check Reoccurrence"))
            set_if("coercion_mode", policies.get("Drive Coercion Mode") or defaults.get("Coercion Mode"))
            set_if("direct_pd_mapping", defaults.get("Direct PD Mapping"))
            set_if("uncertified_drives", defaults.get("Un-Certified Hard Disk Drives"))
            set_if("secure_boot", sec_boot.get("Secure Boot Enabled"))
            if isinstance(cv_list, list) and cv_list and isinstance(cv_list[0], dict):
                cv0 = cv_list[0]
                cv_txt = " ".join(x for x in (str(cv0.get("Model") or "").strip(), f"({cv0.get('State')})" if cv0.get("State") else "") if x)
                set_if("cachevault", cv_txt)
            elif hwcfg.get("BBU"):
                set_if("cachevault", f"BBU: {hwcfg.get('BBU')}")

            # Physical & Virtual drive lists
            lists = list(rd.items())
            for path_k, info_v in list(rd.items()):
                m_det = re.match(r"^Drive /c(\d+)(?:/e(\d+))?/s(\d+) - Detailed Information$", path_k, re.I)
                if m_det and m_det.group(1) == cid_str and info_v:
                    loc = f"{m_det.group(2) or ''}:{m_det.group(3)}"
                    lists.append((re.sub(r" - Detailed Information$", "", path_k, flags=re.I), [{"EID:Slt": loc}]))

            for lname, lval in lists:
                if not isinstance(lval, list):
                    continue
                for disk in lval:
                    if not isinstance(disk, dict):
                        continue
                    slot = disk.get("EID:Slt")
                    group = disk.get("DG/VD")
                    if slot is not None:
                        pk = f"{ctrl_key} {slot}"
                        old_p = pds.get(pk) or {}
                        enc, _, slt = str(slot).partition(":")
                        det = (
                            rd.get(f"Drive /c{cid_str}/e{enc}/s{slt} - Detailed Information")
                            or rd.get(f"{lname} - Detailed Information")
                            or {}
                        )
                        merged = {}
                        if isinstance(det, dict):
                            for sub in det.values():
                                if isinstance(sub, dict):
                                    merged.update(sub)
                        merged.update(disk)

                        def pick_p(*klist):
                            for kk in klist:
                                vv = merged.get(kk)
                                if vv is not None and str(vv).strip() != "":
                                    return str(vv).strip()
                            return ""

                        model_s = re.sub(r"\s+", " ", pick_p("Model Number", "Model Number ", "Model") or old_p.get("model", ""))
                        pds[pk] = {
                            "ctrl": short_ctrl,
                            "ctrl_key": ctrl_key,
                            "slot": str(slot),
                            "model": model_s,
                            "serial": pick_p("SN", "Serial Number", "Serial number") or old_p.get("serial", ""),
                            "firmware": pick_p("Firmware Revision", "Firmware Version", "FW Rev", "Firmware revision") or old_p.get("firmware", ""),
                            "protocol": pick_p("Intf", "Interface", "Interface Type") or old_p.get("protocol", ""),
                            "media": pick_p("Med", "Media Type", "Media") or old_p.get("media", ""),
                            "size": pick_p("Size", "Raw size", "Raw Size", "Coerced size") or old_p.get("size", ""),
                            "state": pick_p("State", "Drive State") or old_p.get("state", ""),
                        }

                    if group is not None:
                        vd_num = str(group).split("/")[1] if "/" in str(group) else str(group)
                        vk = f"{ctrl_key} {group}"
                        old_v = vds.get(vk) or {}
                        vprop = rd.get(f"VD{vd_num} Properties") or rd.get(f"VD {vd_num} Properties") or {}
                        cache_raw = str(disk.get("Cache") or old_v.get("cache_code") or "").strip()
                        pol = decode_raid_cache_policy(
                            cache_raw,
                            vprop.get("Current Read Policy") or vprop.get("Read Policy") or "",
                            vprop.get("Current Write Policy") or vprop.get("Write Policy") or "",
                            vprop.get("IO Policy") or vprop.get("Current Cache Policy") or "",
                        )
                        boot_vd = str(vprop.get("Boot VD") if vprop.get("Boot VD") is not None else old_v.get("boot_vd", "")).strip()
                        if boot_vd.lower() in ("yes", "true", "on", "1") and not entry.get("bootdrive"):
                            entry["bootdrive"] = f"VD:{vd_num}"
                        vds[vk] = {
                            "ctrl": short_ctrl,
                            "ctrl_key": ctrl_key,
                            "dg_vd": str(group),
                            "vd_id": f"{short_ctrl}/v{vd_num}",
                            "raid_level": str(disk.get("TYPE") or old_v.get("raid_level") or "—").strip(),
                            "size": str(disk.get("Size") or old_v.get("size") or "—").strip(),
                            "state": str(disk.get("State") or old_v.get("state") or "—").strip(),
                            "cache_code": pol["code"],
                            "read_policy": pol["read_policy"],
                            "write_policy": pol["write_policy"],
                            "io_policy": pol["io_policy"],
                            "policy_summary": pol["summary"],
                            "disk_cache": str(vprop.get("Disk Cache Policy") or old_v.get("disk_cache") or "—").strip(),
                            "strip_size": str(vprop.get("Strip Size") or old_v.get("strip_size") or "—").strip(),
                            "access": str(disk.get("Access") or vprop.get("Current Access Policy") or old_v.get("access") or "—").strip(),
                            "boot_vd": boot_vd or "—",
                        }

    # Backfill Boot VD flag on VDs if controller bootdrive is VD:<n>
    for vk, vitem in vds.items():
        c_entry = ctrls.get(vitem["ctrl_key"])
        if c_entry and c_entry.get("bootdrive") and vitem.get("boot_vd") in ("", "—"):
            bd = c_entry["bootdrive"].upper().replace(" ", "")
            vd_num = vitem["vd_id"].split("/v")[-1]
            if bd in (f"VD:{vd_num}", f"VD{vd_num}", f"/C{c_entry['ctrl'][2:]}/V{vd_num}"):
                vitem["boot_vd"] = "Yes"

    return {
        "controllers": list(ctrls.values()),
        "volumes": list(vds.values()),
        "physical_drives": list(pds.values()),
    }


def extract_disk_firmwares(inv, raid_parsed=None):
    """Extract {disk_model: firmware_version} across RAID PDs and OS/NVMe SMART disks."""
    if not isinstance(inv, dict):
        return {}
    raid_parsed = raid_parsed or parse_raid_details(inv)
    by_model = {}
    seen_sn = set()

    def record(model_raw, fw_raw, sn_raw=""):
        m = re.sub(r"\s+", " ", str(model_raw or "").strip())
        fw = str(fw_raw or "").strip()
        sn = str(sn_raw or "").strip()
        if not m or m == "—" or not fw or fw == "—":
            return
        if re.search(r"virtual|qemu|vmware|ramdisk|loop", m, re.I):
            return
        if sn:
            if sn in seen_sn:
                return
            seen_sn.add(sn)
        by_model.setdefault(m, set()).add(fw)

    for pd in raid_parsed.get("physical_drives") or []:
        record(pd.get("model"), pd.get("firmware"), pd.get("serial"))

    smart_map = inv.get("smart") if isinstance(inv.get("smart"), dict) else {}
    for blk in (inv.get("disks") or {}).get("blockdevices") or []:
        if not isinstance(blk, dict) or blk.get("type") != "disk":
            continue
        path = blk.get("path") or (f"/dev/{blk['name']}" if blk.get("name") else "")
        sm = smart_map.get(path) if isinstance(smart_map.get(path), dict) else {}
        model = blk.get("model") or sm.get("model_name") or ""
        fw = sm.get("firmware_version") or blk.get("rev") or ""
        sn = blk.get("serial") or sm.get("serial_number") or ""
        record(model, fw, sn)

    for nv in (inv.get("nvme") or {}).get("Devices") or []:
        if isinstance(nv, dict):
            record(nv.get("ModelNumber"), nv.get("Firmware"), nv.get("SerialNumber"))

    out = {}
    for m in sorted(by_model):
        fws = sorted(by_model[m])
        out[m] = fws[0] if len(fws) == 1 else f"{' / '.join(fws)} (混用)"
    return out


def extract_nic_firmwares(inv):
    """Extract {nic_adapter_model: firmware_version} across bound netdevs and unbound PCIe NICs (e.g. wxtool)."""
    if not isinstance(inv, dict):
        return {}
    pci_devs = {
        str(p.get("bdf")): p
        for p in (inv.get("pci_devices") or [])
        if isinstance(p, dict) and p.get("bdf")
    }
    pci_lines = _cmd_text(inv.get("pci")).splitlines()

    def lspci_desc(bdf):
        if not bdf:
            return ""
        short = bdf[5:] if bdf.startswith("0000:") else bdf
        for line in pci_lines:
            if line.startswith(bdf + " ") or line.startswith(short + " "):
                return line.split(": ", 1)[1].strip() if ": " in line else line.strip()
        return ""

    vendor_by_bdf = {}
    for rec in inv.get("nic_vendor") or []:
        if not isinstance(rec, dict) or not rec.get("pci"):
            continue
        fmap = {}
        for pair in rec.get("fields") or []:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                fmap[str(pair[0]).strip().lower()] = str(pair[1]).strip()
        vendor_by_bdf.setdefault(str(rec["pci"]), {}).update(fmap)

    cards = {}

    def register_bdf(bdf, driver="", ethtool_fw="", fallback_name=""):
        bus_key = re.sub(r"\.[0-7]$", "", bdf) if bdf else f"net-{fallback_name}"
        pci = pci_devs.get(bdf) or {}
        vfields = vendor_by_bdf.get(bdf) or {}
        desc = lspci_desc(bdf)
        # Clean lspci description (strip revision suffix like "(rev 03)")
        clean_desc = re.sub(r"\s*\(rev [0-9a-fA-F]+\)\s*$", "", desc).strip()
        clean_desc = re.sub(r"^Ethernet controller:\s*", "", clean_desc, flags=re.I).strip()
        model = (
            vfields.get("part number")
            or vfields.get("device type")
            or clean_desc
            or vfields.get("image_name")
            or driver
            or fallback_name
        )
        if driver and model and driver.lower() not in model.lower() and len(model) < 48:
            model_label = f"{model} ({driver})"
        else:
            model_label = model
        fw = (
            vfields.get("fw version")
            or vfields.get("firmware version")
            or ethtool_fw
            or ""
        ).strip()
        if bus_key not in cards:
            cards[bus_key] = {"model": model_label, "fw": fw}
        else:
            if fw and not cards[bus_key]["fw"]:
                cards[bus_key]["fw"] = fw
            if model_label and not cards[bus_key]["model"]:
                cards[bus_key]["model"] = model_label

    covered_bdfs = set()
    for n in inv.get("network") or []:
        if not isinstance(n, dict):
            continue
        et = _kv_lines(_cmd_text(n.get("driver_firmware")))
        bdf = (et.get("bus-info") or ((inv.get("links") or {}).get(n.get("name") or "") or {}).get("bus") or "").strip()
        drv = (et.get("driver") or "").strip()
        fw = (et.get("firmware-version") or "").strip()
        if bdf:
            covered_bdfs.add(bdf)
        register_bdf(bdf, driver=drv, ethtool_fw=fw, fallback_name=n.get("name") or "")

    for bdf, p in sorted(pci_devs.items()):
        cls_str = str(p.get("class") or "").lower()
        if bdf in covered_bdfs:
            continue
        if cls_str.startswith("0x02") or bdf in vendor_by_bdf:
            register_bdf(bdf, driver=str(p.get("driver") or "").strip())

    for bdf in sorted(vendor_by_bdf):
        if bdf not in covered_bdfs and bdf not in pci_devs:
            register_bdf(bdf)

    by_model = {}
    for c in cards.values():
        m = re.sub(r"\s+", " ", str(c.get("model") or "").strip())
        fw = str(c.get("fw") or "").strip()
        if m and fw and fw != "—":
            by_model.setdefault(m, set()).add(fw)

    out = {}
    for m in sorted(by_model):
        fws = sorted(by_model[m])
        out[m] = fws[0] if len(fws) == 1 else f"{' / '.join(fws)} (混用)"
    return out



class SumaR6240H0Collector(BaseModelCollector):
    """Dedicated hardware & SCELNX_64 BIOS collector for 中科可控 R6240H0."""

    profile_id = "suma-r6240h0"
    vendor_label = "中科可控 (Suma)"
    model_label = "R6240H0"
    display_name = "中科可控 R6240H0"
    scelnx_candidates = (
        "/usr/sbin/SCELNX_64_R6240H0",
        "/usr/sbin/SCELNX_64",
    )
    # R6240H0 exposes dedicated MGMT on channel 1 and internal USB Host-BMC on channel 8.
    ipmi_lan_channels = (1, 8, 2)
    ipmi_user_channels = (1, 2)

    @classmethod
    def matches(cls, vendor="", model="", board=""):
        m = f"{model} {board}".upper().replace("_", "-")
        if "R6240H0" not in m:
            return False
        v = str(vendor or "").strip().lower()
        if not v or any(w in v for w in ("suma", "可控", "sugon", "dawning", "曙光", "hygon")):
            return True
        return "R6240H0" in str(model or "").upper()


class SugonH620G30Collector(BaseModelCollector):
    """Dedicated hardware & SCELNX_64 BIOS collector for 曙光 H620-G30."""

    profile_id = "sugon-h620-g30"
    vendor_label = "曙光 (Sugon)"
    model_label = "H620-G30"
    display_name = "曙光 H620-G30"
    scelnx_candidates = (
        "/usr/sbin/SCELNX_64_H620_G30",
        "/usr/sbin/SCELNX_64",
    )
    ipmi_lan_channels = (1, 2, 8)
    ipmi_user_channels = (1, 2)

    @classmethod
    def matches(cls, vendor="", model="", board=""):
        m = re.sub(r"[\s_]+", "-", f"{model} {board}".upper())
        if "H620-G30" not in m and "H620G30" not in m.replace("-", ""):
            return False
        v = str(vendor or "").strip().lower()
        if not v or any(w in v for w in ("sugon", "dawning", "曙光", "suma", "可控", "hygon")):
            return True
        return "H620" in str(model or "").upper()


COLLECTORS = (
    SumaR6240H0Collector,
    SugonH620G30Collector,
)

PROFILE_MAP = {cls.profile_id: cls for cls in COLLECTORS}


def supported_models():
    return [cls.metadata() for cls in COLLECTORS]


def supported_names_text():
    return "、".join(cls.display_name for cls in COLLECTORS)


def match_collector(vendor="", model="", board=""):
    for cls in COLLECTORS:
        if cls.matches(vendor, model, board):
            return cls()
    return None


def resolve_inventory_profile(inv):
    if not isinstance(inv, dict):
        return None
    vendor = inv.get("vendor") or ""
    model = inv.get("model") or ""
    board = (inv.get("system") or {}).get("board_name") or ""
    col = match_collector(vendor, model, board)
    if col:
        return col
    pid = inv.get("profile_id") or ""
    if pid in PROFILE_MAP:
        return PROFILE_MAP[pid]()
    return None


def require_supported_inventory(inv, action="硬件抓取"):
    col = resolve_inventory_profile(inv)
    if not col:
        v = str((inv or {}).get("vendor") or "").strip()
        m = str((inv or {}).get("model") or "").strip()
        label = " ".join(x for x in (v, m) if x) or "未识别机型"
        raise ValueError(
            f"当前机型（{label}）不在后端{action}支持范围内；目前仅支持：{supported_names_text()}"
        )
    return col

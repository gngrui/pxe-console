"""BIOS golden baselines and multi-device hardware/BIOS diff engine.

Strictly scoped to adapted server profiles in agent.profiles (currently
Suma R6240H0 and Sugon H620-G30).
"""

import json
import re
import time
from agent import profiles as hw_profiles


def init(c):
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS bios_baselines(
            id INTEGER PRIMARY KEY,
            profile_id TEXT NOT NULL,
            name TEXT NOT NULL,
            source_serial TEXT,
            bios_version TEXT,
            is_default INTEGER NOT NULL DEFAULT 0,
            values_json TEXT NOT NULL,
            components_json TEXT NOT NULL DEFAULT '{}',
            created REAL NOT NULL,
            UNIQUE(profile_id, name)
        )
        """
    )
    cols = {r[1] for r in c.execute("PRAGMA table_info(bios_baselines)").fetchall()}
    if "components_json" not in cols:
        c.execute("ALTER TABLE bios_baselines ADD COLUMN components_json TEXT NOT NULL DEFAULT '{}'")


COMPONENT_CATEGORIES = (
    ("system_fw", "整机固件"),
    ("raid_fw", "RAID 卡固件"),
    ("raid_cfg", "RAID 卡配置"),
    ("raid_vd", "RAID 组读写策略"),
    ("disk_fw", "硬盘固件"),
    ("nic_fw", "网卡固件"),
)


def extract_bios_values(inv):
    """Extract {parameter: current_value} from a supported device inventory."""
    if not isinstance(inv, dict):
        return {}
    lb = inv.get("local_bios") or {}
    vals = lb.get("values")
    if isinstance(vals, dict) and vals:
        return {
            str(k)[:160]: str(v)[:240]
            for k, v in vals.items()
            if k and not hw_profiles.SENSITIVE_RE.search(str(k))
        }
    rf_bios = (inv.get("redfish") or {}).get("bios")
    if isinstance(rf_bios, dict) and rf_bios:
        return {
            str(k)[:160]: str(v)[:240]
            for k, v in rf_bios.items()
            if k and not hw_profiles.SENSITIVE_RE.search(str(k))
        }
    attrs = lb.get("attributes")
    if isinstance(attrs, list) and attrs:
        return {
            str(a.get("name"))[:160]: str(a.get("value", ""))[:240]
            for a in attrs
            if isinstance(a, dict)
            and a.get("name")
            and not hw_profiles.SENSITIVE_RE.search(str(a.get("name")))
        }
    bp = inv.get("bios_params")
    if isinstance(bp, dict) and bp:
        return {
            str(k).split("/")[-1][:160]: str(v)[:240]
            for k, v in bp.items()
            if k and not hw_profiles.SENSITIVE_RE.search(str(k))
        }
    return {}


def _mem_summary(inv):
    text = ((inv.get("memory") or {}).get("text") or "") if isinstance(inv.get("memory"), dict) else ""
    count = 0
    total_mib = 0
    for block in re.split(r"\n(?=Handle )", text):
        if "Memory Device" not in block:
            continue
        m = re.search(r"^\s*Size:\s*(\d+)\s*(MB|MiB|GB|GiB)", block, re.M | re.I)
        if not m:
            continue
        count += 1
        num = int(m.group(1))
        unit = m.group(2).lower()
        total_mib += num * (1024 if unit.startswith("g") else 1)
    if not count:
        return "—"
    gib = round(total_mib / 1024)
    return f"{count} 条 / {gib} GiB"


def _bmc_ver(inv):
    s = (inv.get("bmc_summary") or {}).get("bmc_version")
    if s and s != "—":
        return s
    bmc_txt = ((inv.get("bmc") or {}).get("text") or "") if isinstance(inv.get("bmc"), dict) else ""
    for line in bmc_txt.splitlines():
        if "Firmware Revision" in line and ":" in line:
            return line.split(":", 1)[1].strip() or "—"
    return "—"


def extract_hardware_components(inv):
    """Extract non-BIOS golden baseline dimensions: system FW, RAID FW/config/VD policies, disk FW, NIC FW."""
    if not isinstance(inv, dict):
        return {k: {} for k, _ in COMPONENT_CATEGORIES}

    def put(target, key, val):
        s = str(val or "").strip()
        if s and s != "—":
            target[str(key)[:160]] = s[:240]

    sys_fw = {}
    put(sys_fw, "BIOS 固件版本", inv.get("bios_version"))
    put(sys_fw, "BMC 固件版本", _bmc_ver(inv))
    put(sys_fw, "CPLD 固件版本", (inv.get("bmc_summary") or {}).get("cpld_version"))
    put(sys_fw, "CPU 微码版本", inv.get("microcode"))
    put(sys_fw, "系统引导模式", inv.get("boot_mode") or (inv.get("local_bios") or {}).get("mode"))

    raid_parsed = hw_profiles.parse_raid_details(inv)
    raid_fw = {}
    raid_cfg = {}
    for c in raid_parsed.get("controllers") or []:
        pfx = c.get("ctrl") or c.get("key") or "/c0"
        put(raid_fw, f"{pfx} · 控制器型号", c.get("model"))
        put(raid_fw, f"{pfx} · Firmware Package", c.get("fw_package"))
        put(raid_fw, f"{pfx} · Firmware Version", c.get("fw_version"))
        put(raid_fw, f"{pfx} · RAID BIOS 版本", c.get("bios_version"))
        put(raid_fw, f"{pfx} · NVDATA 版本", c.get("nvdata_version"))

        put(raid_cfg, f"{pfx} · 工作模式 (Personality)", c.get("personality"))
        put(raid_cfg, f"{pfx} · 启动盘 (BootDrive)", c.get("bootdrive"))
        put(raid_cfg, f"{pfx} · 固件设备顺序 (FDO)", c.get("fdo"))
        put(raid_cfg, f"{pfx} · JBOD 模式", c.get("jbod"))
        put(raid_cfg, f"{pfx} · 外部配置自动导入 (ForeignAutoImport)", c.get("foreign_auto_import"))
        put(raid_cfg, f"{pfx} · 外部配置状态 (Foreign)", c.get("foreign_state"))
        put(raid_cfg, f"{pfx} · AutoConfig 策略", c.get("autoconfig"))
        put(raid_cfg, f"{pfx} · 默认写策略 (Default Write)", c.get("default_write_policy"))
        put(raid_cfg, f"{pfx} · 默认读策略 (Default Read)", c.get("default_read_policy"))
        put(raid_cfg, f"{pfx} · 默认条带 (Default Strip)", c.get("default_strip_size"))
        put(raid_cfg, f"{pfx} · BBU 故障写缓存", c.get("cache_when_bbu_bad"))
        put(raid_cfg, f"{pfx} · RAID OPROM/BIOS", c.get("enable_bios"))
        put(raid_cfg, f"{pfx} · 错误暂停启动 (Stop on Error)", c.get("stop_bios_on_error"))
        put(raid_cfg, f"{pfx} · 自动重构 (Auto Rebuild)", c.get("auto_rebuild"))
        put(raid_cfg, f"{pfx} · Rebuild 速率", c.get("rebuild_rate"))
        put(raid_cfg, f"{pfx} · BGI 速率", c.get("bgi_rate"))
        put(raid_cfg, f"{pfx} · 巡检读周期 (Patrol Read)", c.get("patrol_read"))
        put(raid_cfg, f"{pfx} · 一致性校验周期 (CC)", c.get("consistency_check"))
        put(raid_cfg, f"{pfx} · Direct PD Mapping", c.get("direct_pd_mapping"))
        put(raid_cfg, f"{pfx} · 控制器 Secure Boot", c.get("secure_boot"))

    raid_vd = {}
    for v in raid_parsed.get("volumes") or []:
        vpfx = f"{v.get('vd_id') or 'VD'} ({v.get('dg_vd') or ''})".strip()
        put(raid_vd, f"{vpfx} · RAID 级别", v.get("raid_level"))
        put(raid_vd, f"{vpfx} · 读策略 (Read Policy)", v.get("read_policy"))
        put(raid_vd, f"{vpfx} · 写策略 (Write Policy)", v.get("write_policy"))
        put(raid_vd, f"{vpfx} · IO 策略 (IO Policy)", v.get("io_policy"))
        put(raid_vd, f"{vpfx} · 缓存策略码 (Cache)", v.get("cache_code"))
        put(raid_vd, f"{vpfx} · 磁盘缓存 (Disk Cache)", v.get("disk_cache"))
        put(raid_vd, f"{vpfx} · 条带大小 (Strip Size)", v.get("strip_size"))
        put(raid_vd, f"{vpfx} · 访问策略 (Access)", v.get("access"))
        put(raid_vd, f"{vpfx} · 启动卷 (BootDrive/BootVD)", v.get("boot_vd"))

    disk_fw = hw_profiles.extract_disk_firmwares(inv, raid_parsed)
    nic_fw = hw_profiles.extract_nic_firmwares(inv)

    return {
        "system_fw": sys_fw,
        "raid_fw": raid_fw,
        "raid_cfg": raid_cfg,
        "raid_vd": raid_vd,
        "disk_fw": disk_fw,
        "nic_fw": nic_fw,
    }


def _normalize_components(raw_comp, fallback_bios_ver=""):
    out = {k: {} for k, _ in COMPONENT_CATEGORIES}
    if isinstance(raw_comp, dict):
        for sec, _label in COMPONENT_CATEGORIES:
            sub = raw_comp.get(sec)
            if isinstance(sub, dict):
                out[sec] = {
                    str(k).strip()[:160]: str(v).strip()[:240]
                    for k, v in sub.items()
                    if str(k).strip() and str(v).strip() and str(v).strip() != "—"
                }
    if fallback_bios_ver and fallback_bios_ver != "—" and "BIOS 固件版本" not in out["system_fw"]:
        out["system_fw"]["BIOS 固件版本"] = fallback_bios_ver
    return out


def extract_firmware_summary(inv, collector):
    sockets = inv.get("cpu_sockets") or []
    if sockets:
        cpu_str = f"{len(sockets)}x {sockets[0].get('model', '—')}"
    else:
        cpu_txt = ((inv.get("cpu") or {}).get("text") or "") if isinstance(inv.get("cpu"), dict) else ""
        m_name = ""
        for line in cpu_txt.splitlines():
            if line.startswith("Model name:"):
                m_name = line.split(":", 1)[1].strip()
                break
        cpu_str = m_name or "—"
    return [
        ("适配机型", collector.display_name),
        ("BIOS 版本", inv.get("bios_version") or "—"),
        ("BMC 固件版本", _bmc_ver(inv)),
        ("CPLD 版本", (inv.get("bmc_summary") or {}).get("cpld_version") or "—"),
        ("CPU 微码", inv.get("microcode") or "—"),
        ("处理器配置", cpu_str),
        ("内存总量", _mem_summary(inv)),
        ("启动模式", inv.get("boot_mode") or (inv.get("local_bios") or {}).get("mode") or "—"),
    ]


def baselines_for_profile(c, profile_id):
    if profile_id not in hw_profiles.PROFILE_MAP:
        return []
    rows = c.execute(
        "SELECT id,profile_id,name,source_serial,bios_version,is_default,values_json,components_json,created "
        "FROM bios_baselines WHERE profile_id=? ORDER BY is_default DESC, created DESC",
        (profile_id,),
    ).fetchall()
    out = []
    for r in rows:
        vals = json.loads(r["values_json"])
        raw_comp = json.loads(r["components_json"] or "{}") if r["components_json"] else {}
        comps = _normalize_components(raw_comp, r["bios_version"] or "")
        comp_cnt = sum(len(v) for v in comps.values())
        out.append(
            {
                "id": r["id"],
                "profile_id": r["profile_id"],
                "name": r["name"],
                "source_serial": r["source_serial"] or "",
                "bios_version": r["bios_version"] or "",
                "is_default": bool(r["is_default"]),
                "item_count": len(vals),
                "component_count": comp_cnt,
                "values": vals,
                "components": comps,
                "created": r["created"],
            }
        )
    return out


def strip_unsupported_inventory(inv):
    """Ensure backend never exposes deep hardware scrape fields for unadapted models."""
    col = hw_profiles.resolve_inventory_profile(inv)
    if col:
        inv["profile_id"] = col.profile_id
        inv["profile_name"] = col.display_name
        inv["inspection_supported"] = True
        inv.pop("inspection_notice", None)
        return inv, col
    vendor = str(inv.get("vendor") or "").strip()
    model = str(inv.get("model") or "").strip()
    label = " ".join(x for x in (vendor, model) if x) or "未识别机型"
    keep_keys = {
        "serial",
        "uuid",
        "board_serial",
        "hostname",
        "image",
        "arch",
        "model",
        "vendor",
        "bios_version",
        "boot_id",
        "ssh_host_key",
        "agent_version",
        "release",
        "heartbeat_interval",
        "scan_received",
        "scan_seconds",
        "scan_id",
        "disks",
        "network",
        "addresses",
        "clone",
    }
    cleaned = {k: v for k, v in inv.items() if k in keep_keys}
    # Strip ethtool deep firmware text on unadapted models while keeping MAC/state for UI list
    if isinstance(cleaned.get("network"), list):
        cleaned["network"] = [
            {k: n[k] for k in ("name", "mac", "state", "speed") if k in n}
            for n in cleaned["network"]
            if isinstance(n, dict)
        ]
    cleaned.update(
        profile_id="",
        profile_name="",
        inspection_supported=False,
        inspection_notice=f"当前机型（{label}）不在后端硬件抓取支持范围内；目前仅针对 {hw_profiles.supported_names_text()} 开放硬件参数抓取",
    )
    return cleaned, None


def handle(c, b):
    op = b.get("op", "list")
    if op == "list":
        pid = b.get("profile_id", "")
        if pid:
            if pid not in hw_profiles.PROFILE_MAP:
                raise ValueError("不支持的机型标识")
            items = baselines_for_profile(c, pid)
        else:
            items = []
            for k in hw_profiles.PROFILE_MAP:
                items.extend(baselines_for_profile(c, k))
        return {
            "supported_models": hw_profiles.supported_models(),
            "baselines": items,
        }

    if op == "save":
        name = str(b.get("name") or "").strip()
        if not name or len(name) > 64 or not name.isprintable():
            raise ValueError("基线名称应为 1–64 个可打印字符")
        dev_id = b.get("device_id")
        source_sn = ""
        bios_ver = ""
        if dev_id:
            row = c.execute("SELECT serial,inventory FROM devices WHERE id=?", (str(dev_id),)).fetchone()
            if not row:
                raise ValueError("设备不存在")
            inv = json.loads(row["inventory"])
            col = hw_profiles.require_supported_inventory(inv, "黄金基线保存")
            pid = col.profile_id
            source_sn = row["serial"] or inv.get("serial") or ""
            bios_ver = inv.get("bios_version") or ""
            values = extract_bios_values(inv)
            components = extract_hardware_components(inv)
        else:
            pid = str(b.get("profile_id") or "").strip()
            if pid not in hw_profiles.PROFILE_MAP:
                raise ValueError("仅支持保存中科可控 R6240H0 或曙光 H620-G30 的机型基线")
            raw_vals = b.get("values")
            if raw_vals is not None and not isinstance(raw_vals, dict):
                raise ValueError("基线参数格式无效")
            values = {
                str(k).strip()[:160]: str(v).strip()[:240]
                for k, v in (raw_vals or {}).items()
                if str(k).strip() and not hw_profiles.SENSITIVE_RE.search(str(k))
            }
            bios_ver = str(b.get("bios_version") or "")[:64]
            source_sn = str(b.get("source_serial") or "")[:64]
            components = _normalize_components(b.get("components"), bios_ver)
        if not values and not any(components.values()):
            raise ValueError("未找到可用的 BIOS、固件或 RAID 参数，请先对该机型执行硬件扫描")
        c.execute("BEGIN IMMEDIATE")
        has_default = c.execute(
            "SELECT 1 FROM bios_baselines WHERE profile_id=? AND is_default=1",
            (pid,),
        ).fetchone()
        make_default = 1 if (b.get("set_default", True) or not has_default) else 0
        if make_default:
            c.execute("UPDATE bios_baselines SET is_default=0 WHERE profile_id=?", (pid,))
        now = time.time()
        c.execute(
            """
            INSERT INTO bios_baselines(profile_id,name,source_serial,bios_version,is_default,values_json,components_json,created)
            VALUES(?,?,?,?,?,?,?,?)
            ON CONFLICT(profile_id,name) DO UPDATE SET
                source_serial=excluded.source_serial,
                bios_version=excluded.bios_version,
                is_default=excluded.is_default,
                values_json=excluded.values_json,
                components_json=excluded.components_json,
                created=excluded.created
            """,
            (
                pid,
                name,
                source_sn,
                bios_ver,
                make_default,
                json.dumps(values, ensure_ascii=False),
                json.dumps(components, ensure_ascii=False),
                now,
            ),
        )
        return {"ok": True, "baselines": baselines_for_profile(c, pid)}

    if op == "set_default":
        bid = int(b["id"])
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT profile_id FROM bios_baselines WHERE id=?", (bid,)).fetchone()
        if not row:
            raise ValueError("基线不存在")
        pid = row["profile_id"]
        c.execute("UPDATE bios_baselines SET is_default=0 WHERE profile_id=?", (pid,))
        if not b.get("clear"):
            c.execute("UPDATE bios_baselines SET is_default=1 WHERE id=?", (bid,))
        return {"ok": True, "baselines": baselines_for_profile(c, pid)}

    if op == "delete":
        bid = int(b["id"])
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT profile_id FROM bios_baselines WHERE id=?", (bid,)).fetchone()
        if not row:
            raise ValueError("基线不存在")
        pid = row["profile_id"]
        c.execute("DELETE FROM bios_baselines WHERE id=?", (bid,))
        return {"ok": True, "baselines": baselines_for_profile(c, pid)}

    if op == "compare":
        ids = b.get("ids")
        if not isinstance(ids, list) or not 1 <= len(ids) <= 50 or not all(isinstance(x, str) for x in ids):
            raise ValueError("请选择 1–50 台已适配机型设备进行对比")
        devices = []
        bios_maps = []
        fw_maps = []
        comp_maps = []
        profile_ids = set()
        for did in dict.fromkeys(ids):
            row = c.execute("SELECT id,ip,serial,seen,inventory FROM devices WHERE id=?", (did,)).fetchone()
            if not row:
                raise ValueError("所选设备不存在，请刷新列表")
            inv = json.loads(row["inventory"])
            col = hw_profiles.require_supported_inventory(inv, "多机 BIOS、固件与 RAID 对比")
            profile_ids.add(col.profile_id)
            bmap = extract_bios_values(inv)
            fmap = dict(extract_firmware_summary(inv, col))
            cmap = extract_hardware_components(inv)
            devices.append(
                {
                    "id": row["id"],
                    "ip": row["ip"],
                    "serial": row["serial"],
                    "profile_id": col.profile_id,
                    "profile_name": col.display_name,
                    "bios_version": inv.get("bios_version") or "—",
                    "bios_count": len(bmap),
                    "scan_received": inv.get("scan_received"),
                }
            )
            bios_maps.append(bmap)
            fw_maps.append(fmap)
            comp_maps.append(cmap)

        baseline = None
        base_vals = {}
        base_comps = {k: {} for k, _ in COMPONENT_CATEGORIES}
        req_bid = b.get("baseline_id")
        brow = None
        if req_bid:
            brow = c.execute("SELECT * FROM bios_baselines WHERE id=?", (int(req_bid),)).fetchone()
            if not brow:
                raise ValueError("所选基线不存在")
        elif len(profile_ids) == 1:
            only_pid = next(iter(profile_ids))
            brow = c.execute(
                "SELECT * FROM bios_baselines WHERE profile_id=? AND is_default=1 LIMIT 1",
                (only_pid,),
            ).fetchone()
        if brow:
            base_vals = json.loads(brow["values_json"])
            raw_bc = json.loads(brow["components_json"] or "{}") if brow["components_json"] else {}
            base_comps = _normalize_components(raw_bc, brow["bios_version"] or "")
            baseline = {
                "id": brow["id"],
                "name": brow["name"],
                "profile_id": brow["profile_id"],
                "bios_version": brow["bios_version"] or "—",
                "source_serial": brow["source_serial"] or "—",
                "components": base_comps,
            }

        fw_labels = [
            "适配机型",
            "BIOS 版本",
            "BMC 固件版本",
            "CPLD 版本",
            "CPU 微码",
            "处理器配置",
            "内存总量",
            "启动模式",
        ]
        fw_base_lookup = {
            "BIOS 版本": base_comps["system_fw"].get("BIOS 固件版本") or (baseline["bios_version"] if baseline else ""),
            "BMC 固件版本": base_comps["system_fw"].get("BMC 固件版本", ""),
            "CPLD 版本": base_comps["system_fw"].get("CPLD 固件版本", ""),
            "CPU 微码": base_comps["system_fw"].get("CPU 微码版本", ""),
            "启动模式": base_comps["system_fw"].get("系统引导模式", ""),
        }
        firmware_rows = []
        legacy_fw_diff = 0
        for label in fw_labels:
            vals = [fm.get(label, "—") for fm in fw_maps]
            b_val = fw_base_lookup.get(label, "") if baseline else ""
            distinct = {v for v in vals}
            has_diff = len(distinct) > 1 or bool(b_val and b_val != "—" and any(v != b_val for v in vals))
            if has_diff and label != "适配机型":
                legacy_fw_diff += 1
            firmware_rows.append(
                {
                    "label": label,
                    "baseline": b_val or ("—" if baseline else ""),
                    "values": vals,
                    "has_diff": has_diff,
                }
            )

        component_rows = []
        per_dev_comp_dev = [0] * len(devices)
        diff_comp_count = 0
        for sec_id, cat_label in COMPONENT_CATEGORIES:
            base_sec = base_comps.get(sec_id) or {}
            # Preserve natural discovery order for keys while covering all devices and baseline
            seen_k = {}
            for k in base_sec:
                seen_k[k] = None
            for cm in comp_maps:
                for k in (cm.get(sec_id) or {}):
                    seen_k[k] = None
            for key in seen_k:
                vals = [(cm.get(sec_id) or {}).get(key, "—") for cm in comp_maps]
                has_base = bool(baseline and key in base_sec and base_sec[key] and base_sec[key] != "—")
                b_val = base_sec[key] if has_base else ("—" if baseline else "")
                mismatches = [
                    bool((has_base and v != b_val) or "(混用)" in str(v))
                    for v in vals
                ]
                for idx, mm in enumerate(mismatches):
                    if mm:
                        per_dev_comp_dev[idx] += 1
                has_diff = len(set(vals)) > 1 or any(mismatches)
                if has_diff:
                    diff_comp_count += 1
                component_rows.append(
                    {
                        "section": sec_id,
                        "category": cat_label,
                        "key": key,
                        "baseline": b_val,
                        "values": vals,
                        "mismatches": mismatches,
                        "has_diff": has_diff,
                    }
                )

        all_keys = sorted(set().union(*(m.keys() for m in bios_maps), base_vals.keys()))
        bios_rows = []
        per_dev_dev = [0] * len(devices)
        diff_bios_count = 0
        for key in all_keys:
            vals = [m.get(key, "—") for m in bios_maps]
            b_val = base_vals.get(key, "") if baseline else ""
            mismatches = [
                bool(baseline and key in base_vals and v != b_val)
                for v in vals
            ]
            for idx, mm in enumerate(mismatches):
                if mm:
                    per_dev_dev[idx] += 1
            has_diff = len(set(vals)) > 1 or any(mismatches)
            if has_diff:
                diff_bios_count += 1
            meta = hw_profiles.classify_bios_item(key)
            bios_rows.append(
                {
                    "key": key,
                    "zh_label": meta["zh_label"],
                    "category": meta["category"],
                    "is_key": meta["is_key"],
                    "tip": meta["tip"],
                    "baseline": b_val if (baseline and key in base_vals) else ("—" if baseline else ""),
                    "values": vals,
                    "mismatches": mismatches,
                    "has_diff": has_diff,
                }
            )
        bios_rows.sort(key=lambda r: (not r["has_diff"], not r["is_key"], r["category"], r["key"]))
        total_devs = [per_dev_dev[i] + per_dev_comp_dev[i] for i in range(len(devices))]
        return {
            "devices": devices,
            "baseline": baseline,
            "firmware_rows": firmware_rows,
            "component_rows": component_rows,
            "bios_rows": bios_rows,
            "summary": {
                "total_bios_keys": len(bios_rows),
                "diff_bios_keys": diff_bios_count,
                "total_component_keys": len(component_rows),
                "diff_component_keys": diff_comp_count,
                "diff_firmware_keys": max(legacy_fw_diff, diff_comp_count),
                "per_device_deviations": per_dev_dev,
                "per_device_component_deviations": per_dev_comp_dev,
                "per_device_total_deviations": total_devs,
            },
        }

    raise ValueError("未知基线操作")

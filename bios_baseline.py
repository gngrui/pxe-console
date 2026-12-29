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
            created REAL NOT NULL,
            UNIQUE(profile_id, name)
        )
        """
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
        "SELECT id,profile_id,name,source_serial,bios_version,is_default,values_json,created "
        "FROM bios_baselines WHERE profile_id=? ORDER BY is_default DESC, created DESC",
        (profile_id,),
    ).fetchall()
    out = []
    for r in rows:
        vals = json.loads(r["values_json"])
        out.append(
            {
                "id": r["id"],
                "profile_id": r["profile_id"],
                "name": r["name"],
                "source_serial": r["source_serial"] or "",
                "bios_version": r["bios_version"] or "",
                "is_default": bool(r["is_default"]),
                "item_count": len(vals),
                "values": vals,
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
            col = hw_profiles.require_supported_inventory(inv, "BIOS 基线保存")
            pid = col.profile_id
            source_sn = row["serial"] or inv.get("serial") or ""
            bios_ver = inv.get("bios_version") or ""
            values = extract_bios_values(inv)
        else:
            pid = str(b.get("profile_id") or "").strip()
            if pid not in hw_profiles.PROFILE_MAP:
                raise ValueError("仅支持保存中科可控 R6240H0 或曙光 H620-G30 的机型基线")
            raw_vals = b.get("values")
            if not isinstance(raw_vals, dict):
                raise ValueError("基线参数格式无效")
            values = {
                str(k).strip()[:160]: str(v).strip()[:240]
                for k, v in raw_vals.items()
                if str(k).strip() and not hw_profiles.SENSITIVE_RE.search(str(k))
            }
            bios_ver = str(b.get("bios_version") or "")[:64]
            source_sn = str(b.get("source_serial") or "")[:64]
        if not values:
            raise ValueError("未找到可用的 BIOS 参数，请先对该机型执行 SCELNX 硬件扫描")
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
            INSERT INTO bios_baselines(profile_id,name,source_serial,bios_version,is_default,values_json,created)
            VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(profile_id,name) DO UPDATE SET
                source_serial=excluded.source_serial,
                bios_version=excluded.bios_version,
                is_default=excluded.is_default,
                values_json=excluded.values_json,
                created=excluded.created
            """,
            (pid, name, source_sn, bios_ver, make_default, json.dumps(values, ensure_ascii=False), now),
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
        profile_ids = set()
        for did in dict.fromkeys(ids):
            row = c.execute("SELECT id,ip,serial,seen,inventory FROM devices WHERE id=?", (did,)).fetchone()
            if not row:
                raise ValueError("所选设备不存在，请刷新列表")
            inv = json.loads(row["inventory"])
            col = hw_profiles.require_supported_inventory(inv, "多机 BIOS 与固件对比")
            profile_ids.add(col.profile_id)
            bmap = extract_bios_values(inv)
            fmap = dict(extract_firmware_summary(inv, col))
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

        baseline = None
        base_vals = {}
        req_bid = b.get("baseline_id")
        if req_bid:
            brow = c.execute("SELECT * FROM bios_baselines WHERE id=?", (int(req_bid),)).fetchone()
            if not brow:
                raise ValueError("所选基线不存在")
            base_vals = json.loads(brow["values_json"])
            baseline = {
                "id": brow["id"],
                "name": brow["name"],
                "profile_id": brow["profile_id"],
                "bios_version": brow["bios_version"] or "—",
                "source_serial": brow["source_serial"] or "—",
            }
        elif len(profile_ids) == 1:
            only_pid = next(iter(profile_ids))
            brow = c.execute(
                "SELECT * FROM bios_baselines WHERE profile_id=? AND is_default=1 LIMIT 1",
                (only_pid,),
            ).fetchone()
            if brow:
                base_vals = json.loads(brow["values_json"])
                baseline = {
                    "id": brow["id"],
                    "name": brow["name"],
                    "profile_id": brow["profile_id"],
                    "bios_version": brow["bios_version"] or "—",
                    "source_serial": brow["source_serial"] or "—",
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
        firmware_rows = []
        diff_fw_count = 0
        for label in fw_labels:
            vals = [fm.get(label, "—") for fm in fw_maps]
            b_val = baseline["bios_version"] if (baseline and label == "BIOS 版本") else ""
            distinct = {v for v in vals}
            has_diff = len(distinct) > 1 or bool(b_val and b_val != "—" and any(v != b_val for v in vals))
            if has_diff and label != "适配机型":
                diff_fw_count += 1
            firmware_rows.append(
                {
                    "label": label,
                    "baseline": b_val,
                    "values": vals,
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
        return {
            "devices": devices,
            "baseline": baseline,
            "firmware_rows": firmware_rows,
            "bios_rows": bios_rows,
            "summary": {
                "total_bios_keys": len(bios_rows),
                "diff_bios_keys": diff_bios_count,
                "diff_firmware_keys": diff_fw_count,
                "per_device_deviations": per_dev_dev,
            },
        }

    raise ValueError("未知基线操作")

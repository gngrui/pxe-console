"""End-to-end tests for per-model hardware collectors (R6240H0 & H620-G30),
deep SCELNX_64 parsing, in-band IPMI OOB/users, BIOS golden baselines,
backend model gating, and inspection report HTML rendering.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from agent import agent as pxe_agent
from agent import profiles as hw_profiles

BASE = Path(__file__).resolve().parent

# 1. Per-model collector matching & strict gating
assert hw_profiles.match_collector("Suma", "R6240H0").profile_id == "suma-r6240h0"
assert hw_profiles.match_collector("中科可控", "Suma R6240H0").profile_id == "suma-r6240h0"
assert hw_profiles.match_collector("Sugon", "H620-G30").profile_id == "sugon-h620-g30"
assert hw_profiles.match_collector("Dawning Information", "H620-G30-S").profile_id == "sugon-h620-g30"
assert hw_profiles.match_collector("曙光", "H620_G30").profile_id == "sugon-h620-g30"

# Unadapted models MUST NOT match
assert hw_profiles.match_collector("Dell Inc.", "PowerEdge R750") is None
assert hw_profiles.match_collector("Inspur", "NF5280M6") is None
assert hw_profiles.match_collector("QEMU", "Standard PC") is None
assert hw_profiles.match_collector("Suma", "R6240A0") is None

# 2. Deep SCELNX_64 NVRAM parser
SCELNX_SAMPLE = """
// AMI SCELNX_64 NVRAM Script Fixture
Setup Question  = SMT Control
Help String     = Toggle Simultaneous Multithreading on all physical cores.
                  Requires warm reset to take effect.
Map String      = CbsCpuSmtCtrl
Token           = 701A // Do NOT change this line
Offset          = 0042
Width           = 01
BIOS Default    = [01]Auto
Options         = [00]Disabled  // Move "*" to the desired Option
                 *[01]Enabled

Setup Question  = Global C-state Control
Map String      = CbsCmnCpuGlobalCstateCtrl
Token           = 7020 // Do NOT change this line
BIOS Default    = [03]Auto
Options         = *[00]Disabled
                  [01]Enabled
                  [03]Auto

Setup Question  = IRConfig
Map String      = IRConfig
Token           = 0105
BIOS Default    = [00]RX & TX0 / TX1
Options         = *[00]RX & TX0 / TX1
                  [01]Disabled

Setup Question  = BIOSHotKeySupport
Map String      = BIOSHotKeySupport
Token           = 0201
BIOS Default    = [01]Enabled
Options         = *[01]Enabled

Setup Question  = Setup Prompt Timeout
Help String     = Seconds to wait for setup hotkey.
Token           = 0012
BIOS Default    = <5>
Value           = <3>

Setup Question  = HostAdministratorPassword
Value           = <TopSecret123>

Setup Question  = SETUP006
Value           = UEFI: B41D00F00 PXE IP4 Mellanox Network Adapter - E8:61:1F:50:D7:41,0x0004,true;UEFI: B63D00F00 PXE IP4 Intel I350,0x0008,false;
"""

parsed = hw_profiles.parse_scelnx_nvram(SCELNX_SAMPLE)
assert parsed["values"]["SMT Control"] == "Enabled"
assert parsed["values"]["Global C-state Control"] == "Disabled"
# Single '/' inside option value must NOT be truncated
assert parsed["values"]["IRConfig"] == "RX & TX0 / TX1"
# 'BIOSHotKeySupport' must NOT be falsely dropped by 'key' filter, while Password MUST be redacted
assert parsed["values"]["BIOSHotKeySupport"] == "Enabled"
assert "HostAdministratorPassword" not in parsed["values"]
assert "TopSecret123" not in json.dumps(parsed)
assert parsed["values"]["Setup Prompt Timeout"] == "3"

smt_item = next(x for x in parsed["items"] if x["question"] == "SMT Control")
assert smt_item["is_key"] is True
assert smt_item["zh_label"] == "SMT 超线程控制"
assert smt_item["default"] == "Auto"
assert smt_item["non_default"] is True
assert smt_item["options"] == ["Disabled", "Enabled"]
assert "Requires warm reset" in smt_item["help"]

assert len(parsed["boot_entries"]) == 2
assert parsed["boot_entries"][0]["boot_id"] == "0x0004"
assert parsed["boot_entries"][0]["enabled"] is True
assert parsed["boot_entries"][1]["enabled"] is False
print("PASS SCELNX_64 deep parser, key dictionary, slash preservation, boot sequence, redaction")

# 3. Per-socket CPU & In-band IPMI OOB + BMC AccountService parsers
DMI_T4 = """Handle 0x0040, DMI type 4, 48 bytes
Processor Information
\tSocket Designation: CPU0
\tManufacturer: Hygon
\tID: 22 0F 90 00 FF FB 8B 17
\tVersion: Hygon C86 7380 32-core Processor
\tVoltage: 1.2 V
\tExternal Clock: 100 MHz
\tMax Speed: 3300 MHz
\tCurrent Speed: 2200 MHz
\tStatus: Populated, Enabled
\tCore Count: 32
\tCore Enabled: 32
\tThread Count: 64

Handle 0x0041, DMI type 4, 48 bytes
Processor Information
\tSocket Designation: CPU1
\tManufacturer: Hygon
\tID: 22 0F 90 00 FF FB 8B 17
\tVersion: Hygon C86 7380 32-core Processor
\tExternal Clock: 100 MHz
\tCurrent Speed: 2200 MHz
\tStatus: Populated, Enabled
\tCore Count: 32
\tThread Count: 64
"""
DMI_T7 = """Handle 0x0030, DMI type 7, 27 bytes
Cache Information
\tSocket Designation: CPU0 L1 Cache
\tInstalled Size: 3072 kB
Handle 0x0031, DMI type 7, 27 bytes
Cache Information
\tSocket Designation: CPU0 L2 Cache
\tInstalled Size: 16 MB
Handle 0x0032, DMI type 7, 27 bytes
Cache Information
\tSocket Designation: CPU0 L3 Cache
\tInstalled Size: 64 MB
"""
LSCPU = "Architecture: x86_64\nCPU family: 24\nModel: 2\nStepping: 2\n"
sockets = hw_profiles.parse_cpu_sockets(DMI_T4, LSCPU, DMI_T7)
assert len(sockets) == 2
assert sockets[0]["model"] == "Hygon C86 7380 32-core Processor"
assert sockets[0]["l1_cache_kib"] == "3072"
assert sockets[0]["l2_cache_kib"] == "16384"
assert sockets[0]["l3_cache_kib"] == "65536"
assert sockets[0]["family_model_step"] == "24/2/2"

LAN1 = """IP Address Source       : Static Address
IP Address              : 131.108.6.155
Subnet Mask             : 255.255.255.192
MAC Address             : e8:61:1f:4f:d6:f2
Default Gateway IP      : 131.108.6.190
802.1q VLAN ID          : Disabled
"""
LAN8 = """IP Address Source       : Static Address
IP Address              : 169.254.0.17
Subnet Mask             : 255.255.240.0
MAC Address             : 46:e9:26:fc:08:9c
Default Gateway IP      : 0.0.0.0
"""
USERS = """ID  Name             Callin  Link Auth  IPMI Msg   Channel Priv Limit
1                    true    false      false      NO ACCESS
2   admin            true    true       true       ADMINISTRATOR
3   sysadminsh       false   true       true       ADMINISTRATOR
4   readonly         true    false      true       USER
"""
MC = "Firmware Revision         : 3.80\nIPMI Version              : 2.0\nAux Firmware Rev Info     : \n    0x0c05\n"
oob1 = hw_profiles.parse_ipmi_lan_channel(1, LAN1)
oob8 = hw_profiles.parse_ipmi_lan_channel(8, LAN8)
assert oob1["ipv4"] == "131.108.6.155" and oob1["id"] == "E8611F4FD6F2" and not oob1["is_internal"]
assert oob8["ipv4"] == "169.254.0.17" and oob8["is_internal"] is True
users = hw_profiles.parse_ipmi_users(USERS)
assert [u["username"] for u in users] == ["admin", "sysadminsh", "readonly"]
assert users[0]["role"] == "Administrator" and users[0]["enabled"] is True
bmc_sum = hw_profiles.parse_bmc_summary(MC, "Board Extra: CPLD: 1.6\n", [oob1, oob8])
assert bmc_sum["bmc_ip"] == "131.108.6.155"
assert "3.80" in bmc_sum["bmc_version"] and bmc_sum["cpld_version"] == "1.6"
print("PASS CPU per-socket cache parser and in-band IPMI OOB + BMC user parser")

# 4. Agent collect() model gating: unadapted models MUST NOT invoke deep hardware commands
called_cmds = []


def fake_run(args, timeout=20):
    called_cmds.append(args[0])
    if args[0] == "lsblk":
        return {"rc": 0, "text": '{"blockdevices":[{"name":"sda","path":"/dev/sda","type":"disk","size":1000}]}'}
    if args[0] == "ip":
        return {"rc": 0, "text": "[]"}
    return {"rc": 0, "text": ""}


def fake_read_unsupported(p):
    s = str(p)
    if s.endswith("sys_vendor"):
        return "Dell Inc."
    if s.endswith("product_name"):
        return "PowerEdge R750"
    if s.endswith("product_serial"):
        return "DELL-SN-99"
    return "stub"


with patch.object(pxe_agent, "run", side_effect=fake_run), patch.object(
    pxe_agent, "read", side_effect=fake_read_unsupported
):
    unadapted_inv = pxe_agent.collect()
    assert unadapted_inv["inspection_supported"] is False
    assert unadapted_inv["profile_id"] == ""
    assert "local_bios" not in unadapted_inv and "raid" not in unadapted_inv
    for forbidden in ("dmidecode", "ipmitool", "smartctl", "storcli64", "ethtool", "lspci"):
        assert forbidden not in called_cmds, f"{forbidden} must not run on unadapted model"
print("PASS Agent collect() skips deep hardware scraping on unadapted models")

# 5. Live server integration: model gating, BIOS golden baselines & multi-device diff
with tempfile.TemporaryDirectory() as folder:
    port = 18945
    env = {
        **os.environ,
        "PXE_DEMO": "1",
        "PXE_DATA": folder,
        "PXE_WEB": folder,
        "PXE_PORT": str(port),
    }
    proc = subprocess.Popen(
        [sys.executable, str(BASE / "server.py")],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    def api_call(path, data=None, agent=False):
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}",
            None if data is None else json.dumps(data).encode(),
            {
                "Authorization": "Bearer " + ("demo-agent" if agent else "demo"),
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            return json.load(resp)

    def expect_400(path, data):
        try:
            api_call(path, data)
        except urllib.error.HTTPError as e:
            assert e.code == 400, f"expected 400, got {e.code}"
            return json.loads(e.read().decode())["error"]
        raise AssertionError(f"Expected 400 on {path}")

    try:
        for _ in range(50):
            try:
                api_call("/api/state")
                break
            except OSError:
                time.sleep(0.1)

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/inspection.js", timeout=3) as js_resp:
            assert js_resp.status == 200 and b"renderInspectionReportHtml" in js_resp.read()

        # Register Suma R6240H0 #1 (golden reference), R6240H0 #2 (deviated), Sugon H620-G30, and unadapted Dell R750
        r6240_1 = {
            "agent_version": "0.19.6",
            "serial": "9800183903908766",
            "boot_id": "b1",
            "arch": "x86_64",
            "vendor": "Suma",
            "model": "R6240H0",
            "bios_version": "CXYH051029",
            "microcode": "0x09002029",
            "boot_mode": "UEFI",
            "cpu_sockets": sockets,
            "oob_interfaces": [oob1, oob8],
            "bmc_users": users,
            "bmc_summary": bmc_sum,
            "local_bios": {
                "source": "pxe-scelnx (中科可控 R6240H0)",
                "status": "SCELNX 已解析 5 项",
                "values": parsed["values"],
                "items": parsed["items"],
                "boot_entries": parsed["boot_entries"],
            },
            "disks": {"blockdevices": []},
            "network": [],
        }
        r6240_2 = {
            **r6240_1,
            "serial": "9800183903908799",
            "boot_id": "b2",
            "bios_version": "CXYH051021",
            "local_bios": {
                "source": "pxe-scelnx (中科可控 R6240H0)",
                "values": {
                    **parsed["values"],
                    "SMT Control": "Disabled",
                    "Global C-state Control": "Enabled",
                },
            },
        }
        h620 = {
            "agent_version": "0.19.6",
            "serial": "SUGON-H620-001",
            "boot_id": "b3",
            "arch": "x86_64",
            "vendor": "Sugon",
            "model": "H620-G30",
            "bios_version": "H620G30_1.12",
            "local_bios": {
                "source": "pxe-scelnx (曙光 H620-G30)",
                "values": {"SMT Control": "Enabled", "IOMMU": "Enabled"},
            },
            "disks": {"blockdevices": []},
            "network": [],
        }
        unadapted = {
            "agent_version": "0.19.6",
            "serial": "OTHER-SN-001",
            "boot_id": "b4",
            "arch": "x86_64",
            "vendor": "Dell Inc.",
            "model": "PowerEdge R750",
            # Attempt to smuggle deep fields on an unadapted model: backend MUST strip them
            "local_bios": {"values": {"SMT": "Enabled"}},
            "bmc_users": users,
            "raid": {"storcli": {"rc": 0, "text": "{}"}},
            "disks": {"blockdevices": []},
            "network": [],
        }

        id_r1 = api_call("/agent/checkin", {"inventory": r6240_1, "scan_state": "idle"}, True)["device"]
        id_r2 = api_call("/agent/checkin", {"inventory": r6240_2, "scan_state": "idle"}, True)["device"]
        id_h1 = api_call("/agent/checkin", {"inventory": h620, "scan_state": "idle"}, True)["device"]
        id_un = api_call("/agent/checkin", {"inventory": unadapted, "scan_state": "idle"}, True)["device"]

        # Verify backend stripped deep fields on unadapted model and rejects scan / baseline / compare
        hw_un = api_call("/api/hardware", {"ids": [id_un]})[0]
        assert hw_un["supported_model"] is False
        inv_un = json.loads(hw_un["inventory"])
        assert inv_un["inspection_supported"] is False
        assert "local_bios" not in inv_un and "bmc_users" not in inv_un and "raid" not in inv_un
        err_scan = expect_400("/api/hardware", {"op": "scan", "ids": [id_un]})
        assert "中科可控 R6240H0" in err_scan and "曙光 H620-G30" in err_scan
        expect_400("/api/bios-baseline", {"op": "save", "device_id": id_un, "name": "bad"})
        expect_400("/api/bios-baseline", {"op": "compare", "ids": [id_r1, id_un]})

        # Supported models can trigger scan & save baselines
        assert api_call("/api/hardware", {"op": "scan", "ids": [id_r1, id_h1]}) == [id_r1, id_h1]
        saved = api_call(
            "/api/bios-baseline",
            {"op": "save", "device_id": id_r1, "name": "R6240H0-性能基线", "set_default": True},
        )
        assert saved["ok"] and len(saved["baselines"]) == 1
        assert saved["baselines"][0]["is_default"] is True

        # Reading R6240H0 hardware now automatically includes its model baselines
        hw_r2 = api_call("/api/hardware", {"ids": [id_r2]})[0]
        assert hw_r2["supported_model"] is True and hw_r2["profile_id"] == "suma-r6240h0"
        assert hw_r2["baselines"][0]["name"] == "R6240H0-性能基线"

        # Multi-device compare between R6240H0 #1 and R6240H0 #2 against default Golden Baseline
        cmp_res = api_call("/api/bios-baseline", {"op": "compare", "ids": [id_r1, id_r2]})
        assert cmp_res["baseline"]["name"] == "R6240H0-性能基线"
        assert cmp_res["summary"]["diff_bios_keys"] == 2
        assert cmp_res["summary"]["per_device_deviations"] == [0, 2]
        assert cmp_res["summary"]["diff_firmware_keys"] >= 1  # BIOS version CXYH051029 vs CXYH051021
        smt_diff = next(r for r in cmp_res["bios_rows"] if r["key"] == "SMT Control")
        assert smt_diff["has_diff"] is True and smt_diff["mismatches"] == [False, True]
        print("PASS backend model gating, BIOS golden baselines, and multi-device diff matrix")

        # 6. Verify frontend inspection renderer & standalone offline HTML exporter in Node.js
        node_script = """
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const hwRow = JSON.parse(process.argv[1]);

const ctx = {
  console,
  Date,
  Math,
  Number,
  String,
  Boolean,
  Array,
  Object,
  Map,
  Set,
  RegExp,
  JSON,
  Error,
  URLSearchParams,
  safe: (fn) => fn,
  ageScan: () => '刚刚',
  performance: { now: () => 100 },
  sessionStorage: { getItem: () => null, setItem: () => {} },
  localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
  document: {
    addEventListener: () => {},
    querySelectorAll: () => [],
    getElementById: () => null,
  },
  window: {},
};
vm.createContext(ctx);
const appSrc = fs.readFileSync('static/app.js', 'utf8');
// Load helper utilities from app.js without DOM boot calls
vm.runInContext(appSrc.slice(appSrc.indexOf('const esc ='), appSrc.indexOf('async function refresh(')), ctx);
vm.runInContext(appSrc.slice(appSrc.indexOf('const clean ='), appSrc.indexOf('window.onkeydown =') > 0 ? appSrc.indexOf('window.onkeydown =') : appSrc.length), ctx);
vm.runInContext(fs.readFileSync('static/hardware.js', 'utf8'), ctx);
vm.runInContext(fs.readFileSync('static/inspection.js', 'utf8'), ctx);

const inv = JSON.parse(hwRow.inventory);
const base = hwRow.baselines[0];
const liveHtml = ctx.renderInspectionReportHtml(hwRow, inv, { standalone: false, baseline: base, baselines: hwRow.baselines });
assert(liveHtml.includes('服务器资产与硬件巡检报告 - 序列号: 9800183903908799'));
assert(liveHtml.includes('中科可控 R6240H0'));
assert(liveHtml.includes('131.108.6.155'));
assert(liveHtml.includes('169.254.0.17'));
assert(liveHtml.includes('Hygon C86 7380 32-core Processor'));
assert(liveHtml.includes('SMT 超线程控制'));
assert(liveHtml.includes('偏离基线「R6240H0-性能基线」共 2 项'));
assert(liveHtml.includes('sysadminsh'));

const standalone = ctx.buildStandaloneInspectionHtml(hwRow, inv, base);
assert(standalone.startsWith('<!DOCTYPE html>'));
assert(standalone.includes('id="sec-overview"'));
assert(standalone.includes('id="sec-bios"'));
assert(standalone.includes('id="sec-oob"'));
assert(standalone.includes('id="sec-acct"'));
console.log('PASS frontend inspection report UI and standalone offline HTML generation');
"""
        hw_r2["ip"] = "192.168.254.108"
        hw_r2["seen"] = time.time()
        hw_r2["status"] = "在线"
        subprocess.run(
            ["node", "-e", node_script, json.dumps(hw_r2, ensure_ascii=False)],
            cwd=BASE,
            check=True,
        )
    finally:
        proc.terminate()
        proc.wait(timeout=5)

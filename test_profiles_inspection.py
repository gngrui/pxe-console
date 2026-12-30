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

        def wrap_storcli(data, status="Success", desc="None"):
            return {
                "rc": 0,
                "text": json.dumps(
                    {
                        "Controllers": [
                            {
                                "Command Status": {"Controller": 0, "Status": status, "Description": desc},
                                "Response Data": data,
                            }
                        ]
                    }
                ),
            }

        # Verify collect_raid_props runs targeted StorCLI controller property queries
        col_r6240 = hw_profiles.SumaR6240H0Collector()
        prop_calls = []

        def fake_storcli_run(cmd, timeout=15):
            prop_calls.append(" ".join(cmd))
            if "bootdrive" in cmd:
                return wrap_storcli({"Controller Properties": [{"Ctrl_Prop": "Boot Drive", "Value": "VD:0"}]})
            if "deviceorderbyfirmware" in cmd:
                return wrap_storcli({"Controller Properties": [{"Ctrl_Prop": "Device Order By Firmware", "Value": "ON"}]})
            if "jbod" in cmd:
                return wrap_storcli({"Controller Properties": [{"Ctrl_Prop": "JBOD", "Value": "OFF"}]})
            if "foreignautoimport" in cmd:
                return wrap_storcli({"Controller Properties": [{"Ctrl_Prop": "Foreign Auto Import", "Value": "OFF"}]})
            if "personality" in cmd:
                return wrap_storcli({"Controller Properties": [{"Ctrl_Prop": "Personality", "Value": "RAID-Mode"}]})
            return wrap_storcli({}, desc="No foreign configuration")

        base_raid_1 = {
            "storcli64": wrap_storcli(
                {
                    "Basics": {"Controller": 0, "Model": "MegaRAID 9560-16i 8GB", "Serial Number": "SKC01", "PCI Address": "00:11:00:00"},
                    "Version": {
                        "Firmware Package Build": "52.21.0-4428",
                        "Firmware Version": "5.210.02-3663",
                        "Bios Version": "7.21.01.0",
                        "NVDATA Version": "5.2100.00-0528",
                        "Driver Name": "megaraid_sas",
                        "Driver Version": "07.727.03.00",
                    },
                    "Defaults": {"Write Policy": "WB", "Read Policy": "RA", "Strip Size": "256 KB"},
                    "Boot": {"Enable BIOS": "Yes", "Stop BIOS on Error": "Off"},
                }
            ),
            "storcli64_virtual": wrap_storcli(
                {
                    "/c0/v0": [{"DG/VD": "0/0", "TYPE": "RAID1", "Size": "1.92 TB", "State": "Optl", "Cache": "RWBD", "Access": "RW"}],
                    "VD0 Properties": {"Strip Size": "256 KB", "Disk Cache Policy": "Disabled", "Boot VD": "Yes"},
                }
            ),
            "storcli64_physical": wrap_storcli(
                {
                    "Drive /c0/e252/s0": [{"EID:Slt": "252:0", "DID": 1, "DG": 0, "Model": "SAMSUNG MZ7LH3T8HMLT", "Size": "3.49 TB", "Intf": "SATA", "Med": "SSD", "State": "Onln"}],
                    "Drive /c0/e252/s0 - Detailed Information": {
                        "Drive /c0/e252/s0 Device attributes": {"SN": "S456001", "Model Number": "SAMSUNG MZ7LH3T8HMLT", "Firmware Revision": "HXT7904Q"}
                    },
                }
            ),
        }
        raid_props_1 = col_r6240.collect_raid_props(fake_storcli_run, base_raid_1)["raid_props"]
        assert any("show bootdrive J" in c for c in prop_calls)
        assert any("show deviceorderbyfirmware J" in c for c in prop_calls)

        nic_common = {
            "pci": {"rc": 0, "text": "21:00.0 Ethernet controller: Beijing Wangxun Technology Co., Ltd. Ethernet Controller SP1000A for 10GbE SFP+ [8088:1001] (rev 03)\n31:00.0 Ethernet controller: Intel Corporation I350 Gigabit Network Connection [8086:1521] (rev 01)\n"},
            "pci_devices": [
                {"bdf": "0000:21:00.0", "class": "0x020000", "vendor": "0x8088", "device": "0x1001", "driver": "", "module": "", "current_link_speed": "8.0 GT/s PCIe", "current_link_width": "8"},
                {"bdf": "0000:31:00.0", "class": "0x020000", "vendor": "0x8086", "device": "0x1521", "driver": "igb", "module": "igb", "current_link_speed": "5.0 GT/s PCIe", "current_link_width": "4"},
            ],
            "network": [
                {"name": "enp49s0f0", "mac": "04:42:1a:1a:e2:7c", "state": "up", "speed": "1000", "driver_firmware": {"rc": 0, "text": "driver: igb\nversion: 6.12\nfirmware-version: 1.63\nbus-info: 0000:31:00.0\n"}}
            ],
            "nic_vendor": [
                {"pci": "0000:21:00.0", "tool": "wxtool", "vendor": "0x8088", "fields": [["fw version", "0002000e"], ["SN in VPD", "WXSN001"], ["MAC Address0 is", "0x3009f921c545"], ["image_name", "RP1000"]]}
            ],
        }

        # Register Suma R6240H0 #1 (golden reference), R6240H0 #2 (deviated across BIOS + RAID FW/FDO/BootDrive/VD + Disk FW + NIC FW), Sugon H620-G30, and unadapted Dell R750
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
            "raid": base_raid_1,
            "raid_props": raid_props_1,
            "disks": {"blockdevices": []},
            **nic_common,
        }

        base_raid_2 = json.loads(json.dumps(base_raid_1))
        # Deviate RAID FW, VD cache policy (NRWTD instead of RWBD), and disk FW (HXT7404Q instead of HXT7904Q)
        r2_ctrl = json.loads(base_raid_2["storcli64"]["text"])
        r2_ctrl["Controllers"][0]["Response Data"]["Version"]["Firmware Package Build"] = "52.16.0-4000"
        base_raid_2["storcli64"]["text"] = json.dumps(r2_ctrl)
        r2_vd = json.loads(base_raid_2["storcli64_virtual"]["text"])
        r2_vd["Controllers"][0]["Response Data"]["/c0/v0"][0]["Cache"] = "NRWTD"
        base_raid_2["storcli64_virtual"]["text"] = json.dumps(r2_vd)
        r2_pd = json.loads(base_raid_2["storcli64_physical"]["text"])
        r2_pd["Controllers"][0]["Response Data"]["Drive /c0/e252/s0 - Detailed Information"]["Drive /c0/e252/s0 Device attributes"]["Firmware Revision"] = "HXT7404Q"
        base_raid_2["storcli64_physical"]["text"] = json.dumps(r2_pd)

        raid_props_2 = json.loads(json.dumps(raid_props_1))
        raid_props_2["storcli64"]["fdo"] = wrap_storcli({"Controller Properties": [{"Ctrl_Prop": "Device Order By Firmware", "Value": "OFF"}]})
        raid_props_2["storcli64"]["bootdrive"] = wrap_storcli({}, desc="Boot drive is not set")

        r6240_2 = {
            **r6240_1,
            "serial": "9800183903908799",
            "boot_id": "b2",
            "bios_version": "CXYH051021",
            "raid": base_raid_2,
            "raid_props": raid_props_2,
            "nic_vendor": [
                {"pci": "0000:21:00.0", "tool": "wxtool", "vendor": "0x8088", "fields": [["fw version", "0001000a"], ["SN in VPD", "WXSN002"], ["MAC Address0 is", "0x3009f921c545"], ["image_name", "RP1000"]]}
            ],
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
            "raid_props": raid_props_1,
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
        assert "local_bios" not in inv_un and "bmc_users" not in inv_un and "raid" not in inv_un and "raid_props" not in inv_un
        err_scan = expect_400("/api/hardware", {"op": "scan", "ids": [id_un]})
        assert "中科可控 R6240H0" in err_scan and "曙光 H620-G30" in err_scan
        expect_400("/api/bios-baseline", {"op": "save", "device_id": id_un, "name": "bad"})
        expect_400("/api/bios-baseline", {"op": "compare", "ids": [id_r1, id_un]})

        # Supported models can trigger scan & save multi-dimensional baselines
        assert api_call("/api/hardware", {"op": "scan", "ids": [id_r1, id_h1]}) == [id_r1, id_h1]
        saved = api_call(
            "/api/bios-baseline",
            {"op": "save", "device_id": id_r1, "name": "R6240H0-性能基线", "set_default": True},
        )
        assert saved["ok"] and len(saved["baselines"]) == 1
        b0 = saved["baselines"][0]
        assert b0["is_default"] is True
        assert b0["component_count"] >= 15
        assert b0["components"]["raid_cfg"]["/c0 · 启动盘 (BootDrive)"] == "VD:0"
        assert b0["components"]["raid_cfg"]["/c0 · 固件设备顺序 (FDO)"] == "ON"
        assert b0["components"]["raid_fw"]["/c0 · Firmware Package"] == "52.21.0-4428"
        assert b0["components"]["raid_vd"]["/c0/v0 (0/0) · 写策略 (Write Policy)"] == "WriteBack (WB)"
        assert b0["components"]["disk_fw"]["SAMSUNG MZ7LH3T8HMLT"] == "HXT7904Q"
        assert any(v == "0002000e" for v in b0["components"]["nic_fw"].values())

        # Reading R6240H0 hardware now automatically includes its model baselines
        hw_r2 = api_call("/api/hardware", {"ids": [id_r2]})[0]
        assert hw_r2["supported_model"] is True and hw_r2["profile_id"] == "suma-r6240h0"
        assert hw_r2["baselines"][0]["name"] == "R6240H0-性能基线"

        # Multi-device compare between R6240H0 #1 and R6240H0 #2 against default Golden Baseline
        cmp_res = api_call("/api/bios-baseline", {"op": "compare", "ids": [id_r1, id_r2]})
        assert cmp_res["baseline"]["name"] == "R6240H0-性能基线"
        assert cmp_res["summary"]["diff_bios_keys"] == 2
        assert cmp_res["summary"]["per_device_deviations"] == [0, 2]
        assert cmp_res["summary"]["diff_component_keys"] >= 6
        assert cmp_res["summary"]["per_device_component_deviations"][0] == 0
        assert cmp_res["summary"]["per_device_component_deviations"][1] >= 6
        comp_by_key = {r["key"]: r for r in cmp_res["component_rows"]}
        assert comp_by_key["BIOS 固件版本"]["mismatches"] == [False, True]
        assert comp_by_key["/c0 · Firmware Package"]["mismatches"] == [False, True]
        assert comp_by_key["/c0 · 固件设备顺序 (FDO)"]["values"] == ["ON", "OFF"]
        assert comp_by_key["/c0 · 启动盘 (BootDrive)"]["values"] == ["VD:0", "未设置 (None)"]
        assert comp_by_key["/c0/v0 (0/0) · 写策略 (Write Policy)"]["values"] == ["WriteBack (WB)", "WriteThrough (WT)"]
        assert comp_by_key["SAMSUNG MZ7LH3T8HMLT"]["values"] == ["HXT7904Q", "HXT7404Q"]
        smt_diff = next(r for r in cmp_res["bios_rows"] if r["key"] == "SMT Control")
        assert smt_diff["has_diff"] is True and smt_diff["mismatches"] == [False, True]
        print("PASS backend model gating, multi-dimensional RAID/FW/BIOS golden baselines, and diff matrix")

        # 6. Verify frontend inspection renderer, unbound NICs, PXE IP banner omission & PDF print HTML in Node.js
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
// Unbound Wangxun 8088:1001 NIC & wxtool MAC/FW/SN rendered in NIC section
assert(liveHtml.includes('网迅 (Wangxun)'));
assert(liveHtml.includes('30:09:F9:21:C5:45'));
assert(liveHtml.includes('0001000a'));
assert(liveHtml.includes('基线: 0002000e'));
// RAID controller BootDrive, FDO, FW, VD policy, and Disk FW baseline diffs rendered
assert(liveHtml.includes('启动盘 (BootDrive)'));
assert(liveHtml.includes('固件设备顺序 (FDO)'));
assert(liveHtml.includes('基线: 52.21.0-4428'));
assert(liveHtml.includes('基线: HXT7904Q'));
assert(liveHtml.includes('导出 PDF 报告'));

const standalone = ctx.buildStandaloneInspectionHtml(hwRow, inv, base);
assert(standalone.startsWith('<!DOCTYPE html>'));
assert(standalone.includes('id="sec-overview"'));
assert(standalone.includes('id="sec-bios"'));
assert(standalone.includes('id="sec-oob"'));
assert(standalone.includes('id="sec-acct"'));
// Temporary PXE DHCP IP (192.168.254.108) MUST NOT appear in exported standalone HTML or print PDF
assert(!standalone.includes('192.168.254.108'), 'Exported report must omit temporary PXE LAN IP');

const printHtml = ctx.buildBatchPrintInspectionHtml([hwRow]);
assert(printHtml.includes('@media print'));
assert(printHtml.includes('@page{size:A4 landscape'));
assert(!printHtml.includes('192.168.254.108'));
console.log('PASS frontend inspection report UI, unbound NICs, multi-dim baselines, and PDF/HTML export');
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

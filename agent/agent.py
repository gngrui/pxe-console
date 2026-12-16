#!/usr/bin/env python3
import ssl, urllib.parse
import json, os, subprocess, socket, time, urllib.request, traceback, re, tempfile, threading
from pathlib import Path

os.environ["LC_ALL"] = "C"
CFG = {}


def run(args, timeout=20):
    try:
        p = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=timeout,
        )
        return {"rc": p.returncode, "text": p.stdout[-500000:]}
    except Exception as e:
        return {"rc": -1, "text": str(e)}


def read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def parsed(args):
    r = run(args)
    try:
        return json.loads(r["text"])
    except ValueError:
        return r


def extended():
    def attrs(p, names):
        return {n: read(p / n) for n in names.split()}

    def target(p):
        return p.resolve().name if p.is_symlink() else ""

    data = {
        "agent_version": "0.16.0",
        "release": os.uname().release,
        "pci_devices": [],
        "modules": [],
        "nvme_ctrl": [],
        "namespaces": [],
        "links": {},
    }
    dmi = Path("/sys/class/dmi/id")
    data["system"] = attrs(
        dmi,
        "bios_date bios_vendor board_vendor board_name board_version chassis_serial chassis_asset_tag product_sku product_version",
    )
    data["boot_mode"] = (
        "UEFI" if Path("/sys/firmware/efi").exists() else "Legacy / 未检测到 EFI"
    )
    for p in sorted(Path("/sys/bus/pci/devices").glob("*")):
        row = attrs(
            p,
            "class vendor device subsystem_vendor subsystem_device numa_node current_link_speed current_link_width max_link_speed max_link_width revision",
        )
        row.update(
            bdf=p.name,
            driver=target(p / "driver"),
            module=target(p / "driver/module"),
            slot=read(p / "physical_slot"),
        )
        data["pci_devices"].append(row)
    for p in sorted(Path("/sys/module").glob("*")):
        if (p / "initstate").exists() or (p / "version").exists():
            data["modules"].append(
                dict(name=p.name, **attrs(p, "version srcversion refcnt taint"))
            )
    for p in Path("/sys/class/net").glob("*"):
        if p.name == "lo":
            continue
        data["links"][p.name] = dict(
            bus=target(p / "device"),
            permanent=run(["ethtool", "-P", p.name], 4),
            **attrs(p, "duplex mtu operstate phys_port_name"),
        )
    for p in Path("/sys/class/nvme").glob("nvme*"):
        data["nvme_ctrl"].append(
            dict(
                name=p.name,
                **attrs(
                    p, "model serial firmware_rev address transport state subsysnqn"
                ),
            )
        )
    for p in Path("/sys/block").glob("nvme*"):
        data["namespaces"].append(
            dict(name=p.name, **attrs(p, "nsid uuid wwid eui nguid"))
        )
    for name, cmd in {
        "processor": ["dmidecode", "-t", "4"],
        "arrays": ["dmidecode", "-t", "16"],
        "power": ["dmidecode", "-t", "39"],
        "fru": ["ipmitool", "fru", "print"],
        "sensors": ["ipmitool", "sensor", "list"],
        "lan": ["ipmitool", "lan", "print"],
        "scsi": ["lsscsi", "-g"],
        "devlink": ["devlink", "dev", "info"],
    }.items():
        data[name] = run(cmd, 25)
    for mod in sorted({x["module"] for x in data["pci_devices"] if x["module"]}):
        entry = next((x for x in data["modules"] if x["name"] == mod), None)
        if entry:
            entry["vermagic"] = run(["modinfo", "-F", "vermagic", mod], 4)[
                "text"
            ].strip()
    data["microcode"] = read("/sys/devices/system/cpu/cpu0/microcode/version")
    return data


def bounded(result):
    # Keep the registration below the server's request limit even on large arrays.
    issues = []

    def measure(v):
        return len(json.dumps(v, ensure_ascii=False).encode())

    for name, value in result.items():
        if isinstance(value, dict) and value.get("rc", 0) != 0:
            issues.append(name)
    if measure(result) > 12 * 1024 * 1024:
        for key in (
            "smart",
            "raid",
            "pci",
            "sensors",
            "fru",
            "devlink",
            "nvme",
            "modules",
            "pci_devices",
        ):
            if key not in result:
                continue
            result.pop(key)
            issues.append(key + " 超出上报容量")
            if measure(result) < 12 * 1024 * 1024:
                break
    result["issues"] = issues
    if measure(result) > 13 * 1024 * 1024:
        raise ValueError("硬件数据超过上报限制")
    return result


def setup_values(text):
    values, name = {}, ""
    for line in text.splitlines():
        match = re.match(r"\s*Setup Question\s*=\s*(.*)", line, re.I)
        if match:
            name = match[1].strip()[:160]
            if re.search("password|secret|key|token|credential|passphrase|pwd|chap|community|cert", name, re.I):
                name = ""
            continue
        if not name:
            continue
        choice = re.match(r"\s*(?:Options\s*=\s*)?\*\s*(?:\[[^]]+\])?\s*([^/]+)", line)
        scalar = re.match(r"\s*Value\s*=\s*([^/]+)", line, re.I)
        if choice or scalar:
            label = name
            index = 1
            while label in values:
                index += 1
                label = f"{name} ({index})"
            values[label] = (choice or scalar)[1].strip()[:200]
            name = ""
            if len(values) >= 4096:
                break
    return values


def local_bios():
    info = {"mode": "UEFI" if Path("/sys/firmware/efi").exists() else "Legacy / EFI 不可见"}
    if info["mode"] == "UEFI":
        result = run(["efibootmgr"], 6)
        if not result["rc"]:
            info["boot"] = result["text"][:12000]
    tool = Path("/usr/local/sbin/SCELNX_64")
    if os.uname().machine != "x86_64" or not os.access(tool, os.X_OK):
        info["status"] = "未安装适配的 SCELNX"
        return info
    try:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "setup.txt"
            proc = subprocess.run([str(tool), "/o", "/s", str(file)], cwd=folder,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
            if proc.returncode or not file.is_file() or file.stat().st_size > 32*1024**2:
                info["status"] = f"SCELNX 导出失败或文件异常 (rc={proc.returncode})"
                return info
            data = file.read_bytes()
            encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
            info["values"] = setup_values(data.decode(encoding, errors="replace"))
            info["status"] = f"SCELNX 已解析 {len(info['values'])} 项"
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as err:
        info["status"] = "SCELNX " + type(err).__name__
    return info


def collect():
    dmi = "/sys/class/dmi/id/"
    net = []
    for p in Path("/sys/class/net").glob("*"):
        if p.name == "lo":
            continue
        net.append(
            {
                "name": p.name,
                "mac": read(p / "address"),
                "state": read(p / "operstate"),
                "speed": read(p / "speed"),
                "driver_firmware": run(["ethtool", "-i", p.name]),
            }
        )
    disks = parsed(
        [
            "lsblk",
            "-J",
            "-b",
            "-d",
            "-o",
            "NAME,PATH,SIZE,TYPE,MODEL,SERIAL,REV,TRAN,WWN,HCTL,ROTA,LOG-SEC,PHY-SEC,SUBSYSTEMS",
        ]
    )
    if "blockdevices" not in disks:
        disks = parsed(
            [
                "lsblk",
                "-J",
                "-b",
                "-d",
                "-o",
                "NAME,PATH,SIZE,TYPE,MODEL,SERIAL,REV,TRAN,WWN,HCTL,ROTA",
            ]
        )
    smart = {}
    for d in disks.get("blockdevices", []):
        if d.get("type") == "disk" and d.get("path"):
            smart[d["path"]] = parsed(["smartctl", "-x", "-j", d["path"]])
    raid = {}
    seen_tools = set()
    for tool in [
        "storcli64",
        "storcli",
        "storcli2",
        "perccli64",
        "perccli",
        "ssacli",
        "arcconf",
    ]:
        import shutil

        if not shutil.which(tool):
            continue
        resolved = os.path.realpath(shutil.which(tool))
        if resolved in seen_tools:
            continue
        seen_tools.add(resolved)
        if tool == "ssacli":
            args = [tool, "ctrl", "all", "show", "config", "detail"]
        elif tool == "arcconf":
            args = [tool, "GETCONFIG", "1", "AL"]
        else:
            args = [tool, "/call", "show", "all", "J"]
        raid[tool] = run(args, 90)
        if tool in ("storcli64", "storcli", "storcli2", "perccli64", "perccli"):
            raid[tool + "_physical"] = run(
                [tool, "/call/eall/sall", "show", "all", "J"], 90
            )
            raid[tool + "_virtual"] = run([tool, "/call/vall", "show", "all", "J"], 90)
    bios = {}
    for p in Path("/sys/class/firmware-attributes").glob("*/attributes/*"):
        if (p / "current_value").exists():
            bios[str(p)] = read(p / "current_value")
    return {
        **extended(),
        "serial": read(dmi + "product_serial"),
        "uuid": read(dmi + "product_uuid"),
        "board_serial": read(dmi + "board_serial"),
        "hostname": socket.gethostname(),
        "image": read("/etc/pxe-image-version"),
        "arch": os.uname().machine,
        "model": read(dmi + "product_name"),
        "vendor": read(dmi + "sys_vendor"),
        "bios_version": read(dmi + "bios_version"),
        "bios_params": bios,
        "local_bios": local_bios(),
        "boot_id": read("/proc/sys/kernel/random/boot_id"),
        "ssh_host_key": read("/etc/ssh/ssh_host_ed25519_key.pub"),
        "cpu": run(["lscpu"]),
        "memory": run(["dmidecode", "-t", "17"]),
        "dmi": run(["dmidecode", "-t", "0", "-t", "1", "-t", "2"]),
        "pci": run(["lspci", "-nnk"]),
        "network": net,
        "addresses": parsed(["ip", "-j", "address"]),
        "disks": disks,
        "smart": smart,
        "nvme": parsed(["nvme", "list", "-o", "json"]),
        "raid": raid,
        "bmc": run(["ipmitool", "mc", "info"]),
    }


def post(path, data):
    req = urllib.request.Request(
        CFG["url"].rstrip("/") + path,
        json.dumps(data, ensure_ascii=False).encode(),
        {"Content-Type": "application/json", "Authorization": "Bearer " + CFG["token"]},
    )
    with TRANSPORT.open(req, timeout=6) as r:
        return json.load(r)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def main():


    global TRANSPORT
    context = ssl.create_default_context(cafile="/etc/pxe-fleet.crt")
    TRANSPORT = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        NoRedirect(),
        urllib.request.HTTPSHandler(context=context),
    )
    CFG.update(json.loads(Path("/etc/pxe-agent.json").read_text()))
    dmi = "/sys/class/dmi/id/"
    CFG["url"] = "https://" + urllib.parse.urlsplit(CFG["url"]).hostname + ":8088"
    inventory = {
        "ssh_host_key": read("/etc/ssh/ssh_host_ed25519_key.pub"),
        "agent_version": "0.16.0",
        "serial": read(dmi + "product_serial"),
        "uuid": read(dmi + "product_uuid"),
        "boot_id": read("/proc/sys/kernel/random/boot_id"),
        "hostname": socket.gethostname(),
        "arch": os.uname().machine,
        "image": read("/etc/pxe-image-version"),
        "model": read(dmi + "product_name"),
        "heartbeat_interval": 3,
    }
    sent = None
    worker = None
    device = None
    wake = threading.Event()
    requested = ""
    scan_state = "running"

    policy = {"enabled": 0, "interval": 300}


    def scan():
        nonlocal inventory, scan_state
        while True:
            wake.clear()
            scan_state = "running"
            start = time.monotonic()
            try:
                result = collect()
                try:
                    import fleet_disk
                    result["clone"] = fleet_disk.scan()
                except Exception as e:
                    result["clone"] = {"error":str(e)}
                result = bounded(result)
                inventory = {
                    **result,
                    "scan_seconds": round(time.monotonic() - start, 1),
                    "scan_id": str(time.time_ns()),
                    "heartbeat_interval": 3,
                }
                scan_state = "idle"
            except Exception:
                traceback.print_exc()
                scan_state = "failed"
            last = time.monotonic()
            while not wake.wait(1) and time.monotonic() - last < policy["interval"]:
                pass

    def execute(job, dev):
        for i, step in enumerate(job["steps"]):
            try:
                if "clone" in step:
                    with tempfile.TemporaryFile() as log:
                        p = subprocess.run(["unshare","--mount","--propagation","private","python3","/usr/local/sbin/fleet_disk.py"],
                            input=json.dumps(step["clone"]).encode(), stdout=log,stderr=subprocess.STDOUT)
                        log.seek(max(0,log.tell()-60000))
                        rc,out=p.returncode,log.read().decode(errors="replace")
                else:
                    p = subprocess.run(
                        ["/bin/bash", "-c", step["body"]],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        timeout=step["timeout"],
                        text=True,
                        errors="replace",
                    )
                    rc, out = p.returncode, p.stdout[-60000:]
            except Exception as e:
                rc, out = -1, str(e)
            try:
                post(
                    "/agent/result",
                    {
                        "device": dev,
                        "job": job["id"],
                        "index": i,
                        "rc": rc,
                        "output": out,
                    },
                )
            except Exception:
                traceback.print_exc()
                break
            if rc:
                break

    # Register before the first potentially slow RAID/IPMI inventory.
    scanner = threading.Thread(target=scan, daemon=True)
    while True:
        try:
            if inventory:
                snapshot = inventory
                payload = {
                    "scan_state": scan_state,
                    "scan_ack": requested,
                    "device": device,
                    "boot_id": snapshot["boot_id"],
                    "busy": bool(worker and worker.is_alive()),
                }
                if not snapshot.get("ssh_host_key"):
                    host_key = read("/etc/ssh/ssh_host_ed25519_key.pub")
                    if host_key and inventory is snapshot:
                        snapshot = {**snapshot, "ssh_host_key":host_key}
                        if inventory.get("scan_id") == snapshot.get("scan_id"):
                            inventory = snapshot
                if not device or snapshot is not sent:
                    payload["inventory"] = snapshot
                reply = post("/agent/checkin", payload)
                if reply.get("register"):
                    device = None
                    sent = None
                    continue
                device = reply["device"]
                if scanner.ident is None:
                    scanner.start()
                if "rf" in reply:
                    policy["interval"] = reply["rf"]["interval"]
                sent = snapshot
                ticket = reply.get("scan_ticket")
                if ticket and requested != ticket:
                    requested = ticket
                    wake.set()
                job = reply.get("job")
                if job:
                    worker = threading.Thread(
                        target=execute, args=(job, device), daemon=True
                    )
                    worker.start()
            time.sleep(3)
        except Exception:
            traceback.print_exc()
            time.sleep(1 if not device else 3)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
import ssl, urllib.parse
import json, os, subprocess, socket, time, urllib.request, traceback, re, tempfile, threading
from pathlib import Path

try:
    from agent import profiles as hw_profiles
except ImportError:
    import profiles as hw_profiles

os.environ["LC_ALL"] = "C"
CFG = {}
AGENT_VERSION = "0.19.6"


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
        "agent_version": AGENT_VERSION,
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
        "cache": ["dmidecode", "-t", "7"],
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
    return hw_profiles.parse_scelnx_nvram(text)["values"]


def firmware_settings(root=Path("/sys/class/firmware-attributes")):
    rows=[]
    for p in sorted(root.glob("*/attributes/*")):
        if not (p/"current_value").is_file(): continue
        label=read(p/"display_name") or p.name
        if hw_profiles.SENSITIVE_RE.search(p.name+" "+label):
            continue
        def attr(key):
            try: return read(p/key)[:256]
            except UnicodeError: return ""
        rows.append(dict(source=p.parents[1].name,name=label[:160],value=attr("current_value"),
                         default=attr("default_value"),choices=attr("possible_values"),type=attr("type")))
        if len(rows)>=2048: break
    return rows

def os_settings():
    cpu=Path("/sys/devices/system/cpu")
    rows={}
    smt=read(cpu/"smt/active")
    rows["SMT 当前状态"]={"1":"开启","0":"关闭"}.get(smt,"未知")
    rows["在线 NUMA 节点编号"]=read("/sys/devices/system/node/online") or "未知"
    rows["CPU 调频策略"]=", ".join(sorted(set(filter(None,(read(p) for p in cpu.glob("cpufreq/policy*/scaling_governor")))))) or "未知"
    rows["CPU0 可用空闲状态"]=", ".join(filter(None,(read(p) for p in sorted(cpu.glob("cpu0/cpuidle/state*/name")) if read(p.parent/"disable")!="1"))) or "未知"
    rows["IOMMU 分组数"]=str(len(list(Path("/sys/kernel/iommu_groups").glob("[0-9]*"))))
    rows["已启用 SR-IOV VF 总数"]=str(sum(int(n) for n in (read(p) for p in Path("/sys/bus/pci/devices").glob("*/sriov_numvfs")) if n.isdigit()))
    rows["微码版本"]=read(cpu/"cpu0/microcode/version") or "未知"
    try:
        flag=Path("/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c").read_bytes()[4:]
        rows["Secure Boot"]={b"\1":"开启",b"\0":"关闭"}.get(flag,"未知")
    except OSError: rows["Secure Boot"]="无法读取"
    return rows

VENDOR_RESULT={}
DEFAULT_SCELNX = Path("/usr/sbin/SCELNX_64")
SCELNX = DEFAULT_SCELNX
BIOS_LOCK = hw_profiles.BIOS_LOCK


def export_setup(tool, result, key_lookup=None):
    exported = hw_profiles.export_scelnx_tool(tool, key_lookup)
    result.update(exported)


def bundled_bios(collector=None):
    import hashlib
    tool = (
        collector.resolve_scelnx_binary()
        if collector and SCELNX == DEFAULT_SCELNX
        else SCELNX
    )
    source = f"pxe-scelnx ({collector.display_name})" if collector else "pxe-scelnx"
    result={"vendor_time":time.time(),"values":{},"items":[],"source":source}
    if collector:
        result["profile_id"] = collector.profile_id
    try:
        if os.uname().machine != 'x86_64' or not tool.is_file():
            raise ValueError("当前架构或镜像未提供 SCELNX")
        result["vendor_sha256"]=hashlib.sha256(tool.read_bytes()).hexdigest()
        export_setup(tool,result,collector.key_lookup() if collector else None)
    except Exception as e:
        result["status"]=str(e)[:240]
    return result


def nic_details(root=Path('/sys/bus/pci/devices')):
    commands={
        '0x8088': [('wxtool', '/usr/sbin/wxtool', ['--show','-s','{}','-i'])],
        '0x15b3': [('flint','/usr/bin/flint',['-d','{}','query']),
                   ('mlxlink','/usr/bin/mlxlink',['-d','{}','--show_module'])]}
    records=[]
    deadline=time.monotonic()+60
    for dev in sorted(root.iterdir()):
        vendor=read(dev/'vendor').lower()
        if vendor not in commands or not read(dev/'class').startswith('0x02') or (dev/'physfn').exists():
            continue
        if not re.fullmatch(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]',dev.name):
            continue
        names=', '.join(sorted(p.name for p in (dev/'net').glob('*')))
        for name,path,args in commands[vendor]:
            row=dict(pci=dev.name,ports=names,tool=name,fields=[],vendor=vendor)
            if len(records)>=64:
                return records+[dict(tool="PCI",status="超过 64 项，已截断")]
            records.append(row)
            left=deadline-time.monotonic()
            if left<1:
                row['status']='跳过 · 已达 60 秒总时限'
                continue
            if not os.access(path,os.X_OK):
                row['status']='未安装或不可执行'
                continue
            reply=run([path]+[x.format(dev.name) for x in args],min(12,left))
            text=re.sub(r'\x1b\[[0-9;]*[a-zA-Z]','',reply['text'])
            lines=[line.strip()[:500] for line in text.splitlines()
                   if line.strip() and not re.search(r'password|secret|credential|token|private.key',line,re.I)]
            row.update(rc=reply['rc'],text='\n'.join(lines)[:8192])
            row['status']=('成功' if lines else '无输出') if not reply['rc'] else '失败 rc=%s · %s'%(reply['rc'], ' '.join(lines[-2:])[:220])
            if not reply['rc']:
                for line in lines:
                    match=re.match(r'^([^:=]{1,80}?)\s*[:=]\s*(.+)$',line)
                    if match and len(row['fields'])<80:
                        row['fields'].append([match[1].strip(),match[2][:200]])
    return records



def vendor_scan(spec):
    import hashlib
    result={"vendor_time":time.time(),"vendor_sha256":spec["sha256"],"values":{},"items":[]}
    try:
        pid = spec.get("profile_id", "")
        if pid and pid not in hw_profiles.PROFILE_MAP:
            raise ValueError("当前机型不在后端 BIOS 抓取支持范围内")
        collector = hw_profiles.PROFILE_MAP[pid]() if pid else None
        if collector is None and Path("/sys/class/dmi/id/product_name").exists():
            collector = hw_profiles.match_collector(
                read("/sys/class/dmi/id/sys_vendor"),
                read("/sys/class/dmi/id/product_name"),
                read("/sys/class/dmi/id/board_name"),
            )
            if not collector:
                raise ValueError("当前机型不在后端 BIOS 抓取支持范围内；目前仅支持：" + hw_profiles.supported_names_text())
        if spec["boot"]!=read("/proc/sys/kernel/random/boot_id"):
            raise ValueError("设备已重启，请重新选择")
        cpu=os.uname().machine
        if cpu!=spec["cpu"] or cpu not in ("x86_64","aarch64"):
            raise ValueError("架构不匹配")
        path="/agent/files?"+urllib.parse.urlencode(dict(op="get",path=spec["path"]))
        req=urllib.request.Request(CFG["url"].rstrip("/")+path,headers={"Authorization":"Bearer "+CFG["token"]})
        with TRANSPORT.open(req,timeout=60) as response:
            binary=response.read(64*1024**2+1)
        if len(binary)>64*1024**2 or hashlib.sha256(binary).hexdigest()!=spec["sha256"]:
            raise ValueError("工具已变化，请重新提交")
        if binary[:7]!=b"\x7fELF\x02\x01\x01" or int.from_bytes(binary[18:20],"little")!={"x86_64":62,"aarch64":183}[cpu]:
            raise ValueError("工具 ELF 不匹配")
        with tempfile.TemporaryDirectory() as folder:
            tool=Path(folder)/"SCELNX"
            tool.write_bytes(binary)
            tool.chmod(0o700)
            result["source"]=f"文件库 ({collector.display_name})" if collector else "文件库"
            export_setup(tool,result,collector.key_lookup() if collector else None)
    except Exception as e:
        result["status"]=str(e)[:240] if type(e) is ValueError else "采集失败 · "+type(e).__name__
    return result

def local_bios(collector=None):
    info={"mode":"UEFI" if Path("/sys/firmware/efi").exists() else "Legacy / EFI 不可见",
          "status":"未手动采集 · 可从文件库下发兼容工具", "timestamp":time.time()}
    for key,fn in (("runtime",os_settings),("attributes",firmware_settings)):
        try: info[key]=fn()
        except Exception as e: info[key+"_error"]=type(e).__name__
    if info["mode"]=="UEFI":
        result=run(["efibootmgr"],6)
        if not result["rc"]: info["boot"]=result["text"][:12000]
        else: info["efi_error"]="efibootmgr rc="+str(result["rc"])
    global VENDOR_RESULT
    if not VENDOR_RESULT:
        auto=bundled_bios(collector)
        if not VENDOR_RESULT:
            VENDOR_RESULT=auto
    info.update(VENDOR_RESULT)
    return info


def _basic_disks():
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
    return disks


def collect():
    dmi = "/sys/class/dmi/id/"
    vendor = read(dmi + "sys_vendor")
    model = read(dmi + "product_name")
    board_name = read(dmi + "board_name")
    collector = hw_profiles.match_collector(vendor, model, board_name)
    disks = _basic_disks()

    # Model-scoped backend policy: only run deep hardware & BIOS collection
    # on adapted server profiles (currently Suma R6240H0 & Sugon H620-G30).
    if collector is None:
        basic_net = [
            {
                "name": p.name,
                "mac": read(p / "address"),
                "state": read(p / "operstate"),
                "speed": read(p / "speed"),
            }
            for p in Path("/sys/class/net").glob("*")
            if p.name != "lo"
        ]
        label = " ".join(x for x in (vendor, model) if x) or "未识别机型"
        return {
            "agent_version": AGENT_VERSION,
            "release": os.uname().release,
            "serial": read(dmi + "product_serial"),
            "uuid": read(dmi + "product_uuid"),
            "board_serial": read(dmi + "board_serial"),
            "hostname": socket.gethostname(),
            "image": read("/etc/pxe-image-version"),
            "arch": os.uname().machine,
            "model": model,
            "vendor": vendor,
            "bios_version": read(dmi + "bios_version"),
            "boot_id": read("/proc/sys/kernel/random/boot_id"),
            "ssh_host_key": read("/etc/ssh/ssh_host_ed25519_key.pub"),
            "network": basic_net,
            "addresses": parsed(["ip", "-j", "address"]),
            "disks": disks,
            "profile_id": "",
            "profile_name": "",
            "inspection_supported": False,
            "inspection_notice": f"当前机型（{label}）暂未启用专项硬件抓取；后端目前仅针对 {hw_profiles.supported_names_text()} 采集",
        }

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
    bios = local_bios(collector)
    try:
        nic_vendor=nic_details()
    except Exception as e:
        nic_vendor=[dict(tool="PCI",status=str(e)[:200])]
    ext = extended()
    cpu_res = run(["lscpu"])
    bmc_res = run(["ipmitool", "mc", "info"])
    ipmi_extra = collector.collect_ipmi_oob(run, mc_info=bmc_res, fru_info=ext.get("fru"))
    mem_ecc = collector.collect_memory_ecc(run)
    raid_extra = collector.collect_raid_props(run, raid)
    cpu_sockets = hw_profiles.parse_cpu_sockets(
        (ext.get("processor") or {}).get("text", ""),
        cpu_res.get("text", ""),
        (ext.get("cache") or {}).get("text", ""),
        read("/proc/cpuinfo"),
    )
    return {
        **ext,
        **ipmi_extra,
        **mem_ecc,
        **raid_extra,
        "cpu_sockets": cpu_sockets,
        "profile_id": collector.profile_id,
        "profile_name": collector.display_name,
        "inspection_supported": True,
        "serial": read(dmi + "product_serial"),
        "uuid": read(dmi + "product_uuid"),
        "board_serial": read(dmi + "board_serial"),
        "hostname": socket.gethostname(),
        "image": read("/etc/pxe-image-version"),
        "arch": os.uname().machine,
        "model": model,
        "vendor": vendor,
        "bios_version": read(dmi + "bios_version"),
        "bios_params": {},
        "local_bios": bios,
        "boot_id": read("/proc/sys/kernel/random/boot_id"),
        "ssh_host_key": read("/etc/ssh/ssh_host_ed25519_key.pub"),
        "cpu": cpu_res,
        "memory": run(["dmidecode", "-t", "17"]),
        "dmi": run(["dmidecode", "-t", "0", "-t", "1", "-t", "2"]),
        "pci": run(["lspci", "-nnk"]),
        "network": net,
        "nic_vendor": nic_vendor,
        "addresses": parsed(["ip", "-j", "address"]),
        "disks": disks,
        "smart": smart,
        "nvme": parsed(["nvme", "list", "-o", "json"]),
        "raid": raid,
        "bmc": bmc_res,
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
    init_vendor = read(dmi + "sys_vendor")
    init_model = read(dmi + "product_name")
    init_col = hw_profiles.match_collector(init_vendor, init_model, read(dmi + "board_name"))
    inventory = {
        "ssh_host_key": read("/etc/ssh/ssh_host_ed25519_key.pub"),
        "agent_version": AGENT_VERSION,
        "serial": read(dmi + "product_serial"),
        "uuid": read(dmi + "product_uuid"),
        "boot_id": read("/proc/sys/kernel/random/boot_id"),
        "hostname": socket.gethostname(),
        "arch": os.uname().machine,
        "image": read("/etc/pxe-image-version"),
        "vendor": init_vendor,
        "model": init_model,
        "profile_id": init_col.profile_id if init_col else "",
        "profile_name": init_col.display_name if init_col else "",
        "inspection_supported": bool(init_col),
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
        global VENDOR_RESULT
        for i, step in enumerate(job["steps"]):
            try:
                if "bios" in step:
                    VENDOR_RESULT=vendor_scan(step["bios"])
                    rc,out=(0 if VENDOR_RESULT["values"] else 1),VENDOR_RESULT["status"]
                    wake.set()
                elif "clone" in step:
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

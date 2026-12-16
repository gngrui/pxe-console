#!/bin/bash
# Suma BMC Redfish V1.3 — local interface diagnosis only
python3 - <<'PY_SUMA'
import hashlib, http.client, ipaddress, json, re, socket, ssl, subprocess, time

from pathlib import Path

from urllib.parse import urlsplit

from collections import deque

def records(table):
    pos = 0
    while pos + 4 <= len(table):
        typ, n = table[pos : pos + 2]
        if n < 4 or typ == 127:
            break
        rec = table[pos : pos + n]
        pos = table.find(b"\0\0", pos + n)
        if pos < 0:
            break
        pos += 2
        if typ != 42 or len(rec) < 8 or rec[4] != 0x40:
            continue
        desc = rec[6 : 6 + rec[5]]
        if not desc or desc[0] not in (2, 4):
            continue
        idx = 6 + len(desc)
        if idx >= len(rec):
            continue
        for _ in range(rec[idx]):
            idx += 1
            if idx + 2 > len(rec):
                break
            kind, size = rec[idx : idx + 2]
            data = rec[idx + 2 : idx + 2 + size]
            idx += 1 + size
            if kind != 4 or len(data) < 90:
                continue
            start = 2 if desc[0] == 4 else 1
            if len(desc) < start + 4:
                continue
            mac = desc[7:13] if start == 2 else b""
            ip = lambda offset: str(ipaddress.IPv4Address(data[offset : offset + 4]))
            yield dict(
                vid=desc[start : start + 2][::-1].hex(),
                pid=desc[start + 2 : start + 4][::-1].hex(),
                mac=mac.hex(":")
                if len(mac) == 6 and any(mac) and mac != b"\xff" * 6
                else "",
                mode=data[16],
                family=data[17],
                host=ip(18),
                mask=ip(34),
                service=ip(52) if data[51] == 1 else "",
                port=int.from_bytes(data[84:86], "little") or 443,
                vlan=int.from_bytes(data[86:90], "little"),
            )

def usb():
    for dev in Path("/sys/class/net").iterdir():
        for parent in (dev / "device").resolve().parents:
            try:
                yield dict(
                    name=dev.name,
                    mac=(dev / "address").read_text().strip(),
                    vid=(parent / "idVendor").read_text().strip(),
                    pid=(parent / "idProduct").read_text().strip(),
                )
                break
            except OSError:
                pass

SUMA_MODELS = ("R6240H0", "R6240A0", "R6440H0")

def suma_model():
    try:
        model = Path("/sys/class/dmi/id/product_name").read_text().strip().upper()
        return next((m for m in SUMA_MODELS if m in model), "")
    except OSError:
        return ""

def route(target):
    p = subprocess.run(["ip", "-j", "-4", "route", "get", target],
                       capture_output=True, timeout=3)
    return (json.loads(p.stdout) or [{}])[0] if not p.returncode else {}

def suma_local(info, devices):
    # The address in the V1.3 example is only a candidate, never add a route.
    candidate = "169.254.0.17"
    record = route(candidate)
    dev = record.get("dev", "")
    info.update(candidate=candidate, candidate_dev=dev, via_gateway=bool(record.get("gateway")))
    if not devices:
        info["state"] = "suma_no_usb"
        return info
    info["state"] = "suma_no_link"
    match = [d for d in devices if d["name"] == dev]
    src = record.get("prefsrc", "")
    if (len(match) != 1 or record.get("gateway") or not src or src == candidate
            or not ipaddress.IPv4Address(src).is_link_local):
        return info
    cfg = json.loads(Path("/etc/pxe-agent.json").read_text())
    fleet = str(ipaddress.IPv4Address(urlsplit(cfg["url"]).hostname))
    fleet_dev = route(fleet).get("dev")
    defaults = json.loads(subprocess.check_output(["ip","-j","-4","route","show","default"],timeout=3))
    if not fleet_dev or fleet_dev == dev or any(r.get("dev") == dev for r in defaults):
        return info
    info.pop("state")
    info.update(match[0], service=candidate, port=443, host=src, local_only=True, mode=3)
    return info

def discover():
    path = Path("/sys/firmware/dmi/tables/DMI")
    try:
        entries = list(records(path.read_bytes()))
    except OSError:
        entries = []
    devices = list(usb())
    info = dict(type42=len(entries), usb=[d["vid"] + ":" + d["pid"] for d in devices])
    model = suma_model()
    if model:
        info.update(suma_model=model, adapter="Suma V1.3")
        if not entries:
            return suma_local(info, devices)
    matches = [
        dict(r, **{"name": d["name"], "mac": d["mac"]})
        for r in entries
        for d in devices
        if r["vid"] == d["vid"]
        and r["pid"] == d["pid"]
        and (not r["mac"] or r["mac"] == d["mac"])
    ]
    if len(matches) != 1:
        info["state"] = (
            "no_descriptor" if not entries else "ambiguous" if matches else "no_usb"
        )
        return info
    info.update(matches[0])
    if info["vlan"] or not info["service"] or info["mode"] not in (1, 2):
        info["state"] = "unsupported"
    return info

def network(d):
    if d.get("state"):
        return ""
    service = ipaddress.IPv4Address(d["service"])
    if (
        service.is_unspecified
        or service.is_loopback
        or service.is_multicast
        or service.is_reserved
    ):
        return ""
    if d["mode"] == 1:
        if d["family"] != 1:
            return ""
        host = ipaddress.IPv4Interface(d["host"] + "/" + d["mask"])
        if (
            host.network.prefixlen < 8
            or service not in host.network
            or service == host.ip
            or host.ip.is_loopback
            or host.ip.is_multicast
        ):
            return ""
        config = f"DHCP=no\n[Address]\nAddress={host}\nAddPrefixRoute=no\n[Route]\nDestination={service}/32\nScope=link"
    else:
        config = "DHCP=ipv4\n[DHCPv4]\nUseDNS=no\nUseRoutes=no\nUseGateway=no\nUseNTP=no\nUseHostname=no\nRouteMetric=4096"
    return f"""[Match]
MACAddress={d["mac"]}
[Link]
RequiredForOnline=no
[Network]
IPv6AcceptRA=no
LinkLocalAddressing=no
LLMNR=no
MulticastDNS=no
{config}
"""

def validpath(path):
    return (
        isinstance(path, str)
        and (path.startswith("/redfish/v1/") or path == "/redfish/v1")
        and not re.search(r"\.\.|[\\#\x00-\x20]|%2e|%2f", path, re.I)
    )

class Client:
    def __init__(self, d):
        self.d = d
        self.deadline = time.monotonic() + 65
        self.token = ""
        self.pin = ""

    def request(self, path, method="GET", payload=None):
        if not validpath(path):
            raise ValueError("path")
        remaining = self.deadline - time.monotonic()
        if remaining <= 0 and method != "DELETE":
            raise TimeoutError()
        c = http.client.HTTPSConnection(
            self.d["service"],
            self.d["port"],
            timeout=max(0.5, min(4, remaining)),
            context=ssl._create_unverified_context(),
        )
        try:
            raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            with raw:
                raw.settimeout(c.timeout)
                raw.setsockopt(
                    socket.SOL_SOCKET,
                    socket.SO_BINDTODEVICE,
                    self.d["name"].encode() + b"\0",
                )
                raw.connect((c.host, c.port))
                c.sock = c._context.wrap_socket(raw, server_hostname=c.host)
            pin = hashlib.sha256(c.sock.getpeercert(binary_form=True)).hexdigest()
            if self.pin and self.pin != pin:
                raise ssl.SSLError("certificate changed")
            self.pin = pin
            headers = {"Accept": "application/json", "Content-Type": "application/json"}
            if self.token:
                headers["X-Auth-Token"] = self.token
            c.request(method, path, json.dumps(payload) if payload else None, headers)
            r = c.getresponse()
            if method == "POST" and r.status in (200, 201):
                self.token = r.getheader("X-Auth-Token", "")
                return r.status, r.getheader("Location", "")
            if r.status != 200 or method != "GET":
                return r.status, {}
            data = r.read(2**20 + 1)
            if len(data) > 2**20:
                raise ValueError("size")
            return r.status, json.loads(data)
        finally:
            c.close()

def configured(info):
    path = Path("/run/systemd/network/05-pxe-bmc.network")
    return path.is_file() and path.read_text() == network(info)

def task():
    model = suma_model()
    if not model:
        print("不适用。仅支持 R6240H0、R6240A0、R6440H0。")
        return
    print(model, "· 曙光 Redfish V1.3")
    print("本机 IPMI 设备", Path("/dev/ipmi0").exists())
    for path in Path("/sys/firmware/dmi/entries").glob("42-*/raw"):
        raw = path.read_bytes()
        if len(raw) >= 5:
            print("Type 42: 0x%02x" % raw[4], {2:"KCS",64:"Network Host Interface"}.get(raw[4],"其他"))
    info = discover()
    print("可用 USB Redfish 描述",info["type42"],"USB 网卡",info["usb"] or "无")
    if info.get("candidate"):
        print("文档示例",info["candidate"],"路由",info["candidate_dev"] or "无",
              "经网关，禁止使用" if info["via_gateway"] else "")
    if info.get("state"):
        print("停止：", info["state"], "未登录，未修改系统。请核对 BIOS 的 Redfish Host Interface Settings 和 BMC 内部网络接口。")
        return
    if not info.get("local_only") and (not network(info) or not configured(info)):
        print("停止：固件提供了描述，但本次 Live 未配置相应网卡。未修改网络。")
        return
    print("本机接口",info["name"],"服务",info["service"],info["port"])
    probe = Client(info)
    code, _ = probe.request("/redfish/v1/")
    if code == 404:
        code, _ = probe.request("/redfish/v1")
    print("Redfish 根资源 HTTP",code,"证书 SHA-256",probe.pin)

    if code in (200,401,403):
        print("可进入接口核验和授权步骤。尚未验证 BIOS 读取权限。")
    else:
        print("未确认 Redfish 根资源。")
try:
    task()
except (OSError,ValueError,http.client.HTTPException,subprocess.SubprocessError) as exc:
    raise SystemExit("本机检测失败："+type(exc).__name__)
PY_SUMA

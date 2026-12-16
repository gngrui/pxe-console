"""Read-only Redfish over a uniquely identified SMBIOS USB host interface."""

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


def prepare():
    # Never touch the interface already used by live-boot.
    for _ in range(8):
        d = discover()
        if d.get("state") != "no_usb":
            break
        time.sleep(0.5)
    if d.get("local_only"):
        return
    config = network(d)
    if not config:
        return
    # Never install a host route to the Fleet server itself.
    cfg = json.loads(Path("/etc/pxe-agent.json").read_text())
    fleet = urlsplit(cfg["url"]).hostname
    if fleet in (d["service"], d["host"]):
        return
    path = subprocess.run(["ip", "-j", "route", "get", fleet], capture_output=True)
    if not path.returncode and any(
        row.get("dev") == d["name"] for row in json.loads(path.stdout)
    ):
        return
    routes = subprocess.check_output(["ip", "-j", "route", "show", "default"])
    if any(row.get("dev") == d["name"] for row in json.loads(routes)):
        return
    target = Path("/run/systemd/network/05-pxe-bmc.network")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(config)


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


LINKS = set(
    "Systems Chassis Managers UpdateService FirmwareInventory Bios Storage Drives Volumes Controllers Memory Processors NetworkAdapters NetworkDeviceFunctions EthernetInterfaces PCIeDevices Power Thermal PowerSubsystem ThermalSubsystem Fans PowerSupplies Sensors LogServices Entries Members".split()
)
FIELDS = set(
    "Name Manufacturer Model SerialNumber PartNumber FirmwareVersion FirmwareRevision Version BiosVersion PowerState Health HealthRollup State CapacityBytes CapacityMiB MediaType Protocol RAIDType PhysicalLocation ServiceLabel LocationOrdinalValue Reading ReadingUnits ReadingCelsius PowerWatts LastPowerOutputWatts PowerCapacityWatts SpeedRPM FailurePredicted PredictedMediaLifeLeftPercent DurableName Severity Created MessageId Message".split()
)


def resource_link(client, obj):
    if isinstance(obj, dict):
        obj = obj.get("@odata.id")
    if not isinstance(obj, str):
        return ""
    try:
        u = urlsplit(obj)
        if u.netloc and u.scheme == "https" and u.hostname == client.d["service"] and (u.port or 443) == client.d["port"]:
            obj = u.path
    except ValueError:
        return ""
    return obj if validpath(obj) else ""


def attributes(resource):
    values = resource.get("Attributes", resource.get("Atributes"))
    if not isinstance(values, dict):
        return {}
    return {
        k[:160]: str(v)[:256] for k, v in list(values.items())[:4096]
        if isinstance(v, (str, int, float, bool))
        and not re.search("pass|pwd|secret|key|token|credential|community|chap|cert|private", k, re.I)
    }

def suma_read(client, out):
    # R6240H0/R6240A0/R6440H0 V1.3, sections 3.3.16–18, 3.5.56.
    base = "/redfish/v1/Systems/1/Bios"
    out["suma_v13"] = True
    for kind, path, target in (
        ("Bios", base, "bios"), ("SD", base+"/SD", "bios_sd"),
        ("Settings", base+"/Settings", "bios_settings"),
        ("HostInterfaces", "/redfish/v1/Managers/1/HostInterfaces", None)):
        try:
            code, obj = client.request(path)
        except (OSError, ValueError, http.client.HTTPException):
            code, obj = 0, {}
        out["bios_checks"].append([kind, code])
        if code != 200 or not isinstance(obj, dict):
            if kind != "Bios":
                out["errors"].append([kind,code])
            if code == 401:
                break
            continue
        if target:
            out[target] = attributes(obj)
            if kind == "Bios" and out[target]:
                out.update(bios_source="suma")
                out["types"].append("Bios")
        else:
            out["host_type"] = str(obj.get("HostInterfaceType",obj.get("HostInterfacType","")))[:64]
            if isinstance(obj.get("InterfaceEnabled"), bool):
                out["host_enabled"] = obj["InterfaceEnabled"]


def read_bios(client, system, path, out):
    """Read live settings before the large inventory walk. Never substitute pending values."""
    def get(uri, kind):
        try:
            status, data = client.request(uri)
        except (OSError, ValueError, http.client.HTTPException):
            status, data = 0, {}
        out["bios_checks"].append([kind, status])
        if status != 200 or not isinstance(data, dict):
            return {}, status
        return data, status

    child = system.get("Bios") or system.get("BIOS") or {}
    resource = child if isinstance(child, dict) else {}
    current = attributes(resource)
    fallback = path.split("?")[0].rstrip("/") + "/Bios"
    source = "inline"
    if not current:
        candidates = [resource_link(client, child), fallback, fallback + "/"]
        for uri in dict.fromkeys(candidates):
            if not uri or uri.rstrip("/").lower().endswith("/settings"):
                continue
            resource, status = get(uri, "Bios")
            source = "standard" if uri.rstrip("/") == fallback else "link"
            current = attributes(resource)
            if current or status not in (404, 405):
                break
    if current:
        out["bios"] = current
        out["bios_source"] = source
        out["types"].append("Bios")
    settings = resource.get("@Redfish.Settings")
    if isinstance(settings, dict):
        uri = resource_link(client, settings.get("SettingsObject"))
        if uri:
            pending, code = get(uri, "Settings")
            if code != 200:
                out["errors"].append(["Settings", code])
            out["bios_settings"] = attributes(pending)


def collect(client, root, out):
    out.update(bios_checks=[], bios_settings={}, bios_source="")
    if client.d.get("suma_model"):
        suma_read(client,out)
        if ["Bios",401] in out["bios_checks"]:
            out.update(state="partial", errors=[["Bios",401]])
            return
    todo = deque()
    seen = set()

    def links(node, kind):
        for key, value in node.items():
            if key == "Members@odata.nextLink" and validpath(value):
                todo.append((kind, value))
            if key not in LINKS or key == "Bios":
                continue
            for child in value if isinstance(value, list) else [value]:
                if not isinstance(child, dict):
                    continue
                name = kind if key == "Members" else key
                path = resource_link(client, child)
                if validpath(path):
                    if name == "Systems":
                        todo.appendleft((name, path))
                    else:
                        todo.append((name, path))

    links(root, "Root")
    missing_links = not todo
    if not any(kind == "Systems" for kind, _ in todo):
        todo.appendleft(("Systems", "/redfish/v1/Systems"))
    if missing_links:
        todo.extend(
            (k, "/redfish/v1/" + k)
            for k in ["Chassis", "Managers", "UpdateService"]
        )
    while todo and len(seen) < 180 and time.monotonic() < client.deadline:
        kind, path = todo.popleft()
        if path in seen:
            continue
        seen.add(path)
        try:
            status, node = client.request(path)
        except (OSError, ValueError, http.client.HTTPException):
            out["errors"].append([kind, 0])
            continue
        if status != 200 or not isinstance(node, dict):
            out["errors"].append([kind, status])
            continue
        if kind == "Systems" and "Members" not in node and not out.get("suma_v13") and not out["bios"] and len(out["bios_checks"]) < 12:
            read_bios(client, node, path, out)
        links(node, kind)
        if isinstance(node.get("Links"), dict):
            links(node["Links"], kind)
        out["types"].append(kind)
        # Preserve OEM field structure for adapters, never unknown values.
        oem = node.get("Oem")
        if isinstance(oem, dict):
            for vendor, data in list(oem.items())[:8]:
                if not isinstance(data, dict) or not re.fullmatch(
                    r"[A-Za-z_]{2,32}", vendor
                ):
                    continue
                tag = kind + "." + vendor
                if len(out["oem"]) < 80:
                    out["oem"][tag] = [
                        x
                        for x in data
                        if re.fullmatch(r"[A-Za-z_]{2,60}", x)
                        and not re.search("pass|secret|token|key|community", x, re.I)
                    ][:50]

        def add(name, item):
            row = {"group": name}
            for src in (
                item,
                item.get("Status"),
                item.get("Location", {}).get("PartLocation")
                if isinstance(item.get("Location"), dict)
                else None,
            ):
                if isinstance(src, dict):
                    for k, v in src.items():
                        if k in FIELDS and isinstance(v, (str, int, float, bool)):
                            row[k] = str(v)[:256]
            if len(row) > 1 and len(out["items"]) < 600:
                out["items"].append(row)

        if "Members" not in node:
            add(kind, node)
        for k in (
            "Temperatures",
            "Fans",
            "PowerSupplies",
            "PowerControl",
            "StorageControllers",
            "Entries",
        ):
            if isinstance(node.get(k), list):
                for item in node[k][:100]:
                    if isinstance(item, dict):
                        add(k, item)
    if not out["bios"] and out["bios_checks"]:
        codes = [code for name, code in out["bios_checks"] if name == "Bios"]
        out["errors"].append(["Bios", codes[-1] if codes else 0])
    out["state"] = (
        "partial"
        if todo or out["errors"] or not out["bios"] or not out["items"] or len(out["items"]) >= 600
        else "ok"
    )


def configured(info):
    path = Path("/run/systemd/network/05-pxe-bmc.network")
    return path.is_file() and path.read_text() == network(info)


def broker(url, context, token, body, info):
    # Forward only encrypted BMC TLS records on the identified USB interface.
    endpoint = urlsplit(url)
    conn = http.client.HTTPSConnection(
        endpoint.hostname, endpoint.port, context=context, timeout=16
    )
    try:
        conn.request(
            "POST",
            "/agent/bmc",
            json.dumps(body),
            {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        )
        sock = conn.sock
        reply = conn.getresponse()
        if reply.status != 200:
            raise OSError("broker")
        if reply.getheader("Content-Type") != "application/octet-stream":
            return json.loads(reply.read())
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
            raw.settimeout(5)
            raw.setsockopt(
                socket.SOL_SOCKET, socket.SO_BINDTODEVICE, info["name"].encode() + b"\0"
            )
            raw.connect((info["service"], info["port"]))
            for _ in range(180):
                tag = reply.read(1)
                size = int.from_bytes(reply.read(4), "big")
                if size > 131072:
                    raise ValueError("size")
                data = reply.read(size)
                if tag == b"J":
                    return json.loads(data)
                if tag == b"W":
                    raw.sendall(data)
                elif tag == b"R":
                    block = raw.recv(65536)
                    sock.sendall(len(block).to_bytes(4, "big") + block)
                else:
                    raise OSError("bad frame")
            raise TimeoutError()
    finally:
        conn.close()


def scan(fetch):
    info = {}
    try:
        info = discover()
        if info.get("state"):
            return info
        if not info.get("local_only") and not network(info):
            return dict(info, state="unsupported")
        if not info.get("local_only") and not configured(info):
            return dict(info, state="unconfigured")
        client = Client(info)
        status, root = client.request("/redfish/v1/")
        if info.get("suma_model") and status == 404:
            status, root = client.request("/redfish/v1")
        info.update(pin=client.pin, http=status)
        if status not in (200, 401, 403) or not isinstance(root, dict):
            return dict(info, state="bad_root")
        session = (
            root.get("Links", {})
            .get("Sessions", {})
            .get("@odata.id", "/redfish/v1/SessionService/Sessions")
        )
        if not validpath(session) or not session.rstrip("/").endswith("/Sessions"):
            return dict(info, state="bad_root")
        result = fetch(info, session)
        if not result:
            return dict(info, state="pair")
        status = result.get("status", 0)
        if result.get("blocked") or status in (400, 401, 403, 429):
            return dict(info, state="blocked")
        client.token = result.get("token", "")
        path = result.get("location", "")
        if not client.token:
            return dict(info, state="login_error", http=status)
        try:
            info.update(items=[], types=[], errors=[], bios={}, oem={})
            collect(client, root, info)
        finally:
            path = urlsplit(path).path
            if validpath(path) and path.startswith(session.rstrip("/") + "/"):
                try:
                    client.request(path, "DELETE")
                except Exception:
                    pass
        return info
    except Exception as exc:
        return dict(info, state="error", error=type(exc).__name__)


if __name__ == "__main__":
    prepare()

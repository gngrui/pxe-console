#!/usr/bin/env python3
import depot, imaging
import bios_baseline
import bmc, ssl
import fleet_ops as ops
import compiler
import terminal as bridge
from agent import profiles as hw_profiles
from catalog import Catalog
from kernel import Kernel
from live_output import wrap
import os, json, sqlite3, time, threading, subprocess, secrets, hmac, re, ipaddress, hashlib, shutil
from pathlib import Path
from package_manifest import manifest, read_status
from validate_storcli import validate as validate_vendor
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs

SCAN_AGENTS = (
    "0.9",
    "0.10.0",
    "0.10.1",
    "0.11.2",
    "0.12.0",
    "0.16.0",
    "0.17.1",
    "0.17.2",
    "0.19.0",
    "0.19.6",
)

BASE = Path(__file__).resolve().parent
DATA = Path(os.getenv("PXE_DATA", "/var/lib/pxe-console"))
DATA.mkdir(parents=True, exist_ok=True)
catalog = Catalog(BASE, DATA)
kernel = Kernel(DATA, Path(os.getenv("PXE_SOURCE_DIR", "/usr/src")))
CONF = Path(os.getenv("PXE_CONF", "/etc/pxe-console"))
WEB = Path(os.getenv("PXE_WEB", "/var/www/html"))
URL = os.getenv("PXE_URL", "http://192.168.254.10")
DEMO = os.getenv("PXE_DEMO") == "1"
depot.seed(DATA,None if DEMO else CONF)
ADMIN = (CONF / "admin.token").read_text().strip() if not DEMO else "demo"
AGENT = (
    json.loads((CONF / "agent.json").read_text())["token"] if not DEMO else "demo-agent"
)
from contextlib import contextmanager


@contextmanager
def db():
    c = sqlite3.connect(DATA / "db.sqlite", timeout=30)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def query(sql, args=()):
    with db() as c:
        return [dict(r) for r in c.execute(sql, args)]


def write(sql, args=()):
    with db() as c:
        return c.execute(sql, args).lastrowid


def device_id(serial):
    return hashlib.sha256(serial.encode()).hexdigest()[:32]


def migrate_sn(c):
    c.execute("CREATE TABLE IF NOT EXISTS fleet_migrations(name TEXT PRIMARY KEY)")
    if not c.execute("INSERT OR IGNORE INTO fleet_migrations VALUES('sn-v1')").rowcount:
        return
    # Newest registration owns the inventory and current boot credentials.
    rows = c.execute("SELECT id,serial FROM devices ORDER BY seen DESC,rowid DESC").fetchall()
    for old, sn in rows:
        if not sn:
            continue
        new = device_id(sn)
        if old == new:
            continue
        c.execute("UPDATE jobs SET device=? WHERE device=?", (new, old))
        for table in ("bmc_profiles", "bmc_identity", "bmc_grants", "scans"):
            c.execute(f"UPDATE OR IGNORE {table} SET device=? WHERE device=?", (new,old))
            c.execute(f"DELETE FROM {table} WHERE device=?", (old,))
        c.execute("UPDATE OR IGNORE devices SET id=? WHERE id=?", (new,old))
        c.execute("DELETE FROM devices WHERE id=?", (old,))
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS devices_sn ON devices(serial)")
    body = (BASE / "agent/stream_bench.sh").read_text()
    name = "stream_bench.sh"
    if c.execute("SELECT 1 FROM scripts WHERE name=?", (name,)).fetchone():
        name = "stream_bench.sh (PXE Fleet)"
    c.execute("INSERT INTO scripts(name,body,timeout) VALUES(?,?,3600)", (name,body))


with db() as c:
    c.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS images(id INTEGER PRIMARY KEY,arch TEXT,version TEXT,status TEXT,packages TEXT,created REAL,UNIQUE(arch,version));
    CREATE TABLE IF NOT EXISTS routes(arch TEXT PRIMARY KEY,version TEXT);
    CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,ip TEXT,serial TEXT,seen REAL,inventory TEXT);
    CREATE TABLE IF NOT EXISTS rf_settings(id INTEGER PRIMARY KEY,enabled INTEGER,auto INTEGER,interval INTEGER,hours INTEGER);
    INSERT OR IGNORE INTO rf_settings VALUES(1,1,1,300,0);
    CREATE TABLE IF NOT EXISTS bmc_identity(device TEXT PRIMARY KEY,proof TEXT);
    CREATE TABLE IF NOT EXISTS bmc_profiles(device TEXT PRIMARY KEY,data BLOB);
    CREATE TABLE IF NOT EXISTS bmc_grants(device TEXT PRIMARY KEY,boot TEXT,proof TEXT,pin TEXT,expires REAL,blocked INTEGER);
    CREATE TABLE IF NOT EXISTS scans(device TEXT PRIMARY KEY,ticket TEXT,state TEXT,updated REAL);
    CREATE TABLE IF NOT EXISTS scripts(id INTEGER PRIMARY KEY,name TEXT,body TEXT,timeout INTEGER);
    CREATE TABLE IF NOT EXISTS workflows(id INTEGER PRIMARY KEY,name TEXT,steps TEXT);
    CREATE TABLE IF NOT EXISTS job_counter(id INTEGER PRIMARY KEY CHECK(id=1),last INTEGER);
    CREATE TABLE IF NOT EXISTS previews(job INTEGER PRIMARY KEY,key TEXT,idx INTEGER,output TEXT);
    CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,device TEXT,name TEXT,steps TEXT,status TEXT,results TEXT,created REAL,updated REAL);
    """)
    c.execute("BEGIN IMMEDIATE")
    migrate_sn(c)
    compiler.init(c)
    bios_baseline.init(c)
    c.execute(
        "CREATE TABLE IF NOT EXISTS bindings(token TEXT PRIMARY KEY,owner TEXT,arch TEXT,version TEXT)"
    )
    for key in ["parent", "kind", "digest", "inputs"]:
        if key not in {x[1] for x in c.execute("pragma table_info(images)")}:
            c.execute("ALTER TABLE images ADD COLUMN " + key + " TEXT")
    c.execute("UPDATE images SET status='interrupted' WHERE status='building'")
    c.execute("UPDATE jobs SET status='interrupted' WHERE status='running' OR (status='queued' AND json_extract(steps,'$[0].clone') IS NOT NULL)")
    c.execute("INSERT OR IGNORE INTO job_counter VALUES(1,0)")
    c.execute(
        "UPDATE job_counter SET last=max(last,(SELECT coalesce(max(id),0) FROM jobs))"
    )
    c.execute(
        "DELETE FROM previews WHERE job NOT IN (SELECT id FROM jobs WHERE status='queued')"
    )
builder = compiler.Compiler(DATA, kernel, db, DEMO)


def slug(s, field="镜像版本"):
    if not isinstance(s, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", s
    ):
        raise ValueError(
            f"{field}应为 1–64 位，以英文字母或数字开头，可包含点、短横线和下划线，例如 v0.10-test"
        )
    return s


def archdir(a):
    return {"amd64": "x86_64", "arm64": "arm64"}[a]


def ready(a, v):
    p = WEB / "live" / archdir(a) / "versions" / v
    return all(
        (p / f).is_file() for f in ["vmlinuz", "initrd.img", "filesystem.squashfs"]
    )


def boot(a, q=None):
    v = query("SELECT version FROM routes WHERE arch=?", (a,))
    if q:
        matches = query(
            "SELECT DISTINCT owner,version FROM bindings WHERE arch=? AND token IN (?,?)",
            (a, q.get("mac", [""])[0].lower(), q.get("uuid", [""])[0].lower()),
        )
        if len(matches) > 1:
            return "#!ipxe\necho Conflicting device bindings\nshell\n"
        if matches:
            v = matches
    if not v:
        return "#!ipxe\necho No active image\nshell\n"
    path = f"{URL}/live/{archdir(a)}/versions/{v[0]['version']}"
    return f"#!ipxe\nkernel {path}/vmlinuz initrd=initrd.img boot=live components ip=dhcp fetch={path}/filesystem.squashfs\ninitrd {path}/initrd.img\nboot\n"


def reserve(c, b):
    a = b["arch"]
    archdir(a)
    version = b.get("version", "")
    if b.get("parent") or b.get("base"):
        raise ValueError("仅支持独立构建，请刷新页面")
    v=slug(version)
    if DEMO:
        raise ValueError("演示模式不构建镜像")
    if c.execute(
        "SELECT 1 FROM images WHERE arch=? AND version=?", (a, v)
    ).fetchone() or ready(a, v):
        raise ValueError(f"镜像版本 {v} 已存在，请更换镜像版本")
    kid = int(b.get("kernel_id") or 0) or None
    builder.artifact(c, kid, a)
    targets = b.get("targets", [])
    if (
        not isinstance(targets, list)
        or not all(isinstance(t, str) for t in targets)
        or (targets and b.get("activate"))
    ):
        raise ValueError("分发范围冲突")
    i = (
        max(
            [c.execute("SELECT coalesce(max(id),0) FROM images").fetchone()[0]]
            + [
                int(f.stem[6:])
                for f in DATA.glob("build-*.log")
                if f.stem[6:].isdigit()
            ]
        )
        + 1
    )
    p = DATA / ("inputs-" + secrets.token_hex(10))
    policy = compiler.boot_policy(builder.folder(kid), b.get("force_modules")) if kid else ""
    packages = catalog.freeze(a, b, p)
    if kid:
        (p/"boot-policy").write_text(policy)
    (p / "route.json").write_text(json.dumps([bool(b.get("activate")), targets]))
    c.execute(
        "INSERT INTO images(id,arch,version,status,packages,created,kernel_id,parent,kind,inputs) VALUES(?,?,?,'queued',?,?,?,?,?,?)",
        (i, a, v, packages, time.time(), kid, None, "full", p.name),
    )
    return i





def schedule():
    with builder.lock, db() as c:
        c.execute("BEGIN IMMEDIATE")
        if compiler.busy(c):
            return
        c.execute(
            "UPDATE images SET status='blocked' WHERE status='queued' AND kernel_id IN (SELECT id FROM kernels WHERE status IN ('failed','interrupted','canceled'))"
        )
        task = c.execute("""SELECT id,created,'image' AS kind FROM images WHERE status='queued' AND
        (kernel_id IS NULL OR kernel_id IN (SELECT id FROM kernels WHERE status='ready'))
        UNION ALL SELECT id,created,'kernel' FROM kernels WHERE status='queued' ORDER BY created LIMIT 1""").fetchone()
        if not task:
            return
        n = task["id"]
        if task["kind"] == "kernel":
            k = c.execute("SELECT * FROM kernels WHERE id=?", (n,)).fetchone()
            try:
                cfg = (builder.folder(n) / "input.config").read_text()
            except OSError:
                c.execute(
                    "UPDATE kernels SET status='failed',finished=? WHERE id=?",
                    (time.time(), n),
                )
                return
            c.execute("UPDATE kernels SET status='building' WHERE id=?", (n,))
            builder.cancel.clear()
            fn, args = builder.worker, (n, k["revision"], k["jobs"], k["mode"], cfg)
        else:
            c.execute("UPDATE images SET status='building' WHERE id=?", (n,))
            fn, args = (
                build,
                (dict(c.execute("SELECT * FROM images WHERE id=?", (n,)).fetchone()),),
            )
        c.commit()
        threading.Thread(target=fn, args=args, daemon=True).start()


def loop():
    while True:
        try:
            schedule()
        except Exception:
            import traceback

            traceback.print_exc()
        time.sleep(1)


def build(row):
    id, a, v = row["id"], row["arch"], row["version"]
    p = DATA / row["inputs"]
    root = WEB / "live" / archdir(a) / "versions"
    logpath = DATA / f"build-{id}.log"
    try:
        if shutil.disk_usage(DATA).free < 2 * 2**30:
            raise ValueError("可用空间不足 2 GiB")
        with db() as c:
            custom = builder.artifact(c, row["kernel_id"], a)
        kdir = ""
        with logpath.open("w") as log:
            if row["parent"] or row["kind"] in ("derived","base"):
                raise ValueError("旧版构建任务已停用，请重新完整构建")
            if custom:
                kdir = builder.folder(custom["id"])
                if compiler.sha(kdir / "image.deb") != custom["checksum"]:
                    raise ValueError("内核 DEB 校验失败")
                (p / "kernel.json").write_text(
                    json.dumps(
                        {
                            key: custom[key]
                            for key in ("id", "revision", "release", "checksum")
                        }
                    )
                )
            subprocess.run(
                [
                    str(BASE / "build-image.sh"),
                    a,
                    v,
                    str(p / "apt.txt"),
                    str(p),
                    str(kdir),
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
        if not ready(a, v):
            raise ValueError("发布文件不完整")
        digest = ops.fingerprint(root / v)
        activate, targets = json.loads((p / "route.json").read_text())
        if (p / "work.path").exists():
            try:
                ops.cleanup((p / "work.path").read_text().strip())
            except Exception as e:
                with logpath.open("a") as log:
                    print("清理跳过", e, file=log)
        with db() as c:
            c.execute(
                "UPDATE images SET status='ready',digest=? WHERE id=?", (digest, id)
            )
            c.execute("SAVEPOINT routing")
            try:
                if activate:
                    c.execute("INSERT OR REPLACE INTO routes VALUES(?,?)", (a, v))
                if targets:
                    ops.bind(c, targets, v)
            except Exception as e:
                c.execute("ROLLBACK TO routing")
                with logpath.open("a") as log:
                    print("分发未更改", e, file=log)
    except Exception as e:
        with logpath.open("a") as log:
            print(e, file=log)
        write("UPDATE images SET status='failed' WHERE id=?", (id,))
        # Keep only the newest failed workspace managed by this release.
        for prior in query(
            "SELECT inputs FROM images WHERE id<>? AND status='failed' AND inputs IS NOT NULL",
            (id,),
        ):
            old = DATA / prior["inputs"]
            if (old / "work.path").is_file():
                try:
                    ops.cleanup((old / "work.path").read_text().strip())
                except (ValueError, OSError):
                    continue
            shutil.rmtree(old, ignore_errors=True)
    else:
        shutil.rmtree(p, ignore_errors=True)


def presence(d):
    age = max(0, time.time() - d["seen"])
    quick = (
        d["interval"]
        if "interval" in d.keys()
        else json.loads(d["inventory"]).get("heartbeat_interval")
    ) == 3
    warn, limit = (6, 10) if quick else (15, 24)
    return dict(
        age=age,
        warn=warn,
        limit=limit,
        status="离线" if age >= limit else "心跳延迟" if age >= warn else "在线",
    )


def terminal(device):
    if DEMO:
        raise ValueError("演示模式不连接真实设备")
    d = query("SELECT * FROM devices WHERE id=?", (device,))[0]
    ip = str(ipaddress.ip_address(d["ip"]))
    if presence(d)["status"] == "离线":
        raise ValueError("设备离线")
    inv = json.loads(d["inventory"])

    key = inv.get("ssh_host_key", "").split()
    if (
        len(key) < 2
        or key[0] != "ssh-ed25519"
        or not re.fullmatch(r"[A-Za-z0-9+/=]+", key[1])
    ):
        raise ValueError("尚未收到有效 SSH 主机公钥，请等待采集")
    return bridge.issue((ip, " ".join(key[:2])))


MANAGEMENT = os.getenv("PXE_MANAGEMENT_BIND", "")
WEB_HOST = MANAGEMENT or urlsplit(URL).hostname


def trusted(h):
    if getattr(h.server, "role", None) == "management":
        return True
    addr = h.client_address[0]
    if addr in ("127.0.0.1","::1",urlsplit(URL).hostname) and h.headers.get("Host","").startswith(("127.0.0.1:","localhost:")):
        return h.headers.get("Host","").split(":")[0] in ("localhost","127.0.0.1")
    allow = CONF/"management-ips"
    return allow.is_file() and addr in allow.read_text().split() and h.headers.get("Host","").split(":")[0] == WEB_HOST


class Handler(BaseHTTPRequestHandler):
    def send(self, obj, status=200, kind="application/json"):
        b = (
            json.dumps(obj, ensure_ascii=False).encode()
            if kind == "application/json"
            else obj.encode()
            if isinstance(obj, str)
            else obj
        )
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(b)

    def authorized(self, key):
        return hmac.compare_digest(
            self.headers.get("Authorization", ""), "Bearer " + key
        )

    def do_GET(self):
        self.handle_req(False)

    def do_POST(self):
        self.handle_req(True)

    def handle_req(self, post):
        path = urlsplit(self.path).path
        q = parse_qs(urlsplit(self.path).query)
        try:
            role = getattr(self.server, "role", "combined")
            deployment = path.startswith(("/boot/", "/agent/"))
            if role == "deployment" and not deployment:
                return self.send({"error": "请使用管理网络"}, 403)
            if role == "management":
                host = self.headers.get("Host", "").split(":")[0]
                if deployment or host != WEB_HOST:
                    return self.send({"error": "管理地址或接口不匹配"}, 403)
            if not post and path == "/ws/terminal":
                return bridge.connect(self, CONF, DATA)
            if not post and path in (
                "/",
                "/hardware.js",
                "/inspection.js",
                "/fflate.js",
                "/fleet.js",
                "/depot.js","/imaging.js",
                "/app.js",
                "/style.css",
                "/console.js",
                "/extensions.js",
                "/compile.js",
                "/gitview.js",
                "/editor.js",
                "/xterm.js",
                "/addon-fit.js",
                "/xterm.css",
            ):
                f = BASE / "static" / ("index.html" if path == "/" else path[1:])
                return self.send(
                    f.read_bytes(),
                    kind={
                        ".html": "text/html; charset=utf-8",
                        ".js": "text/javascript; charset=utf-8",
                        ".css": "text/css",
                    }[f.suffix],
                )
            if not post and path.startswith("/boot/"):
                return self.send(boot(path.split("/")[-1], q), kind="text/plain")
            origin = self.headers.get("Origin")
            web = (path.startswith("/api/") and self.headers.get("X-PXE-Console") == "web"
                   and self.headers.get("Sec-Fetch-Site","same-origin") in ("same-origin","none")
                   and (not origin or origin in ("http://"+self.headers.get("Host",""),"https://"+self.headers.get("Host",""))))
            if web and (CONF/"management-ips").is_file() and not trusted(self):
                return self.send({"error":"当前 IP 不在管理地址清单中"},403)
            if not web and not self.authorized(AGENT if path.startswith("/agent/") else ADMIN):
                return self.send({"error": "未授权"}, 401)
            if path in ("/api/files","/agent/files"):
                try:
                    return depot.serve(self,DATA,q,post,path.startswith("/agent/"))
                except OSError as e:
                    raise ValueError("文件操作失败 · "+str(e)) from e

            if post and path == "/api/upload-deb":
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 64 * 1024 * 1024:
                    raise ValueError("文件必须在 64 MiB 以内")
                blob = self.rfile.read(length)
                if len(blob) != length:
                    raise ValueError("上传不完整")
                return self.send(catalog.change(q["arch"][0], "upload", blob=blob))
            b = {}
            if post:
                n = int(self.headers.get("Content-Length", 0))
                if n > 16 * 1024 * 1024:
                    return self.send({"error": "请求过大"}, 413)
                b = json.loads(self.rfile.read(n) or b"{}")
            if path in ("/agent/bmc", "/api/bmc"):
                return self.send({"error":"Redfish 已暂停"}, 403)
            if path == "/api/bios-baseline" and post:
                with db() as c:
                    out = bios_baseline.handle(c, b)
                return self.send(out)
            if path == "/api/hardware" and post:
                ids = b.get("ids")
                if (
                    not isinstance(ids, list)
                    or not 1 <= len(ids) <= 100
                    or not all(isinstance(x, str) for x in ids)
                ):
                    raise ValueError("每次请选择 1–100 台")
                op = b.get("op", "read")
                result = []
                with db() as c:
                    if op == "scan":
                        c.execute("BEGIN IMMEDIATE")
                    for key in dict.fromkeys(ids):
                        r = c.execute(
                            "SELECT d.*,s.state as scan_state FROM devices d LEFT JOIN scans s ON s.device=d.id WHERE d.id=?",
                            (key,),
                        ).fetchone()
                        if not r:
                            raise ValueError("设备已经删除，请刷新")
                        row = dict(r)
                        row.update(presence(r))
                        inv = json.loads(r["inventory"])
                        if op == "scan":
                            hw_profiles.require_supported_inventory(inv, "硬件抓取")
                            if row["status"] != "在线" or inv.get("agent_version") not in SCAN_AGENTS:
                                raise ValueError(
                                    row["ip"] + " 需要在线的 v0.9 或更新 Agent"
                                )
                            if row["scan_state"] not in ("running", "pending"):
                                c.execute(
                                    "INSERT OR REPLACE INTO scans VALUES(?,?,?,?)",
                                    (
                                        key,
                                        secrets.token_hex(12),
                                        "pending",
                                        time.time(),
                                    ),
                                )
                            result.append(key)
                        else:
                            cleaned_inv, col = bios_baseline.strip_unsupported_inventory(inv)
                            row["inventory"] = json.dumps(cleaned_inv, ensure_ascii=False)
                            row["supported_model"] = bool(col)
                            row["profile_id"] = col.profile_id if col else ""
                            row["profile_name"] = col.display_name if col else ""
                            row["supported_models_text"] = hw_profiles.supported_names_text()
                            row["baselines"] = (
                                bios_baseline.baselines_for_profile(c, col.profile_id)
                                if col
                                else []
                            )
                            result.append(row)
                return self.send(result)
            if path == "/api/presence" and not post:
                return self.send(
                    {
                        d["id"]: {
                            **presence(d),
                            "seen": d["seen"],
                            "scan_state": d["scan_state"],
                            "stamp": d["stamp"],
                            "clock": time.time(),
                        }
                        for d in query(
                            "SELECT id,seen,json_extract(inventory,'$.heartbeat_interval') AS interval,json_extract(inventory,'$.scan_received') AS stamp,scans.state AS scan_state FROM devices LEFT JOIN scans ON scans.device=devices.id"
                        )
                    }
                )
            if path == "/api/state" and not post:
                snapshot = {
                    k: query(
                        "SELECT * FROM "
                        + k
                        + " ORDER BY "
                        + ("seen DESC" if k == "devices" else "rowid DESC")
                    )
                    for k in (
                        "images",
                        "routes",
                        "devices",
                        "scripts",
                        "workflows",
                        "jobs",
                    )
                }
                if q.get("compact") == ["1"]:
                    for job in snapshot["jobs"]:
                        job.pop("steps", None)
                scan_states = {
                    x["device"]: x["state"]
                    for x in query("SELECT device,state FROM scans")
                }
                for device in snapshot["devices"]:
                    device.update(presence(device))
                    device["scan_state"] = scan_states.get(device["id"])
                    inv = json.loads(device["inventory"])
                    col = hw_profiles.resolve_inventory_profile(inv)
                    if q.get("compact") == ["1"]:
                        compact = {
                            k: inv[k]
                            for k in (
                                "serial",
                                "uuid",
                                "model",
                                "vendor",
                                "arch",
                                "hostname",
                                "image",
                                "disks",
                                "agent_version",
                                "scan_received",
                                "issues",
                                "scan_seconds",
                                "release",
                                "bios_version",
                            )
                            if k in inv
                        }
                        compact["profile_id"] = col.profile_id if col else ""
                        compact["profile_name"] = col.display_name if col else ""
                        compact["inspection_supported"] = bool(col)
                        device["inventory"] = json.dumps(compact, ensure_ascii=False)
                    else:
                        cleaned_inv, _ = bios_baseline.strip_unsupported_inventory(inv)
                        device["inventory"] = json.dumps(cleaned_inv, ensure_ascii=False)
                snapshot["server_time"] = time.time()
                snapshot["supported_models"] = hw_profiles.supported_models()
                snapshot["bindings"] = query(
                    "SELECT DISTINCT owner,version FROM bindings"
                )
                return self.send(snapshot)
            if path == "/api/package-config" and not post:
                return self.send(catalog.view())
            if path == "/api/catalog" and post:
                if b.get("op") == "upload":
                    raise ValueError("请上传 DEB")
                return self.send(
                    catalog.change(
                        b["arch"], b["op"], b.get("name", ""), b.get("default", False)
                    )
                )
            if path.startswith("/api/compile/") and post:
                return self.send(builder.handle(path.split("/")[-1], b))
            if path.startswith("/api/kernel/") and post:
                result = kernel.handle(path.split("/")[-1], b)
                if path == "/api/kernel/graph":
                    result["kernels"] = query(
                        "SELECT id, name, revision, status FROM kernels ORDER BY id DESC"
                    )
                return self.send(result)
            if path == "/api/image-support" and not post:
                import image_support
                a,v=q["arch"][0],slug(q["version"][0])
                found=query("SELECT kernel_id FROM images WHERE status='ready' AND arch=? AND version=?",(a,v))
                if not found or not ready(a,v):
                    raise ValueError("镜像未就绪")
                return self.send(image_support.inspect(WEB/"live"/archdir(a)/"versions"/v,bool(found[0]["kernel_id"])))
            if path == "/api/image-packages" and not post:
                a = q["arch"][0]
                v = slug(q["version"][0])
                p = WEB / "live" / archdir(a) / "versions" / v
                row = query("SELECT * FROM images WHERE arch=? AND version=?", (a, v))[
                    0
                ]
                if (p / "packages.json").is_file():
                    return self.send(json.loads((p / "packages.json").read_text()))
                if not ready(a, v):
                    raise ValueError("镜像尚未就绪")
                # Old/imported images: actual installed list, historic requested baseline unknown.
                result = manifest(
                    read_status(p / "filesystem.squashfs"),
                    "",
                    row["packages"] or "",
                    [],
                    a,
                )
                result["legacy"] = True
                return self.send(result)
            if path == "/api/build" and post:
                with db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    i = reserve(c, b)
                return self.send({"id": i})
            if path == "/api/fleet" and post:
                op = b["op"]
                if op == "storage":
                    work = (
                        []
                        if DEMO
                        else sorted(
                            p.name
                            for p in ops.WORK.glob("build-*-*-??????")
                            if p.is_dir()
                        )
                    )
                    return self.send(dict(rows=ops.storage(DATA, WEB), work=work))
                if op == "tasks":
                    return self.send(query("SELECT * FROM kernels ORDER BY id DESC"))
                with db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    if op == "bind":
                        ops.bind(c, b["ids"], b["version"])
                    elif op == "cancel":
                        table = {"image": "images", "kernel": "kernels"}[b["kind"]]
                        if not c.execute(
                            "UPDATE "
                            + table
                            + " SET status='canceled' WHERE id=? AND status='queued'",
                            (int(b["id"]),),
                        ).rowcount:
                            raise ValueError("仅能撤回排队任务")
                    elif op == "clean":
                        if DEMO or compiler.busy(c):
                            raise ValueError("不可清理")
                        ops.cleanup(ops.WORK / slug(b["name"], "工作目录名称"))
                    else:
                        raise ValueError("未知操作")
                return self.send({"ok": True})
            if path == "/api/import" and post:
                a = b["arch"]
                v = slug(b["version"])
                if not ready(a, v):
                    raise ValueError("版本目录缺少三个镜像文件")
                return self.send(
                    {
                        "id": write(
                            "INSERT INTO images(arch,version,status,packages,created) VALUES(?,?,?,?,?)",
                            (a, v, "ready", "", time.time()),
                        )
                    }
                )
            if path == "/api/activate" and post:
                a = b["arch"]
                v = slug(b["version"])
                with db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    if not ready(a, v):
                        raise ValueError("镜像不完整")
                    if not c.execute(
                        "SELECT id FROM images WHERE arch=? AND version=? AND status='ready'",
                        (a, v),
                    ).fetchone():
                        raise ValueError("版本未就绪")
                    c.execute(
                        "INSERT INTO routes VALUES(?,?) ON CONFLICT(arch) DO UPDATE SET version=excluded.version",
                        (a, v),
                    )
                return self.send({"ok": True})
            if path == "/api/deactivate" and post:
                a = b["arch"]
                archdir(a)
                v = slug(b["version"])
                write("DELETE FROM routes WHERE arch=? AND version=?", (a, v))
                return self.send({"ok": True})
            if path == "/api/delete-image" and post:
                a = b["arch"]
                v = slug(b["version"])
                parent = WEB / "live" / archdir(a) / "versions"
                target = parent / v
                if b.get("confirm") != v:
                    raise ValueError("请确认版本号")
                staged = None
                try:
                    with db() as c:
                        c.execute("BEGIN IMMEDIATE")
                        row = c.execute(
                            "SELECT * FROM images WHERE arch=? AND version=?", (a, v)
                        ).fetchone()
                        if not row:
                            raise ValueError("镜像不存在")
                        if c.execute(
                            "SELECT 1 FROM bindings WHERE arch=? AND version=?", (a, v)
                        ).fetchone():
                            raise ValueError("请先解除设备绑定")
                        if row["status"] in ("queued", "building"):
                            raise ValueError("构建中不能删除")
                        if c.execute(
                            "SELECT 1 FROM routes WHERE arch=? AND version=?", (a, v)
                        ).fetchone():
                            raise ValueError("请先切换或停用当前下发版本")
                        for d in c.execute(
                            "SELECT inventory FROM devices WHERE seen>?",
                            (time.time() - 90,),
                        ):
                            inv = json.loads(d["inventory"])
                            da = {"x86_64": "amd64", "aarch64": "arm64"}.get(
                                inv.get("arch"), inv.get("arch")
                            )
                            if inv.get("image") == v and (not da or da == a):
                                raise ValueError("仍有在线设备使用该镜像，请先迁移")
                        if target.is_symlink() or parent.resolve() != parent.absolute():
                            raise ValueError("拒绝删除符号链接目录")
                        if target.exists():
                            if not target.is_dir():
                                raise ValueError("异常镜像路径")
                            staged = parent / (".deleted-" + secrets.token_hex(16))
                            target.rename(staged)
                        if row["inputs"] and re.fullmatch(
                            "inputs-[0-9a-f]{20}", row["inputs"]
                        ):
                            shutil.rmtree(DATA / row["inputs"], ignore_errors=True)
                        c.execute("DELETE FROM images WHERE id=?", (row["id"],))
                except Exception:
                    if staged and staged.exists():
                        staged.rename(target)
                    raise
                if staged:
                    try:
                        shutil.rmtree(staged)
                    except OSError as e:
                        return self.send(
                            {
                                "ok": True,
                                "warning": "记录已删除，但残留目录需管理员清理："
                                + str(staged),
                            }
                        )
                return self.send({"ok": True})
            if path == "/api/log" and not post:
                f = DATA / f"build-{int(q['id'][0])}.log"
                if not f.exists():
                    return self.send({"log": "暂无日志，请查看任务状态"})
                with f.open("rb") as stream:
                    stream.seek(max(0, f.stat().st_size - 100000))
                    out = stream.read().decode(errors="replace")
                return self.send({"log": out})
            if path == "/api/script" and post:
                name = b["name"].strip()
                body = b["body"]
                timeout = int(b.get("timeout", 60))
                if not name or not body or not 1 <= timeout <= 3600:
                    raise ValueError("名称、脚本或超时无效")
                if b.get("id"):
                    write(
                        "UPDATE scripts SET name=?,body=?,timeout=? WHERE id=?",
                        (name, body, timeout, int(b["id"])),
                    )
                else:
                    write(
                        "INSERT INTO scripts(name,body,timeout) VALUES(?,?,?)",
                        (name, body, timeout),
                    )
                return self.send({"ok": True})
            if path == "/api/remove" and post:
                table = b["table"]
                if table not in ("jobs", "devices", "scripts", "workflows"):
                    raise ValueError("无效类型")
                with db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    row = c.execute(
                        f"SELECT * FROM {table} WHERE id=?", (b["id"],)
                    ).fetchone()
                    if not row:
                        raise ValueError("记录已删除，请刷新")
                    if table == "devices":
                        if c.execute(
                            "SELECT 1 FROM bindings WHERE owner=?", (row["id"],)
                        ).fetchone():
                            raise ValueError("请先解除镜像绑定")
                        if (
                            row["seen"] != b["seen"]
                            or presence(row)["status"] != "离线"
                        ):
                            raise ValueError("设备已签到或仍在线，请刷新")
                        c.execute(
                            "UPDATE jobs SET status='interrupted',updated=? WHERE device=? AND status='running' AND updated<?",
                            (time.time(), row["id"], time.time() - 3800),
                        )
                        if c.execute(
                            "SELECT 1 FROM jobs WHERE device=? AND status IN ('queued','running')",
                            (row["id"],),
                        ).fetchone():
                            raise ValueError("设备仍有排队或运行中的任务，请先处理任务")
                    elif table == "jobs":
                        if (
                            row["created"] != b["created"]
                            or row["status"] != b["status"]
                        ):
                            raise ValueError("任务状态已变化，请刷新")
                        if row["status"] == "running":
                            raise ValueError("运行中不可删除")
                        c.execute("DELETE FROM previews WHERE job=?", (row["id"],))
                    else:
                        if row["name"] != b["name"]:
                            raise ValueError("名称已变化，请刷新")
                        if table == "scripts":
                            refs = [
                                w["name"]
                                for w in c.execute("SELECT name,steps FROM workflows")
                                if row["id"] in json.loads(w["steps"])
                            ]
                            if refs:
                                raise ValueError(
                                    "请先从以下功能移除此脚本：" + "、".join(refs)
                                )
                    if table == "devices":
                        c.execute(
                            "DELETE FROM bmc_identity WHERE device=?", (row["id"],)
                        )
                        c.execute("DELETE FROM bmc_grants WHERE device=?", (row["id"],))
                        c.execute(
                            "DELETE FROM bmc_profiles WHERE device=?", (row["id"],)
                        )
                        c.execute("DELETE FROM scans WHERE device=?", (row["id"],))
                    c.execute(f"DELETE FROM {table} WHERE id=?", (row["id"],))
                return self.send({"ok": True})
            if path == "/api/workflow" and post:
                steps = [int(x) for x in b["steps"]]
                with db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    if (
                        not b["name"].strip()
                        or not steps
                        or any(
                            not c.execute(
                                "SELECT id FROM scripts WHERE id=?", (s,)
                            ).fetchone()
                            for s in steps
                        )
                    ):
                        raise ValueError("功能名称或步骤无效")
                    if b.get("id"):
                        c.execute(
                            "UPDATE workflows SET name=?,steps=? WHERE id=?",
                            (b["name"], json.dumps(steps), int(b["id"])),
                        )
                    else:
                        c.execute(
                            "INSERT INTO workflows(name,steps) VALUES(?,?)",
                            (b["name"], json.dumps(steps)),
                        )
                return self.send({"ok": True})
            if path == "/api/imaging":
                with db() as c:
                    return self.send(imaging.handle(DATA/"disk-images",c,b,URL,lambda d:presence(d)["status"]=="在线",trusted(self) and not DEMO))
            if path == "/api/transfer" and post:
                return self.send(depot.transfer(b,DATA))
            if path == "/api/dispatch" and post:
                ids = list(dict.fromkeys(b["devices"]))
                jobs = []
                with db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    if b.get("biosFile"):
                        if len(ids)!=1: raise ValueError("每次选择一台设备")
                        row=c.execute("SELECT * FROM devices WHERE id=?",(ids[0],)).fetchone()
                        if not row or presence(row)["status"]!="在线": raise ValueError("设备离线")
                        steps=[depot.bios_step(DATA,b["biosFile"],json.loads(row["inventory"]))]
                        name=steps[0]["name"]
                    elif b.get("transfer"):
                        steps = [depot.transfer(b["transfer"],DATA)]
                        name = steps[0]["name"]
                    elif b.get("script"):
                        row = c.execute(
                            "SELECT * FROM scripts WHERE id=?", (int(b["script"]),)
                        ).fetchone()
                        if not row:
                            raise ValueError("脚本不存在")
                        name, steps = row["name"], [dict(row)]
                    else:
                        w = c.execute(
                            "SELECT * FROM workflows WHERE id=?", (int(b["workflow"]),)
                        ).fetchone()
                        if not w:
                            raise ValueError("功能不存在")
                        name = w["name"]
                        steps = [
                            dict(
                                c.execute(
                                    "SELECT * FROM scripts WHERE id=?", (s,)
                                ).fetchone()
                            )
                            for s in json.loads(w["steps"])
                        ]
                    for d in ids:
                        if not c.execute(
                            "SELECT 1 FROM devices WHERE id=?", (d,)
                        ).fetchone():
                            raise ValueError("未知设备")
                        created = time.time()
                        jid = c.execute(
                            "UPDATE job_counter SET last=last+1 RETURNING last"
                        ).fetchone()[0]
                        c.execute(
                            "INSERT INTO jobs(id,device,name,steps,status,results,created,updated) VALUES(?,?,?,?,?,?,?,?)",
                            (
                                jid,
                                d,
                                name,
                                json.dumps(steps),
                                "queued",
                                "[]",
                                created,
                                created,
                            ),
                        )
                        if b.get("watch"):
                            c.execute(
                                "INSERT INTO previews VALUES(?,?,?,?)",
                                (jid, secrets.token_hex(16), 0, ""),
                            )
                        jobs.append(dict(id=jid, device=d, created=created))
                return self.send({"count": len(ids), "jobs": jobs})
            if path == "/agent/preview" and post:
                with db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    row = c.execute(
                        """SELECT j.results FROM jobs j JOIN devices d ON j.device=d.id
                        JOIN previews p ON p.job=j.id WHERE j.id=? AND j.device=? AND d.ip=?
                        AND j.status='running' AND p.key=?""",
                        (int(b["job"]), b["device"], self.client_address[0], b["key"]),
                    ).fetchone()
                    if not row or len(json.loads(row["results"])) != int(b["index"]):
                        raise ValueError("任务或步骤已失效")
                    c.execute(
                        "UPDATE previews SET idx=?,output=? WHERE job=?",
                        (int(b["index"]), str(b["output"])[-16000:], int(b["job"])),
                    )
                return self.send({"ok": True})
            if path == "/api/output" and not post:
                rows = query(
                    """SELECT j.id,j.device,j.created,j.status,j.name,j.results,p.output,p.idx
                    FROM jobs j LEFT JOIN previews p ON p.job=j.id WHERE j.id=?""",
                    (int(q["id"][0]),),
                )
                return self.send(rows[0] if rows else None)
            if path == "/agent/checkin" and post:
                inv = b.get("inventory")
                ip = str(ipaddress.ip_address(self.client_address[0]))
                if inv is None:
                    prior = query(
                        "SELECT inventory FROM devices WHERE id=? AND ip=?",
                        (b.get("device"), ip),
                    )
                    if not prior:
                        return self.send({"register": True})
                    inv = json.loads(prior[0]["inventory"])
                    if inv.get("boot_id") != b.get("boot_id"):
                        return self.send({"register": True})
                serial = str(inv.get("serial") or "").strip()
                if serial.lower() in (
                    "",
                    "none",
                    "unknown",
                    "default string",
                    "to be filled by o.e.m.",
                    "not specified",
                ):
                    raise ValueError("缺少有效整机 SN，无法注册")
                d = device_id(serial)
                with db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    old = c.execute(
                        "SELECT inventory FROM devices WHERE id=?", (d,)
                    ).fetchone()
                    if old and json.loads(old[0]).get("boot_id") != inv.get("boot_id"):
                        c.execute(
                            "UPDATE jobs SET status='interrupted',updated=? WHERE device=? AND status='running'",
                            (time.time(), d),
                        )
                    if b.get("inventory") is None:
                        col = hw_profiles.resolve_inventory_profile(inv)
                        c.execute(
                            "UPDATE devices SET seen=? WHERE id=?", (time.time(), d)
                        )
                    else:
                        proof = inv.pop("proof", "")
                        c.execute(
                            "insert or replace into bmc_identity values(?,?)",
                            (
                                d,
                                proof
                                if isinstance(self.connection, ssl.SSLSocket)
                                else "",
                            ),
                        )
                        inv.pop("scan_received", None)
                        inv, col = bios_baseline.strip_unsupported_inventory(inv)
                        if col and "disks" in inv and "network" in inv:
                            previous = json.loads(old[0]) if old else {}
                            inv["scan_received"] = (
                                previous.get("scan_received", time.time())
                                if inv.get("scan_id")
                                and inv.get("scan_id") == previous.get("scan_id")
                                else time.time()
                            )
                        c.execute(
                            "INSERT INTO devices VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET ip=excluded.ip,seen=excluded.seen,inventory=excluded.inventory",
                            (d, ip, serial, time.time(), json.dumps(inv, ensure_ascii=False)),
                        )
                    c.execute(
                        "UPDATE jobs SET status='interrupted',updated=? WHERE device=? AND status='running' AND updated<?",
                        (time.time(), d, time.time() - 3800),
                    )
                    j = c.execute(
                        "SELECT * FROM jobs WHERE device=? AND status='queued' AND NOT EXISTS(SELECT 1 FROM jobs WHERE device=? AND status='running') ORDER BY id LIMIT 1",
                        (d, d),
                    ).fetchone()
                    if j:
                        clone=json.loads(j["steps"])[0].get("clone")
                        if clone:
                            running=c.execute("SELECT count(*) FROM jobs WHERE status='running' AND json_extract(steps,'$[0].clone') IS NOT NULL").fetchone()[0]
                            batch=c.execute("SELECT count(*) FROM jobs WHERE status='running' AND json_extract(steps,'$[0].clone.batch')=?",(clone["batch"],)).fetchone()[0]
                            if clone["boot"]!=inv.get("boot_id") or clone["expires"]<time.time():
                                c.execute("UPDATE jobs SET status='interrupted',updated=? WHERE id=?",(time.time(),j["id"]))
                                j=None
                            elif running>=4 or batch>=clone["parallel"]:
                                j=None
                    if b.get("busy"):
                        c.execute("UPDATE jobs SET updated=? WHERE device=? AND status='running'",(time.time(),d))
                        j = None
                    if j:
                        c.execute(
                            "UPDATE jobs SET status='running',updated=? WHERE id=?",
                            (time.time(), j["id"]),
                        )
                    job = None
                    if j:
                        job = {"id": j["id"], "steps": json.loads(j["steps"])}
                        stream = c.execute(
                            "SELECT key FROM previews WHERE job=?", (j["id"],)
                        ).fetchone()
                        if stream:
                            for idx, step in enumerate(job["steps"]):
                                step["body"] = wrap(
                                    step["body"], j["id"], d, stream["key"], idx
                                )
                    oldscan = c.execute(
                        "SELECT ticket FROM scans WHERE device=?", (d,)
                    ).fetchone()
                    ticket = oldscan[0] if oldscan else ""
                    if col and inv.get("agent_version") in SCAN_AGENTS:
                        if ticket == b.get("scan_ack"):
                            ticket = ""
                        state = b.get("scan_state")
                        if state not in ("running", "idle", "failed"):
                            state = "idle"
                        c.execute(
                            "INSERT OR REPLACE INTO scans VALUES(?,?,?,?)",
                            (d, ticket, "pending" if ticket else state, time.time()),
                        )
                    elif oldscan:
                        c.execute("DELETE FROM scans WHERE device=?", (d,))
                        ticket = ""
                    policy = dict(bmc.settings(c), enabled=0)
                return self.send(
                    {"device": d, "job": job, "scan_ticket": ticket, "rf": policy}
                )
            if path == "/agent/result" and post:
                with db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    j = c.execute(
                        "SELECT * FROM jobs WHERE id=? AND device=? AND status='running'",
                        (int(b["job"]), b["device"]),
                    ).fetchone()
                    if not j:
                        raise ValueError("任务状态无效")
                    if not c.execute(
                        "SELECT 1 FROM devices WHERE id=? AND ip=?",
                        (b["device"], self.client_address[0]),
                    ).fetchone():
                        raise ValueError("设备地址不匹配")
                    results = json.loads(j["results"])
                    idx = int(b["index"])
                    if idx != len(results):
                        raise ValueError("步骤顺序错误")
                    rc = int(b["rc"])
                    results.append(
                        {"index": idx, "rc": rc, "output": str(b["output"])[:60000]}
                    )
                    status = (
                        "failed"
                        if rc
                        else "success"
                        if len(results) == len(json.loads(j["steps"]))
                        else "running"
                    )
                    if status != "running":
                        c.execute("DELETE FROM previews WHERE job=?", (j["id"],))
                    c.execute(
                        "UPDATE jobs SET status=?,results=?,updated=? WHERE id=?",
                        (status, json.dumps(results), time.time(), j["id"]),
                    )
                return self.send({"ok": True})
            if path == "/api/terminal" and post:
                device = b["device"]
                if isinstance(device,str) and device.startswith("local:"):
                    import pwd
                    # Direct management UI only. Keep disk operations on trusted().
                    host = self.headers.get("Host", "")
                    direct = (web and origin in ("http://"+host, "https://"+host)
                              and host.split(":")[0] == WEB_HOST
                              and not (CONF/"management-ips").exists())
                    if DEMO or not (trusted(self) or direct):
                        raise ValueError("请从配置的管理地址打开终端，并检查管理 IP 清单")
                    try:
                        pwd.getpwnam("geng")
                    except KeyError:
                        raise ValueError("管理机缺少本地用户 geng")
                    name = device[6:]
                    if not re.fullmatch("[a-zA-Z0-9_-]{1,32}",name):
                        raise ValueError("会话名称无效")
                    return self.send(bridge.issue((name,None)))
                return self.send(terminal(device))
            self.send({"error": "未找到"}, 404)
        except (
            ValueError,
            KeyError,
            IndexError,
            sqlite3.IntegrityError,
            FileNotFoundError,
        ) as e:
            self.send({"error": str(e)}, 400)
        except Exception as e:
            self.log_error("%s", e)
            self.send({"error": "服务内部错误"}, 500)


def make_listeners(bind, port):
    if not MANAGEMENT:
        return [bmc.listener(ThreadingHTTPServer, Handler, bind, CONF, port)]
    addresses = [ipaddress.IPv4Address(x) for x in (bind, MANAGEMENT)]
    if len(set(addresses)) != 2 or any(x.is_unspecified or x.is_multicast for x in addresses):
        raise ValueError("部署和管理地址必须是不同的单播地址")
    management = ThreadingHTTPServer((MANAGEMENT, port), Handler)
    management.role = "management"
    try:
        deployment = bmc.listener(ThreadingHTTPServer, Handler, bind, CONF, management.server_port)
    except Exception:
        management.server_close()
        raise
    deployment.role = "deployment"
    return [management, deployment]


if __name__ == "__main__":
    bind = os.getenv("PXE_BIND", "127.0.0.1")
    port = int(os.getenv("PXE_PORT", "8088"))
    if not DEMO:
        listeners = make_listeners(bind, port)
        http = listeners[0]
        for other in listeners[1:]:
            threading.Thread(target=other.serve_forever, daemon=True).start()
        threading.Thread(target=loop, daemon=True).start()
    else:
        http = ThreadingHTTPServer((bind, port), Handler)
    http.serve_forever()

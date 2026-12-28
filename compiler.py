import hashlib
import json
import platform
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

CACHE = Path("/var/cache/pxe-compiler")
UNIT = "pxe-kbuild.service"
ACTIVE = ("building", "canceling")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def configs():
    return {
        p.name: p
        for p in Path("/boot").glob("config-*")
        if p.is_file() and not p.is_symlink()
    }


def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS kernels(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, revision TEXT, mode TEXT,
      jobs INTEGER, status TEXT, created REAL, finished REAL, release TEXT, checksum TEXT)""")
    c.execute(
        "UPDATE kernels SET status='interrupted',finished=? WHERE status IN ('building','canceling')",
        (time.time(),),
    )
    if "kernel_id" not in {r[1] for r in c.execute("PRAGMA table_info(images)")}:
        c.execute("ALTER TABLE images ADD COLUMN kernel_id INTEGER")


def busy(c):
    return bool(
        c.execute(
            "SELECT 1 FROM kernels WHERE status IN ('building','canceling')"
        ).fetchone()
        or c.execute("SELECT 1 FROM images WHERE status='building'").fetchone()
    )


def busy_other(c, num):
    return (
        c.execute(
            "SELECT 1 FROM kernels WHERE id<>? AND status IN ('building','queued','canceling')",
            (num,),
        ).fetchone()
        or c.execute(
            "SELECT 1 FROM images WHERE status IN ('building','queued') AND (kernel_id IS NULL OR kernel_id<>?)",
            (num,),
        ).fetchone()
    )


class Compiler:
    def __init__(self, data, kernel, db, demo):
        self.root = data / "kernels"
        self.root.mkdir(exist_ok=True)
        self.kernel = kernel
        self.db = db
        self.demo = demo
        self.lock = threading.RLock()
        self.cancel = threading.Event()

    def folder(self, num):
        return self.root / str(int(num))

    def guard(self):
        if self.demo:
            raise ValueError("演示模式不允许编译内核")
        if platform.machine() != "x86_64":
            raise ValueError("当前仅支持 amd64 原生编译")

    def handle(self, op, b):
        with self.lock, self.db() as c:
            if op == "list":
                return dict(
                    rows=[
                        dict(r)
                        for r in c.execute("SELECT * FROM kernels ORDER BY id DESC")
                    ],
                    configs=sorted(configs(), reverse=True),
                    free=shutil.disk_usage(CACHE.parent).free,
                    busy=busy(c),
                    native=platform.machine(),
                    demo=self.demo,
                )
            if op == "defaults":
                validate_config(b["baseline"])
                raid = linkdata_option(self.kernel,self.kernel.revision(b["revision"]))
                return dict(config=driver_defaults(b["baseline"],raid), raid=raid)
            if op == "modules":
                self.artifact(c,int(b["id"]),"amd64")
                return dict(modules=driver_list(self.folder(b["id"])))
            if op == "preset":
                file=configs().get(b.get("preset"))
                if not file:
                    raise ValueError("配置不存在")
                return dict(config=file.read_text())
            if op == "comparison":
                return comparison(self.folder(b["id"]))
            if op == "preview":
                validate_config(b.get("baseline"))
                validate_config(b.get("config"))
                return dict(rows=diff_config(b["baseline"],b["config"],None))
            if op == "log":
                path = self.folder(b["id"]) / "build.log"
                if not path.exists():
                    return dict(text="")
                with path.open("rb") as f:
                    f.seek(max(0, path.stat().st_size - 180000))
                    return dict(text=f.read().decode(errors="replace"))
            self.guard()
            c.execute("BEGIN IMMEDIATE")
            if op == "cancel":
                num = int(b["id"])
                if not c.execute(
                    "UPDATE kernels SET status='canceling' WHERE id=? AND status='building'",
                    (num,),
                ).rowcount:
                    raise ValueError("任务已结束")
                self.cancel.set()
                subprocess.run(["systemctl", "stop", "--no-block", UNIT], check=False)
                return dict(ok=True)
            if op != "start" and (
                busy(c)
                or c.execute("SELECT 1 FROM kernels WHERE status='queued'").fetchone()
            ):
                raise ValueError("已有编译或镜像构建任务")
            if op == "clear":
                if CACHE.is_symlink():
                    raise ValueError("缓存路径异常")
                if CACHE.exists():
                    shutil.rmtree(CACHE)
                return dict(ok=True)
            if op == "delete":
                num = int(b["id"])
                if c.execute(
                    "SELECT 1 FROM images WHERE kernel_id=?", (num,)
                ).fetchone():
                    raise ValueError("该内核已被镜像引用，请先处理对应镜像")
                if not c.execute("DELETE FROM kernels WHERE id=?", (num,)).rowcount:
                    raise ValueError("未知版本")
                if self.folder(num).exists():
                    shutil.rmtree(self.folder(num))
                return dict(ok=True)
            if op != "start":
                raise ValueError("未知操作")
            if not self.kernel.root.exists():
                raise ValueError("请先导入内核源码")
            rev = self.kernel.revision(b["revision"])
            if rev == "baseline":
                rev = self.kernel.git("rev-parse", "baseline^{commit}").decode().strip()
            jobs = int(b.get("jobs", 3))
            if not 1 <= jobs <= 4:
                raise ValueError("并发数必须是 1–4")
            name = b["name"].strip()
            if not 1 <= len(name) <= 64:
                raise ValueError("请输入 1–64 字符的名称")
            preset=b.get("preset")
            if preset:
                baseline=configs()[preset].read_text()
                if b.get("baseline",baseline)!=baseline:
                    raise ValueError("基准配置已变化，请重新载入")
                source="/boot/"+preset
            else:
                baseline=b.get("baseline",b.get("config"))
                source="上传文件 · "+Path(str(b.get("filename") or ".config")).name[:120]
            config=b.get("config",baseline)
            validate_config(baseline)
            raid = linkdata_option(self.kernel,rev)
            if "baseline" not in b:
                config = driver_defaults(config,raid)
            validate_config(config)
            mode = b.get("mode", "incremental")
            if mode not in ("full", "incremental"):
                raise ValueError("未知编译模式")
            if shutil.disk_usage(CACHE.parent).free < 5 * 2**30:
                raise ValueError(
                    "编译缓存分区至少需要 5 GiB 可用空间，建议 16 GiB 以上"
                )
            num = c.execute(
                "INSERT INTO kernels(name,revision,mode,jobs,status,created) VALUES(?,?,?,?,'building',?)",
                (name, rev, mode, jobs, time.time()),
            ).lastrowid
            if b.get("derive"):
                raise ValueError("已取消联动构建")
            folder = self.folder(num)
            folder.mkdir(exist_ok=True)
            (folder / "raid.symbol").write_text(raid)
            (folder / "baseline.config").write_text(baseline)
            (folder / "baseline.source").write_text(source)
            (folder / "input.config").write_text(config)
            if busy_other(c, num):
                c.execute("UPDATE kernels SET status='queued' WHERE id=?", (num,))
                return dict(id=num)
            c.commit()
            self.cancel.clear()
            threading.Thread(
                target=self.worker, args=(num, rev, jobs, mode, config), daemon=True
            ).start()
            return dict(id=num)

    def worker(self, num, rev, jobs, mode, config):
        folder = self.folder(num)
        status = "failed"
        release = checksum = None
        with (folder / "build.log").open("wb", buffering=0) as log:
            try:
                marker = CACHE / "snapshot"
                prev = (
                    marker.read_text().strip()
                    if marker.is_file() and not marker.is_symlink()
                    else ""
                )
                clean = (
                    mode == "full"
                    or not re.fullmatch("[0-9a-f]{40}", prev)
                    or not (CACHE / "linux/Makefile").is_file()
                )
                paths = []
                if not clean:
                    try:
                        self.kernel.revision(prev)
                        paths = (
                            self.kernel.git("diff", "--name-only", "-z", prev, rev)
                            .decode()
                            .strip("\0")
                            .split("\0")
                        )
                        paths = list(filter(None, paths))
                        if len(paths) > 400:
                            clean = True
                    except ValueError:
                        clean = True
                if clean and mode == "incremental":
                    with self.db() as c:
                        c.execute("UPDATE kernels SET mode='full' WHERE id=?", (num,))
                header = dict(
                    raid=(folder/"raid.symbol").read_text() if (folder/"raid.symbol").exists() else "",
                    commit=rev,
                    previous=prev,
                    id=num,
                    config=config,
                    jobs=jobs,
                    clean=clean,
                    archive=bool(clean or paths),
                )
                log.write(
                    (f"Git {rev} · {'完整' if clean else '增量'} · -j{jobs}\n").encode()
                )
                args = [
                    "systemd-run",
                    "--quiet",
                    "--wait",
                    "--pipe",
                    "--collect",
                    "--unit=" + UNIT,
                    "--uid=pxe-builder",
                    "--working-directory=" + str(CACHE),
                ]
                for prop in (
                    "CacheDirectory=pxe-compiler",
                    "ProtectSystem=strict",
                    "ProtectHome=yes",
                    "PrivateTmp=yes",
                    "PrivateNetwork=yes",
                    "NoNewPrivileges=yes",
                    "PrivateDevices=yes",
                    "MemoryMax=6G",
                    "Nice=10",
                    "TasksMax=512",
                    "RuntimeMaxSec=12h",
                    "BindsTo=pxe-console.service",
                    "TimeoutStopSec=10s",
                ):
                    args += ["--property=" + prop]
                args += [
                    "/usr/bin/python3",
                    str(Path(__file__).with_name("kworker.py")),
                ]
                if self.cancel.is_set():
                    raise ValueError("已取消")
                with subprocess.Popen(
                    args, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT
                ) as proc:
                    try:
                        proc.stdin.write(
                            json.dumps(header, ensure_ascii=False).encode() + b"\n"
                        )
                        proc.stdin.flush()
                        if header["archive"]:
                            cmd = ["git", "--literal-pathspecs", "archive", rev]
                            if not clean:
                                cmd += ["--", *paths]
                            subprocess.run(
                                cmd,
                                cwd=self.kernel.root,
                                stdout=proc.stdin,
                                stderr=log,
                                check=True,
                            )
                    finally:
                        proc.stdin.close()
                    while proc.poll() is None:
                        if (
                            self.cancel.wait(1)
                            or shutil.disk_usage(CACHE.parent).free < 2 * 2**30
                        ):
                            log.write(
                                "取消任务或磁盘剩余不足 2 GiB，停止编译。\n".encode()
                            )
                            subprocess.run(["systemctl", "stop", UNIT], check=False)
                            break
                    if proc.wait() != 0 or self.cancel.is_set():
                        raise ValueError("编译未完成，请检查上方日志")
                for name in ("image.deb", "release", "final.config"):
                    src = CACHE / name
                    if src.is_symlink() or not src.is_file():
                        raise ValueError("缺少构建产物 " + name)
                    shutil.copyfile(src, folder / name)
                    src.unlink()
                release = (folder / "release").read_text().strip()
                if not re.fullmatch(r"[a-zA-Z0-9.+_-]+-pxe-" + str(num), release):
                    raise ValueError("内核版本标识不符")
                pkg = subprocess.check_output(
                    ["dpkg-deb", "-f", folder / "image.deb", "Package"], text=True
                ).strip()
                if pkg != "linux-image-" + release.lower():
                    raise ValueError("DEB 包名不匹配")
                checksum = sha(folder / "image.deb")
                status = "ready"
                log.write(("已完成 " + release + " SHA256 " + checksum + "\n").encode())
            except Exception as e:
                log.write((str(e) + "\n").encode())
            finally:
                with self.lock, self.db() as c:
                    if self.cancel.is_set():
                        status = "canceled"
                    if status != "ready":
                        (folder / "image.deb").unlink(missing_ok=True)
                    c.execute(
                        "UPDATE kernels SET status=?,finished=?,release=?,checksum=? WHERE id=?",
                        (status, time.time(), release, checksum, num),
                    )

    def artifact(self, c, num, arch):
        if not num:
            return None
        row = c.execute(
            "SELECT * FROM kernels WHERE id=? AND status='ready'", (int(num),)
        ).fetchone()
        if not row or arch != "amd64":
            raise ValueError("内核不可用或架构不符")
        return dict(row)


def validate_config(text):
    if (not isinstance(text,str) or len(text.encode())>1048576
            or "CONFIG_X86_64=y" not in text.splitlines()):
        raise ValueError("需要完整 amd64 .config，最大 1 MiB，须含 CONFIG_X86_64=y")
    seen={}
    for n,line in enumerate(text.splitlines(),1):
        if (not re.fullmatch(r"(?:#.*|CONFIG_[A-Za-z0-9_]+=.+)?",line)
                or any(ch in line for ch in ("$", chr(96), "\x00"))):
            raise ValueError(f"配置第 {n} 行格式错误或含不支持的变量")
        m=re.fullmatch(r"(?:# (CONFIG_\w+) is not set|(CONFIG_\w+)=.+)",line)
        if m:
            k=m[1] or m[2]
            if k in seen:
                raise ValueError(f"{k} 重复定义于第 {seen[k]}、{n} 行")
            seen[k]=n


def parse_config(text):
    result={}
    for line in (text or "").splitlines():
        if line.startswith("CONFIG_") and "=" in line:
            k,v=line.split("=",1)
            result[k]=v
        elif re.fullmatch(r"# CONFIG_\w+ is not set",line):
            result[line.split()[1]]="n"
    return result


def diff_config(base,edited,final):
    maps=[parse_config(s) for s in (base,edited,final)]
    rows=[]
    for k in sorted(set().union(*maps)):
        a,b,c=[m.get(k) for m in maps]
        changed=base is not None and a!=b
        adjusted=final is not None and b!=c
        if changed or adjusted:
            label="已编辑" if changed else "构建调整"
            if adjusted and changed:
                label="与提交不同"
            rows.append([k,a,b,c,label])
    return rows


def comparison(folder):
    def read(name):
        path=folder/name
        return path.read_text() if path.is_file() else None
    base,submitted,final=[read(k+".config") for k in ("baseline","input","final")]
    if submitted is None:
        raise ValueError("未保存该任务的输入配置")
    return dict(source=read("baseline.source") or "旧任务未记录基准",
                baseline=base,config=submitted,final=final,rows=diff_config(base,submitted,final))

# Map only the deployment defaults, not a PCI database.
BOOT_MODULES = {"NGBE":"ngbe", "TXGBE":"txgbe", "MLX4_CORE":"mlx4_core",
                "MLX4_EN":"mlx4_en", "MLX5_CORE":"mlx5_core"}


def linkdata_option(kernel, rev):
    for path in ("linkdata/ps3stor", "linkdata", "ps3stor", ""):
        prefix = "drivers/scsi/" + (path + "/" if path else "")
        text = kernel.git("show", rev + ":" + prefix + "Makefile", check=False).decode(errors="replace")
        match = re.search(r"(?m)^\s*obj-\$\(CONFIG_([A-Z0-9_]+)\)\s*[:+]?=\s*(?:linkdata/)?ps3stor(?:\.o|/)(?:\s|$)", text)
        if match:
            return match[1]
    return ""


def driver_defaults(text, raid):
    options = dict.fromkeys(("PCI","NET","NETDEVICES","ETHERNET","NET_VENDOR_WANGXUN",
                             "NET_VENDOR_MELLANOX","MLX5_CORE_EN"), "y")
    options.update(dict.fromkeys(BOOT_MODULES, "m"))
    if raid:
        options[raid] = "m"
    current = parse_config(text)
    for sym, value in options.items():
        key = "CONFIG_" + sym
        if current.get(key) == "y":
            continue
        line = key + "=" + value
        if key in current:
            text = re.sub(r"^(?:# "+key+r" is not set|"+key+r"=.*)$", line, text, flags=re.M)
        else:
            text = text.rstrip("\n")+"\n"+line+"\n"
    return text


def driver_list(folder):
    symbols = BOOT_MODULES.copy()
    meta = folder / "raid.symbol"
    if meta.exists() and meta.read_text():
        symbols[meta.read_text()] = "ps3stor"
    cfg = parse_config((folder/"final.config").read_text())
    return {name:cfg.get("CONFIG_"+sym,"n") for sym,name in symbols.items()}


def boot_policy(folder, forced):
    available = [name for name, state in driver_list(folder).items() if state == "m"]
    if forced is None:
        forced = available
    if not isinstance(forced,list) or any(name not in available for name in forced):
        raise ValueError("只能提前加载已编译的模块")
    return "".join(name + (" force\n" if name in forced else " auto\n") for name in available)

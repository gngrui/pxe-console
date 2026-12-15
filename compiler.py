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
            config = b.get("config") or configs()[b["preset"]].read_text()
            if (
                len(config) > 1024 * 1024
                or "CONFIG_X86_64=y" not in config.splitlines()
            ):
                raise ValueError("需要 amd64 的完整 .config，最大 1 MiB")
            if any(
                not re.fullmatch(r"(?:#.*|CONFIG_[A-Za-z0-9_]+=.*)?", line)
                or "$" in line
                or "`" in line
                for line in config.splitlines()
            ):
                raise ValueError("配置文件包含不支持的行或变量")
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
                self.reserve(c, b["derive"], num)
            folder = self.folder(num)
            folder.mkdir(exist_ok=True)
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

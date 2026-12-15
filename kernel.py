"""Single, private Debian source workspace. No build or execution of kernel code."""

import hashlib
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
from pathlib import Path

LIMIT = 2 * 1024 * 1024


class Kernel:
    def __init__(self, data, sources=Path("/usr/src")):
        self.root = data / "kernel"
        self.sources = sources
        self.lock = threading.RLock()
        self.running = False
        self.message = ""

    def archives(self):
        return {
            p.name: p
            for p in self.sources.glob("linux-source-*.tar.xz")
            if re.fullmatch(r"linux-source-[0-9][a-zA-Z0-9.+~-]*\.tar\.xz", p.name)
            and not p.is_symlink()
            and p.is_file()
        }

    def git(self, *args, at=None, check=True):
        env = dict(
            os.environ,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL="/dev/null",
            GIT_LITERAL_PATHSPECS="1",
            LC_ALL="C.UTF-8",
        )
        proc = subprocess.run(
            [
                "git",
                "-c",
                "user.name=PXE Fleet",
                "-c",
                "user.email=kernel@localhost",
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "core.quotePath=false",
                "-c",
                "gc.auto=0",
                "-c",
                "pack.threads=2",
                *args,
            ],
            cwd=at or self.root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=1800,
        )
        if check and proc.returncode:
            raise ValueError(
                proc.stderr.decode(errors="replace")[-500:] or "Git 操作失败"
            )
        return proc.stdout

    def candidates(self):
        # Use the local, administrator-configured APT indices. No arbitrary URLs.
        proc = subprocess.run(
            ["apt-cache", "pkgnames", "linux-source-"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        names = sorted(
            {
                n
                for n in proc.stdout.splitlines()
                if re.fullmatch(r"linux-source-[0-9]+[.][0-9]+", n)
            }
        )
        result = []
        if names:
            text = subprocess.check_output(
                ["apt-cache", "policy", *names],
                text=True,
                timeout=30,
                env=dict(os.environ, LC_ALL="C"),
            )
            package = ""
            for line in text.splitlines():
                if not line.startswith(" "):
                    package = line.rstrip(":")
                if package in names and line.strip().startswith("Candidate:"):
                    version = line.split(":", 1)[1].strip()
                    if version and version != "(none)":
                        result.append(package + "=" + version)
        return result

    def fetch(self, package):
        try:
            self.message = "正在下载 " + package
            with tempfile.TemporaryDirectory(
                dir=self.root.parent, prefix="source-"
            ) as name:
                tmp = Path(name)
                for args in (
                    [
                        "apt-get",
                        "-o",
                        "Acquire::AllowInsecureRepositories=false",
                        "download",
                        package,
                    ],
                    ["dpkg-deb", "-x"],
                ):
                    if args[0] == "dpkg-deb":
                        args.extend([str(next(tmp.glob("*.deb"))), str(tmp / "deb")])
                        self.message = "正在提取 Debian 源码包"
                    proc = subprocess.run(
                        args, cwd=tmp, timeout=1800, capture_output=True, text=True
                    )
                    if proc.returncode:
                        raise ValueError(proc.stderr[-400:] or "提取失败")
                archive = tmp / "deb/usr/src" / (package.split("=")[0] + ".tar.xz")
                if not archive.is_file() or archive.is_symlink():
                    raise ValueError("DEB 内未找到源码归档")
                self.load(archive, package)
        except Exception as e:
            with self.lock:
                self.message = "获取失败：" + str(e)
                self.running = False

    def load(self, archive, origin=""):
        try:
            with tempfile.TemporaryDirectory(
                dir=self.root.parent, prefix="import-"
            ) as temp:
                dest = Path(temp)
                self.message = "正在校验及解包 " + archive.name
                with archive.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                with tarfile.open(archive, "r|xz") as tar:
                    for member in tar:
                        if not (member.isfile() or member.isdir() or member.issym()):
                            raise ValueError("源码包含不支持的文件类型")
                        tar.extract(member, dest, filter="data")
                tree = dest / archive.name[:-7]
                if (
                    not (tree / "Makefile").is_file()
                    or not (tree / "drivers/scsi/sd.c").is_file()
                    or tree.is_symlink()
                ):
                    raise ValueError("无效内核源码树")
                if any(tree.rglob(".git")):
                    raise ValueError("源码内不能有嵌套仓库")
                self.message = "正在创建 Git 基线"
                self.git("init", "-q", "-b", "main", at=tree)
                self.git("add", "-f", "--", ".", at=tree)
                self.git(
                    "commit",
                    "-qm",
                    archive.name,
                    "-m",
                    origin + " SHA256 " + digest,
                    at=tree,
                )
                self.git("tag", "baseline", at=tree)
                tree.rename(self.root)
                self.message = "导入完成"
        except Exception as e:
            self.message = "导入失败：" + str(e)
        finally:
            with self.lock:
                self.running = False

    def file(self, path):
        if (
            not path
            or any(x in ("", ".", "..", ".git") for x in path.split("/"))
            or "\0" in path
        ):
            raise ValueError("路径无效")
        p = self.root / path
        if (
            p.resolve() != p
            or not p.is_file()
            or not self.git("ls-files", "-z", "--", path)
        ):
            raise ValueError("仅支持仓库内的普通文件")
        return p

    def revision(self, rev):
        if rev == "baseline":
            return rev
        if not re.fullmatch("[a-f0-9]{40}", rev):
            raise ValueError("无效快照")
        self.git("merge-base", "--is-ancestor", rev, "HEAD")
        return rev

    def changes(self, rev):
        return (
            self.git("diff", "--name-only", "-z", rev, "HEAD")
            .decode()
            .strip("\0")
            .split("\0")
            if rev != "HEAD"
            else []
        )

    def handle(self, op, b):
        with self.lock:
            if op == "status":
                result = dict(
                    ready=self.root.exists(),
                    running=self.running,
                    message=self.message,
                    archives=sorted(self.archives()),
                    free=shutil.disk_usage(self.root.parent).free,
                )
                if result["ready"]:
                    history = (
                        self.git("log", "-100", "--format=%H%x09%as%x09%s")
                        .decode()
                        .splitlines()
                    )
                    result.update(
                        baseline=self.git("rev-parse", "baseline^{commit}").decode().strip(),
                        history=[x.split("\t", 2) for x in history],
                        base=self.git("log", "-1", "--format=%B", "baseline")
                        .decode()
                        .strip(),
                        changed=list(filter(None, self.changes("baseline"))),
                    )
                return result
            if op == "candidates":
                return self.candidates()
            if op == "download":
                if self.running or self.root.exists():
                    raise ValueError("工作区已存在或正在初始化")
                if b["package"] not in self.candidates():
                    raise ValueError("请刷新 APT 候选版本")
                if shutil.disk_usage(self.root.parent).free < 4 * 2**30:
                    raise ValueError("至少预留 4 GiB")
                self.running = True
                threading.Thread(
                    target=self.fetch, args=(b["package"],), daemon=True
                ).start()
                return dict(ok=True)
            if op == "import":
                if self.running or self.root.exists():
                    raise ValueError("已有工作区或正在导入")
                archive = self.archives().get(b.get("archive"))
                if not archive:
                    raise ValueError("请选择已安装的 Debian 源码包")
                if shutil.disk_usage(self.root.parent).free < max(
                    3 * 2**30, archive.stat().st_size * 15
                ):
                    raise ValueError("可用磁盘空间不足")
                self.running = True
                threading.Thread(target=self.load, args=(archive,), daemon=True).start()
                return dict(ok=True)
            if not self.root.exists():
                raise ValueError("请先导入源码")
            path = b.get("path", "")
            if op == "tree":
                p = self.root / path
                if path and (
                    any(x in ("", ".", "..", ".git") for x in path.split("/"))
                    or p.resolve() != p
                    or not p.is_dir()
                ):
                    raise ValueError("目录无效")
                return sorted(
                    [
                        dict(name=f.name, dir=f.is_dir())
                        for f in p.iterdir()
                        if f.name != ".git" and not f.is_symlink()
                    ],
                    key=lambda x: (not x["dir"], x["name"]),
                )
            if op == "find":
                text = b["text"].strip()
                if not 2 <= len(text) <= 100:
                    raise ValueError("请输入 2–100 个字符")
                if b.get("code"):
                    # Limit the number of matches while reading the pipe.
                    cmd = [
                        "git",
                        "-c",
                        "grep.threads=2",
                        "grep",
                        "-n",
                        "-I",
                        "-F",
                        "-e",
                        text,
                        "HEAD",
                        "--",
                    ]
                    rows = []
                    with subprocess.Popen(
                        cmd,
                        cwd=self.root,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                    ) as proc:
                        for line in proc.stdout:
                            _, name, number, chunk = line.decode(
                                errors="replace"
                            ).split(":", 3)
                            rows.append(
                                dict(
                                    path=name,
                                    line=int(number),
                                    text=chunk.strip()[:120],
                                )
                            )
                            if len(rows) >= 100:
                                proc.terminate()
                                break
                    return rows
                names = self.git("ls-files", "-z").decode().split("\0")
                return [dict(path=n) for n in names if text.lower() in n.lower()][:100]
            head = self.git("rev-parse", "HEAD").decode().strip()
            rev = self.revision(b.get("rev", "baseline"))
            if op == "origin":
                baseline = self.git("rev-parse", "baseline^{commit}").decode().strip()
                if rev == "baseline":
                    rev = baseline
                parent, date, subject = self.git(
                    "show", "-s", "--format=%P%x09%as%x09%s", rev
                ).decode().rstrip("\n").split("\t", 2)
                paths = self.git("diff", "--name-only", "-z", baseline, rev, "--").decode(
                    errors="replace"
                ).split("\0")[:-1]
                return dict(revision=rev, parent=parent, date=date, subject=subject,
                            head=head, baseline=baseline, count=len(paths), paths=paths[:500])
            if op == "read":
                p = self.file(path)
                if p.stat().st_size > LIMIT:
                    raise ValueError("文件超过 2 MiB")
                data = p.read_bytes()
                if b"\0" in data:
                    raise ValueError("不支持二进制文件")
                return dict(text=data.decode(), head=head)
            if op == "diff":
                if path:
                    self.file(path)
                patch = self.git(
                    "diff",
                    "--no-ext-diff",
                    rev,
                    "HEAD",
                    "--",
                    *([path] if path else []),
                )
                return dict(
                    text=patch[:LIMIT].decode(errors="replace"),
                    truncated=len(patch) > LIMIT,
                )
            if b.get("head") != head:
                raise ValueError("工作区已发生变化，请先备份编辑内容并重新打开")
            if op in ("save", "save-many"):
                files = [b] if op == "save" else b["files"]
                if not isinstance(files, list) or not 1 <= len(files) <= 64:
                    raise ValueError("请选择 1–64 个文件")
                changes = {}
                for f in files:
                    p = self.file(f["path"])
                    data = f["text"].encode()
                    if len(data) > LIMIT or b"\0" in data or p in changes:
                        raise ValueError("文件重复、无效或超过 2 MiB")
                    if p.read_bytes() != data:
                        changes[p] = data
                if not changes:
                    return dict(head=head)
                if self.git("status", "--porcelain", "-uno"):
                    raise ValueError("Git 工作区有外部修改，请先核对")
                message = (
                    b.get("message", "").strip()[:140] or "修改 " + files[0]["path"]
                )
                paths = [str(p.relative_to(self.root)) for p in changes]
                try:
                    for p, data in changes.items():
                        with tempfile.NamedTemporaryFile(
                            dir=p.parent, delete=False
                        ) as tmp:
                            tmp.write(data)
                        os.chmod(tmp.name, p.stat().st_mode & 0o777)
                        os.replace(tmp.name, p)
                    self.git("commit", "-q", "--only", "-m", message, "--", *paths)
                except Exception:
                    self.git(
                        "restore",
                        "--source=HEAD",
                        "--staged",
                        "--worktree",
                        "--",
                        *paths,
                    )
                    raise
                return dict(head=self.git("rev-parse", "HEAD").decode().strip())
            elif op == "restore":
                if path:
                    self.file(path)
                message = "恢复 " + (path or "全部源码") + " 至 " + rev[:10]
                self.git("restore", "--source=" + rev, "--worktree", "--", path or ".")
            else:
                raise ValueError("未知操作")
            if self.git("diff", "--name-only", "HEAD"):
                try:
                    self.git("commit", "-q", "-a", "-m", message)
                except Exception:
                    self.git(
                        "restore", "--source=HEAD", "--staged", "--worktree", "--", "."
                    )
                    raise
            return dict(head=self.git("rev-parse", "HEAD").decode().strip())

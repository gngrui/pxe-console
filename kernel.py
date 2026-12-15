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
        if self.git("cat-file", "-t", rev).strip() != b"commit":
            raise ValueError("请选择提交")
        self.git("merge-base", "--is-ancestor", "baseline", rev)
        return rev

    def branch(self):
        return (
            self.git("symbolic-ref", "--quiet", "HEAD", check=False)
            .decode()
            .strip()
            .removeprefix("refs/heads/")
        )

    def graph(self, limit):
        refs = []
        lines = (
            self.git(
                "for-each-ref",
                "--format=%(refname)%09%(objectname)%09%(*objectname)",
                "refs/heads",
                "refs/tags",
            )
            .decode()
            .splitlines()
        )
        for line in lines:
            name, oid, peeled = line.split("\t")
            _, kind, name = name.split("/", 2)
            refs.append(dict(name=name, kind=kind, id=peeled or oid))
        rows = []
        raw = self.git(
            "log",
            "--topo-order",
            "--all",
            "HEAD",
            f"-{limit + 1}",
            "--format=%H%x09%P%x09%as%x09%an%x09%s",
        ).decode(errors="replace")
        for line in raw.rstrip("\n").split("\n"):
            oid, parents, date, author, subject = line.split("\t", 4)
            rows.append(
                dict(
                    id=oid,
                    parents=parents.split(),
                    date=date,
                    author=author,
                    subject=subject,
                )
            )
        return dict(
            rows=rows[:limit],
            more=len(rows) > limit,
            refs=refs,
            branch=self.branch(),
            head=self.git("rev-parse", "HEAD").decode().strip(),
        )

    def clean(self):
        if self.git("status", "--porcelain", "--untracked-files=normal"):
            raise ValueError("工作区有外部改动，请先在服务器上处理")
        if any(
            (self.root / ".git" / n).exists()
            for n in (
                "MERGE_HEAD",
                "CHERRY_PICK_HEAD",
                "REVERT_HEAD",
                "rebase-apply",
                "rebase-merge",
                "sequencer",
            )
        ):
            raise ValueError("存在未完成的 Git 操作，请先在服务器上处理")

    def change_ref(self, b, head, rev):
        branch = self.branch()
        if b.get("branch") != branch:
            raise ValueError("当前分支已变化，请刷新")
        self.clean()
        action = b["action"]
        if rev == "baseline":
            rev = self.git("rev-parse", "baseline^{commit}").decode().strip()
        name = b.get("name", "").strip()
        if action in ("new", "switch", "delete", "tag", "untag", "rename"):
            if (
                not name
                or len(name) > 128
                or name.startswith("-")
                or name in ("HEAD", "baseline", "@")
                or re.fullmatch("[a-fA-F0-9]{40}", name)
            ):
                raise ValueError("名称无效或已保留")
            prefix = "refs/tags/" if action in ("tag", "untag") else "refs/heads/"
            self.git("check-ref-format", prefix + name)
            if action in ("new", "rename", "tag") and self.git(
                "for-each-ref",
                "--format=%(refname)",
                "refs/tags/" + name,
                "refs/heads/" + name,
            ):
                raise ValueError("该分支或标签名称已使用")
            if (
                action in ("switch", "delete", "untag")
                and self.git("rev-parse", "--verify", prefix + name + "^{commit}")
                .decode()
                .strip()
                != rev
            ):
                raise ValueError("引用已变化，请刷新 Git 树")
        if action == "checkout":
            self.git("switch", "--detach", "--no-overwrite-ignore", rev)
        elif action == "switch":
            self.git("switch", "--no-guess", "--no-overwrite-ignore", name)
        elif action == "new":
            self.git("switch", "--no-overwrite-ignore", "-c", name, rev)
        elif action == "tag":
            self.git("tag", name, rev)
        elif action == "untag":
            self.git("merge-base", "--is-ancestor", rev, "HEAD")
            self.git("tag", "-d", name)
        elif action == "rename":
            if not branch or branch == "main":
                raise ValueError("请在非 main 分支上重命名")
            self.git("branch", "-m", name)
        elif action == "delete":
            if name in ("main", branch):
                raise ValueError("不能删除 main 或当前分支")
            self.git("merge-base", "--is-ancestor", rev, "HEAD")
            self.git("branch", "-d", name)
        elif action in ("merge", "cherry-pick", "revert"):
            if not branch:
                raise ValueError("请先切换或新建分支")
            args = {
                "merge": ["--no-edit", "--no-ff"],
                "cherry-pick": [],
                "revert": ["--no-edit"],
            }[action]
            try:
                self.git(action, *args, rev)
            except ValueError as error:
                marker = {
                    "merge": "MERGE_HEAD",
                    "cherry-pick": "CHERRY_PICK_HEAD",
                    "revert": "REVERT_HEAD",
                }[action]
                if (self.root / ".git" / marker).exists():
                    self.git(action, "--abort")
                    raise ValueError(
                        "存在冲突或空提交，已中止操作并保留原分支"
                    ) from error
                raise
        else:
            raise ValueError("未知 Git 操作")
        return dict(
            head=self.git("rev-parse", "HEAD").decode().strip(), branch=self.branch()
        )

    def changes(self, rev):
        return (
            self.git("diff", "--name-only", "-z", rev, "HEAD")
            .decode()
            .strip("\0")
            .split("\0")
            if rev != "HEAD"
            else []
        )

    def index_state(self):
        raw = self.git("diff", "--cached", "--raw", "--no-abbrev", "-z", "--no-renames")
        return dict(
            indexKey=hashlib.sha256(raw).hexdigest(),
            staged=[p.decode() for p in raw.split(b"\0")[1::2]],
            unstaged=self.git("diff", "--name-only", "-z").decode().split("\0")[:-1],
        )

    def stage_action(self, op, b, path):
        state = self.index_state()
        if b.get("indexKey") != state["indexKey"] or b.get("branch") != self.branch():
            raise ValueError("暂存区或分支已变化，请核对后刷新页面")
        if any((self.root / ".git" / n).exists() for n in
               ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply", "rebase-merge", "sequencer")):
            raise ValueError("请先处理未完成的 Git 操作")
        if op == "stage":
            if not self.branch():
                raise ValueError("请先从此提交新建分支")
            p = self.file(path)
            data = b["text"].encode()
            if len(data) > LIMIT or b"\0" in data or p.stat().st_size > LIMIT:
                raise ValueError("文件无效或超过 2 MiB")
            original = p.read_bytes()
            if hashlib.sha256(original).hexdigest() != b.get("disk"):
                raise ValueError("磁盘文件已经变化，请重新打开核对")
            def write(content):
                with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as tmp:
                    tmp.write(content)
                os.chmod(tmp.name, p.stat().st_mode & 0o777)
                os.replace(tmp.name, p)
            if data != original:
                write(data)
            try:
                self.git("add", "--", path)
            except Exception:
                if data != original:
                    write(original)
                raise
            return dict(disk=hashlib.sha256(data).hexdigest())
        if op == "unstage":
            self.file(path)
            if path not in state["staged"]:
                raise ValueError("文件未暂存")
            self.git("restore", "--staged", "--", path)
        elif op == "commit-index":
            message = b.get("message", "").strip()
            if not self.branch() or not state["staged"] or not message or len(message) > 140:
                raise ValueError("请确认当前分支、暂存内容并填写 1–140 字提交说明")
            self.git("commit", "-q", "-m", message)
        elif op == "index-diff":
            patch = self.git("diff", "--cached", "--no-ext-diff", "--no-color")
            return dict(text=patch[:LIMIT].decode(errors="replace"), truncated=len(patch)>LIMIT)
        return dict(head=self.git("rev-parse", "HEAD").decode().strip())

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
                        **self.index_state(),
                        branch=self.branch(),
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
            if op == "graph":
                return self.graph(min(5000, max(1, int(b.get("limit", 150)))))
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
            if op == "inspect":
                parents = self.git("show", "-s", "--format=%P", rev).decode().split()
                paths = (
                    self.git("diff", "--name-only", "-z", parents[0], rev, "--")
                    .decode(errors="replace")
                    .split("\0")[:-1]
                    if parents
                    else []
                )
                return dict(paths=paths[:500], count=len(paths))
            if op == "historical":
                self.file(path)
                spec = rev + ":" + path
                if int(self.git("cat-file", "-s", spec)) > LIMIT:
                    raise ValueError("文件过大")
                data = self.git("cat-file", "blob", spec)
                if b"\0" in data:
                    raise ValueError("不是文本文件")
                return dict(head=head, text=data.decode())
            if op == "read":
                p = self.file(path)
                if p.stat().st_size > LIMIT:
                    raise ValueError("文件超过 2 MiB")
                data = p.read_bytes()
                if b"\0" in data:
                    raise ValueError("不支持二进制文件")
                return dict(text=data.decode(), head=head, disk=hashlib.sha256(data).hexdigest())
            if op == "diff":
                if path:
                    self.file(path)
                patch = self.git(
                    "diff",
                    "--no-ext-diff",
                    rev,
                    self.revision(b["to"]) if b.get("to") else "HEAD",
                    "--",
                    *([path] if path else []),
                )
                return dict(
                    text=patch[:LIMIT].decode(errors="replace"),
                    truncated=len(patch) > LIMIT,
                )
            if b.get("head") != head:
                raise ValueError("工作区已发生变化，请先备份编辑内容并重新打开")
            if op in ("stage", "unstage", "commit-index", "index-diff"):
                return self.stage_action(op, b, path)
            if op == "ref":
                return self.change_ref(b, head, rev)
            if "branch" in b and b["branch"] != self.branch():
                raise ValueError("当前分支已变化，请刷新")
            if op == "restore" and not path:
                return self.change_ref(
                    dict(b, branch=self.branch(), action="checkout"), head, rev
                )
            if not self.branch():
                raise ValueError("当前处于分离 HEAD，请从此提交新建分支后保存")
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
                disks = {f["path"]: hashlib.sha256(f["text"].encode()).hexdigest() for f in files}
                if not changes:
                    return dict(head=head, disks=disks)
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
                return dict(head=self.git("rev-parse", "HEAD").decode().strip(), disks=disks)
            raise ValueError("未知操作，单个文件请从 Git 树取出后手动提交")

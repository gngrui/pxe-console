"""APT choices and per-architecture local packages. Freeze build inputs before queuing."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from validate_storcli import validate

REQUIRED = set("python3 util-linux iproute2".split())
ARCHES = ("amd64", "arm64")


def package_name(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]{0,127}", name):
        raise ValueError("软件包名称无效：" + str(name))
    return name


def inspect(path, arch):
    validate(path, arch)
    fields = subprocess.check_output(
        ["dpkg-deb", "-f", str(path), "Package", "Version", "Architecture", "Depends"],
        text=True,
        timeout=15,
    )
    info = dict(line.split(": ", 1) for line in fields.splitlines() if ": " in line)
    name = package_name(info["Package"])
    return dict(
        name=name,
        version=info["Version"],
        arch=info["Architecture"],
        depends=info.get("Depends", ""),
        required=False,
        valid=True,
        file=path.name,
    )


class Catalog:
    def __init__(self, base, data):
        self.base = base
        self.data = data
        self.path = data / "catalog.json"
        self.lock = threading.RLock()
        self.cache = {}

    def config(self):
        if self.path.exists():
            cfg = json.loads(self.path.read_text())
            for arch in ARCHES:
                if not cfg[arch].get("tools12"):
                    for name in ("efibootmgr",):
                        cfg[arch]["apt"].setdefault(name, True)
                    cfg[arch]["tools12"] = True
                entry = cfg[arch]
                selected = entry["apt"].pop("pxe-stream", not entry.get("stream121"))
                entry["local"].setdefault("pxe-stream", selected)
            return cfg
        return {
            a: {
                "apt": {
                    n: True
                    for n in (self.base / "base-packages.txt").read_text().split()
                },
                "local": {}, "tools12": True,
            }
            for a in ARCHES
        }

    def local(self, arch, cfg):
        result = []
        for folder in (self.base / "packages" / arch, self.data / "uploads" / arch):
            for f in sorted(folder.glob("*.deb")):
                if f.is_symlink():
                    continue
                stamp = (f.stat().st_mtime_ns, f.stat().st_size)
                if f not in self.cache or self.cache[f][0] != stamp:
                    try:
                        row = inspect(f, arch)
                    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                        row = dict(
                            file=f.name, name=f.name, valid=False, required=False
                        )
                    self.cache[f] = (stamp, row)
                row = self.cache[f][1]
                result.append(
                    dict(
                        row,
                        uploaded=folder.parent.name == "uploads",
                        default=row["required"]
                        or cfg["local"].get(row["name"], row["valid"]),
                    )
                )
        return result

    def view(self):
        with self.lock:
            cfg = self.config()
            return dict(
                base=(self.base / "base-packages.txt").read_text().split(),
                local={a: self.local(a, cfg[a]) for a in ARCHES},
                apt={
                    a: [
                        dict(name=x, required=x in REQUIRED, default=x in REQUIRED or v)
                        for x, v in sorted(cfg[a]["apt"].items())
                    ]
                    for a in ARCHES
                },
            )

    def change(self, arch, op, name="", default=False, blob=None):
        if arch not in ARCHES:
            raise ValueError("未知架构")
        with self.lock:
            config = self.config()
            c = config[arch]
            local = self.local(arch, c)
            if op == "upload":
                folder = self.data / "uploads" / arch
                folder.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=folder) as tmp:
                    f = Path(tmp) / "input.deb"
                    f.write_bytes(blob)
                    try:
                        row = inspect(f, arch)
                    except (KeyError, subprocess.SubprocessError) as e:
                        raise ValueError("无效 DEB") from e
                    name = row["name"]
                    if name in REQUIRED or any(x["name"] == name for x in local):
                        raise ValueError("必需工具或本地同名包已存在，请先核对")
                    os.replace(f, folder / (name + ".deb"))
                    c["local"][name] = False
            elif op == "apt-add":
                for item in name.split():
                    if item == "pxe-stream":
                        raise ValueError("请在本地 DEB 中选择 pxe-stream")
                    c["apt"].setdefault(package_name(item), False)
            elif op in ("apt-remove", "apt-set"):
                if name not in c["apt"] or name in REQUIRED:
                    raise ValueError("不能修改必需包或未知包")
                if op == "apt-remove":
                    del c["apt"][name]
                else:
                    c["apt"][name] = bool(default)
            elif op in ("local-remove", "local-set"):
                row = next((x for x in local if x["name"] == name), None)
                if not row or row["required"]:
                    raise ValueError("不能修改此包")
                if op == "local-remove":
                    if not row["uploaded"]:
                        raise ValueError("预置包只能取消默认安装")
                    (self.data / "uploads" / arch / row["file"]).unlink()
                    c["local"].pop(name, None)
                else:
                    c["local"][name] = bool(default)
            else:
                raise ValueError("未知操作")
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(config))
            tmp.replace(self.path)
            return dict(ok=True)

    def freeze(self, arch, body, folder):
        with self.lock:
            view = self.view()
            apt = set(
                body.get("apt", [r["name"] for r in view["apt"][arch] if r["default"]])
            )
            apt.update(body.get("packages", "").split())
            apt.update(REQUIRED)
            for name in apt:
                package_name(name)
            rows = view["local"][arch]
            names = set(body.get("local", [x["name"] for x in rows if x["default"]]))
            names.update(x["name"] for x in rows if x["required"])
            if "pxe-stream" in apt:
                apt.remove("pxe-stream")
                names.add("pxe-stream")
            if names & apt:
                raise ValueError(
                    "同名包只能选一个来源：" + ", ".join(sorted(names & apt))
                )
            folder.mkdir(mode=0o700)
            try:
                (folder / "apt.txt").write_text("\n".join(sorted(apt)) + "\n")
                checks = {}
                for name in names:
                    matches = [x for x in rows if x["name"] == name and x["valid"]]
                    if len(matches) != 1:
                        raise ValueError("缺少或重复的本地包：" + name)
                    r = matches[0]
                    src = (
                        (
                            self.data / "uploads"
                            if r["uploaded"]
                            else self.base / "packages"
                        )
                        / arch
                        / r["file"]
                    )
                    dest = folder / (name + ".deb")
                    shutil.copyfile(src, dest)
                    meta = inspect(dest, arch)
                    with dest.open("rb") as f:
                        checks[name] = dict(
                            version=meta["version"],
                            sha256=hashlib.file_digest(f, "sha256").hexdigest(),
                        )
                (folder / "local.json").write_text(json.dumps(checks))
                return " ".join(sorted(apt))
            except Exception:
                shutil.rmtree(folder)
                raise

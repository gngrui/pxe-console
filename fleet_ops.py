import hashlib, json, os, re, shutil, subprocess, sys
from pathlib import Path

WORK = Path("/root/live/managed")


def fingerprint(folder):
    h = hashlib.sha256()
    for name in ("filesystem.squashfs", "packages.json"):
        with (folder / name).open("rb") as f:
            h.update(hashlib.file_digest(f, "sha256").digest())
    return h.hexdigest()


def inherit(old, new):
    def users(m):
        return sorted(
            (p["name"], p["arch"], p["version"])
            for p in m["installed"]
            if not p["name"].startswith("linux-image-")
        )

    if users(old) != users(new):
        raise ValueError("基础镜像用户空间软件包发生变化，中止派生")
    new["requested"] += [
        x for x in old["requested"] if not x["name"].startswith("linux-image-")
    ]
    new["local_packages"] += [
        n for n in old["local_packages"] if not n.startswith("linux-image-")
    ]
    new["local_inputs"] = old.get("local_inputs", {})
    return new


def keys(inv):
    uid = str(inv.get("uuid", "")).lower()
    out = set()
    if (
        re.fullmatch("[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", uid)
        and len(set(uid.replace("-", ""))) > 1
    ):
        out.add(uid)
    for n in inv.get("network") or []:
        if not isinstance(n, dict):
            continue
        m = str(n.get("mac", "")).lower()
        if (
            re.fullmatch("([0-9a-f]{2}:){5}[0-9a-f]{2}", m)
            and not int(m[:2], 16) & 1
            and m != "00:00:00:00:00:00"
        ):
            out.add(m)
    return out


def bind(c, ids, version):
    for device in ids:
        d = c.execute("SELECT inventory FROM devices WHERE id=?", (device,)).fetchone()
        if not d:
            raise ValueError("未知设备")
        inv = json.loads(d[0])
        arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(
            inv.get("arch"), inv.get("arch")
        )
        tokens = keys(inv)
        if not tokens:
            raise ValueError("等待完整扫描以获取 MAC 或 UUID")
        owners = {
            r[0]
            for k in tokens
            for r in c.execute("SELECT owner FROM bindings WHERE token=?", (k,))
        }
        if owners - {device}:
            raise ValueError("MAC 或 UUID 与其他绑定冲突，请先解除原设备绑定")
        if (
            version
            and not c.execute(
                "SELECT 1 FROM images WHERE arch=? AND version=? AND status='ready'",
                (arch, version),
            ).fetchone()
        ):
            raise ValueError("镜像未就绪或架构不符")
        c.execute("DELETE FROM bindings WHERE owner=?", (device,))
        if version:
            c.executemany(
                "INSERT INTO bindings VALUES(?,?,?,?)",
                [(k, device, arch, version) for k in tokens],
            )


def cleanup(folder):
    p = Path(folder)
    if (
        p.parent != WORK
        or p.resolve() != p
        or not re.fullmatch(r"build-(amd64|arm64)-[\w.-]+-[a-zA-Z0-9]{6}", p.name)
    ):
        raise ValueError("非受管目录")
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        if Path(line.split()[4]).is_relative_to(p):
            raise ValueError("存在挂载点，已跳过 " + p.name)
    shutil.rmtree(p)


def storage(data, web):
    rows = []
    for name, path in [
        ("内核源码", data / "kernel"),
        ("编译缓存", Path("/var/cache/pxe-compiler")),
        ("软件包缓存", Path("/var/cache/apt-cacher-ng")),
        ("内核产物", data / "kernels"),
        ("已发布镜像", web / "live"),
        ("临时构建", WORK),
        ("文件库",data/"repository"),
        ("磁盘镜像",data/"disk-images"),
        ("管理数据总计", data),
    ]:
        if path.is_dir():
            size = subprocess.run(
                ["du", "-sxB1", str(path)], capture_output=True, text=True, timeout=90
            )
            rows.append(
                [
                    name,
                    str(path),
                    int(size.stdout.split()[0]) if not size.returncode else None,
                    shutil.disk_usage(path).free,
                ]
            )
    return rows


if __name__ == "__main__":
    a, b = map(Path, sys.argv[1:])
    b.write_text(
        json.dumps(
            inherit(json.loads(a.read_text()), json.loads(b.read_text())),
            ensure_ascii=False,
        )
    )

#!/usr/bin/python3
"""Runs as pxe-builder, never as the console user. stdin = JSON header + Git tar stream."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess


def run(*cmd, **kwargs):
    print("+", *cmd, flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def compile_tree(work, job, stream):
    src, out, stage = (work / x for x in ("linux", "out", "stage"))
    marker = work / "snapshot"
    if job["clean"]:
        for folder in (src, out):
            if folder.exists():
                shutil.rmtree(folder)
    elif not marker.exists() or marker.read_text() != job["previous"]:
        raise ValueError("增量缓存已失效，请完整编译")
    marker.unlink(missing_ok=True)
    src.mkdir(exist_ok=True)
    out.mkdir(exist_ok=True)
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    if job["archive"]:
        run(
            "tar",
            "--extract",
            "--touch",
            "--no-same-owner",
            "--file=-",
            "-C",
            str(src),
            stdin=stream,
        )
    marker.write_text(job["commit"])
    # Keep object timestamps; only rewrite the config when input options change.
    config = out / ".config"
    seed = work / "seed-0193"
    if (
        job["clean"]
        or not seed.exists()
        or seed.read_text() != job["config"]
        or not config.exists()
    ):
        config.write_text(job["config"])
        seed.write_text(job["config"])
    run(
        str(src / "scripts/config"),
        "--file",
        str(config),
        "--set-str",
        "LOCALVERSION",
        "",
        "-d",
        "LOCALVERSION_AUTO",
        "--set-str",
        "SYSTEM_TRUSTED_KEYS",
        "",
        "--set-str",
        "SYSTEM_REVOCATION_KEYS",
        "",
        "--set-str",
        "MODULE_SIG_KEY",
        "certs/signing_key.pem",
        "-d",
        "DEBUG_INFO_DWARF_TOOLCHAIN_DEFAULT",
        "-d",
        "DEBUG_INFO_DWARF4",
        "-d",
        "DEBUG_INFO_DWARF5",
        "-e",
        "DEBUG_INFO_NONE",
        "-d",
        "DEBUG_INFO_BTF",
        "-d",
        "GDB_SCRIPTS",
        "-e",
        "BLK_DEV_INITRD",
        "-e",
        "RD_GZIP",
        "-e",
        "RD_ZSTD",
        "-e",
        "MODULES",
        "-e",
        "DEVTMPFS",
        "-e",
        "SQUASHFS",
        "-e",
        "SQUASHFS_XZ",
        "-e",
        "SQUASHFS_ZLIB",
        "-e",
        "OVERLAY_FS",
    )
    suffix = "-pxe-" + str(job["id"])
    make = [
        "make",
        "-C",
        str(src),
        "O=" + str(out),
        "ARCH=x86",
        "LOCALVERSION=" + suffix,
    ]
    run(*make, "olddefconfig")
    release = subprocess.check_output(
        [*make, "-s", "--no-print-directory", "kernelrelease"], text=True
    ).strip()
    if not re.fullmatch(r"[0-9][a-zA-Z0-9.+_-]{1,62}", release) or not release.endswith(
        suffix
    ):
        raise ValueError("内核 release 异常：" + release)
    lines = set(config.read_text().splitlines())
    for symbol in [
        "X86_64",
        "MODULES",
        "BLK_DEV_INITRD",
        "RD_GZIP",
        "DEVTMPFS",
        "SQUASHFS",
        "SQUASHFS_ZLIB",
        "OVERLAY_FS",
        "BLK_DEV_SD",
        "MEGARAID_SAS",
        "NET",
    ]:
        if not any("CONFIG_" + symbol + "=" + opt in lines for opt in ("y", "m")):
            raise ValueError("所选配置缺少 CONFIG_" + symbol)
    requested = {x for x in job["config"].splitlines() if x.startswith("CONFIG_") and x.endswith(("=m","=y"))}
    for line in sorted(requested - lines):
        print("配置未按请求生效，请检查依赖或源码版本", line, flush=True)
    raid = job.get("raid")
    if not raid:
        print("警告：未识别灵达 ps3stor 的源码构建选项，本次无法自动启用", flush=True)
    for sym in ("NGBE","TXGBE","MLX4_CORE","MLX4_EN","MLX5_CORE","MLX5_CORE_EN",raid):
        if not sym:
            continue
        key = "CONFIG_" + sym + "="
        active = next((s for s in lines if s.startswith(key)), "")
        if any(s.startswith(key) for s in requested) and active not in (key+"m",key+"y"):
            raise ValueError(key+"未生效，请检查源码和配置依赖")
        print(active or key+"n",flush=True)
    print("内核版本", release, flush=True)
    run(*make, "-j" + str(job["jobs"]), "bzImage", "modules")
    run(
        *make,
        "modules_install",
        "INSTALL_MOD_PATH=" + str(stage),
        "INSTALL_MOD_STRIP=1",
        "DEPMOD=true",
    )
    mods = stage / "lib/modules" / release
    for name in ["build", "source"]:
        if (mods / name).is_symlink():
            (mods / name).unlink()
    if not (mods / "modules.order").is_file():
        raise ValueError("缺少 modules.order")
    (stage / "usr").mkdir(exist_ok=True)
    (stage / "lib").rename(stage / "usr/lib")
    boot = stage / "boot"
    boot.mkdir()
    for source, name in [
        ("arch/x86/boot/bzImage", "vmlinuz"),
        ("System.map", "System.map"),
        (".config", "config"),
    ]:
        shutil.copyfile(out / source, boot / (name + "-" + release))
    control = stage / "DEBIAN"
    control.mkdir()
    (control / "control").write_text(f"""Package: linux-image-{release.lower()}
Version: 1.{job["id"]}
Architecture: amd64
Maintainer: PXE Fleet <kernel@localhost>
Description: PXE-only kernel from {job["commit"]}
""")
    run(
        "dpkg-deb",
        "--root-owner-group",
        "-Zzstd",
        "-z3",
        "--build",
        str(stage),
        str(work / "image.deb"),
    )
    shutil.copyfile(config, work / "final.config")
    (work / "release").write_text(release)
    shutil.rmtree(stage)


if __name__ == "__main__":
    if os.geteuid() == 0:
        raise SystemExit("拒绝以 root 运行 Kbuild")
    os.umask(0o022)
    os.environ["KBUILD_BUILD_USER"] = "pxe-builder"
    os.environ["KBUILD_BUILD_HOST"] = "pxe-fleet"
    # Unbuffered so tar sees every byte after the first line.
    with os.fdopen(0, "rb", buffering=0) as stream:
        header = bytearray()
        while True:
            data = stream.read(1)
            if not data:
                raise EOFError()
            if data == b"\n":
                break
            header += data
        compile_tree(Path.cwd(), json.loads(header), stream)

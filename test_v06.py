"""No root, network or real kernel required. Test with a synthetic Makefile and loopback API."""

import os
import subprocess
import sys
import time
import tempfile
import json
import sqlite3
import urllib.request
import urllib.error
from pathlib import Path

CONFIG = "".join(
    "CONFIG_" + symbol + "=y\n"
    for symbol in "X86_64 MODULES BLK_DEV_INITRD RD_GZIP DEVTMPFS SQUASHFS SQUASHFS_ZLIB OVERLAY_FS BLK_DEV_SD MEGARAID_SAS NET".split()
)
MAKE = r"""
release=6.12.0$(LOCALVERSION)
olddefconfig:
	@test -f $(O)/.config
kernelrelease:
	@echo $(release)
bzImage: $(O)/sd.o
	mkdir -p $(O)/arch/x86/boot
	cp $(O)/sd.o $(O)/arch/x86/boot/bzImage
	touch $(O)/System.map
$(O)/sd.o: drivers/scsi/sd.c
	gcc -c $< -o $@
modules:
	@echo compiling modules
modules_install:
	mkdir -p $(INSTALL_MOD_PATH)/lib/modules/$(release)
	cp $(O)/sd.o $(INSTALL_MOD_PATH)/lib/modules/$(release)/sd_mod.ko
	echo sd_mod.ko > $(INSTALL_MOD_PATH)/lib/modules/$(release)/modules.order
"""
URL = "http://127.0.0.1:18996/api/"


def api(route, payload=None):
    r = urllib.request.Request(
        URL + route,
        None if payload is None else json.dumps(payload).encode(),
        headers={"Authorization": "Bearer test"},
    )
    with urllib.request.urlopen(r, timeout=8) as response:
        return json.load(response)


def reject(route, body):
    try:
        api(route, body)
    except urllib.error.HTTPError as e:
        assert e.code == 400, e
        return
    raise AssertionError(route)


def status(num):
    return next(r for r in api("compile/list", {})["rows"] if r["id"] == num)


def wait(num):
    for _ in range(140):
        if status(num)["status"] not in ("building", "canceling"):
            return status(num)
        time.sleep(0.1)
    raise AssertionError("timeout")


def script(path, text):
    path.write_text("#!/bin/bash\nset -eu\n" + text)
    path.chmod(0o755)


def setup(d):
    (d / "admin.token").write_text("test")
    (d / "agent.json").write_text('{"token":"agent"}')
    (d / "cache").mkdir()
    src = d / "kernel"
    (src / "drivers/scsi").mkdir(parents=True)
    (src / "drivers/scsi/sd.c").write_text("int foo(void){return 1;}\n")
    (src / "Makefile").write_text(MAKE)
    (src / "scripts").mkdir()
    script(src / "scripts/config", "exit 0")
    subprocess.run(["git", "init", "-q", src], check=True)
    subprocess.run(["git", "add", "."], cwd=src, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "fixture",
        ],
        cwd=src,
        check=True,
    )
    subprocess.run(["git", "tag", "baseline"], cwd=src, check=True)
    # Unprivileged stand-in for systemd-run. Launch the actual packaged worker.
    script(
        d / "systemd-run",
        'cd "$PXE_DATA/cache"\necho $$ >worker.pid\nexec python3 "${!#}"',
    )
    script(
        d / "systemctl",
        'if test -e "$PXE_DATA/cache/worker.pid"; then kill "$(cat "$PXE_DATA/cache/worker.pid")" || true; fi',
    )
    with sqlite3.connect(d / "db.sqlite") as c:
        c.execute(
            "CREATE TABLE images(id INTEGER PRIMARY KEY,arch TEXT,version TEXT,status TEXT,packages TEXT,created REAL,UNIQUE(arch,version))"
        )
        c.execute("INSERT INTO images VALUES(1,'amd64','old','ready','',1)")
    env = dict(
        os.environ,
        PXE_BIND="127.0.0.1",
        PXE_PORT="18996",
        PXE_DATA=str(d),
        PXE_WEB=str(d),
        PXE_CONF=str(d),
        PXE_DEMO="0",
        PATH=str(d) + ":" + os.environ["PATH"],
    )
    return subprocess.Popen(
        [
            sys.executable,
            "-c",
            """import server
server.compiler.CACHE=server.DATA/'cache'
server.ThreadingHTTPServer(('127.0.0.1',18996),server.Handler).serve_forever()""",
        ],
        env=env,
    )


def test(d):
    for _ in range(80):
        try:
            rows = api("state")["images"]
            break
        except OSError:
            time.sleep(0.05)
    assert rows[0]["version"] == "old" and rows[0]["kernel_id"] is None
    src = api("kernel/status", {})
    h = src["history"][0][0]
    job = dict(name="SCSI 基线 · 测试", revision=h, config=CONFIG, jobs=2)
    reject("compile/start", dict(job, jobs=10))
    num = api("compile/start", job)["id"]
    result = wait(num)
    assert result["status"] == "ready", api("compile/log", dict(id=num))
    assert result["release"] == "6.12.0-pxe-1"
    f = d / "kernels/1/image.deb"
    subprocess.run(["dpkg-deb", "-x", f, d / "inspect"], check=True)
    assert (d / "inspect/usr/lib/modules/6.12.0-pxe-1/sd_mod.ko").read_bytes()[
        :4
    ] == b"\x7fELF"
    h2 = api(
        "kernel/save",
        dict(head=h, path="drivers/scsi/sd.c", text="int foo(void){return 2;}\n"),
    )["head"]
    num = api("compile/start", dict(job, revision=h2, name="SCSI 增量 · 测试"))["id"]
    assert wait(num)["status"] == "ready", api("compile/log", dict(id=num))
    assert "增量" in api("compile/log", dict(id=num))["text"]
    assert (d / "cache/linux/drivers/scsi/sd.c").read_text().find("return 2;") != -1
    reject("build", dict(arch="arm64", version="reject", kernel_id=1))
    with sqlite3.connect(d / "db.sqlite") as c:
        c.execute("UPDATE images SET kernel_id=1 WHERE id=1")
    reject("compile/delete", dict(id=1))
    if os.getenv("CHROMIUM"):
        browser(d)
    missing = api(
        "compile/start",
        dict(job, mode="full", config=CONFIG.replace("CONFIG_MEGARAID_SAS=y", "")),
    )["id"]
    assert wait(missing)["status"] == "failed"
    assert "CONFIG_MEGARAID_SAS" in api("compile/log", dict(id=missing))["text"]
    h3 = api(
        "kernel/save",
        dict(
            head=h2, path="Makefile", text=MAKE.replace("@test -f", "sleep 3; test -f")
        ),
    )["head"]
    n = api("compile/start", dict(job, revision=h3))["id"]
    reject("compile/clear", {})
    queued = api("compile/start", job)["id"]
    assert status(queued)["status"] == "queued"
    api("fleet", dict(op="cancel", kind="kernel", id=queued))
    assert status(queued)["status"] == "canceled"
    time.sleep(0.3)
    api("compile/cancel", dict(id=n))
    assert wait(n)["status"] == "canceled"
    api("compile/clear", {})
    assert f.is_file() and not (d / "cache").exists()
    api("compile/delete", dict(id=num))
    assert not (d / "kernels/2").exists()
    print(
        "PASS: migration, non-root make/gcc, DEB, incremental source update, cancel, cache, checks and reference guards"
    )


def browser(d):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        b = pw.chromium.launch(
            executable_path=os.environ["CHROMIUM"], args=["--no-sandbox"]
        )
        p = b.new_page(viewport={"width": 1340, "height": 750})
        p.set_default_timeout(7000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto(URL[:-4])
        p.fill("#key", "test")
        p.press("#key", "Enter")
        p.click("[data-page=builds]")
        p.wait_for_selector('[data-live="2"]')
        p.wait_for_function(
            "document.querySelector('.klog').textContent.includes('SHA256')"
        )
        if os.getenv("SCREENSHOT"):
            p.screenshot(path=os.getenv("SCREENSHOT"))
        p.click('[data-live="2"]')
        assert p.input_value("#kversion") == "2"
        p.select_option("#arch", "arm64")
        assert p.input_value("#kversion") == ""
        p.click("#closeModal")
        p.click("[data-page=kernel]")
        p.click(".compile")
        p.wait_for_selector("#kname")
        assert p.input_value("#kthreads") == "3"
        assert not errors, errors
        b.close()
        print(
            "PASS: Chromium kernel list, logs, custom kernel selection, architecture isolation, compile form"
        )


if __name__ == "__main__":
    if os.geteuid() == 0:
        raise SystemExit("Run as ordinary user")
    with tempfile.TemporaryDirectory(dir=Path.cwd().parent) as tmp:
        d = Path(tmp)
        app = setup(d)
        try:
            test(d)
        finally:
            app.terminate()
            app.wait()

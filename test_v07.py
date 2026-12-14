import os, json, tempfile, threading, time, subprocess
from pathlib import Path
from unittest.mock import patch


def check(root):
    os.environ.update(PXE_DATA=str(root), PXE_WEB=str(root), PXE_DEMO="1")
    import server as s
    import fleet_ops as ops

    s.DEMO = False
    a = "amd64"
    base = root / "live/x86_64/versions/debian13"
    base.mkdir(parents=True)
    for f in ("vmlinuz", "initrd.img", "packages.json", "filesystem.squashfs"):
        (base / f).write_text("fixture")
    with s.db() as c:
        c.execute(
            "INSERT INTO images(id,arch,version,status,kind,digest,created) VALUES(1,?,'debian13','ready','base',?,?)",
            (a, ops.fingerprint(base), time.time()),
        )
        c.execute(
            "INSERT INTO kernels(id,name,revision,release,status,checksum,created) VALUES(1,'test','abc','test-pxe-1','ready','test',?)",
            (time.time(),),
        )
        i = s.reserve(c, dict(arch=a, parent="debian13", version="debug", kernel_id=1))
    with patch.object(threading.Thread, "start") as start:
        s.schedule()
        start.assert_called_once()
        s.schedule()
        start.assert_called_once()
    row = s.query("SELECT * FROM images WHERE id=?", (i,))[0]
    assert row["status"] == "building"
    (base / "packages.json").write_text("tampered")
    s.build(row)
    assert "校验失败" in (root / f"build-{i}.log").read_text()
    assert (
        s.query("SELECT status FROM images WHERE id=?", (i,))[0]["status"] == "failed"
    )
    inv = dict(
        arch="x86_64",
        network=[dict(mac="02:11:22:33:44:55")],
        uuid="01234567-89ab-cdef-1234-123456789abc",
        serial="S1",
        disks={},
    )
    with s.db() as c:
        c.execute(
            "INSERT INTO devices VALUES('D','10.0.0.1','S1',?,?)",
            (time.time(), json.dumps(inv)),
        )
        ops.bind(c, ["D"], "debian13")
        c.execute("INSERT INTO routes VALUES('amd64','fallback')")
    assert "/debian13/" in s.boot(a, {"mac": ["02:11:22:33:44:55"]})
    assert "/fallback/" in s.boot(a)
    assert "/debian13/" in s.boot(a, {"uuid": [inv["uuid"]]})
    assert "/debian13/" not in s.boot("arm64", {"uuid": [inv["uuid"]]})
    s.catalog.freeze(a, dict(local=[], apt=[]), root / "minimal")
    assert not list((root / "minimal").glob("*.deb"))
    assert "python3" in (root / "minimal/apt.txt").read_text()
    assert "ipmitool" not in (root / "minimal/apt.txt").read_text()
    ops.WORK = root
    tmp = root / "build-amd64-t-123456"
    tmp.mkdir()
    ops.cleanup(tmp)
    assert not tmp.exists()
    tmp.symlink_to(base)
    try:
        ops.cleanup(tmp)
    except ValueError:
        pass
    else:
        raise AssertionError()
    assert base.exists()
    old = dict(
        installed=[dict(name="python3", arch=a, version="1")],
        requested=[],
        local_packages=[],
    )
    try:
        ops.inherit(old, dict(installed=[]))
    except ValueError:
        pass
    else:
        raise AssertionError()
    print(
        "PASS queue exclusion, tamper rejection, optional packages, bindings, architecture, cleanup, manifest"
    )
    if not os.getenv("CHROMIUM"):
        return
    from playwright.sync_api import sync_playwright

    s.DEMO = True
    http = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        b = pw.chromium.launch(
            executable_path=os.environ["CHROMIUM"], args=["--no-sandbox"]
        )
        p = b.new_page(viewport=dict(width=1350, height=730))
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.set_default_timeout(4000)
        p.goto(f"http://127.0.0.1:{http.server_port}")
        p.fill("#key", "demo")
        p.press("#key", "Enter")
        p.click("[data-page=tree]")
        p.click("[data-derive]")
        assert (
            p.input_value("#method") == "derived"
            and p.input_value("#parent") == "debian13"
        )
        assert not p.is_visible("#choices")
        p.select_option("#method", "full")
        assert p.is_enabled("[value=ipmitool]")
        p.click("#closeModal")
        p.click("[data-page=tasks]")
        p.wait_for_selector("[data-tasklog]")
        p.click("[data-page=storage]")
        p.wait_for_selector("[data-reload]")
        p.click("[data-page=devices]")
        p.check("[data-check]")
        p.click("[data-assign]")
        p.wait_for_selector("#routeVer")
        assert not errors, errors
        b.close()
    http.shutdown()
    print("PASS Chromium lineage, derive, choices, tasks, storage, binding")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))

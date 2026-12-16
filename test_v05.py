"""Test with a synthetic source tree and a real, locally built DEB."""

import os, subprocess, tempfile, tarfile, json, shutil, time
from pathlib import Path
from kernel import Kernel
from catalog import Catalog


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("unexpected success")


def source(d):
    src = d / "linux-source-6.12"
    (src / "drivers/scsi").mkdir(parents=True)
    (src / "Makefile").write_text("VERSION = 6\n")
    (src / "drivers/scsi/sd.c").write_text("""/* PXE Fleet editor test fixture */
static int sd_probe(struct device *dev)
{
    int index = ida_alloc(&sd_index_ida, GFP_KERNEL);
    if (index < 0)
        return index;
    return 0;
}
""")
    (src / "alias").symlink_to("Makefile")
    with tarfile.open(d / "linux-source-6.12.tar.xz", "w:xz") as tar:
        tar.add(src, arcname=src.name)
    return src


def package(d):
    (d / "pkg/DEBIAN").mkdir(parents=True)
    (d / "pkg/DEBIAN/control").write_text(
        "Package: lab-info\nVersion: 1.0\nArchitecture: amd64\nMaintainer: Test <test@localhost>\nDescription: example\n"
    )
    shutil.copyfile("/bin/true",d/"pkg/test-tool")
    subprocess.run(["dpkg-deb", "-b", d / "pkg", d / "lab.deb"], check=True)
    return (d / "lab.deb").read_bytes()


def test(d):
    source(d)
    k = Kernel(d, d)
    k.load(d / "linux-source-6.12.tar.xz")
    assert k.root.exists(), k.message

    def op(action, **args):
        return k.handle(action, args)

    file = "drivers/scsi/sd.c"
    head = op("read", path=file)["head"]
    for bad in [".git/config", "../catalog.json", "alias", "/etc/passwd"]:
        reject(lambda: op("read", path=bad))
    assert op("find", text="sd_probe", code=True)[0]["line"] == 2
    new = op("save", path=file, head=head, text="hello\n")["head"]
    reject(lambda: op("save", path=file, head=head, text="stale"))
    assert op("status")["changed"] == [file] and "+hello" in op("diff")["text"]
    reject(lambda:op("restore", path=file, head=new))
    op("restore",head=new)
    assert not op("status")["changed"]
    op("restore", head=op("status")["history"][0][0], rev=new)
    assert op("read", path=file)["text"] == "hello\n"
    print("PASS kernel snapshots and path checks")
    c = Catalog(Path(__file__).parent, d)
    blob = package(d)
    reject(lambda: c.change("arm64", "upload", blob=blob))
    c.change("amd64", "upload", blob=blob)
    reject(lambda: c.change("amd64", "upload", blob=blob))
    c.change("amd64", "local-set", "lab-info", True)
    c.change("amd64", "apt-add", "fio htop")
    c.change("amd64", "apt-set", "fio", True)
    c.change("amd64", "apt-set", "nano", False)
    reject(lambda: c.change("amd64", "apt-remove", "python3"))
    if (c.base / "packages/amd64").exists():
        a = c.freeze("amd64", {}, d / "frozen").split()
        assert "fio" in a and "nano" not in a and "htop" not in a
        assert (d / "frozen/lab-info.deb").exists()
        reject(lambda: c.freeze("amd64", dict(apt=["lab-info"]), d / "bad"))
        c.change("amd64", "local-remove", "lab-info")
        assert (d / "frozen/lab-info.deb").read_bytes() == blob
        assert "fio" not in c.freeze("arm64", {}, d / "other").split()
        assert (
            set(json.loads((d / "other/local.json").read_text()))
            == {"storcli64", "storcli2"}
            or set(json.loads((d / "other/local.json").read_text())) == set()
        )
    print("PASS local DEB, per-arch settings and frozen build inputs")


def apt_fixture(d):
    # Replace the network calls only. dpkg-deb, tar and Git are real.
    from unittest.mock import patch

    source(d)
    package(d)
    pkg = d / "pkg"
    (pkg / "usr/src").mkdir(parents=True)
    shutil.copy(d / "linux-source-6.12.tar.xz", pkg / "usr/src")
    ctrl = pkg / "DEBIAN/control"
    ctrl.write_text(ctrl.read_text().replace("lab-info", "linux-source-6.12"))
    shutil.copyfile("/bin/true",d/"pkg/test-tool")
    subprocess.run(["dpkg-deb", "-b", pkg, d / "source.deb"], check=True)
    k = Kernel(d, d)
    real = subprocess.run

    def stub(cmd, *args, **opts):
        if cmd[0] == "apt-cache":
            out = (
                "linux-source-6.12\n"
                if cmd[1] == "pkgnames"
                else "linux-source-6.12:\n  Candidate: 1.0\n"
            )
        elif cmd[0] == "apt-get":
            assert cmd[-1] == "linux-source-6.12=1.0"
            shutil.copy(d / "source.deb", opts["cwd"])
            out = ""
        else:
            return real(cmd, *args, **opts)
        return subprocess.CompletedProcess(cmd, 0, out, "")

    with patch("subprocess.run", stub):
        reject(lambda: k.handle("download", {"package": "other"}))
        k.handle("download", {"package": k.candidates()[0]})
        for _ in range(100):
            if not k.running:
                break
            time.sleep(0.05)
        assert "linux-source-6.12=1.0" in k.handle("status", {})["base"], k.message
        print("PASS simulated APT candidate and real DEB import")


def browser(d):
    from playwright.sync_api import sync_playwright

    source(d)
    package(d)
    env = dict(
        os.environ,
        PXE_PORT="18994",
        PXE_DEMO="1",
        PXE_DATA=str(d),
        PXE_WEB=str(d),
        PXE_SOURCE_DIR=str(d),
    )
    app = subprocess.Popen(["python", "server.py"], env=env)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(
                executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"),
                args=["--no-sandbox"],
            )
            p = b.new_page(viewport=dict(width=1380, height=730))
            errors = []
            p.set_default_timeout(7000)
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.on(
                "dialog",
                lambda dialog: (
                    dialog.accept("修改 sd.c")
                    if dialog.type == "prompt"
                    else dialog.accept()
                ),
            )
            p.goto("http://127.0.0.1:18994/")
            p.click("[data-page=kernel]")
            p.click(".load")
            p.click(".names")
            p.click(".files button")
            p.click(".cm-content")
            p.keyboard.press("Control+Home")
            p.keyboard.type("/* log sd probe */")
            p.keyboard.press("Enter")
            p.click("[data-page=devices]")
            p.click("[data-page=kernel]")
            p.click(".save")
            p.wait_for_function(
                "document.querySelector('.changed').textContent.includes('(1)')"
            )
            p.click(".changed")
            p.wait_for_selector(".files .modified:nth-child(3)")
            if os.getenv("SCREENSHOT"):
                p.screenshot(path=os.getenv("SCREENSHOT"))
            p.click(".diff")
            assert "log sd probe" in p.inner_text(".patch")
            p.click("#closeModal")
            p.click(".gitTree")
            p.locator(".gitNode").last.click()
            p.click("[data-git=take]")
            p.click(".save")
            p.wait_for_function(
                "document.querySelector('.changed').textContent.includes('(0)')"
            )
            p.click("[data-page=catalog]")
            p.click(".aptAdd")
            p.fill("#aptNames", "fio htop")
            p.click("#save")
            p.wait_for_selector("text=fio")
            p.set_input_files("input[type=file]", d / "lab.deb")
            p.wait_for_selector("text=lab-info")
            p.click("[data-page=images]")
            p.click("#build")
            p.wait_for_selector("#choices")
            assert not p.is_checked("[value=fio]")
            assert p.is_disabled("[value=python3]")
            p.select_option("#arch", "arm64")
            assert not p.locator("[value=lab-info]").count()
            assert not errors, errors
            print("PASS browser edit/diff/restore, upload and architecture selector")
            b.close()
    finally:
        app.terminate()
        app.wait()


if __name__ == "__main__":
    for fn in (
        [test, apt_fixture, browser] if os.getenv("CHROMIUM") else [test, apt_fixture]
    ):
        with tempfile.TemporaryDirectory() as folder:
            fn(Path(folder))

"""Real local Git operations, then exercise the editor using a disposable repository."""

import os, subprocess, tempfile, shutil, time
from pathlib import Path
from test_v05 import source, Kernel, reject
from playwright.sync_api import sync_playwright


def check(d):
    source(d)
    k = Kernel(d, d)
    k.load(d / "linux-source-6.12.tar.xz")
    file = "drivers/scsi/sd.c"

    def graph():
        return k.handle("graph", {})

    def ref(action, rev, name=""):
        return k.handle(
            "ref",
            dict(
                action=action,
                head=graph()["head"],
                rev=rev,
                branch=k.branch(),
                name=name,
            ),
        )

    def save(path, txt, msg):
        return k.handle(
            "save", dict(head=graph()["head"], path=path, text=txt, message=msg)
        )["head"]

    base = graph()["head"]
    original = k.handle("read", dict(path=file))["text"]
    a = save(file, "/* PXE-SD: PROBE_ENTER */\n" + original, "记录 sd_probe 入口")
    ref("checkout", base)
    assert graph()["head"] == base and not k.branch() and len(graph()["rows"]) == 2
    assert k.revision(a) == a
    reject(lambda: save(file, "bad", "detached"))
    ref("new", base, "trial")
    ref("rename", base, "scsi-debug")
    b = save(file, "/* PXE-SD: NAME_ASSIGNED */\n" + original, "跟踪盘符分配")
    ref("tag", b, "test-01")
    ref("untag", b, "test-01")
    ref("switch", a, "main")
    reject(lambda: ref("merge", b))
    assert graph()["head"] == a and not k.git("status", "--porcelain")
    reject(lambda: ref("delete", b, "scsi-debug"))
    reject(lambda: ref("new", a, "../bad"))
    assert "NAME_ASSIGNED" in k.handle("diff", dict(rev=a, to=b))["text"]
    assert k.handle("inspect", dict(rev=b))["paths"] == [file]
    assert k.handle("historical", dict(path=file, rev=base))["text"] == original
    ref("new", a, "config")
    c = save("Makefile", "VERSION = 6\n# test\n", "调整构建参数")
    ref("switch", a, "main")
    ref("merge", c)
    merged = graph()["head"]
    assert len(graph()["rows"][0]["parents"]) == 2
    ref("delete", c, "config")
    ref("tag", merged, "lab-01")
    ref("new", b, "validation")
    ref("cherry-pick", c)
    ref("revert", graph()["head"])
    ref("switch", merged, "main")
    (k.root / file).write_text("external")
    reject(lambda: ref("checkout", base))
    k.git("restore", "--", file)
    reject(
        lambda: k.handle(
            "ref", dict(action="checkout", head=a, branch="main", rev=base)
        )
    )
    print(
        "PASS detached checkout, branches, tags, merge and abort, cherry-pick, revert, guards"
    )
    env = dict(
        os.environ,
        PXE_PORT="18993",
        PXE_DEMO="1",
        PXE_DATA=str(d),
        PXE_WEB=str(d),
        PXE_SOURCE_DIR=str(d),
    )
    app = subprocess.Popen(["python", "server.py"], env=env)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"),
                args=["--no-sandbox"],
            )
            p = browser.new_page(viewport=dict(width=1500, height=880))
            p.set_default_timeout(5000)
            errors = []
            p.on("pageerror", lambda e: errors.append(str(e)))

            def dialog(q):
                if q.type == "alert":
                    errors.append(q.message)
                q.accept("scsi-test" if q.type == "prompt" else None)

            p.on("dialog", dialog)
            p.goto("http://127.0.0.1:18993/")
            p.fill("#key", "demo")
            p.press("#key", "Enter")
            p.click("[data-page=kernel]")
            p.click(".names")
            p.click(".files button")
            p.wait_for_selector(".cm-content")
            p.click(".gitTree")
            p.click(f'[data-id="{b}"]')
            if os.getenv("SCREENSHOT"):
                p.screenshot(path=os.environ["SCREENSHOT"])
            p.click("[data-git=build]")
            assert p.input_value("#ksnapshot") == b
            p.click("#closeModal")
            p.click("[data-git=take]")
            p.wait_for_selector(".save:enabled")
            assert graph()["head"] == merged and "NAME_ASSIGNED" in p.inner_text(
                ".cm-content"
            )
            p.click(".docTabs button:last-child")
            p.click("[data-git=checkout]")
            p.wait_for_selector(".kernelbar strong:has-text('分离 HEAD')")
            assert graph()["head"] == b
            p.click("[data-git=new]")
            p.wait_for_selector(".kernelbar strong:has-text('scsi-test')")
            assert graph()["head"] == b and not errors, errors
            p.click(".names")
            p.click(".files button")
            def edit(text):
                p.click(".cm-content")
                p.keyboard.press("Control+Home")
                p.keyboard.type(text)
            edit("/* first */")
            p.click(".stageFile")
            p.wait_for_selector(".indexPanel:has-text('(1)')")
            assert graph()["head"] == b and b"first" in k.git("diff","--cached")
            p.reload()
            if p.locator("#key").is_visible():
                p.fill("#key","demo")
                p.press("#key","Enter")
            p.click("[data-page=kernel]")
            p.click(".indexPanel")
            p.click("[data-unstage]")
            p.wait_for_selector("[data-edit=u0]")
            assert not k.git("diff","--cached") and b"first" in k.git("diff")
            p.click("[data-edit=u0]")
            p.click(".stageFile")
            p.wait_for_selector(".indexPanel:has-text('(1)')")
            edit("/* later */")
            p.click(".indexPanel")
            assert "later" not in p.inner_text(".indexPatch")
            p.fill("#indexMessage","test staged version")
            p.click("#save")
            p.wait_for_selector(".indexPanel:has-text('(0)')")
            saved=k.git("show","HEAD:"+file)
            assert b"first" in saved and b"later" not in saved
            assert "later" in p.inner_text(".cm-content") and not errors,errors
            print("PASS stage, reload, unstage, restage and commit while editing")
            browser.close()
            print(
                "PASS Git tree, branch checkout, pinned compilation form, uncommitted file extraction"
            )
    finally:
        app.terminate()
        app.wait()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        check(Path(d))

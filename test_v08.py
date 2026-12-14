import os, tempfile, threading, time, json
from pathlib import Path
from test_v05 import source, reject


def test(d):
    os.environ.update(PXE_DEMO="1", PXE_DATA=str(d), PXE_WEB=str(d))
    import server as s

    source(d)
    k = s.kernel
    k.load(d / "linux-source-6.12.tar.xz")
    orig = k.handle("read", {"path": "Makefile"})
    reject(
        lambda: k.handle(
            "save-many",
            dict(
                head=orig["head"],
                files=[
                    dict(path="Makefile", text="bad"),
                    dict(path="../bad", text="bad"),
                ],
            ),
        )
    )
    assert k.handle("read", {"path": "Makefile"}) == orig
    with s.db() as c:
        for j, (v, t, parent) in enumerate(
            [
                ("debian13-base01", "base", None),
                ("sd-trace-01", "derived", "debian13-base01"),
                ("sd-delay-02", "derived", "debian13-base01"),
                ("v0.6", "full", None),
                ("v0.3", None, None),
            ]
        ):
            c.execute(
                "insert into images(id,arch,version,status,kind,digest,parent,kernel_id,created) values(?, 'amd64',?,'ready',?,'abc',?,?,?)",
                (j + 1, v, t, parent, j if j in (1, 2, 3) else None, time.time()),
            )
    if not os.getenv("CHROMIUM"):
        return
    from playwright.sync_api import sync_playwright

    http = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        b = pw.chromium.launch(
            executable_path=os.environ["CHROMIUM"], args=["--no-sandbox"]
        )
        p = b.new_page(viewport=dict(width=1290, height=720))
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.set_default_timeout(6000)

        def shot(n):
            if os.getenv("SHOTS"):
                p.screenshot(path=os.environ["SHOTS"] + "/PXE-v0.8-" + n + ".png")

        p.goto(f"http://127.0.0.1:{http.server_port}")
        p.fill("#key", "demo")
        p.press("#key", "Enter")
        p.click("[data-page=tree]")
        p.wait_for_selector(".child")
        assert p.locator(".family section").first.evaluate(
            "s => getComputedStyle(s).margin === '8px 10px'"
        )
        assert p.locator("[data-page=tree] path").get_attribute("d") != p.locator(
            "[data-page=images] path"
        ).get_attribute("d")
        assert p.locator("[data-fold]").count() == 1
        shot("tree")
        p.click("[data-fold]")
        p.evaluate("refresh()")
        assert not p.locator(".child").count()
        p.click("[data-fold]")

        def fixture(route):
            route.fulfill(
                json=dict(
                    rows=[
                        [n, x, int(g * 2**30), int(31.57 * 2**30)]
                        for n, x, g in [
                            ("内核源码", "/var/lib/pxe-console/kernel", 2.17),
                            ("编译缓存", "/var/cache/pxe-compiler", 4.99),
                            ("软件包缓存", "/var/cache/apt-cacher-ng", 0),
                            ("内核产物", "/var/lib/pxe-console/kernels", 0.09),
                            ("已发布镜像", "/var/www/html/live", 1.18),
                            ("临时构建", "/root/live/managed", 8.38),
                            ("管理数据总计", "/var/lib/pxe-console", 2.26),
                        ]
                    ],
                    work=[
                        "build-amd64-v0.1-iOsNSb",
                        "build-amd64-v0.6-scsi-debug-01-e554ez",
                        "build-amd64-v0.6-zTTjFu",
                    ],
                )
            )

        p.route("**/api/fleet", fixture)
        p.click("[data-page=storage]")
        p.wait_for_selector("[data-clean]")
        assert (
            len(
                set(
                    p.locator("[data-clean]").evaluate_all(
                        "bs=>bs.map(b=>b.getBoundingClientRect().x)"
                    )
                )
            )
            == 1
        )
        shot("storage")
        p.unroute("**/api/fleet", fixture)
        for name in ("storage", "devices", "images", "tasks"):
            if name != "storage":
                p.click(f"[data-page={name}]")
            p.wait_for_selector("#content .panel > .tablewrap th")
            for width in (1290, 960):
                p.set_viewport_size(dict(width=width, height=720))
                assert p.evaluate("""() => {
                    const panel = document.querySelector('#content > .panel');
                    return [...panel.querySelectorAll(':scope > .tablewrap')].every(w => {
                        const s = getComputedStyle(w), r = w.getBoundingClientRect();
                        const x = r.left - panel.getBoundingClientRect().left;
                        return Math.abs(x) < 1 && Math.abs(panel.clientWidth - r.width - 2*x) < 1
                            && s.borderLeftWidth === '1px' && s.borderRightWidth === '1px'
                            && getComputedStyle(w.querySelector('th:last-child')).borderRightWidth === '0px';
                    });
                }"""), (name, width)
            p.set_viewport_size(dict(width=1290, height=720))
        p.fill("#navFilter", "内核")
        p.click("[data-page=kernel]")
        p.click(".names")
        p.click(".files button")
        p.click(".cm-content")
        p.keyboard.press("Control+Home")
        p.keyboard.type("/* trace */")
        p.keyboard.press("Enter")
        p.click(".symbols")
        p.click('.files button:has-text("sd_probe")')
        p.click(".star")
        p.fill(".lookup input", "Makefile")
        p.click(".names")
        p.click(".files button")
        p.wait_for_selector(".docTabs>div:nth-child(2)")
        p.click(".docHost:not([hidden]) .cm-content")
        # editing second file
        p.keyboard.press("Control+Home")
        p.keyboard.type("# new")
        p.keyboard.press("Control+z")
        assert p.locator(".commit").is_enabled()
        p.keyboard.press("Control+Shift+z")
        p.click(".docTabs>div:first-child button:first-child")
        p.click(".recent")
        assert "trace" in p.inner_text(".docHost:not([hidden]) .cm-content")
        shot("editor")
        p.keyboard.press("Control+Shift+s")
        assert p.locator("[data-pick]").count() == 2
        p.fill("#message8", "two files")
        p.click("#save")
        p.wait_for_function(
            "document.querySelector('.changed').textContent.includes('(2)')"
        )
        assert len(k.handle("status", {})["history"]) == 2
        reject(
            lambda: k.handle(
                "save-many",
                dict(head=orig["head"], files=[dict(path="Makefile", text="bad")]),
            )
        )
        p.click(".diff")
        p.wait_for_selector(".patch > pre")
        assert p.locator(".patch > pre").evaluate("""el=>{
            el.append(document.createTextNode("long line\\n".repeat(200)));
            el.scrollTop=el.scrollHeight;
            return getComputedStyle(el).overflowY==='auto' && el.scrollTop>100;
        }""")
        p.click("#side")
        assert p.locator(".splitPatch pre").count() == 2
        assert not errors, errors
        b.close()
    http.shutdown()
    print(
        "PASS navigation, tree, padding layout, multi-tab undo and retention, batch Git, stale head, split view"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp))

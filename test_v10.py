import os, ssl, hashlib, threading, urllib.request, json, tempfile, subprocess
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet
from agent import redfish as rf


def test(folder):
    os.environ.update(
        PXE_DATA=str(folder), PXE_CONF=str(folder), PXE_WEB=str(folder), PXE_DEMO="1"
    )
    import server as s

    raw = bytearray(91)
    raw[16:18] = bytes([1, 1])
    raw[18:22] = bytes([169, 254, 1, 2])
    raw[34:38] = bytes([255, 255, 255, 0])
    raw[51] = 1
    raw[52:56] = bytes([169, 254, 1, 1])
    raw[84:86] = (443).to_bytes(2, "little")
    rec = (
        bytes(
            [
                42,
                113,
                0,
                0,
                64,
                13,
                4,
                13,
                0x34,
                0x12,
                0x78,
                0x56,
                0,
                2,
                3,
                4,
                5,
                6,
                7,
                1,
                4,
                91,
            ]
        )
        + raw
        + b"\0\0"
    )
    d = next(rf.records(rec))
    assert d["mac"] == "02:03:04:05:06:07" and d["vid"] == "1234"
    assert "169.254.1.1/32" in rf.network(d) and "UseRoutes=no" in rf.network(
        dict(d, mode=2)
    )
    with patch.object(rf, "discover", return_value={"state": "no_descriptor"}):
        assert rf.scan(None)["state"] == "no_descriptor"
    (folder / "vault.key").write_bytes(Fernet.generate_key())
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            str(folder / "fleet.key"),
            "-out",
            str(folder / "fleet.crt"),
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )

    def link(name):
        return {"@odata.id": "/redfish/v1/" + name}

    class Mock(s.Handler):
        closed = 0

        def do_GET(self):
            if self.path == "/redfish/v1/":
                return self.send(dict(Systems=link("Systems")))
            assert self.headers["X-Auth-Token"] == "temp"
            return self.send(
                {
                    "SD": dict(Atributes={"SMT":"Auto"}),
                    "Settings": dict(Attributes={"SMT":"Disabled"}),
                    "HostInterfaces": dict(HostInterfacType="NetworkHostInterface",InterfaceEnabled=True),
                    "Systems": dict(Members=[link("Systems/ABC")]),
                    "ABC": dict(
                        Name="模拟服务器",
                        Oem={"Vendor": {"Internal": "sensitive", "Password": "secret"}},
                        Bios=link("Bios"),
                        Storage=link("Storage"),
                    ),
                    "Bios": dict(Attributes=dict(BootMode="UEFI", Password="private")),
                    "Storage": dict(Drives=[link("Drives/0")]),
                    "0": dict(
                        SerialNumber="DISKTEST",
                        Model="测试盘",
                        Status=dict(Health="OK"),
                    ),
                }[self.path.split("/")[-1]]
            )

        def do_POST(self):
            if (
                json.loads(self.rfile.read(int(self.headers["Content-Length"])))[
                    "Password"
                ]
                != "test-secret"
            ):
                return self.send({}, 401)
            self.send_response(201)
            self.send_header("X-Auth-Token", "temp")
            self.send_header("Location", self.path + "/1")
            self.end_headers()

        def do_DELETE(self):
            assert self.path.endswith("Sessions/1")
            Mock.closed += 1
            self.send({}, 200)

    def listener(handler):
        return s.bmc.start(s.ThreadingHTTPServer, handler, "127.0.0.1", folder, 0)

    m = listener(Mock)
    d.update(name="lo", service="127.0.0.1", port=m.server_port)
    app = listener(s.Handler)
    url = "https://127.0.0.1:" + str(app.server_port)
    context = ssl.create_default_context(cafile=str(folder / "fleet.crt"))

    def post(path, body):
        req = urllib.request.Request(
            url + path,
            json.dumps(body).encode(),
            {
                "Authorization": "Bearer demo"
                + ("-agent" if path.startswith("/agent/") else "")
            },
        )
        return json.load(urllib.request.urlopen(req, context=context))

    secret = "one-boot"
    proof = hashlib.sha256(secret.encode()).hexdigest()

    def submit(scan):
        inv = dict(
            boot_id="test",
            agent_version="0.11.2",
            serial="SAMPLE",
            disks={},
            network=[],
            proof=proof,
            redfish=scan,
            model="模拟设备 · 测试数据",
        )
        return post("/agent/checkin", dict(inventory=inv, scan_state="idle"))["device"]

    with (
        patch.object(rf, "discover", side_effect=lambda: d.copy()),
        patch.object(rf, "network", return_value="test"),
        patch.object(rf, "configured", return_value=True),
    ):
        sample = rf.scan(lambda *_: {})
        assert sample["state"] == "pair", sample
        pin = sample["pin"]
        device = submit(sample)

        def admin(op, **kw):
            return post("/api/bmc", dict(device=device, op=op, pin=pin, **kw))

        def fetch(info, path, secret=secret):
            return rf.broker(
                url,
                context,
                "demo-agent",
                dict(
                    device=device,
                    pin=info["pin"],
                    host=info["service"],
                    port=info["port"],
                    path=path,
                    secret=secret,
                ),
                info,
            )

        path = "/redfish/v1/SessionService/Sessions"
        admin("save", scope="default", user="monitor", password="test-secret")
        assert not fetch(sample, path)
        post("/api/bmc", dict(op="batch", ids=[dict(device=device, pin=pin)]))
        assert not fetch(dict(sample, pin="changed"), path) and not fetch(
            sample, path, secret="wrong"
        )
        scan = rf.scan(fetch)
        assert (
            scan["state"] == "ok"
            and scan["bios"] == {"BootMode": "UEFI"}
            and Mock.closed == 1
        ), scan
        d.update(suma_model="R6240H0", local_only=True)
        scan = rf.scan(fetch)
        assert scan["bios"] == {"BootMode":"UEFI"} and scan["bios_source"] == "suma", scan
        assert scan["bios_sd"] == {"SMT":"Auto"} and scan["bios_settings"] == {"SMT":"Disabled"}
        assert scan["host_enabled"] and scan["host_type"] == "NetworkHostInterface"
        assert Mock.closed == 2 and "private" not in str(scan)
        submit(scan)
        assert "test-secret" not in (folder / "db.sqlite").read_bytes().decode(
            errors="ignore"
        )
        admin("save", scope="local", user="monitor", password="wrong")
        admin("approve")
        assert rf.scan(fetch)["state"] == "blocked" and fetch(sample, path) == {
            "blocked": True
        }
        admin("delete", scope="local")
        assert rf.scan(fetch)["state"] == "ok"
        secret = "new-boot"
        proof = hashlib.sha256(secret.encode()).hexdigest()
        submit(sample)
        assert fetch(sample, path, secret)["token"] == "temp"
        admin("policy", enabled=True, auto=False, hours=1, interval=90)
        assert not fetch(sample, path, secret)
        admin("policy", enabled=True, auto=True, hours=0, interval=300)
        submit(scan)
        admin("revoke")
        assert not fetch(sample, path, secret)
    print(
        "PASS SMBIOS, TLS, pin and pairing, encrypted profiles, override, lockout, fallback and session cleanup"
    )
    if os.getenv("CHROMIUM"):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=os.environ["CHROMIUM"], args=["--no-sandbox"]
            )
            p = browser.new_page(
                ignore_https_errors=True, viewport={"width": 1440, "height": 900}
            )
            p.set_default_timeout(4000)
            dialogs = []

            def record(dialog):
                dialogs.append(dialog.message)
                dialog.dismiss()

            p.on("dialog", record)
            p.goto(url.replace("https:", "http:"))
            p.fill("#key", "demo")
            p.press("#key", "Enter")
            p.click("[data-detail]")
            p.click("[data-hwtab=firmware]")
            assert "BMC 当前值" in p.inner_text("#hwBody") and "UEFI" in p.inner_text("#hwBody")
            p.click("#openBiosRf")
            assert "UEFI" in p.inner_text("#hwBody")
            if os.getenv("SCREENSHOT"):
                p.screenshot(path=os.environ["SCREENSHOT"])
            with p.expect_download() as dl:
                p.click("#rfSample")
            text = dl.value.path().read_text()
            assert (
                "Internal" in text
                and "sensitive" not in text
                and "DISKTEST" not in text
                and "127.0.0.1" not in text
                and "Drives" in text
            )
            p.click("#rfSetup")

            p.wait_for_selector('#rfStatus:has-text("全局 已设置")')
            p.click("#closeModal")
            p.click("#rfGlobal")
            p.wait_for_selector("#rfInterval")
            p.fill("#rfInterval", "90")
            p.click("[data-rf=policy]")
            p.wait_for_selector("#rfStatus:has-text('已更新')")
            assert admin("status")["interval"] == 90
            if os.getenv("RF_SHOT"):
                p.screenshot(path=os.getenv("RF_SHOT"))
            p.click("#closeModal")
            p.click("#logout")
            p.fill("#key","demo")
            p.click("#signin")
            p.wait_for_selector("#rfGlobal")
            assert not dialogs, dialogs
            browser.close()
            print(
                "PASS HTTP Chromium and HTTPS Agent on one port, hardware tab, diagnostic privacy, credentials UI"
            )
    app.shutdown()
    m.shutdown()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp))

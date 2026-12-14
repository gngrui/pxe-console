import json, tempfile, os, threading, time, urllib.request, zipfile
from pathlib import Path


def test(d):
    os.environ.update(PXE_DATA=str(d), PXE_WEB=str(d), PXE_DEMO="1")
    import server as s
    from agent.agent import bounded

    assert bounded({"smart": {"big": "x" * 13000000}})["issues"]
    http = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{http.server_port}"

    def req(path, body=None):
        token = "demo-agent" if path.startswith("/agent") else "demo"
        return json.load(
            urllib.request.urlopen(
                urllib.request.Request(
                    url + path,
                    data=json.dumps(body).encode() if body else None,
                    headers={"Authorization": "Bearer " + token},
                )
            )
        )

    def wrap(data):
        return dict(
            rc=0,
            text=json.dumps(
                {
                    "Controllers": [
                        {
                            "Command Status": {"Controller": 0, "Status": "Success"},
                            "Response Data": data,
                        }
                    ]
                }
            ),
        )

    naa = "600605b00abc1234"
    raid = {
        "storcli64": wrap(
            {
                "Basics": {
                    "Model": "MegaRAID 9560-8i",
                    "Serial Number": "LAB001",
                    "PCI Address": "00:3b:00:00",
                },
                "Version": {"Firmware Version": "5.21", "Driver Name": "megaraid_sas"},
            }
        ),
        "storcli64_physical": wrap(
            {
                "Drive /c0/e252/s0": [
                    {
                        "EID:Slt": "252:0",
                        "DID": 12,
                        "DG": 0,
                        "Model": "SAS SSD",
                        "Size": "1.92 TB",
                        "Intf": "SAS",
                        "Med": "SSD",
                        "State": "Onln",
                    }
                ],
                "Drive /c0/e252/s0 - Detailed Information": {
                    "Drive /c0/e252/s0 Device attributes": {
                        "SN": "000013",
                        "Firmware Revision": "E003",
                    }
                },
            }
        ),
        "storcli64_virtual": wrap(
            {
                "/c0/v0": [
                    {
                        "DG/VD": "0/0",
                        "TYPE": "RAID1",
                        "Size": "1.92 TB",
                        "State": "Optl",
                        "Cache": "RWBD",
                    }
                ],
                "VD0 Properties": {"SCSI NAA Id": naa},
            }
        ),
    }
    inv = dict(
        agent_version="0.9",
        serial="LAB-SN-01",
        boot_id="1",
        arch="x86_64",
        vendor="PXE Lab",
        model="Server 01 · 测试数据",
        scan_id="01",
        network=[],
        disks=dict(
            blockdevices=[
                dict(type="disk", path="/dev/sdb", hctl="0:2:1:0", wwn="0x" + naa)
            ]
        ),
        raid=raid,
    )

    def register():
        return req("/agent/checkin", dict(inventory=inv, scan_state="idle"))["device"]

    key = register()
    inv.update(serial="=formula", scan_id="02", boot_id="2")
    other = register()

    def read():
        return json.loads(req("/api/hardware", dict(ids=[key]))[0]["inventory"])

    stamp = read()["scan_received"]
    req("/api/hardware", dict(op="scan", ids=[key]))
    hb = dict(device=key, boot_id="1", scan_state="idle")
    ticket = req("/agent/checkin", hb)["scan_ticket"]
    assert ticket and req("/agent/checkin", hb)["scan_ticket"] == ticket
    hb.update(scan_ack=ticket, scan_state="running")
    assert not req("/agent/checkin", hb)["scan_ticket"]
    assert read()["scan_received"] == stamp
    assert req("/api/presence")[key]["scan_state"] == "running"
    assert "raid" not in json.loads(
        req("/api/state?compact=1")["devices"][0]["inventory"]
    )
    inv.update(serial="LAB-SN-01", scan_id="03", boot_id="1")
    register()
    assert read()["scan_received"] > stamp
    print("PASS scan tickets, timestamps, compact state, payload limits")
    if not os.getenv("CHROMIUM"):
        return
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ["CHROMIUM"], args=["--no-sandbox"]
        )
        p = browser.new_page(viewport={"width": 1510, "height": 905})
        p.set_default_timeout(5000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("dialog", lambda x: x.accept())
        p.goto(url)
        p.fill("#key", "demo")
        p.press("#key", "Enter")
        p.click(f'[data-detail="{key}"]')
        p.click("[data-hwtab=raid]")
        assert "000013" in p.inner_text("#hwBody") and "/dev/sdb" in p.inner_text(
            "#hwBody"
        )
        assert (
            p.evaluate(
                """i=>{i.disks.blockdevices[0].wwn="";return raidInfo(i).vd[0][7]}""",
                inv,
            )
            == "未匹配"
        )
        if os.getenv("SCREENSHOT"):
            p.screenshot(path=os.getenv("SCREENSHOT"))
        for name in [
            "disk",
            "memory",
            "firmware",
            "pci",
            "fw",
            "diag",
            "raw",
            "overview",
        ]:
            p.click("[data-hwtab=" + name + "]")
        p.click("#closeModal")
        for fmt in ["xlsx", "csv", "html", "zip", "json"]:
            p.click("[data-report]")
            p.select_option("#fmt9", fmt)
            with p.expect_download() as dl:
                p.click("#save")
            file = d / ("test." + fmt)
            dl.value.save_as(file)
            if fmt == "xlsx":
                import openpyxl

                w = openpyxl.load_workbook(file)
                assert w["概览"].max_row == 3
                assert all(c.data_type == "s" for c in w["概览"]["C"])
                assert w["RAID 物理盘"]["J2"].value == "000013"
            if fmt == "zip":
                assert len(zipfile.ZipFile(file).namelist()) == 2
            if fmt == "csv":
                assert "'=formula" in file.read_text()
        assert not errors, errors
        browser.close()
    http.shutdown()
    print(
        "PASS chromium RAID mapping, unknown identity, tab switching and five multi-device export formats"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp))

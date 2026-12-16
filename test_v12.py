import os, tempfile, json, threading, urllib.request, urllib.error, subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright
from agent.agent import setup_values

assert setup_values("""Setup Question = SMT
Options = [00]Disabled
         *[01]Enabled // current
Setup Question = Admin Password
Value = private
Setup Question = CPU Count
Value = 8
""") == {"SMT":"Enabled","CPU Count":"8"}

with tempfile.TemporaryDirectory() as d:
    os.environ.update(PXE_DATA=d,PXE_WEB=d,PXE_DEMO="1")
    import server as s
    http=s.ThreadingHTTPServer(("127.0.0.1",0),s.Handler)
    threading.Thread(target=http.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{http.server_port}"
    def post(body,headers=None):
        req=urllib.request.Request(url+"/agent/checkin",json.dumps(body).encode(),
             headers or {"Authorization":"Bearer demo-agent"})
        return json.load(urllib.request.urlopen(req))
    try:
        post({},{"X-PXE-Console":"web"})
        raise AssertionError("anonymous agent")
    except urllib.error.HTTPError as e:
        assert e.code==401
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ["CHROMIUM"],args=["--no-sandbox"])
        p=b.new_page(viewport={"width":1450,"height":850})
        p.set_default_timeout(6500)
        errors=[]
        p.on("pageerror",lambda e:errors.append(str(e)))
        p.on("dialog",lambda q:(errors.append(q.message),q.dismiss()))
        p.goto(url)
        p.wait_for_selector("#dispatch")
        assert not p.locator("#key,#rfGlobal").count()
        inv=dict(agent_version="0.17.2",serial="LAB12",boot_id="new",model="Server")
        ack=post(dict(inventory=inv,scan_state="running"))
        assert not ack["rf"]["enabled"]
        p.wait_for_selector("[data-detail]")
        assert not p.locator("#streamRun,#streamOne").count()
        p.click("[data-page=images]")
        p.click("#build")
        p.wait_for_selector("#toolGroups")
        assert not p.locator("#presets,#keepPreset,#dropPreset,#cloneTools").count()
        assert p.locator("#toolGroups input").count()==6
        p.fill("#packages","my-addon")
        p.check("[value=网络测试]")
        p.check("[value=存储测试]")
        assert "iperf3" in p.inner_text("#toolSummary") and "fio" in p.inner_text("#toolSummary")
        p.uncheck("[value=网络测试]")
        assert "iperf3" not in p.inner_text("#toolSummary") and p.input_value("#packages")=="my-addon"
        assert p.is_checked("[value=ethtool]") and not p.is_disabled("[value=ethtool]")
        p.click("#closeModal")
        cmd=(Path(d)/"repository/tools/STREAM/stream.sh").read_text()
        output=subprocess.check_output(["bash","-c",cmd,"stream","1","16","3"],text=True,timeout=60)
        assert "Solution Validates" in output and output.count("GB/s")>=4
        print(output[-125:])
        assert not errors,errors
        b.close()
    http.shutdown()
    print("PASS passwordless dashboard, authenticated checkin, early registration, STREAM, SCELNX fixture")

# Verify the real Agent loop with an unavailable full scan and fake transport.
from unittest.mock import patch
from agent import agent
events=[]
started = threading.Event()
def slow_scan():
    events.append("scan")
    started.set()
    return {"disks":{}, "network":[]}
def registration(path, data):
    events.append("checkin")
    assert data["inventory"]["agent_version"] == "0.17.2" and "disks" not in data["inventory"]
    return {"device":"client"}
def stop(delay):
    assert started.wait(2)
    raise SystemExit()
with patch.object(agent,"collect",slow_scan),patch.object(agent,"post",registration),patch.object(agent.ssl,"create_default_context",return_value=None),patch.object(agent.time,"sleep",stop),patch.object(Path,"read_text",return_value='{"url":"http://localhost","token":"test"}'):
    try:
        agent.main()
    except SystemExit:
        pass
assert events[:2] == ["checkin","scan"],events
print("PASS agent registration before full inventory")

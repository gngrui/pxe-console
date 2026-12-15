"""Exercise the real compile form and server with a small local Git fixture."""
import json,os,time,tempfile,sqlite3,urllib.error
from pathlib import Path
from test_v06 import setup,api,wait,CONFIG
from playwright.sync_api import sync_playwright

def check(d):
    for _ in range(80):
        try:
            base=api("kernel/status",{})["baseline"]
            break
        except OSError:time.sleep(.05)
    h=api("kernel/save",dict(head=base,path="drivers/scsi/sd.c",text="int foo(void){return 3;}\n"))["head"]
    assert api("kernel/origin",{"rev":base})["paths"]==[]
    with sqlite3.connect(d/"db.sqlite") as c:
        c.execute("UPDATE images SET version='v0.10.1-base',kind='base',digest='test'")
    job=dict(name="6.12.121+自定义",revision=h,config=CONFIG,derive=dict(arch="amd64",parent="v0.10.1-base",version="../bad"))
    try:api("compile/start",job)
    except urllib.error.HTTPError as e:assert '派生镜像版本' in json.load(e)['error']
    else:raise AssertionError("invalid version accepted")
    assert not api("compile/list",{})["rows"]
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ["CHROMIUM"],args=["--no-sandbox"])
        p=b.new_page(viewport={"width":1340,"height":750})
        p.set_default_timeout(6000)
        errors=[]
        p.on("pageerror",lambda e:errors.append(str(e)))
        p.on("dialog",lambda dlg:(errors.append(dlg.message),dlg.dismiss()))
        p.goto("http://127.0.0.1:18996")
        p.fill("#key","test")
        p.click("#signin")
        p.wait_for_selector("#rfGlobal")
        p.click('[data-page=kernel]')
        p.click(".compile")
        assert p.input_value('#ksnapshot')==h
        assert h[:12] in p.inner_text('.kernelbar strong')
        assert h in p.inner_text('#snapFull')
        p.fill('#kname','6.12.121+自定义')
        p.set_input_files('#kfile',dict(name='config',mimeType='text/plain',buffer=CONFIG.encode()))
        p.check('#linkBuild')
        p.fill('#nextImage','../bad')
        p.click('#save')
        assert p.eval_on_selector('#nextImage','el=>!el.validity.valid')
        p.fill('#nextImage','')
        p.click('#save')
        p.wait_for_selector('[data-origin="1"]')
        assert wait(1)['status']=='ready'
        assert api('state')['images'][0]['version']=='kernel-K1'
        assert api("kernel/status",{})["builds"][h]==[1]
        new=api("kernel/save",dict(head=h,path="drivers/scsi/sd.c",text="int foo(void){return 4;}\n"))["head"]
        p.click('[data-origin="1"]')
        detail=p.inner_text('.origin102')
        assert all(x in detail for x in [h,new,base,'历史快照','drivers/scsi/sd.c']),detail
        if os.getenv("SCREENSHOT"):p.screenshot(path=os.getenv("SCREENSHOT"))
        assert not errors,errors
        b.close()
    job['derive']['version']='v0.10-scsi_02'
    num=api("compile/start",job)["id"]
    assert api('state')['images'][0]['version']=='v0.10-scsi_02'
    print("PASS browser linked compile, unsafe, blank and explicit image versions, exact Git lineage after HEAD moved")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=Path.cwd().parent) as t:
        d=Path(t)
        app=setup(d)
        try:check(d)
        finally:app.terminate();app.wait()

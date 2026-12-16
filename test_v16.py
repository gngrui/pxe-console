"""Integration test with disposable fixtures only. No block device operations."""
import os,json,tempfile,threading,urllib.request as http,urllib.error,hashlib,time
from pathlib import Path
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(PXE_DATA=tmp,PXE_WEB=tmp,PXE_DEMO='1')
    import server as s,imaging,depot
    from agent.fleet_disk import select
    server=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url='http://127.0.0.1:'+str(server.server_port)
    def req(path,data=None,raw=False):
        body=data if isinstance(data,bytes) or data is None else json.dumps(data).encode()
        headers={'Authorization':'Bearer demo-agent'} if path.startswith('/agent') else {'X-PXE-Console':'web'}
        with http.urlopen(http.Request(url+path,body,headers),timeout=5) as r:
            return r.read() if raw else json.load(r)
    def bad(fn):
        try: fn()
        except (ValueError,urllib.error.HTTPError): return
        raise AssertionError('expected rejection')
    buf=os.urandom(1500000)
    key='/api/files?path=tools/a&op='
    assert req(key+'put',buf)['sha256']==hashlib.sha256(buf).hexdigest()
    assert req(key+'get',raw=True)==buf
    bad(lambda:req(key+'put',buf))
    bad(lambda:req('/api/files?op=list&path=../'))
    bad(lambda:req('/api/terminal',dict(device="local:main")))
    part="/api/files?op=chunk&path=tools/resumed&total=5&id="+"f"*32+"&offset="
    req(part+"0",b"abc")
    bad(lambda:req(part+"1",b"d"))
    req(part+"3",b"de")
    assert (Path(tmp)/"repository/tools/resumed").read_bytes()==b"abcde"
    root=Path(tmp)/'disk-images'
    req('/api/imaging')
    p=root/'incoming'/'sample'
    p.mkdir()
    for name,body in {'disk':'sda','parts':'sda1','sda1.ext4-ptcl-img.gz.aa':'fixture','sda-pt.parted':'Disk /dev/sda: 1024s\nSector size (logical/physical): 512B/512B'}.items():
        (p/name).write_text(body)
    imaging.process(root,dict(op='import',image='sample',arch='x86_64',efi=True))
    imaging.process(root,dict(op='export',image='sample'))
    assert (root/'export/sample/disk').read_text()=='sda'
    targets=[]
    for idx in range(2):
        uid='serial:S'+str(idx)
        disk={'uid':uid,'unsafe':False,'size':1048576,'log-sec':512,'serial':uid[7:],'name':'sdb'}
        info=dict(disks=[disk],ready=True,efi=True,arch='x86_64')
        inv=dict(boot_id='boot',serial='DEV'+str(idx),clone=info,agent_version='0.16.0',model='lab')
        dev=req('/agent/checkin',dict(inventory=inv))['device']
        targets.append(dict(device=dev,uid=uid,boot='boot'))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ['CHROMIUM'],args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1500,'height':900})
        page.set_default_timeout(5000)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(url)
        page.click('[data-page="scripts"]')
        page.wait_for_selector('#pick')
        page.set_input_files('#uploads',dict(name="browser.txt",mimeType="text/plain",buffer=b"hello"))
        page.wait_for_selector("text=browser.txt")
        assert (Path(tmp)/"repository/browser.txt").read_bytes()==b"hello"
        (Path(tmp)/"repository/tools/nested").mkdir()
        page.click('[data-dir="tools"]')
        page.click('[data-dir="tools/nested"]')
        page.wait_for_selector('.current [data-dir="tools/nested"]')
        assert page.locator("#repoTree").bounding_box()["width"]>150
        page.click('[data-dir="results"]')
        page.click('[data-dir="tools/nested"]')
        page.reload()
        page.click('[data-page=scripts]')
        page.wait_for_selector('.current [data-dir="tools/nested"]')
        page.click('[data-dir=""]')
        page.click('#scriptsTab')
        page.click('#filesTab')
        page.click('[data-page="images"]')
        page.click('[data-img="disk"]')
        page.click('button[data-cz]:text-is("还原")')
        assert page.locator('[name=diskPick]').count()==2
        assert not errors,errors
        browser.close()
    def submit(items):
        with s.db() as c:
            return imaging.handle(root,c,dict(targets=items,op='restoredisk',image='sample',confirm='RESTORE sample',parallel=1),url,lambda d:True,True)
    bad(lambda:submit([targets[0],dict(targets[1],boot='old')]))
    assert not s.query("SELECT * FROM jobs")
    result=submit(targets)
    def poll(i):
        return req('/agent/checkin',dict(device=targets[i]['device'],boot_id='boot'))['job']
    job=poll(0)
    assert job and not poll(1)
    plan=job['steps'][0]['clone']
    plan['uid']=disk['uid'];plan['serial']=disk['serial']
    assert select(info,plan)['name']=='sdb'
    bad(lambda:select(dict(info,disks=[disk,disk]),plan))
    bad(lambda:select(dict(info,disks=[dict(disk,unsafe=True)]),plan))
    req('/agent/result',dict(job=job['id'],device=targets[0]['device'],index=0,rc=0,output='mock'))
    assert poll(1)
    (root/'vault/sample/parts').write_text('corrupt')
    bad(lambda:imaging.process(root,dict(op='verify',image='sample')))
    server.shutdown()
    print('PASS files, browser, native directory fixture, SHA256, rollback, disk guards, batch scheduling')

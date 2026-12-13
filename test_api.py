import tempfile,subprocess,os,time,json,urllib.request,urllib.error,sys
from pathlib import Path
with tempfile.TemporaryDirectory() as folder:
    env={**os.environ,'PXE_DEMO':'1','PXE_DATA':folder,'PXE_WEB':folder,'PXE_PORT':'18888'}
    p=subprocess.Popen([sys.executable,str(Path(__file__).with_name('server.py'))],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    def req(path,data=None,agent=False,key=None):
        r=urllib.request.Request('http://127.0.0.1:18888'+path,None if data is None else json.dumps(data).encode(),{'Authorization':'Bearer '+(key or ('demo-agent' if agent else 'demo')),'Content-Type':'application/json'})
        with urllib.request.urlopen(r,timeout=3) as f:
            return json.load(f) if f.headers['Content-Type']=='application/json' else f.read().decode()
    try:
        for _ in range(50):
            try: req('/api/state');break
            except OSError: time.sleep(.1)
        try: req('/api/state',key='bad');assert False
        except urllib.error.HTTPError as e: assert e.code==401
        inv={'serial':'SN-001','uuid':'UUID1','boot_id':'boot-1','model':'Lab server','image':'v1','disks':{'blockdevices':[{'name':'sda','serial':'DISK001','type':'disk'}]}}
        d=req('/agent/checkin',{'inventory':inv},True)['device']
        assert req('/agent/checkin',{'inventory':inv},True)['device']==d
        assert req('/agent/checkin',{'device':d,'boot_id':'boot-1'},True)['device']==d
        assert req('/agent/checkin',{'device':d,'boot_id':'wrong'},True)['register']
        assert 'python3' in req('/api/package-config')['base']
        req('/api/script',{'name':'inventory','body':'lsblk','timeout':20})
        req('/api/script',{'name':'pci','body':'lspci','timeout':20})
        st=req('/api/state'); ids=[x['id'] for x in st['scripts']]
        req('/api/workflow',{'name':'inspect','steps':ids})
        wf=req('/api/state')['workflows'][0]['id']
        req('/api/dispatch',{'workflow':wf,'devices':[d]})
        job=req('/agent/checkin',{'inventory':inv},True)['job']
        assert [x['id'] for x in job['steps']]==ids
        for i in range(2): req('/agent/result',{'device':d,'job':job['id'],'index':i,'rc':0,'output':'ok'},True)
        assert req('/api/state')['jobs'][0]['status']=='success'
        path=Path(folder)/'live/x86_64/versions/v1';path.mkdir(parents=True)
        for f in ('vmlinuz','initrd.img','filesystem.squashfs'): (path/f).write_text('test')
        req('/api/import',{'arch':'amd64','version':'v1'})
        req('/api/activate',{'arch':'amd64','version':'v1'})
        (path/'packages.json').write_text(json.dumps({'verified':True,'installed':[{'name':'python3'}]}))
        assert req('/api/image-packages?arch=amd64&version=v1')['verified']
        assert '/versions/v1/filesystem.squashfs' in req('/boot/amd64')
        assert 'No active image' in req('/boot/arm64')
        def rejected(data):
            try: req('/api/delete-image',data);assert False
            except urllib.error.HTTPError as e: assert e.code==400
        delete={'arch':'amd64','version':'v1','confirm':'v1'}
        rejected(delete) # active version
        req('/api/deactivate',delete)
        rejected(delete) # still online
        inv['image']='v2';req('/agent/checkin',{'inventory':inv},True)
        rejected({**delete,'confirm':'wrong'})
        req('/api/delete-image',delete)
        assert not path.exists() and not req('/api/state')['images']
        assert 'No active image' in req('/boot/amd64')
        print('PASS: active and in-use image protection, confirmation, deletion, deactivation')
        print('PASS: authorization, registration, deduplication, script reuse, dispatch, ordered results, import, activation, architecture isolation')
        import sqlite3
        def deny(body):
            try: req('/api/remove',body);assert False
            except urllib.error.HTTPError as e: assert e.code==400
        deny(dict(table='scripts',id=ids[0],name=st['scripts'][0]['name']))
        inv['heartbeat_interval']=3
        req('/agent/checkin',{'inventory':inv},True)
        def presence():
            return req('/api/presence')[d]
        def age(seconds):
            with sqlite3.connect(Path(folder)/'db.sqlite') as c:
                c.execute('UPDATE devices SET seen=? WHERE id=?',(time.time()-seconds,d))
        assert presence()['status']=='在线'
        deny(dict(table='devices',id=d,seen=presence()['seen']))
        age(7)
        assert presence()['status']=='心跳延迟'
        age(11)
        assert presence()['status']=='离线'
        deletion=dict(table='devices',id=d,seen=presence()['seen'])
        req('/agent/checkin',{'inventory':inv},True)
        deny(deletion)
        queued=req('/api/dispatch',{'workflow':wf,'devices':[d]})['jobs'][0]
        age(11)
        deny(dict(table='devices',id=d,seen=presence()['seen']))
        req('/agent/checkin',{'inventory':inv},True)
        deny(dict(table='jobs',status='running',**queued))
        deny(dict(table='jobs',status='queued',**queued))
        req('/agent/result',dict(device=d,job=queued['id'],index=0,rc=9,output='fail'),True)
        age(300000)
        req('/api/remove',dict(table='devices',id=d,seen=presence()['seen']))
        assert not req('/api/state')['devices'] and len(req('/api/state')['jobs'])==2
        assert req('/agent/checkin',{'device':d,'boot_id':inv['boot_id']},True)['register']
        print('PASS: heartbeat transitions, reference guards, deletion races, offline cleanup')
    finally: p.terminate();p.wait()

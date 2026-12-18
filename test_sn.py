import os, tempfile, threading, json, sqlite3, http.client, importlib, subprocess

with tempfile.TemporaryDirectory() as root:
    os.environ.update(PXE_DEMO='1', PXE_DATA=root, PXE_WEB=root)
    with sqlite3.connect(root+'/db.sqlite') as c:
        c.executescript("""
        CREATE TABLE devices(id TEXT PRIMARY KEY,ip TEXT,serial TEXT,seen REAL,inventory TEXT);
        INSERT INTO devices VALUES('old','1','A',1,'{}'),('recent','2','A',2,'{}');
        CREATE TABLE jobs(id INTEGER PRIMARY KEY,device TEXT,name TEXT,steps TEXT,status TEXT,results TEXT,created REAL,updated REAL);
        INSERT INTO jobs(id,device,status) VALUES(1,'old','done'),(2,'recent','done');
        """)
    import server as s
    importlib.reload(s)
    assert s.query('select ip from devices') == [dict(ip='2')]
    assert [x['device'] for x in s.query('select device from jobs')] == [s.device_id('A')]*2
    script, = s.query("select body from scripts where name='stream_bench.sh'")
    subprocess.run(['bash','-c',script['body'],'--','--help'],check=True,stdout=subprocess.DEVNULL)
    srv=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    def post(ip,**body):
        h=http.client.HTTPConnection('127.0.0.1',srv.server_port,source_address=(ip,0))
        h.request('POST','/agent/checkin',json.dumps(body),{'Authorization':'Bearer demo-agent'})
        r=h.getresponse()
        return r.status,json.loads(r.read())
    def check(ip,sn):
        return post(ip,inventory=dict(serial=sn,boot_id='boot',agent_version='0.17.2'))[1]['device']
    first=check('127.0.0.1','A')
    assert post('127.0.0.2',device=first,boot_id='boot')[1]['register']
    assert first==check('127.0.0.2','A')==s.device_id('A')
    assert s.query('select ip from devices')==[dict(ip='127.0.0.2')]
    assert first!=check('127.0.0.2','B')
    assert post('127.0.0.1',inventory=dict(serial='unknown'))[0]>=400
    srv.shutdown()
    print('SN migration, IP changes, script seed OK')

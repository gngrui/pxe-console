#!/usr/bin/env python3
import os,json,sqlite3,time,threading,subprocess,secrets,hmac,re,ipaddress,pty,select,signal,hashlib,shutil
from pathlib import Path
from package_manifest import manifest,read_status
from validate_storcli import validate as validate_vendor
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit,parse_qs
BASE=Path(__file__).resolve().parent
DATA=Path(os.getenv('PXE_DATA','/var/lib/pxe-console')); DATA.mkdir(parents=True,exist_ok=True)
CONF=Path(os.getenv('PXE_CONF','/etc/pxe-console'))
WEB=Path(os.getenv('PXE_WEB','/var/www/html'))
URL=os.getenv('PXE_URL','http://192.168.254.10')
DEMO=os.getenv('PXE_DEMO')=='1'
ADMIN=(CONF/'admin.token').read_text().strip() if not DEMO else 'demo'
AGENT=json.loads((CONF/'agent.json').read_text())['token'] if not DEMO else 'demo-agent'
from contextlib import contextmanager
@contextmanager
def db():
    c=sqlite3.connect(DATA/'db.sqlite',timeout=30); c.row_factory=sqlite3.Row
    try:
        with c: yield c
    finally: c.close()
def query(sql,args=()):
    with db() as c: return [dict(r) for r in c.execute(sql,args)]
def write(sql,args=()):
    with db() as c: return c.execute(sql,args).lastrowid
with db() as c:
    c.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS images(id INTEGER PRIMARY KEY,arch TEXT,version TEXT,status TEXT,packages TEXT,created REAL,UNIQUE(arch,version));
    CREATE TABLE IF NOT EXISTS routes(arch TEXT PRIMARY KEY,version TEXT);
    CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,ip TEXT,serial TEXT,seen REAL,inventory TEXT);
    CREATE TABLE IF NOT EXISTS scripts(id INTEGER PRIMARY KEY,name TEXT,body TEXT,timeout INTEGER);
    CREATE TABLE IF NOT EXISTS workflows(id INTEGER PRIMARY KEY,name TEXT,steps TEXT);
    CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,device TEXT,name TEXT,steps TEXT,status TEXT,results TEXT,created REAL,updated REAL);
    """)
    c.execute("UPDATE images SET status='interrupted' WHERE status='building'")
    c.execute("UPDATE jobs SET status='interrupted' WHERE status='running'")
def slug(s):
    if not isinstance(s,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}',s): raise ValueError('版本格式非法')
    return s
def archdir(a):
    return {'amd64':'x86_64','arm64':'arm64'}[a]
def ready(a,v):
    p=WEB/'live'/archdir(a)/'versions'/v
    return all((p/f).is_file() for f in ['vmlinuz','initrd.img','filesystem.squashfs'])
def boot(a):
    v=query('SELECT version FROM routes WHERE arch=?',(a,))
    if not v: return '#!ipxe\necho No active image\nshell\n'
    path=f"{URL}/live/{archdir(a)}/versions/{v[0]['version']}"
    return f'#!ipxe\nkernel {path}/vmlinuz initrd=initrd.img boot=live components ip=dhcp fetch={path}/filesystem.squashfs\ninitrd {path}/initrd.img\nboot\n'
def build(id,a,v,p):
    try:
        f=DATA/f'build-{id}.packages'; f.write_text(p+'\n')
        with (DATA/f'build-{id}.log').open('w') as log:
            rc=subprocess.call([str(BASE/'build-image.sh'),a,v,str(f)],stdout=log,stderr=subprocess.STDOUT)
        write('UPDATE images SET status=? WHERE id=?',('ready' if rc==0 and ready(a,v) else 'failed',id))
    except Exception as e:
        (DATA/f'build-{id}.log').write_text(str(e));write("UPDATE images SET status='failed' WHERE id=?",(id,))
TERMS={}; LOCK=threading.Lock()
def offline_after(inv): return 12 if inv.get("heartbeat_interval")==3 else 24
def terminal(device):
    if DEMO: raise ValueError('演示模式不连接真实设备')
    d=query('SELECT * FROM devices WHERE id=?',(device,))[0]; ip=str(ipaddress.ip_address(d['ip']))
    if time.time()-d['seen']>offline_after(json.loads(d['inventory'])): raise ValueError('设备离线')
    inv=json.loads(d['inventory']); bootid=slug(inv['boot_id'])
    known=DATA/f'known-{device}-{bootid}'
    key=inv.get('ssh_host_key','').split()
    if len(key)<2 or key[0]!='ssh-ed25519' or not re.fullmatch(r'[A-Za-z0-9+/=]+',key[1]): raise ValueError('尚未收到有效 SSH 主机公钥，请等待采集')
    known.write_text(ip+' '+key[0]+' '+key[1]+'\n')
    fd,slave=pty.openpty()
    p=subprocess.Popen(['ssh','-tt','-o','HostKeyAlgorithms=ssh-ed25519','-o','BatchMode=yes','-o','ConnectTimeout=8','-o','StrictHostKeyChecking=yes','-o',f'UserKnownHostsFile={known}','-i',str(CONF/'ssh_key'),'root@'+ip],stdin=slave,stdout=slave,stderr=slave,start_new_session=True,env={**os.environ,'TERM':'dumb'})
    os.close(slave); os.set_blocking(fd,False); token=secrets.token_hex(16)
    with LOCK: TERMS[token]=[p,fd,time.time()]
    return token
def cleanup():
    while True:
        time.sleep(10)
        with LOCK:
            for k,(p,fd,t) in list(TERMS.items()):
                if time.time()-t>120 or p.poll() is not None and time.time()-t>15:
                    if p.poll() is None: p.terminate()
                    os.close(fd); del TERMS[k]
threading.Thread(target=cleanup,daemon=True).start()
class Handler(BaseHTTPRequestHandler):
    def send(self,obj,status=200,kind='application/json'):
        b=json.dumps(obj,ensure_ascii=False).encode() if kind=='application/json' else obj.encode() if isinstance(obj,str) else obj
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(b)
    def authorized(self,key): return hmac.compare_digest(self.headers.get('Authorization',''), 'Bearer '+key)
    def do_GET(self): self.handle_req(False)
    def do_POST(self): self.handle_req(True)
    def handle_req(self,post):
        path=urlsplit(self.path).path; q=parse_qs(urlsplit(self.path).query)
        try:
            if not post and path in ('/','/app.js','/style.css'):
                f=BASE/'static'/('index.html' if path=='/' else path[1:])
                return self.send(f.read_bytes(),kind={'/':'text/html; charset=utf-8','/app.js':'text/javascript','/style.css':'text/css'}[path])
            if not post and path.startswith('/boot/'):
                return self.send(boot(path.split('/')[-1]),kind='text/plain')
            if not self.authorized(AGENT if path.startswith('/agent/') else ADMIN): return self.send({'error':'未授权'},401)
            b={}
            if post:
                n=int(self.headers.get('Content-Length',0))
                if n>16*1024*1024: return self.send({'error':'请求过大'},413)
                b=json.loads(self.rfile.read(n) or b'{}')
            if path=='/api/state' and not post:
                return self.send({k:query('SELECT * FROM '+k+' ORDER BY '+('seen DESC' if k=='devices' else 'rowid DESC')) for k in ('images','routes','devices','scripts','workflows','jobs')})
            if path=='/api/package-config' and not post:
                local={}
                for a in ('amd64','arm64'):
                    local[a]=[]
                    for f in sorted((BASE/'packages'/a).glob('*.deb')):
                        try:
                            name,arch,version=[subprocess.check_output(['dpkg-deb','-f',str(f),k],text=True,timeout=8).strip() for k in ('Package','Architecture','Version')]
                            validate_vendor(f,a)
                            local[a].append({'name':name,'arch':arch,'version':version,'file':f.name,'valid':True})
                        except (OSError,ValueError,subprocess.SubprocessError): local[a].append({'file':f.name,'valid':False})
                return self.send({'base':(BASE/'base-packages.txt').read_text().split(),'local':local})
            if path=='/api/image-packages' and not post:
                a=q['arch'][0];v=slug(q['version'][0]);p=WEB/'live'/archdir(a)/'versions'/v
                row=query('SELECT * FROM images WHERE arch=? AND version=?',(a,v))[0]
                if (p/'packages.json').is_file(): return self.send(json.loads((p/'packages.json').read_text()))
                if not ready(a,v): raise ValueError('镜像尚未就绪')
                # Old/imported images: actual installed list, historic requested baseline unknown.
                result=manifest(read_status(p/'filesystem.squashfs'),'',
                    row['packages'] or '',[],a)
                result['legacy']=True
                return self.send(result)
            if path=='/api/build' and post:
                a=b['arch'];archdir(a);v=slug(b['version']);p=b.get('packages','')
                if any(not re.fullmatch(r'[a-z0-9][a-z0-9+.-]*(:[a-z0-9]+)?',x) for x in p.split()): raise ValueError('软件包名非法')
                if DEMO: raise ValueError('演示模式不构建镜像')
                with db() as c:
                    c.execute('BEGIN IMMEDIATE')
                    if c.execute("SELECT 1 FROM images WHERE status='building'").fetchone(): raise ValueError('已有构建进行中')
                    i=max([c.execute('SELECT COALESCE(MAX(id),0) FROM images').fetchone()[0]]+[int(f.stem.split('-')[1]) for f in DATA.glob('build-*.log') if f.stem.split('-')[1].isdigit()])+1
                    c.execute('INSERT INTO images(id,arch,version,status,packages,created) VALUES(?,?,?,?,?,?)',(i,a,v,'building',p,time.time()))
                threading.Thread(target=build,args=(i,a,v,'\n'.join(p.split())),daemon=True).start()
                return self.send({'id':i})
            if path=='/api/import' and post:
                a=b['arch'];v=slug(b['version'])
                if not ready(a,v): raise ValueError('版本目录缺少三个镜像文件')
                return self.send({'id':write('INSERT INTO images(arch,version,status,packages,created) VALUES(?,?,?,?,?)',(a,v,'ready','',time.time()))})
            if path=='/api/activate' and post:
                a=b['arch'];v=slug(b['version'])
                with db() as c:
                    c.execute('BEGIN IMMEDIATE')
                    if not ready(a,v): raise ValueError('镜像不完整')
                    if not c.execute("SELECT id FROM images WHERE arch=? AND version=? AND status='ready'",(a,v)).fetchone(): raise ValueError('版本未就绪')
                    c.execute('INSERT INTO routes VALUES(?,?) ON CONFLICT(arch) DO UPDATE SET version=excluded.version',(a,v))
                return self.send({'ok':True})
            if path=='/api/deactivate' and post:
                a=b['arch'];archdir(a);v=slug(b['version'])
                write('DELETE FROM routes WHERE arch=? AND version=?',(a,v))
                return self.send({'ok':True})
            if path=='/api/delete-image' and post:
                a=b['arch'];v=slug(b['version']);parent=WEB/'live'/archdir(a)/'versions';target=parent/v
                if b.get('confirm')!=v: raise ValueError('请确认版本号')
                staged=None
                try:
                    with db() as c:
                        c.execute('BEGIN IMMEDIATE')
                        row=c.execute('SELECT * FROM images WHERE arch=? AND version=?',(a,v)).fetchone()
                        if not row: raise ValueError('镜像不存在')
                        if row['status']=='building': raise ValueError('构建中不能删除')
                        if c.execute('SELECT 1 FROM routes WHERE arch=? AND version=?',(a,v)).fetchone(): raise ValueError('请先切换或停用当前下发版本')
                        for d in c.execute('SELECT inventory FROM devices WHERE seen>?',(time.time()-90,)):
                            inv=json.loads(d['inventory'])
                            da={'x86_64':'amd64','aarch64':'arm64'}.get(inv.get('arch'),inv.get('arch'))
                            if inv.get('image')==v and (not da or da==a): raise ValueError('仍有在线设备使用该镜像，请先迁移')
                        if target.is_symlink() or parent.resolve()!=parent.absolute(): raise ValueError('拒绝删除符号链接目录')
                        if target.exists():
                            if not target.is_dir(): raise ValueError('异常镜像路径')
                            staged=parent/('.deleted-'+secrets.token_hex(16))
                            target.rename(staged)
                        c.execute('DELETE FROM images WHERE id=?',(row['id'],))
                except Exception:
                    if staged and staged.exists(): staged.rename(target)
                    raise
                if staged:
                    try: shutil.rmtree(staged)
                    except OSError as e: return self.send({'ok':True,'warning':'记录已删除，但残留目录需管理员清理：'+str(staged)})
                return self.send({'ok':True})
            if path=='/api/log' and not post:
                f=DATA/f"build-{int(q['id'][0])}.log"
                with f.open('rb') as stream:
                    stream.seek(max(0,f.stat().st_size-100000));out=stream.read().decode(errors='replace')
                return self.send({'log':out})
            if path=='/api/script' and post:
                name=b['name'].strip();body=b['body'];timeout=int(b.get('timeout',60))
                if not name or not body or not 1<=timeout<=3600: raise ValueError('名称、脚本或超时无效')
                if b.get('id'): write('UPDATE scripts SET name=?,body=?,timeout=? WHERE id=?',(name,body,timeout,int(b['id'])))
                else: write('INSERT INTO scripts(name,body,timeout) VALUES(?,?,?)',(name,body,timeout))
                return self.send({'ok':True})
            if path=='/api/workflow' and post:
                steps=[int(x) for x in b['steps']]
                if not b['name'].strip() or not steps or any(not query('SELECT id FROM scripts WHERE id=?',(s,)) for s in steps): raise ValueError('功能名称或步骤无效')
                if b.get('id'): write('UPDATE workflows SET name=?,steps=? WHERE id=?',(b['name'],json.dumps(steps),int(b['id'])))
                else: write('INSERT INTO workflows(name,steps) VALUES(?,?)',(b['name'],json.dumps(steps)))
                return self.send({'ok':True})
            if path=='/api/dispatch' and post:
                w=query('SELECT * FROM workflows WHERE id=?',(int(b['workflow']),))[0]
                steps=[query('SELECT * FROM scripts WHERE id=?',(s,))[0] for s in json.loads(w['steps'])]
                ids=list(dict.fromkeys(b['devices']))
                with db() as c:
                    for d in ids:
                        if not c.execute('SELECT 1 FROM devices WHERE id=?',(d,)).fetchone(): raise ValueError('未知设备')
                        c.execute('INSERT INTO jobs(device,name,steps,status,results,created,updated) VALUES(?,?,?,?,?,?,?)',(d,w['name'],json.dumps(steps),'queued','[]',time.time(),time.time()))
                return self.send({'count':len(ids)})
            if path=='/agent/checkin' and post:
                inv=b.get('inventory');ip=str(ipaddress.ip_address(self.client_address[0]))
                if inv is None:
                    prior=query('SELECT inventory FROM devices WHERE id=? AND ip=?',(b.get('device'),ip))
                    if not prior: return self.send({'register':True})
                    inv=json.loads(prior[0]['inventory'])
                    if inv.get('boot_id')!=b.get('boot_id'): return self.send({'register':True})
                serial=str(inv.get('serial','')).strip()
                if serial.lower() in ('','none','unknown','default string','to be filled by o.e.m.','not specified'): serial='UUID:'+str(inv.get('uuid') or inv.get('boot_id'))
                d=hashlib.sha256((ip+'|'+serial).encode()).hexdigest()[:32]
                with db() as c:
                    c.execute('BEGIN IMMEDIATE')
                    old=c.execute('SELECT inventory FROM devices WHERE id=?',(d,)).fetchone()
                    if old and json.loads(old[0]).get('boot_id')!=inv.get('boot_id'):
                        c.execute("UPDATE jobs SET status='interrupted',updated=? WHERE device=? AND status='running'",(time.time(),d))
                    if b.get('inventory') is None:
                        c.execute('UPDATE devices SET seen=? WHERE id=?',(time.time(),d))
                    else:
                        c.execute('INSERT INTO devices VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET seen=excluded.seen,inventory=excluded.inventory',(d,ip,serial,time.time(),json.dumps(inv)))
                    c.execute("UPDATE jobs SET status='interrupted',updated=? WHERE device=? AND status='running' AND updated<?",(time.time(),d,time.time()-3800))
                    j=c.execute("SELECT * FROM jobs WHERE device=? AND status='queued' AND NOT EXISTS(SELECT 1 FROM jobs WHERE device=? AND status='running') ORDER BY id LIMIT 1",(d,d)).fetchone()
                    if b.get('busy'): j=None
                    if j: c.execute("UPDATE jobs SET status='running',updated=? WHERE id=?",(time.time(),j['id']))
                return self.send({'device':d,'job':{'id':j['id'],'steps':json.loads(j['steps'])} if j else None})
            if path=='/agent/result' and post:
                with db() as c:
                    c.execute('BEGIN IMMEDIATE')
                    j=c.execute("SELECT * FROM jobs WHERE id=? AND device=? AND status='running'",(int(b['job']),b['device'])).fetchone()
                    if not j: raise ValueError('任务状态无效')
                    if not c.execute('SELECT 1 FROM devices WHERE id=? AND ip=?',(b['device'],self.client_address[0])).fetchone(): raise ValueError('设备地址不匹配')
                    results=json.loads(j['results']);idx=int(b['index'])
                    if idx!=len(results): raise ValueError('步骤顺序错误')
                    rc=int(b['rc']);results.append({'index':idx,'rc':rc,'output':str(b['output'])[:60000]})
                    status='failed' if rc else 'success' if len(results)==len(json.loads(j['steps'])) else 'running'
                    c.execute('UPDATE jobs SET status=?,results=?,updated=? WHERE id=?',(status,json.dumps(results),time.time(),j['id']))
                return self.send({'ok':True})
            if path=='/api/terminal' and post: return self.send({'token':terminal(b['device'])})
            if path=='/api/terminal/io' and post:
                with LOCK:
                    p,fd,_=TERMS[b['token']];TERMS[b['token']][2]=time.time()
                    if b.get('close'):
                        p.terminate();os.close(fd);del TERMS[b['token']];return self.send({'closed':True})
                    if b.get('input'): os.write(fd,b['input'].encode()[:8192])
                    out=b''
                    try:
                        while len(out)<65536 and select.select([fd],[],[],0)[0]: 
                            chunk=os.read(fd,8192)
                            if not chunk: break
                            out+=chunk
                    except OSError: pass
                    return self.send({'output':out.decode(errors='replace'),'closed':p.poll() is not None})
            self.send({'error':'未找到'},404)
        except (ValueError,KeyError,IndexError,sqlite3.IntegrityError,FileNotFoundError) as e: self.send({'error':str(e)},400)
        except Exception as e: self.log_error('%s',e);self.send({'error':'服务内部错误'},500)
if __name__=='__main__':
    ThreadingHTTPServer((os.getenv('PXE_BIND','127.0.0.1'),int(os.getenv('PXE_PORT','8088'))),Handler).serve_forever()

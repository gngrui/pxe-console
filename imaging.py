"""Native Clonezilla directory catalogue and deployment planner."""
import json, os, re, shutil, threading, time, uuid
from pathlib import Path
from urllib.parse import urlsplit
from agent.fleet_disk import files,select

worker=threading.Lock()
task={"status":"空闲"}
def slug(n):
    if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}',n): raise ValueError('镜像名仅支持英文、数字、点、下划线和短横线')
    return n

def native(p):
    disk=p/'disk'
    if p.is_symlink() or disk.is_symlink() or not disk.is_file() or disk.stat().st_size>128: raise ValueError("无效 disk 文件")
    dev=slug(disk.read_text().strip())
    part=p/(dev+'-pt.parted')
    if part.is_symlink() or not part.is_file() or part.stat().st_size>2**20: raise ValueError("缺少单盘 parted 记录")
    text=part.read_text(errors="replace")
    count=re.search(r'Disk /dev/[^:]+:\s*(\d+)s',text)
    sector=re.search(r'logical/physical\):\s*(\d+)B',text)
    if not (count and sector and (p/'parts').is_file() and any(p.glob('*.aa'))):
        raise ValueError("仅支持含扇区数、parts 与分卷的单盘原生目录")
    sec=int(sector[1])
    if sec not in (512,4096) or not int(count[1]): raise ValueError("扇区参数异常")
    return {'size':int(count[1])*sec,'log-sec':sec,'disk':dev}

def read(root,n):
    return json.loads((root/'records'/(slug(n)+'.json')).read_text())

def process(root,b):
    n=slug(b['image'])
    vault=root/'vault'/n
    source=root/'incoming'/n
    op=b['op']
    tmp=root/('.stage-'+uuid.uuid4().hex)
    if op=='import':
        if vault.exists(): raise ValueError('同名镜像已存在')
        meta=native(source)
        auto=root/'records'/(n+'.source')
        if auto.exists():
            src=json.loads(auto.read_text())
            if any(src[k]!=meta[k] for k in ('size','log-sec')): raise ValueError("源盘记录不符")
            meta.update(src)
        else:
            if b['arch'] not in ('x86_64','aarch64') or type(b['efi'])!=bool: raise ValueError("指定启动方式与架构")
            meta.update(arch=b['arch'],efi=b['efi'],model='外部导入')
        total=0
        for f in source.rglob('*'):
            if f.is_symlink() or not(f.is_file() or f.is_dir()): raise ValueError('不允许链接或特殊文件')
            if f.is_file(): total+=f.stat().st_size
        if total+2**30>shutil.disk_usage(root).free: raise ValueError('导入暂存空间不足')
        try:
            shutil.copytree(source,tmp,symlinks=True)
            hashes=files(tmp)
            if hashes!=files(source) or native(tmp)!=native(source): raise ValueError('导入过程中数据变化')
            meta.update(hashes=hashes,bytes=total,created=time.time())
            for f in tmp.rglob('*'): f.chmod(0o755 if f.is_dir() else 0o644)
            tmp.chmod(0o755)
            tmp.rename(vault)
            (root/'records'/(n+'.json')).write_text(json.dumps(meta))
        finally:
            if tmp.exists(): shutil.rmtree(tmp)
    elif op=='verify':
        if files(vault)!=read(root,n)['hashes']: raise ValueError('SHA256 不符')
    elif op=='export':
        if files(vault)!=read(root,n)['hashes']: raise ValueError('校验失败')
        shutil.copytree(vault,root/'export'/n)
    else: raise ValueError('未知操作')

def start(root,b):
    if not worker.acquire(False): raise ValueError('已有镜像文件任务')
    def run():
        try:
            process(root,b)
            task['status']='成功'
        except Exception as e: task['status']='失败 · '+str(e)
        finally: worker.release()
    task.update(status='运行中',name=b['image'],op=b['op'])
    threading.Thread(target=run,daemon=True).start()
    return dict(ok=True)

def handle(root,c,b,server,online,authorized):
    for sub in ('incoming','vault','records','export'): (root/sub).mkdir(parents=True,exist_ok=True)
    op=b.get('op','list')
    if op=='list':
        images=[]
        for f in sorted((root/'records').glob('*.json')):
            meta=read(root,f.stem)
            meta.pop('hashes')
            images.append(dict(image=f.stem,**meta))
        return dict(images=images,task=task.copy(),free=shutil.disk_usage(root).free,
            incoming=[p.name for p in (root/'incoming').iterdir() if p.is_dir() and not p.is_symlink() and not (root/'vault'/p.name).exists()],
            devices=[dict(id=d['id'],ip=d['ip'],serial=d["serial"],boot=i.get("boot_id"),model=i.get("model"),clone=i['clone'])
                for d in c.execute("SELECT * FROM devices") if online(d) and (i:=json.loads(d['inventory'])).get('clone')])
    if not authorized: raise ValueError('请通过受信管理地址访问')
    n=slug(b['image'])
    c.execute("BEGIN IMMEDIATE")
    if op in ('import','verify','export'):
        if c.execute("SELECT 1 FROM jobs WHERE name=? AND status IN ('queued','running')",('savedisk '+n,)).fetchone(): raise ValueError('正在抓取')
        if op=='import' and (root/'records'/(n+'.source')).exists():
            last=c.execute("SELECT status FROM jobs WHERE name=? ORDER BY id DESC LIMIT 1",('savedisk '+n,)).fetchone()
            if not last or last[0]!='success': raise ValueError('抓取未成功，不允许入库')
        return start(root,b)
    if op not in ('savedisk','restoredisk'): raise ValueError('未知操作')
    save=op=='savedisk'
    targets=b['targets']
    if not 1<=len(targets)<=(1 if save else 32) or len({i['device'] for i in targets})!=len(targets):
        raise ValueError("抓取限单台，还原最多 32 台，每台只允许一块盘")
    if len(set(i['uid'] for i in targets))!=len(targets):
        raise ValueError("批次内磁盘身份重复，请核实共享存储")
    if save and c.execute("SELECT 1 FROM jobs WHERE name LIKE 'savedisk %' AND status IN ('queued','running')").fetchone():
        raise ValueError("已有抓取任务")
    batch=uuid.uuid4().hex
    parallel=int(b.get("parallel",1))
    if not 1<=parallel<=4: raise ValueError("并发数量无效")
    if save and any((root/sub/(n+suffix)).exists() for sub,suffix in [('vault',''),('incoming',''),('records','.source')]):
        raise ValueError('名称已占用')
    if not save:
        meta=read(root,n)
        if b.get('confirm')!='RESTORE '+n: raise ValueError("还原确认不符")
    ids=[]
    for item in b['targets']:
        dev=item['device']
        row=c.execute('SELECT * FROM devices WHERE id=?',(dev,)).fetchone()
        if not row or not online(row): raise ValueError('设备不在线')
        if c.execute("SELECT 1 FROM jobs WHERE device=? AND status IN ('queued','running')",(dev,)).fetchone(): raise ValueError("设备忙")
        inv=json.loads(row['inventory'])
        if not inv.get("boot_id") or inv["boot_id"]!=item["boot"]: raise ValueError("设备已重启，请刷新")
        info=inv['clone']
        disk=next((d for d in info['disks'] if d['uid']==item['uid']),None)
        if not disk: raise ValueError('磁盘身份变化')
        plan={k:disk.get(k) for k in ('uid','size','log-sec','model','serial','wwn')}
        plan.update(arch=info['arch'],efi=info['efi'])
        select(info,plan)
        if save:
            if shutil.disk_usage(root).free<2*disk['size']+2**30: raise ValueError('抓取和导入预留空间不足')
            (root/'records'/(n+'.source')).write_text(json.dumps(dict(plan,host=row['serial'],machine=inv.get('model'))))
        else:
            if disk['size']<meta['size'] or any(plan[k]!=meta[k] for k in ('arch','efi','log-sec')):
                raise ValueError("容量、扇区、架构或启动模式不兼容")
            plan['hashes']=meta['hashes']
        plan.update(batch=batch,parallel=parallel,op=op,boot=inv['boot_id'],image=n,expires=time.time()+86400,
                    source=urlsplit(server).hostname+':'+str(root/('incoming' if save else 'vault')))
        jid=c.execute("UPDATE job_counter SET last=last+1 RETURNING last").fetchone()[0]
        now=time.time()
        c.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)",(jid,dev,op+' '+n,json.dumps([dict(name=op,clone=plan,body='exit 125',timeout=86400)]),'queued','[]',now,now))
        ids.append(jid)
    return dict(jobs=ids)

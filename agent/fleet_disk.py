"""Single-disk Clonezilla adapter. Invoked only in a private mount namespace."""
import base64, fcntl, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

def identity(d):
    for field in ('wwn','serial'):
        v=str(d.get(field) or '').strip()
        if v.lower() not in ('','unknown','none','n/a','not specified','default string') and v.lower().removeprefix('0x').strip('0- '):
            return field+':'+v
    return ''

def busy(d):
    return bool(any(d['mountpoints'] or []) or list((Path('/sys/class/block')/d['name']/'holders').iterdir())
                or any(busy(c) for c in d.get('children',[])))

def scan():
    data=json.loads(subprocess.check_output(['lsblk','-Jb','-o','NAME,TYPE,MODEL,SERIAL,WWN,SIZE,LOG-SEC,RO,RM,MOUNTPOINTS,FSTYPE,PKNAME'],timeout=15))
    disks=[]
    for d in data['blockdevices']:
        if d['type']!='disk' or not re.fullmatch(r'(?:sd|vd|xvd)[a-z]+|nvme\d+n\d+',d['name']): continue
        d['uid']=identity(d)
        d['unsafe']=bool(d['ro'] or d['rm'] or busy(d) or not d['uid'] or any(c['type']!='part' for c in d.get('children',[])))
        disks.append(d)
    return dict(disks=disks,efi=Path('/sys/firmware/efi').exists(),arch=os.uname().machine,
                ready=all(shutil.which(x) for x in ('ocs-sr','mount.nfs','unshare')))

def select(info,plan):
    match=[d for d in info['disks'] if d['uid']==plan['uid']]
    if len(match)!=1 or not plan['uid'] or match[0]['unsafe']: raise ValueError('磁盘被占用、只读或身份不唯一')
    d=match[0]
    for k in ('size','log-sec','model','serial','wwn'):
        if plan.get(k)!=d.get(k): raise ValueError('磁盘属性变化 '+k)
    if not info['ready'] or info['arch']!=plan['arch'] or info['efi']!=plan['efi']: raise ValueError('克隆工具或启动环境不符')
    return d

def files(path):
    result={}
    for f in sorted(path.rglob('*')):
        if f.is_symlink() or not (f.is_dir() or f.is_file()): raise ValueError('镜像包含特殊文件')
        if f.is_file():
            with f.open('rb') as stream:
                result[str(f.relative_to(path))]=hashlib.file_digest(stream,'sha256').hexdigest()
    return result

def execute(plan):
    def check():
        if time.time()>plan['expires'] or Path('/proc/sys/kernel/random/boot_id').read_text().strip()!=plan['boot']:
            raise ValueError('已重启或任务过期')
        if 'boot=live' not in Path('/proc/cmdline').read_text().split(): raise ValueError('只允许在 Live OS 上执行')
        return select(scan(),plan)
    lock=open('/run/fleet-clone.lock','w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    check()
    saving=plan['op']=='savedisk'
    if not saving and plan['op']!='restoredisk': raise ValueError('未知任务')
    root=Path('/home/partimag')
    root.mkdir(parents=True,exist_ok=True)
    if root.is_mount(): raise ValueError('镜像挂载点被占用')
    opts='vers=4,hard,nosuid,nodev,noexec,'+('rw' if saving else 'ro')
    subprocess.run(['mount','-t','nfs','-o',opts,plan['source'],str(root)],check=True,timeout=60)
    try:
        image=root/plan['image']
        if saving:
            if image.exists() or shutil.disk_usage(root).free<plan['size']+2**30: raise ValueError('空间不足或同名镜像')
        else:
            print('校验 SHA256',flush=True)
            if image.is_symlink() or not plan['hashes'] or files(image)!=plan['hashes']: raise ValueError('镜像校验失败')
        subprocess.run(['udevadm','settle','--timeout=20'],check=True)
        target=check()
        cmd=['ocs-sr','-batch','-p','true']+(['-q2','-z1p','-i','4096'] if saving else ['-k0'])
        print(plan['op'],target['uid'],target['name'],flush=True)
        subprocess.run(cmd+[plan['op'],plan['image'],target['name']],check=True,stdin=subprocess.DEVNULL)
        if saving and not (image/'disk').is_file(): raise ValueError('缺少磁盘清单')
    finally:
        subprocess.run(['umount',str(root)],check=True)
if __name__=='__main__':
    execute(json.loads(sys.stdin.buffer.read()))

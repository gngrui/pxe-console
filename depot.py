"""Filesystem-backed library. No user-supplied path may traverse symlinks."""
import tempfile
from agent.archive_ops import pack, unpack, publish_dir
import hashlib, os, shutil, threading, uuid
from pathlib import Path
from urllib.parse import quote
lock = threading.RLock()

def child(root,name):
    p=root
    for part in Path(name).parts:
        if part in ('/','//','..') or part.startswith('.') or '\\' in part or not part.isprintable():
            raise ValueError("路径无效")
        p=p/part
        if p.is_symlink(): raise ValueError("不支持软链接")
    if not p.is_relative_to(root): raise ValueError("超出文件库")
    return p

def digest(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def move_entry(root, src, target):
    """Move into an existing directory, or rename to an unused path."""
    if not target:
        raise ValueError("请输入目标目录或新路径")
    if target == ".." or target.startswith("../"):
        if src.parent == root:
            raise ValueError("已在文件库根目录")
        dest = child(src.parent.parent, target[3:])
    else:
        dest = child(root, target.lstrip("/"))
    if dest.is_dir() and dest != src.parent:
        dest = child(dest, src.name)
    elif dest == src.parent and src.name != src.parent.name:
        raise ValueError("已经位于此目录")
    if dest == src.parent and src.is_dir() and src.name == dest.name and dest != root:
        # tools/foo/foo -> tools/foo. Check all collisions before moving any item.
        items = list(src.iterdir())
        for item in items:
            if os.path.lexists(dest/item.name):
                raise ValueError("同名冲突，未移动任何内容："+item.name)
        moved = []
        try:
            for item in items:
                publish_dir(item, dest/item.name)
                moved.append(item)
            src.rmdir()
        except OSError:
            for item in reversed(moved):
                publish_dir(dest/item.name, item)
            raise
        return
    if dest == src or dest.is_relative_to(src):
        raise ValueError("不能移动到自身或其子目录")
    if os.path.lexists(dest):
        raise ValueError("目标同名文件或目录已存在："+dest.name)
    publish_dir(src,dest)


def serve(h,data,q,post,agent):
    root=data/"repository"
    if root.is_symlink(): raise ValueError("文件库根目录不可为链接")
    root.mkdir(exist_ok=True)
    for sub in ("tools","scripts","configs","results","drivers","firmware"):
        (root/sub).mkdir(exist_ok=True)
    arg=lambda key:q.get(key,[""])[0]
    op,name=arg("op"),arg("path")
    p=child(root,name)
    if agent and op not in ("get","put","tree"): raise ValueError("无效操作")
    if op=="list":
        return h.send([dict(name=f.name,folder=f.is_dir(),size=f.stat().st_size,mtime=f.stat().st_mtime)
            for f in sorted(p.iterdir(),key=lambda x:(not x.is_dir(),x.name.lower()))
            if not f.name.startswith(".") and not f.is_symlink() and (f.is_file() or f.is_dir())])
    if p==root: raise ValueError("请选择文件")
    if op=="tree" and agent and not post and p.is_dir():
        with tempfile.TemporaryFile(dir=data) as archive:
            pack(p,archive,"tar.gz",contents=True)
            archive.seek(0)
            checksum=hashlib.file_digest(archive,"sha256").hexdigest()
            archive.seek(0)
            h.send_response(200)
            h.send_header("Content-Length",str(os.fstat(archive.fileno()).st_size))
            h.send_header("X-SHA256",checksum)
            h.end_headers()
            return shutil.copyfileobj(archive,h.wfile,1024**2)
    if op=="get" and p.is_file():
        with p.open("rb") as f:
            h.send_response(200)
            h.send_header("Content-Length",str(os.fstat(f.fileno()).st_size))
            h.send_header("Content-Type","application/octet-stream")
            h.send_header("Content-Disposition","attachment; filename*=UTF-8''"+quote(p.name))
            h.send_header("Cache-Control","no-store")
            if agent:
                h.send_header("X-SHA256",hashlib.file_digest(f,"sha256").hexdigest())
                f.seek(0)
            h.end_headers()
            return shutil.copyfileobj(f,h.wfile,1024*1024)
    if not post and op!="offset": raise ValueError("文件不存在")
    if op in ("offset","chunk") and (post or op=="offset"):
        return chunk(h,data,p,op,arg)
    if op=="put":
        if agent:
            if not p.is_relative_to(root/"results") or p.parent==root: raise ValueError("仅允许回收至 results")
            p.parent.mkdir(parents=True,exist_ok=True)
        n=int(h.headers.get("Content-Length",-1))
        if n<0 or n+512*1024**2>shutil.disk_usage(root).free: raise ValueError("空间不足或长度无效")
        tmp=p.with_name("."+uuid.uuid4().hex)
        try:
            sha=hashlib.sha256()
            with tmp.open("xb") as f:
                while n:
                    buf=h.rfile.read(min(n,1024**2))
                    if not buf: raise ValueError("上传中断")
                    f.write(buf);sha.update(buf);n-=len(buf)
            if agent and sha.hexdigest()!=h.headers.get("X-SHA256"): raise ValueError("校验失败")
            os.link(tmp,p)
            return h.send(dict(sha256=sha.hexdigest()))
        except FileExistsError: raise ValueError("同名文件已存在")
        finally: tmp.unlink(missing_ok=True)
    with lock:
        if op in ("pack","unpack"):
            dest=child(root,arg("to"))
            if dest.parent!=p.parent or dest.exists():
                raise ValueError("请选择当前目录下未使用的名称")
            if op=="unpack":
                if not p.is_file(): raise ValueError("请选择压缩包")
                unpack(p,dest)
            else:
                tmp=p.with_name("."+uuid.uuid4().hex)
                try:
                    with tmp.open("xb") as out:
                        pack(p,out,"tar.gz" if dest.name.lower().endswith(".tar.gz") else dest.suffix.lower()[1:])
                    os.link(tmp,dest)
                finally:
                    tmp.unlink(missing_ok=True)
        elif op=="mkdir": p.mkdir()
        elif op=="delete":
            if p.is_dir(): p.rmdir()
            else: p.unlink()
        elif op=="move":
            move_entry(root,p,arg("to"))
        else: raise ValueError("无效操作")
    return h.send(dict(ok=True))

def transfer(b,root):
    import shlex
    mode=b["mode"]
    local=b["local"]
    remote=b["remote"]
    if mode not in ("get","put","tree") or not local.startswith("/") or not local.isprintable():
        raise ValueError("无效文件传输")
    if mode=="tree":
        repo=root/"repository"
        src=child(repo,remote)
        if repo.is_symlink() or src==repo or not src.is_dir() or ".." in Path(local).parts or not Path(local).name:
            raise ValueError("请选择有效的源目录和 Client 目标目录")
    if mode=="get" and not child(root/"repository",remote).is_file(): raise ValueError("文件不存在")
    cmd="python3 - "+shlex.join([mode,remote,local])+" <<'PY_FLEET'\n"
    if mode=="tree": cmd+=(Path(__file__).parent/"agent/archive_ops.py").read_text()+"\n"
    cmd+=(Path(__file__).parent/"agent/transfer.py").read_text()+"\nPY_FLEET\n"
    return dict(name=("发送 "+remote if mode!="put" else "回收 "+local),body=cmd,timeout=3600)

def chunk(h,data,p,op,arg):
    # Staging outside the visible tree. A fresh random id distinguishes browser sessions.
    import re
    key=arg('id')
    if not re.fullmatch('[0-9a-f]{32}',key): raise ValueError("上传标识无效")
    tmp=data/'upload-staging'
    tmp.mkdir(mode=0o700,exist_ok=True)
    part=tmp/key
    if p.exists(): raise ValueError("目标已存在")
    length=int(h.headers.get('Content-Length',0))
    offset=int(arg('offset') or 0)
    total=int(arg('total'))
    if total<0 or offset<0 or length<0 or length>8*1024**2: raise ValueError("分块参数异常")
    if op=="offset":
        return h.send(dict(offset=part.stat().st_size if part.exists() else 0))
    if offset+length>total or total-offset+512*1024**2>shutil.disk_usage(tmp).free:
        raise ValueError("长度错误或空间不足")
    buf=h.rfile.read(length)
    if len(buf)!=length: raise ValueError("分块未完成")
    with lock:
        with part.open('ab') as f:
            if f.tell()!=offset: raise ValueError("进度不一致，请重试")
            f.write(buf)
        if offset+length==total:
            os.link(part,p)
            part.unlink()
    return h.send(dict(offset=offset+length))

def seed(data,conf=None):
    """Seed once without overwriting locally maintained files."""
    marker=data/'.library-017'
    if marker.exists(): return
    root=data/'repository'
    agent=Path(__file__).parent/'agent'
    folder=root/'tools'/'STREAM'
    for p in (root,root/'tools',folder,root/'tools'/'BIOS'):
        if p.is_symlink(): raise ValueError("请使用真实文件库目录")
        p.mkdir(exist_ok=True)
    src=(agent/'stream.c').read_text()
    script=(agent/'stream.sh').read_text().replace('src=/usr/share/pxe-stream/stream.c',
        """src="$tmp/stream.c"
cat >"$src" <<'FLEET_STREAM'
"""+src+"\nFLEET_STREAM")
    for name,text in [('stream.sh',script),('stream.c',src)]:
        if not (folder/name).exists():
            with (folder/name).open('x') as f: f.write(text)
    if conf is not None:
        old=conf/"SCELNX_64"
        dest=root/"tools/BIOS/SCELNX_64"
        if old.is_file() and not old.is_symlink() and not dest.exists() and not dest.is_symlink():
            with old.open("rb") as src,dest.open("xb") as out: shutil.copyfileobj(src,out)
    marker.touch()

def bios_step(data,path,inv):
    from agent import profiles as hw_profiles
    col = hw_profiles.require_supported_inventory(inv, "带内 BIOS 抓取")
    f=child(data/"repository",path)
    if not path.startswith("tools/BIOS/") or not f.name.upper().startswith(("SCELNX","AMISCE")) or not f.is_file():
        raise ValueError("请在 tools/BIOS 选择 SCELNX 单文件程序")
    if not 64<=f.stat().st_size<=64*1024**2: raise ValueError("工具大小无效")
    with f.open("rb") as stream:
        head=stream.read(64)
        cpu={62:"x86_64",183:"aarch64"}.get(int.from_bytes(head[18:20],"little"))
        if head[:7]!=b"\x7fELF\x02\x01\x01" or not cpu or cpu!=inv.get("arch"):
            raise ValueError("无法确认工具架构或与 Client 不匹配")
        stream.seek(0)
        sha=hashlib.file_digest(stream,"sha256").hexdigest()
    if inv.get("agent_version") not in ("0.17.2","0.19.0","0.19.6") or not inv.get("boot_id"):
        raise ValueError("需要 v0.17.2、v0.19.0 或 v0.19.6 Agent")
    return dict(name=f"带内 BIOS 采集 ({col.display_name})",body="exit 125",timeout=120,
                bios=dict(path=path,cpu=cpu,sha256=sha,boot=inv["boot_id"],profile_id=col.profile_id))

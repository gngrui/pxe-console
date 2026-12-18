#!/usr/bin/python3
import hashlib,json,os,ssl,sys,tempfile,urllib.parse as url,urllib.request as http,uuid
from pathlib import Path
class Direct(http.HTTPRedirectHandler):
    def redirect_request(self,*args): return None
def transfer(mode,remote,local):
    cfg=json.loads(Path("/etc/pxe-agent.json").read_text())
    host=url.urlsplit(cfg["url"]).hostname
    api="https://"+host+":8088/agent/files?"
    opener=http.build_opener(http.ProxyHandler({}),Direct(),http.HTTPSHandler(context=ssl.create_default_context(cafile="/etc/pxe-fleet.crt")))
    headers={"Authorization":"Bearer "+cfg["token"]}
    p=Path(local)
    if not p.is_absolute(): raise ValueError("请使用绝对路径")
    if mode=="put":
        if not p.is_file(): raise ValueError("请选择普通文件")
        sn=Path("/sys/class/dmi/id/product_serial")
        import re
        serial=re.sub("[^a-zA-Z0-9_-]","_",sn.read_text().strip()) if sn.exists() else "client"
        remote="results/"+(serial or "client")+"/"+uuid.uuid4().hex[:12]+"/"+p.name
        with p.open("rb") as f:
            headers.update({"Content-Length":str(os.fstat(f.fileno()).st_size),"X-SHA256":hashlib.file_digest(f,"sha256").hexdigest()})
            f.seek(0)
            req=http.Request(api+url.urlencode(dict(op=mode,path=remote)),f,headers)
            with opener.open(req,timeout=300) as r: print(remote,json.load(r))
    elif mode in ("get","tree"):
        if p.exists() or p.is_symlink(): raise ValueError("目标已存在 "+str(p))
        p.parent.mkdir(parents=True,exist_ok=True)
        req=http.Request(api+url.urlencode(dict(op=mode,path=remote)),headers=headers)
        with opener.open(req,timeout=300) as r,tempfile.NamedTemporaryFile(dir=p.parent) as f:
            sha=hashlib.sha256()
            while buf:=r.read(1024**2):
                sha.update(buf);f.write(buf)
            f.flush()
            if sha.hexdigest()!=r.headers["X-SHA256"]: raise ValueError("SHA256 mismatch")
            if mode=="tree":
                unpack(f.name,p)
            else:
                os.link(f.name,p)
            print(p,sha.hexdigest())
    else: raise ValueError(mode)
if __name__=="__main__": transfer(*sys.argv[1:])

#!/usr/bin/env python3
import json,sys,subprocess
from pathlib import Path
def installed(status):
    result=[]
    for block in status.split('\n\n'):
        d=dict(line.split(': ',1) for line in block.splitlines() if ': ' in line and not line.startswith((' ','\t')))
        if d.get('Status')=='install ok installed' and 'Package' in d:
            result.append({'name':d['Package'],'version':d.get('Version',''),'arch':d.get('Architecture','')})
    return sorted(result,key=lambda x:(x['name'],x['arch']))
def manifest(status,base,extra,local,arch,strict=False):
    packages=installed(status); wanted={p.split(':')[0]:'基础工具' for p in base.split()}
    wanted.update({p.split(':')[0]:'额外软件包' for p in extra.split() if p.split(':')[0] not in wanted})
    wanted.update({p:'本地 DEB' for p in local})
    rows=[{**p,'source':wanted[p['name']]} for p in packages if p['name'] in wanted]
    missing=sorted(set(wanted)-{p['name'] for p in rows})
    if strict and missing: raise ValueError('最终镜像缺少软件包: '+', '.join(missing))
    return {'arch':arch,'verified':True,'requested':rows,'missing':missing,'installed':packages,'local_packages':local}
def read_status(image):
    return subprocess.check_output(['unsquashfs','-cat',str(image),'var/lib/dpkg/status'],text=True,timeout=90)
if __name__=='__main__':
    image,base,extra,local,arch=sys.argv[1:]
    print(json.dumps(manifest(read_status(image),Path(base).read_text(),Path(extra).read_text(),Path(local).read_text().split(),arch,True),ensure_ascii=False,indent=2))

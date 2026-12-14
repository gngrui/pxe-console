#!/usr/bin/env python3
import json, os, subprocess, socket, time, urllib.request, traceback, re, tempfile, threading
from pathlib import Path

CFG=json.loads(Path('/etc/pxe-agent.json').read_text())
def run(args, timeout=20):
    try:
        p=subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', timeout=timeout)
        return {'rc':p.returncode,'text':p.stdout[-500000:]}
    except Exception as e: return {'rc':-1,'text':str(e)}
def read(path):
    try: return Path(path).read_text().strip()
    except OSError: return ''
def parsed(args):
    r=run(args)
    try: return json.loads(r['text'])
    except ValueError: return r
def collect():
    dmi='/sys/class/dmi/id/'
    net=[]
    for p in Path('/sys/class/net').glob('*'):
        if p.name=='lo': continue
        net.append({'name':p.name,'mac':read(p/'address'),'state':read(p/'operstate'),'speed':read(p/'speed'),'driver_firmware':run(['ethtool','-i',p.name])})
    disks=parsed(['lsblk','-J','-b','-d','-o','NAME,PATH,SIZE,TYPE,MODEL,SERIAL,REV,TRAN,WWN,HCTL,ROTA'])
    smart={}
    for d in disks.get('blockdevices',[]):
        if d.get('type')=='disk' and d.get('path'):
            smart[d['path']]=parsed(['smartctl','-x','-j',d['path']])
    raid={}
    seen_tools=set()
    for tool in ['storcli64','storcli','storcli2','perccli64','perccli','ssacli','arcconf']:
        import shutil
        if not shutil.which(tool): continue
        resolved=os.path.realpath(shutil.which(tool))
        if resolved in seen_tools: continue
        seen_tools.add(resolved)
        if tool=='ssacli': args=[tool,'ctrl','all','show','config','detail']
        elif tool=='arcconf': args=[tool,'GETCONFIG','1','AL']
        else: args=[tool,'/call','show','all','J']
        raid[tool]=run(args,90)
        if tool in ('storcli64','storcli','storcli2','perccli64','perccli'):
            raid[tool+'_physical']=run([tool,'/call/eall/sall','show','all','J'],90)
            raid[tool+'_virtual']=run([tool,'/call/vall','show','all','J'],90)
    bios={}
    for p in Path('/sys/class/firmware-attributes').glob('*/attributes/*'):
        if (p/'current_value').exists(): bios[str(p)]=read(p/'current_value')
    return {'serial':read(dmi+'product_serial'),'uuid':read(dmi+'product_uuid'),'board_serial':read(dmi+'board_serial'),'hostname':socket.gethostname(),'image':read('/etc/pxe-image-version'),'arch':os.uname().machine,'model':read(dmi+'product_name'),'vendor':read(dmi+'sys_vendor'),'bios_version':read(dmi+'bios_version'),'bios_params':bios,'boot_id':read('/proc/sys/kernel/random/boot_id'),'ssh_host_key':read('/etc/ssh/ssh_host_ed25519_key.pub'),'cpu':run(['lscpu']),'memory':run(['dmidecode','-t','17']),'dmi':run(['dmidecode','-t','0','-t','1','-t','2']),'pci':run(['lspci','-nnk']),'network':net,'addresses':parsed(['ip','-j','address']),'disks':disks,'smart':smart,'nvme':parsed(['nvme','list','-o','json']),'raid':raid,'bmc':run(['ipmitool','mc','info'])}
def post(path,data):
    req=urllib.request.Request(CFG['url'].rstrip('/')+path,json.dumps(data).encode(),{'Content-Type':'application/json','Authorization':'Bearer '+CFG['token']})
    with urllib.request.urlopen(req,timeout=5) as r: return json.load(r)
def main():
    dmi='/sys/class/dmi/id/'
    inventory={'serial':read(dmi+'product_serial'),'uuid':read(dmi+'product_uuid'),'boot_id':read('/proc/sys/kernel/random/boot_id'),'hostname':socket.gethostname(),'arch':os.uname().machine,'image':read('/etc/pxe-image-version'),'model':read(dmi+'product_name'),'heartbeat_interval':3}
    sent=None; worker=None; device=None
    def scan():
        nonlocal inventory
        while True:
            try: inventory={**collect(),"scan_id":str(time.time_ns()),"heartbeat_interval":3}
            except Exception: traceback.print_exc()
            time.sleep(300)
    def execute(job, dev):
        for i,step in enumerate(job['steps']):
            try:
                p=subprocess.run(['/bin/bash','-c',step['body']],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=step['timeout'],text=True,errors='replace')
                rc,out=p.returncode,p.stdout[-60000:]
            except Exception as e: rc,out=-1,str(e)
            try: post('/agent/result',{'device':dev,'job':job['id'],'index':i,'rc':rc,'output':out})
            except Exception: traceback.print_exc(); break
            if rc: break
    threading.Thread(target=scan,daemon=True).start()
    while True:
        try:
            if inventory:
                snapshot=inventory
                payload={'device':device,'boot_id':snapshot['boot_id'],'busy':bool(worker and worker.is_alive())}
                if not device or snapshot is not sent: payload['inventory']=snapshot
                reply=post('/agent/checkin',payload)
                if reply.get('register'): device=None;sent=None;continue
                device=reply['device'];sent=snapshot
                job=reply.get('job')
                if job:
                    worker=threading.Thread(target=execute,args=(job,device),daemon=True);worker.start()
            time.sleep(3)
        except Exception: traceback.print_exc(); time.sleep(3)
if __name__=='__main__': main()

import tempfile,subprocess,io,os
from pathlib import Path
from unittest.mock import patch
from catalog import inspect
from agent import agent
import depot

def reject(fn):
    try: fn()
    except ValueError: return
    raise AssertionError("must reject")
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    apt=root/'pkg'
    (apt/'DEBIAN').mkdir(parents=True)
    def build(arch):
        (apt/'DEBIAN/control').write_text(f'Package: tool\nVersion: 1\nArchitecture: {arch}\nMaintainer: Lab <a@lab.invalid>\nDescription: fixture\n')
        subprocess.run(['dpkg-deb','--root-owner-group','-b',apt,root/'test.deb'],check=True)
        return root/'test.deb'
    x=Path('/bin/true').read_bytes()
    (apt/'tool').write_bytes(x)
    assert inspect(build('all'),'amd64')['arch']=='amd64'
    reject(lambda:inspect(build('all'),'arm64'))
    reject(lambda:inspect(build('arm64'),'arm64'))
    (apt/'other').write_bytes(x[:18]+b'\xb7\0'+x[20:])
    reject(lambda:inspect(build('all'),'amd64'))
    (apt/'tool').unlink()
    (apt/'other').unlink()
    reject(lambda:inspect(build('all'),'amd64'))
    depot.seed(root)
    path='tools/BIOS/SCELNX_64'
    (root/'repository'/path).write_bytes(x)
    inv=dict(agent_version='0.17.2',boot_id='test',arch='x86_64',vendor='Sugon',model='H620-G30')
    spec=depot.bios_step(root,path,inv)['bios']
    assert spec['profile_id']=='sugon-h620-g30'
    reject(lambda:depot.bios_step(root,path,dict(inv,arch="aarch64")))
    reject(lambda:depot.bios_step(root,path,dict(inv,vendor="Other",model="Generic-1U")))
    agent.CFG.update(url='https://localhost',token='fake')
    def fake(cmd,**kw):
        Path(cmd[-1]).write_text("Setup Question = SMT\nOptions = *[01]Enabled\nSetup Question = Password\nValue = secret")
        return subprocess.CompletedProcess(cmd,0)
    with patch.object(agent,'TRANSPORT',create=True) as transport,patch.object(agent,'read',return_value='test'),patch.object(agent.subprocess,'run',side_effect=fake):
        transport.open.return_value=io.BytesIO(x)
        assert agent.vendor_scan(spec)['values']=={'SMT':'Enabled'}
        transport.open.return_value=io.BytesIO(b'changed')
        assert not agent.vendor_scan(spec)['values']
    p=root/'test/attributes/SMT'
    p.mkdir(parents=True)
    (p/'current_value').write_text('Enabled')
    (p/'possible_values').write_text('Enabled;Disabled')
    assert agent.firmware_settings(root)[0]['value']=='Enabled'
print("PASS mixed/ambiguous DEB, tool identity, firmware fixture, redaction, tampering")

"""Intercept every OS call. Validate plan to argv mapping without real disk I/O."""
import tempfile,time,os
from pathlib import Path
from unittest.mock import patch
import agent.fleet_disk as fd
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    (root/"proc/sys/kernel/random").mkdir(parents=True)
    (root/"proc/sys/kernel/random/boot_id").write_text("test")
    (root/"proc/cmdline").write_text("boot=live")
    (root/"home/partimag/LAB").mkdir(parents=True)
    (root/"home/partimag/LAB/disk").write_text("vda")
    d={"uid":"serial:T","name":"vdb","unsafe":False,"size":1,"log-sec":512,"serial":"T"}
    inv=dict(disks=[d],ready=True,arch="x86_64",efi=True)
    plan=dict(d,arch="x86_64",efi=True,op="restoredisk",image="LAB",source="fixture",expires=time.time()+60,boot="test",hashes=fd.files(root/"home/partimag/LAB"))
    with patch.object(fd,'Path',lambda s:root/s.lstrip('/')),patch.object(fd,'open',lambda *args:open(root/'lock','w')),patch.object(fd,'scan',return_value=inv) as scan,patch.object(fd.subprocess,'run') as run:
        fd.execute(plan)
        assert scan.call_count==2
        assert run.call_args_list[-2].args[0][-3:]==['restoredisk','LAB','vdb']
        assert run.call_args_list[-1].args[0][0]=='umount'
        run.reset_mock()
        scan.side_effect=[inv,dict(inv,disks=[])]
        try: fd.execute(plan)
        except ValueError: pass
        else: raise AssertionError("disk removed after validation")
        assert not any(call.args[0][0]=='ocs-sr' for call in run.call_args_list)
        assert run.call_args_list[-1].args[0][0]=='umount'
print('PASS mocked mount, verify, disk re-identification, cleanup')

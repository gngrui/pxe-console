import tempfile, subprocess
from pathlib import Path
from unittest.mock import patch
from agent import agent as a
from catalog import Catalog

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    for i,v in enumerate(['0x8088','0x15b3','0x8086','0x15b3','0x15b3']):
        dev=root/f'0001:0{i}:00.0'
        (dev/'net'/'eno1').mkdir(parents=True)
        (dev/'vendor').write_text(v)
        (dev/'class').write_text('0x020000' if i!=4 else '0x030000')
        if i==3: (dev/'physfn').symlink_to(root/'0001:01:00.0')
    with patch.object(a.os,'access',return_value=True),patch.object(a,'run',side_effect=[
            dict(rc=0,text='MAC: 12:34:56:78:ab:cd\nSN: test1'),
            dict(rc=0,text='FW Version: 1.2\nPSID: test2'),
            dict(rc=1,text='no transceiver')]) as run:
        rows=a.nic_details(root)
        assert [c.args[0] for c in run.call_args_list]==[
            ['/usr/sbin/wxtool','--show','-s','0001:00:00.0','-i'],
            ['/usr/bin/flint','-d','0001:01:00.0','query'],
            ['/usr/bin/mlxlink','-d','0001:01:00.0','--show_module']]
        assert rows[0]['fields'][0][1]=='12:34:56:78:ab:cd'
        assert rows[1]['fields'][1]==['PSID','test2']
        assert rows[2]['rc']==1 and rows[0]['ports']=='eno1'
    fake=root/'SCELNX_64'
    fake.write_text('fixture')
    def setup(cmd,**kw):
        assert cmd[1:3]==['/o','/s']
        Path(cmd[-1]).write_text("Setup Question = SMT\nOptions = *[01]Enabled\nSetup Question = Password\nValue = secret",encoding='utf-16')
        return subprocess.CompletedProcess(cmd,0)
    with patch.object(a,'SCELNX',fake),patch.object(a.subprocess,'run',side_effect=setup),patch.object(a.os,'uname') as cpu:
        cpu.return_value.machine='x86_64'
        assert a.bundled_bios()['values']=={'SMT':'Enabled'}
        cpu.return_value.machine='aarch64'
        assert not a.bundled_bios()['values']
    print('PASS read-only probes, PF selection, PCI domains, failure isolation and BIOS filtering')
    if Path('packages/amd64').is_dir():
        cat=Catalog(Path.cwd(),root)
        for arch in ('amd64','arm64'):
            dst=root/arch
            cat.freeze(arch,{},dst)
            assert (dst/'mft.deb').exists() and (dst/'pxe-wxtool.deb').exists()
            assert (dst/'pxe-scelnx.deb').exists()==(arch=='amd64')
        print('PASS default DEB selection and freeze')

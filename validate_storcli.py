#!/usr/bin/env python3
"""Verify the actual ELF machine of a vendor DEB, including misleading Architecture: all."""
import subprocess,tarfile,sys
from pathlib import Path
MACHINES={'amd64':62,'arm64':183}
def validate(path,arch):
    pkg=subprocess.check_output(['dpkg-deb','-f',str(path),'Package'],text=True).strip()
    declared=subprocess.check_output(['dpkg-deb','-f',str(path),'Architecture'],text=True).strip()
    if declared not in (arch,'all'): raise ValueError(f'{path}: architecture {declared} != {arch}')
    if not pkg.lower().startswith('storcli'): return
    expected='storcli2' if pkg.lower().startswith('storcli2') else 'storcli64'
    found=0; error=None
    with subprocess.Popen(['dpkg-deb','--fsys-tarfile',str(path)],stdout=subprocess.PIPE) as p:
        with tarfile.open(fileobj=p.stdout,mode='r|*') as tar:
            for member in tar:
                if not member.isfile() or Path(member.name).name not in ({'storcli2'} if expected=='storcli2' else {'storcli64','storcli'}): continue
                with tar.extractfile(member) as f: header=f.read(20)
                if len(header)<20 or header[:4]!=b'\x7fELF' or header[4]!=2 or header[5] not in (1,2):
                    raise ValueError(f'{path}: invalid 64-bit ELF: {member.name}')
                machine=int.from_bytes(header[18:20],'little' if header[5]==1 else 'big')
                if machine!=MACHINES[arch]: error=f'{path}: wrong ELF machine {machine} for {arch}'
                found+=1
        # Drain any compressed tar padding before waiting.
        p.stdout.read()
        if p.wait(): raise ValueError(f'{path}: cannot read DEB')
    if error: raise ValueError(error)
    if not found: raise ValueError(f'{path}: no StorCLI executable found')
if __name__=='__main__':
    validate(sys.argv[1],sys.argv[2])

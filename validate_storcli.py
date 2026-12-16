"""Verify DEB declarations and all directly packaged ELF objects, independent of filenames."""
import subprocess,tarfile,sys
from pathlib import Path
MACHINES={'amd64':62,'arm64':183}

def validate(path,arch):
    def field(key):
        return subprocess.check_output(['dpkg-deb','-f',str(path),key],text=True,timeout=15).strip()
    pkg,declared=field('Package'),field('Architecture')
    if declared not in (arch,'all'):
        raise ValueError(f'{pkg} 声明为 {declared}，与目标 {arch} 不符')
    expected={'storcli2'} if pkg.startswith('storcli2') else {'storcli64','storcli'}
    found=set()
    total=0
    with subprocess.Popen(['dpkg-deb','--fsys-tarfile',str(path)],stdout=subprocess.PIPE) as proc:
        try:
            with tarfile.open(fileobj=proc.stdout,mode='r|') as tar:
                for member in tar:
                    total+=member.size
                    if total>2**30: raise ValueError("DEB 解压体积超限")
                    if not member.isfile(): continue
                    with tar.extractfile(member) as f: header=f.read(64)
                    if not header.startswith(b'\x7fELF'): continue
                    if len(header)<64 or header[4:7]!=b'\x02\x01\x01':
                        raise ValueError('不支持的 ELF 格式 '+member.name)
                    machine=int.from_bytes(header[18:20],'little')
                    if machine!=MACHINES[arch]:
                        actual={62:'amd64',183:'arm64'}.get(machine,'未知')
                        raise ValueError(f'{member.name} 为 {actual}，与目标 {arch} 不符')
                    found.add(Path(member.name).name)
            while proc.stdout.read(65536): pass
            if proc.wait(): raise ValueError('DEB 数据损坏')
        except Exception:
            proc.kill()
            raise
    if not found: raise ValueError('无可核实的 ELF 架构，请放入文件库')
    if pkg.startswith('storcli') and not found & expected: raise ValueError('缺少匹配的 StorCLI 主程序')
    return arch
if __name__=='__main__': validate(sys.argv[1],sys.argv[2])

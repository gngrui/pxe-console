"""Build private local DEBs from supplied files and verified NVIDIA Debian 13 MFT."""
import hashlib, subprocess, sys, tempfile, zipfile, urllib.request, shutil
from pathlib import Path
from validate_storcli import validate

src, wx = map(Path, sys.argv[1:3])
base = Path(__file__).resolve().parent/'packages'
def check(data, expected):
    if hashlib.sha256(data).hexdigest()!=expected:
        raise ValueError('Unexpected input SHA256')
    return data

def deb(arch, pkg, ver, name, data, deps):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'DEBIAN').mkdir()
        (root/'DEBIAN/control').write_text(f"""Package: {pkg}
Version: {ver}
Architecture: {arch}
Maintainer: PXE Fleet <admin@localhost>
Depends: {deps}
Description: PXE Fleet local inventory tool {name}
""")
        f=root/'usr/sbin'/name
        f.parent.mkdir(parents=True)
        f.write_bytes(data)
        f.chmod(0o755)
        target=base/arch/f'{pkg}_{ver}_{arch}.deb'
        subprocess.run(['dpkg-deb','--root-owner-group','--build',root,target],check=True)
        validate(target,arch)

for arch, suffix, ws, platform, digest in [
    ('amd64','x86','247450b26462eb8ca5ad8bcdceeb2b070a8c692d006875e4632f0dc008e2143c','x86_64','c62bbcd747fa18653857a440416a9a6b8f2ffd2aa724b555a7b731769a6b4ebc'),
    ('arm64','arm','8a42a58df0d90ca3b396bd4827ea014b731e2085609b838a517d52e02b19dc66','arm64-sbsa','0652f45435c3ae82035e60a4e6b53bc6b54f8aac0ca623b100bd2fcdc9d74251')]:
    (base/arch).mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(wx) as z:
        data=check(z.read('wxtool-4.0.0/4.0.0/wxtool_'+suffix),ws)
    deb(arch,'pxe-wxtool','4.0.0-1','wxtool',data,'libc6, zlib1g')
    if arch=='amd64':
        deb(arch,'pxe-scelnx','1.0-1','SCELNX_64',check(src.read_bytes(),'344b3af4d7b5632c0ed02391ab0127f6c343ebfd93de5007d04d4d339e499d4b'),'libc6, libstdc++6')
    target=base/arch/f'mft_4.38.0-134_{arch}.deb'
    url=f'https://linux.mellanox.com/public/repo/doca/latest/debian13/{platform}/pool/{target.name}'
    if len(sys.argv)>3:
        data=(Path(sys.argv[3])/(platform+'.deb')).read_bytes()
    else:
        with urllib.request.urlopen(url,timeout=120) as r: data=r.read(50000000)
    target.write_bytes(check(data,digest))
    validate(target,arch)
(base/'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(base)}\n' for p in sorted(base.glob('*/*.deb'))))

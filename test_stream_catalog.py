from pathlib import Path
from tempfile import TemporaryDirectory
from catalog import Catalog,ARCHES
import depot,json,subprocess

with TemporaryDirectory() as t:
    d=Path(t)
    cat=Catalog(Path(__file__).resolve().parent,d)
    cat.path.write_text(json.dumps({a:dict(apt={'pxe-stream':True},local={'pxe-stream':True}) for a in ARCHES}))
    depot.seed(d)
    for arch in ARCHES:
        v=cat.view()
        assert not any(r["name"]=="pxe-stream" for k in ("apt","local") for r in v[k][arch])
        assert all(r["arch"]==arch for r in v["local"][arch])
        packages=cat.freeze(arch,dict(groups=["网络测试","存储测试"],packages="fio",local=[]),d/arch).split()
        assert packages.count("fio")==1 and "iperf3" in packages
    script=d/'repository/tools/STREAM/stream.sh'
    assert "Solution Validates" in subprocess.check_output(["bash",script,"1","16","3"],text=True)
    print("PASS groups, architecture and standalone STREAM")

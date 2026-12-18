import tempfile, zipfile
from pathlib import Path
from agent.archive_ops import pack, unpack

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    src=root/'资料'
    (src/'空').mkdir(parents=True)
    (src/'abc').write_bytes(b'123')
    for fmt in ('zip','tar.gz'):
        path=root/('data.'+fmt)
        with path.open('xb') as out:
            pack(src,out,fmt)
        unpack(path,root/fmt)
        assert (root/fmt/'资料/空').is_dir()
        assert (root/fmt/'资料/abc').read_bytes()==b'123'
    for name in ('../escape','/absolute','dir/../file','a\\b'):
        with zipfile.ZipFile(root/'bad.zip','w') as z:
            z.writestr('ok','ok')
            z.writestr(name,'bad')
        try:
            unpack(root/'bad.zip',root/'output')
        except ValueError:
            pass
        else:
            raise AssertionError(name)
        assert not (root/'output').exists()
    print('Archive round trips and path checks passed')

import json, os, threading, urllib.request, urllib.parse, urllib.error
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(PXE_DATA=tmp,PXE_CONF=tmp,PXE_WEB=tmp,PXE_DEMO="1")
    import server as s
    srv=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    def api(op,path,to):
        query=urllib.parse.urlencode(dict(op=op,path=path,to=to))
        req=urllib.request.Request('http://127.0.0.1:%d/api/files?'%srv.server_port+query,b'{}',{'X-PXE-Console':'web'})
        with urllib.request.urlopen(req) as r:
            assert json.load(r)['ok']
    for fmt in ('zip','tar.gz'):
        api('pack','tools','tools.'+fmt)
        api('unpack','tools.'+fmt,fmt)
        assert (Path(tmp)/'repository'/fmt/'tools/STREAM/stream.sh').exists()
        try:
            api('unpack','tools.'+fmt,fmt)
        except urllib.error.HTTPError as e:
            assert e.code==400
        else:
            raise AssertionError("target replaced")
    srv.shutdown()
    print("Library HTTP API passed")

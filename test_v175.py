"""Exercise management API without opening a real local shell."""
import http.client, json, os, tempfile, threading, urllib.parse
from pathlib import Path
from unittest.mock import patch

with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(PXE_DATA=tmp, PXE_CONF=tmp, PXE_WEB=tmp, PXE_DEMO='1',
                      PXE_URL='http://192.168.254.10')
    import server as s
    srv = s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    host='192.168.254.10:8088'
    def post(path, data, status=200, origin='http://'+host):
        conn=http.client.HTTPConnection('127.0.0.1',srv.server_port,timeout=5)
        conn.request('POST','/api/'+path,json.dumps(data),
                     {'Host':host,'Origin':origin,'X-PXE-Console':'web'})
        response=conn.getresponse()
        result=json.loads(response.read())
        assert response.status==status,(response.status,result)
        return result
    local={'device':'local:main'}
    post('terminal',local,400)
    with patch.object(s,'DEMO',False),patch('pwd.getpwnam') as account:
        ticket=post('terminal',local)['ticket']
        assert s.bridge._pending[ticket][1]==('main',None)
        account.assert_called_once_with('geng')
        post('terminal',local,401,'http://different')
        allow=Path(tmp)/'management-ips'
        allow.write_text('192.168.254.99')
        post('terminal',local,403)
        allow.write_text('127.0.0.1')
        assert post('terminal',local)['ticket']
    def move(src,to,status=200):
        return post('files?'+urllib.parse.urlencode(dict(op='move',path=src,to=to)),{},status)
    root=Path(tmp)/'repository'
    name='tools/stream-bench/stream-bench'
    inner=root/name
    outer=inner.parent
    (inner/'src').mkdir(parents=True)
    (inner/'run.sh').write_text('new')
    (outer/'run.sh').write_text('keep')
    move(name,'..',400)
    assert (inner/'src').exists() and (outer/'run.sh').read_text()=='keep'
    (outer/'run.sh').unlink()
    move(name,'..')
    assert not inner.exists() and (outer/'src').exists() and (outer/'run.sh').read_text()=='new'
    move('tools/stream-bench/src','tools')
    move('tools/src','..')
    move('src','..',400)
    move('src','tools/renamed')
    move('tools/renamed','tools/renamed/nested',400)
    move('tools/stream-bench/run.sh','/')
    assert (root/'run.sh').read_text()=='new' and (root/'tools/renamed').is_dir()
    srv.shutdown()
    print('Local tickets, source restrictions, move and flatten passed')

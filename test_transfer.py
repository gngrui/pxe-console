import tempfile,os,threading,subprocess,json,sys
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    os.environ.update(PXE_DATA=tmp,PXE_CONF=tmp,PXE_WEB=tmp,PXE_DEMO="1")
    import server as s
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1","-keyout",d/"fleet.key","-out",d/"fleet.crt"],check=True,stderr=subprocess.DEVNULL)
    srv=s.bmc.listener(s.ThreadingHTTPServer,s.Handler,"127.0.0.1",d,0)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    (d/"agent.json").write_text(json.dumps(dict(url="http://127.0.0.1",token="demo-agent")))
    p=d/"repository/tools"
    p.mkdir(parents=True,exist_ok=True)
    (p/"a").write_bytes(os.urandom(3500000))
    for mode in ("get","put"):
        body=s.depot.transfer(dict(mode=mode,remote='tools/a',local=str(d/"client file")),d)['body']
        body=body.replace('/etc/pxe-agent.json',str(d/'agent.json')).replace('/etc/pxe-fleet.crt',str(d/'fleet.crt')).replace(':8088/',':%d/'%srv.server_port)
        subprocess.run(["bash","-c",body],check=True)
    assert next((d/"repository/results").rglob("client file")).read_bytes()==(p/"a").read_bytes()
    srv.shutdown()
    print('PASS TLS transfer and collection')

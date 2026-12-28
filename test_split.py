import tempfile,os,threading,subprocess,json,sys
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    os.environ.update(PXE_DATA=tmp,PXE_CONF=tmp,PXE_WEB=tmp,PXE_DEMO="1")
    import server as s
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1","-keyout",d/"fleet.key","-out",d/"fleet.crt"],check=True,stderr=subprocess.DEVNULL)
    import http.client, ssl
    from unittest.mock import patch
    s.MANAGEMENT=s.WEB_HOST="127.0.0.2"
    manager="127.0.0.3"
    management,deployment=s.make_listeners("127.0.0.1",0)
    for srv in (management,deployment):
        threading.Thread(target=srv.serve_forever,daemon=True).start()
    def request(srv,path,status,body=None,source=manager,tls=False):
        ip,port=srv.server_address
        args=dict(timeout=5,source_address=(source,0))
        if tls:
            c=http.client.HTTPSConnection(ip,port,context=ssl.create_default_context(cafile=d/"fleet.crt"),**args)
        else:
            c=http.client.HTTPConnection(ip,port,**args)
        headers={"X-PXE-Console":"web","Origin":f"http://{ip}:{port}"}
        if tls: headers={"Authorization":"Bearer demo-agent"}
        c.request("GET" if body is None else "POST",path,None if body is None else json.dumps(body),headers)
        r=c.getresponse()
        data=r.read()
        c.close()
        assert r.status==status,(path,r.status,data[:120])
        return data
    assert b"0.19.5" in request(management,"/",200)
    (d/"management-ips").write_text("192.168.253.1")
    request(management,"/",200,source="127.0.0.4")
    request(management,"/api/presence",200,source="127.0.0.4")
    request(management,"/api/presence",200)
    request(management,"/agent/checkin",403,{})
    request(management,"/boot/amd64",403)
    with patch.object(s,"DEMO",False), patch("pwd.getpwnam"):
        assert "ticket" in json.loads(request(management,"/api/terminal",200,{"device":"local:main"}))
    for path in ("/","/api/presence","/ws/terminal","/index.html"):
        request(deployment,path,403)
    assert request(deployment,"/boot/amd64",200).startswith(b"#!ipxe")
    request(deployment,"/agent/checkin",401,{})
    assert "device" in json.loads(request(deployment,"/agent/checkin",200,{"inventory":{"serial":"LAB","boot_id":"x","agent_version":"0.17.2"}},tls=True))
    assert "device" in json.loads(request(deployment,"/agent/checkin",200,{"inventory":{"serial":"LAB19","boot_id":"y","agent_version":"0.19.0","nic_vendor":[{"tool":"flint","status":"成功"}]}},tls=True))
    for srv in (management,deployment):
        srv.shutdown()
        srv.server_close()
    print("PASS split management and deployment")

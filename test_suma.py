"""Offline regression using the KCS record from the R6240H0."""
import os, json, tempfile, subprocess
from unittest.mock import patch
from pathlib import Path
from agent import redfish as rf

kcs = bytes.fromhex("2A 0C 1A 00 02 FF 01 02 FF FF FF FF 00 00")
assert not list(rf.records(kcs))
with patch.object(rf,"route",return_value={"dev":"ens22f0","gateway":"192.168.254.10"}):
    assert rf.suma_local({},[])["state"]=="suma_no_usb"
    assert rf.suma_local({},[{"name":"usb0"}])["state"]=="suma_no_link"
with patch.object(rf,"route",side_effect=[dict(dev="usb0",prefsrc="169.254.0.22"),dict(dev="ens22f0")]),patch.object(Path,"read_text",return_value='{"url":"http://192.168.254.10"}'),patch.object(subprocess,"check_output",return_value=b"[]"):
    assert rf.suma_local({},[{"name":"usb0"}])["local_only"]
with tempfile.TemporaryDirectory() as t:
    os.environ.update(PXE_DATA=t,PXE_CONF=t,PXE_WEB=t,PXE_DEMO="0")
    Path(t,"admin.token").write_text("demo")
    Path(t,"agent.json").write_text('{"token":"demo-agent"}')
    import server
    scripts=server.query("SELECT * FROM scripts")
    assert len(scripts)==2
    for i,script in enumerate(scripts):
        body=script["body"]
        subprocess.run(["bash","-n","-c",body],check=True)
        assert len(body)<100000
        # Run the actual Bash heredoc with synthetic DMI data and no sockets.
        body=body.replace("    task(install)", """    assert install == %s
    suma_model=lambda: "R6240H0"
    usb=lambda: []
    route=lambda target: dict(dev="ens22f0",gateway="192.168.254.10")
    Path.read_bytes=lambda self: bytes.fromhex("2A 0C 1A 00 02 FF 01 02 FF FF FF FF 00 00")
    task(install)""" % bool(i))
        result=subprocess.check_output(["bash","-c",body],text=True)
        assert "suma_no_usb" in result and "未修改" in result, result
    print("PASS KCS, isolated USB route, task generation and safe stop")

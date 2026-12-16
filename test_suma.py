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
    assert not any("Redfish" in row["name"] for row in scripts)

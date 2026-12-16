"""Offline Redfish firmware variants, with no external network access."""
from agent import redfish as rf
import time

systems = "/redfish/v1/Systems"
system = systems + "/Self"
bios = system + "/Bios"
settings = bios + "/Settings"


def link(path):
    return {"@odata.id": path}


def scan(attrs, resources):
    class BMC:
        deadline = time.monotonic() + 3
        d = dict(service="169.254.1.1", port=443)

        def request(self, path):
            if path == systems:
                return 200, dict(Members=[link(system)])
            if path == system:
                return 200, dict(Name="Server", **attrs)
            assert path in resources, path
            return resources[path]

    result = dict(items=[], types=[], errors=[], bios={}, oem={})
    rf.collect(BMC(), dict(Systems=link(systems)), result)
    return result


live = {"Attributes": {"NUMA": False, "Mode": "UEFI", "AdminPwd": "private"},
        "@Redfish.Settings": {"SettingsObject": link(settings)}}
pending = dict(Attributes={"Mode": "Legacy", "UserPassword": "private"})
out = scan({}, {bios: (200, live), settings: (200, pending)})
assert out["bios"] == {"NUMA": "False", "Mode": "UEFI"}
assert out["bios_settings"] == {"Mode": "Legacy"} and "private" not in str(out)
assert out["bios_source"] == "standard" and out["state"] == "ok"
assert scan(dict(BIOS=pending), {})["bios_source"] == "inline"
assert scan({}, {bios: (403, {})})["errors"] == [["Bios", 403]]
assert scan({}, {bios: (404, {}), bios+"/": (200, pending)})["bios"]["Mode"] == "Legacy"
out = scan(dict(Bios=link("https://other.example/redfish/v1/test")),
           {bios: (200, {"@Redfish.Settings": live["@Redfish.Settings"]}),
            settings: (200, pending)})
assert not out["bios"] and out["bios_settings"] and out["state"] == "partial"
print("PASS BIOS fallback, inline, slash, access denial, redaction, pending isolation")

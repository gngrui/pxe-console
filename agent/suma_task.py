"""Task appended to the Redfish module by the console. Defaults to diagnosis only."""
import os
import tempfile

def task(install):
    model = suma_model()
    if not model:
        print("不适用。仅支持 R6240H0、R6240A0、R6440H0。")
        return
    print(model, "· 曙光 Redfish V1.3")
    print("本机 IPMI 设备", Path("/dev/ipmi0").exists())
    for path in Path("/sys/firmware/dmi/entries").glob("42-*/raw"):
        raw = path.read_bytes()
        if len(raw) >= 5:
            print("Type 42: 0x%02x" % raw[4], {2:"KCS",64:"Network Host Interface"}.get(raw[4],"其他"))
    info = discover()
    print("可用 USB Redfish 描述",info["type42"],"USB 网卡",info["usb"] or "无")
    if info.get("candidate"):
        print("文档示例",info["candidate"],"路由",info["candidate_dev"] or "无",
              "经网关，禁止使用" if info["via_gateway"] else "")
    if info.get("state"):
        print("停止：", info["state"], "未登录，未修改系统。请核对 BIOS 的 Redfish Host Interface Settings 和 BMC 内部网络接口。")
        return
    if not info.get("local_only") and (not network(info) or not configured(info)):
        print("停止：固件提供了描述，但本次 Live 未配置相应网卡。未修改网络。")
        return
    print("本机接口",info["name"],"服务",info["service"],info["port"])
    probe = Client(info)
    code, _ = probe.request("/redfish/v1/")
    if code == 404:
        code, _ = probe.request("/redfish/v1")
    print("Redfish 根资源 HTTP",code,"证书 SHA-256",probe.pin)
    if code not in (200,401,403) or not install:
        print("未安装。")
        return
    dest = Path("/usr/local/sbin/redfish.py")
    agent = dest.with_name("pxe-agent")
    if not dest.is_file() or not agent.is_file() or "redfish.broker(" not in agent.read_text():
        raise SystemExit("现有 Agent 不支持会话代理，未安装。")
    if subprocess.call(["systemctl","is-active","--quiet","pxe-agent.service"]):
        raise SystemExit("Agent 未运行，未安装。")
    if dest.read_bytes() == source:
        print("已安装，按需在控制台重新扫描。")
        return
    backup = Path("/run/pxe-redfish-pre-0113.py")
    if not backup.exists():
        with backup.open("xb") as f:
            f.write(dest.read_bytes())
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        f.write(source)
        os.fchmod(f.fileno(),0o644)
    previous = dest.read_bytes()
    os.replace(f.name,dest)
    try:
        subprocess.run(["systemd-run","--on-active=20s","/usr/bin/systemctl","restart","pxe-agent.service"],check=True)
    except Exception:
        dest.write_bytes(previous)
        raise
    print("模块已更新，20 秒后重启 Agent。请等待首次采集，在控制台核对指纹并授权。")

try:
    task(install)
except (OSError, ValueError, http.client.HTTPException, subprocess.SubprocessError) as exc:
    raise SystemExit("本机检测或安装失败："+type(exc).__name__)

"""Fleet HTTPS and trusted BMC session broker."""

import hashlib, hmac, json, ssl, time, threading, socket, ipaddress, http.client, re


def listener(server, handler, bind, conf, port):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(conf / "fleet.crt", conf / "fleet.key")

    class Mixed(server):
        def finish_request(self, request, address):
            request.settimeout(15)
            try:
                tls = request.recv(1, socket.MSG_PEEK) == b"\x16"
            except OSError:
                return
            if not tls:
                return super().finish_request(request, address)
            try:
                secured = ctx.wrap_socket(request, server_side=True)
            except OSError:
                return
            with secured:
                super().finish_request(secured, address)

    return Mixed((bind, port), handler)


def start(server, handler, bind, conf, port=8088):
    http = listener(server, handler, bind, conf, port)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    return http


def settings(c):
    return dict(c.execute("select * from rf_settings where id=1").fetchone())


def manage(c, conf, b, agent, ip):
    from cryptography.fernet import Fernet

    vault = Fernet((conf / "vault.key").read_bytes().strip())
    d = b.get("device", "")
    op = "session" if agent else b.get("op")
    if op == "batch":
        ids = b["ids"]
        if not isinstance(ids, list) or not 1 <= len(ids) <= 100:
            raise ValueError("请选择 1–100 台设备")
        for item in ids:
            manage(
                c,
                conf,
                dict(device=item["device"], pin=item["pin"], op="approve"),
                False,
                ip,
            )
        return {"count": len(ids)}
    if op == "policy":
        interval = int(b["interval"])
        hours = int(b["hours"])
        if not 60 <= interval <= 86400 or not 0 <= hours <= 8760:
            raise ValueError("周期 60–86400 秒，授权 0–8760 小时")
        c.execute(
            "update rf_settings set enabled=?,auto=?,interval=?,hours=? where id=1",
            (int(bool(b["enabled"])), int(bool(b["auto"])), interval, hours),
        )
    cfg = settings(c)

    def get(k):
        return c.execute("select * from bmc_profiles where device=?", (k,)).fetchone()

    def grant():
        return c.execute("select * from bmc_grants where device=?", (d,)).fetchone()

    def identity():
        row = c.execute(
            "select d.*,i.proof from devices d left join bmc_identity i on d.id=i.device where d.id=?",
            (d,),
        ).fetchone()
        if not row:
            raise ValueError("设备不存在")
        inv = json.loads(row["inventory"])
        return row, inv.get("redfish", {}).get("pin", ""), inv.get("boot_id", "")

    if d or agent:
        row, fp, boot = identity()
        proof = row["proof"] or ""

    def valid(g):
        return bool(
            g
            and g["pin"] == fp
            and g["expires"] > time.time()
            and (cfg["auto"] or (g["proof"], g["boot"]) == (proof, boot))
        )

    if agent:
        if not fp:
            fp = b["pin"]
        g = grant()
        if (
            not cfg["enabled"]
            or not valid(g)
            or ip != row["ip"]
            or time.time() - row["seen"] > 30
            or fp != b["pin"]
            or not hmac.compare_digest(
                hashlib.sha256(b["secret"].encode()).hexdigest(), proof
            )
        ):
            return {}
        p = get(d) or get("*")
        if not p:
            return {}
        if g["blocked"]:
            return {"blocked": True}
        payload = json.loads(vault.decrypt(p["data"]))
        if payload.pop("scope") != p["device"]:
            raise ValueError("凭据不匹配")
        return payload
    if op in ("save", "delete"):
        k = "*" if b.get("scope") == "default" else d
        if not k:
            raise ValueError("未选择设备")
        if op == "save":
            if not b["user"].strip() or not b["password"]:
                raise ValueError("请填写只读账号及密码")
            data = vault.encrypt(
                json.dumps(
                    dict(scope=k, user=b["user"], password=b["password"])
                ).encode()
            )
            c.execute("insert or replace into bmc_profiles values(?,?)", (k, data))
        else:
            c.execute("delete from bmc_profiles where device=?", (k,))
        if k == "*":
            c.execute(
                "update bmc_grants set blocked=0 where device not in (select device from bmc_profiles)"
            )
        else:
            c.execute("update bmc_grants set blocked=0 where device=?", (d,))
    if op == "approve":
        if not (get(d) or get("*")):
            raise ValueError("请先保存全局或单机只读凭据")
        if (
            not d
            or not re.fullmatch("[0-9a-f]{64}", fp)
            or fp != b.get("pin")
            or not boot
            or time.time() - row["seen"] > 30
            or len(proof) != 64
        ):
            raise ValueError("请检查设备在线状态、HTTPS 注册和证书指纹")
        end = time.time() + cfg["hours"] * 3600 if cfg["hours"] else 253402300799
        c.execute(
            "insert or replace into bmc_grants values(?,?,?,?,?,0)",
            (d, boot, proof, fp, end),
        )
    if op == "revoke":
        c.execute("delete from bmc_grants where device=?", (d,))
    g = grant()
    return dict(
        **cfg,
        default=bool(get("*")),
        local=bool(d and get(d)),
        authorized=valid(g),
        blocked=bool(g and g["blocked"]),
        expires=g["expires"] if g else None,
    )


# TLS inside the Agent HTTPS connection. Only the pinned BMC can decrypt
# the login request. Never serialize the reusable profile to the agent.
def session(handler, b, profile):
    path = b["path"]
    if not re.fullmatch(r"/redfish/v1/(?:[a-zA-Z0-9_-]+/)*Sessions/?", path):
        raise ValueError("无效的会话地址")
    host = str(ipaddress.IPv4Address(b["host"]))
    port = int(b["port"])
    if port != 443:
        host += ":" + str(port)
    handler.send_response(200)
    handler.send_header("Content-Type", "application/octet-stream")
    handler.send_header("Connection", "close")
    handler.end_headers()
    handler.close_connection = True
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = ssl._create_unverified_context().wrap_bio(incoming, outgoing)
    deadline = time.monotonic() + 15

    def frame(tag, buf=b""):
        handler.wfile.write(tag + len(buf).to_bytes(4, "big") + buf)

    def drive(fn):
        for _ in range(64):
            if time.monotonic() > deadline:
                raise TimeoutError()
            try:
                result = fn()
            except ssl.SSLWantReadError:
                pass
            else:
                if outgoing.pending:
                    frame(b"W", outgoing.read())
                return result
            if outgoing.pending:
                frame(b"W", outgoing.read())
            frame(b"R")
            n = int.from_bytes(handler.rfile.read(4), "big")
            if not 0 < n <= 65536:
                raise ValueError("invalid record")
            incoming.write(handler.rfile.read(n))
        raise TimeoutError()

    answer = {"error": True}
    try:
        drive(tls.do_handshake)
        if hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest() != b["pin"]:
            raise ValueError("证书变化")
        payload = json.dumps(
            {"UserName": profile["user"], "Password": profile["password"]}
        ).encode()
        msg = (
            f"POST {path} HTTP/1.1\r\nHost: {host}\r\nContent-Type: application/json\r\nAccept: application/json\r\nContent-Length: {len(payload)}\r\nConnection: close\r\n\r\n"
        ).encode() + payload
        drive(lambda: tls.write(msg))
        headers = b""
        while b"\r\n\r\n" not in headers:
            block = drive(lambda: tls.read(16384))
            if not block or len(headers) > 65536:
                raise ValueError()
            headers += block
        import io

        stream = io.BytesIO(headers)
        status = int(stream.readline().split()[1])
        fields = http.client.parse_headers(stream)
        answer = {"status": status}
        if status in (200, 201):
            answer.update(
                token=fields.get("X-Auth-Token", ""),
                location=fields.get("Location", ""),
            )
    except (ValueError, IndexError, OSError, http.client.HTTPException):
        pass
    frame(b"J", json.dumps(answer).encode())
    return answer.get("status")

"""Credential records are separate from inventory. Grants bind to one live boot."""

import hashlib, hmac, json, ssl, time, threading


def start(server, handler, bind, conf, port=8443):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(conf / "fleet.crt", conf / "fleet.key")

    class Secure(server):
        def finish_request(self, request, address):
            try:
                request.do_handshake()
            except (OSError, ssl.SSLError):
                return
            super().finish_request(request, address)

        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(15)
            return ctx.wrap_socket(
                sock, server_side=True, do_handshake_on_connect=False
            ), addr

    listener = Secure((bind, port), handler)
    threading.Thread(target=listener.serve_forever, daemon=True).start()
    return listener


def manage(c, conf, b, agent, ip):
    from cryptography.fernet import Fernet

    vault = Fernet((conf / "vault.key").read_bytes().strip())
    d = b["device"]
    row = c.execute("select * from devices where id=?", (d,)).fetchone()
    if not row:
        raise ValueError("设备不存在")
    inv = json.loads(row["inventory"])
    rf = inv.get("redfish", {})
    fp = rf.get("pin", "")
    identity = c.execute(
        "select proof from bmc_identity where device=?", (d,)
    ).fetchone()
    proof = identity[0] if identity else ""
    boot = inv.get("boot_id", "")

    def get(k):
        return c.execute("select * from bmc_profiles where device=?", (k,)).fetchone()

    def grant():
        return c.execute("select * from bmc_grants where device=?", (d,)).fetchone()

    def valid(g):
        return bool(
            g
            and g["expires"] > time.time()
            and (proof, boot, fp) == (g["proof"], g["boot"], g["pin"])
        )

    if agent:
        g = grant()
        if (
            not valid(g)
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
        if b.get("failed"):
            c.execute("update bmc_grants set blocked=1 where device=?", (d,))
            return {}
        payload = json.loads(vault.decrypt(p["data"]))
        if payload.pop("scope") != p["device"]:
            raise ValueError("凭据不匹配")
        return payload
    if not hmac.compare_digest(
        str(b.get("key", "")).encode(), (conf / "bmc.token").read_bytes().strip()
    ):
        raise ValueError("BMC 管理令牌错误")
    op = b.get("op")
    if op in ("save", "delete"):
        k = "*" if b.get("scope") == "default" else d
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
                "delete from bmc_grants where device not in (select device from bmc_profiles)"
            )
        else:
            c.execute("delete from bmc_grants where device=?", (d,))
    if op == "approve":
        if not (get(d) or get("*")):
            raise ValueError("请先保存凭据")
        if (
            not fp
            or fp != b.get("pin")
            or not boot
            or time.time() - row["seen"] > 30
            or len(proof) != 64
            or not hmac.compare_digest(proof[:16], b.get("code", "").strip().lower())
        ):
            raise ValueError("请检查设备在线状态、证书和本次启动配对码")
        c.execute(
            "insert or replace into bmc_grants values(?,?,?,?,?,0)",
            (d, boot, proof, fp, time.time() + 8 * 3600),
        )
    if op == "revoke":
        c.execute("delete from bmc_grants where device=?", (d,))
    g = grant()
    return dict(
        default=bool(get("*")),
        local=bool(get(d)),
        authorized=valid(g),
        blocked=bool(valid(g) and g["blocked"]),
    )

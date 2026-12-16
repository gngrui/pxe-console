"""One HTTP handler owns one websocket and its SSH child for their entire lifetime."""
import json
import os
import pty
import secrets
import select
import subprocess
import tempfile
import termios
import threading
import time
from contextlib import contextmanager

from websockets.datastructures import Headers
from websockets.frames import OP_BINARY, OP_TEXT, OP_CLOSE, OP_CONT
from websockets.http11 import Request
from websockets.protocol import Protocol, Side
from websockets.server import ServerProtocol

_pending = {}
_lock = threading.Lock()
_capacity = threading.BoundedSemaphore(24)


def issue(target):
    with _lock:
        now = time.monotonic()
        for key, (deadline, _) in list(_pending.items()):
            if deadline <= now:
                del _pending[key]
        if len(_pending) >= 128:
            raise ValueError('连接请求过多，请稍后重试')
        key = secrets.token_hex(32)
        _pending[key] = (now + 20, target)
        return {'ticket': key}


@contextmanager
def ssh(target, conf, data):
    ip, hostkey = target
    with tempfile.NamedTemporaryFile(dir=data) as known:
        known.write(f'{ip} {hostkey}\n'.encode())
        known.flush()
        cmd = ['ssh', '-F', '/dev/null', '-tt', '-e', 'none', '-o', 'IdentitiesOnly=yes',
               '-o', 'HostKeyAlgorithms=ssh-ed25519', '-o', 'BatchMode=yes',
               '-o', 'ConnectTimeout=8', '-o', 'ServerAliveInterval=15',
               '-o', 'StrictHostKeyChecking=yes', '-o', 'GlobalKnownHostsFile=/dev/null',
               '-o', f'UserKnownHostsFile={known.name}', '-i', str(conf/'ssh_key'), 'root@'+ip]
        local = hostkey is None
        if local:
            cmd = ["/usr/sbin/runuser","-l","geng","-c",
                   "export TERM=xterm-256color; if command -v tmux >/dev/null; then exec setsid -c tmux new-session -A -s fleet-"+ip+"; else exec setsid -c bash -l; fi"]
        master, slave = pty.openpty()
        try:
            try:
                termios.tcsetwinsize(master, (24, 80))
                proc = subprocess.Popen(cmd, stdin=slave, stdout=slave, stderr=slave,
                                        start_new_session=True, env={**({} if local else os.environ), 'TERM':'xterm-256color'})
            finally:
                os.close(slave)
            try:
                os.set_blocking(master, False)
                yield master, proc
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        finally:
            os.close(master)


def pump(sock, ws, fd):
    sock.settimeout(10)
    pending = bytearray()
    last_rx = last_key = ping = time.monotonic()
    # Flow control: xterm acknowledges bytes only after parsing them.
    outstanding = 0
    while True:
        now = time.monotonic()
        if now-last_rx > 75 or now-last_key > 3600:
            ws.send_close(1001, 'idle')
            break
        if now-ping >= 20:
            ws.send_ping(b'pxe')
            sock.sendall(b''.join(ws.data_to_send()))
            ping = now
        r, w, _ = select.select([sock, fd] if outstanding < 262144 else [sock],
                                [fd] if pending else [], [], 1)
        if sock in r:
            data = sock.recv(32768)
            if not data:
                return
            last_rx = now
            ws.receive_data(data)
            for frame in ws.events_received():
                if frame.opcode == OP_CLOSE:
                    sock.sendall(b''.join(ws.data_to_send()))
                    return
                if not frame.fin or frame.opcode == OP_CONT:
                    ws.send_close(1003)
                    sock.sendall(b''.join(ws.data_to_send()))
                    return
                if frame.opcode == OP_BINARY:
                    last_key = now
                    pending.extend(frame.data)
                    if len(pending) > 1048576:
                        raise ValueError('input overflow')
                elif frame.opcode == OP_TEXT:
                    msg = json.loads(frame.data)
                    if not isinstance(msg, dict):
                        raise ValueError('invalid control')
                    if 'ack' in msg:
                        outstanding -= max(0, min(outstanding, int(msg['ack'])))
                    else:
                        rows, cols = int(msg['rows']), int(msg['cols'])
                        if 1 <= rows <= 1000 and 1 <= cols <= 2000:
                            termios.tcsetwinsize(fd, (rows, cols))
            sock.sendall(b''.join(ws.data_to_send()))
            if ws.state.name != 'OPEN':
                return
        if fd in w:
            del pending[:os.write(fd, pending)]
        if fd in r:
            try:
                chunk = os.read(fd, 16384)
            except OSError:
                chunk = b''
            if not chunk:
                ws.send_close(1000)
                break
            ws.send_binary(chunk)
            sock.sendall(b''.join(ws.data_to_send()))
    sock.sendall(b''.join(ws.data_to_send()))


def connect(handler, conf, data):
    handler.close_connection = True
    handler.protocol_version = "HTTP/1.1"
    headers = handler.headers
    origin = headers.get('Origin')
    if not headers.get('Host') or origin not in ['http://'+headers['Host'], 'https://'+headers['Host']]:
        return handler.send_error(403)
    protocols = headers.get('Sec-WebSocket-Protocol', '').split(',')
    if len(protocols) != 2 or protocols[0].strip() != 'pxe':
        return handler.send_error(401)
    ws = ServerProtocol(subprotocols=['pxe'], max_size=65536)
    response = ws.accept(Request(handler.path, Headers(headers.items())))
    if response.status_code != 101:
        return handler.send_error(400)
    with _lock:
        deadline, target = _pending.pop(protocols[1].strip(), (0, None))
    if time.monotonic() >= deadline:
        return handler.send_error(403)
    if not _capacity.acquire(False):
        return handler.send_error(503)
    try:
        ws.send_response(response)
        handler.connection.sendall(b''.join(ws.data_to_send()))
        with ssh(target, conf, data) as (fd, proc):
            handler.log_message('SSH open %s', target[0])
            pump(handler.connection, Protocol(Side.SERVER, max_size=65536), fd)
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        handler.log_message('SSH transport interrupted')
    finally:
        handler.log_message('SSH closed %s', target[0])
        _capacity.release()

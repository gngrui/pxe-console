"""Optional integration test. Run as a normal user with Chromium, Playwright and AsyncSSH."""
import json
import os
import asyncio
import asyncssh
import termios
import pty
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from websockets.sync.client import connect
from websockets.exceptions import InvalidStatus

URL = 'http://127.0.0.1:18991'
WS = URL.replace('http:', 'ws:') + '/ws/terminal'


def api(path, body=None):
    req = urllib.request.Request(URL+path, None if body is None else json.dumps(body).encode(),
                                 {'Authorization':'Bearer local-test'})
    return json.load(urllib.request.urlopen(req, timeout=2))


def test(d):
    for _ in range(60):
        try:
            api('/api/state')
            break
        except OSError:
            time.sleep(.1)
    inv = dict(serial='LAB-001', model='Test machine', boot_id='lab', image='v0.3',
               ssh_host_key=(d/'host.pub').read_text())
    device = api('/agent/checkin', {'inventory':inv})['device']
    ticket = api('/api/terminal', {'device':device})['ticket']
    def open_ws(origin):
        return connect(WS, origin=origin, subprotocols=['pxe',ticket], open_timeout=3)
    success = False
    for origin in ['https://invalid.example',URL,URL]:
        try:
            with open_ws(origin) as ws:
                assert origin == URL and ticket
                ws.send(b'echo ready\r')
                assert ws.recv(timeout=5)
                success = True
        except InvalidStatus as err:
            assert err.response.status_code == 403
            if origin == URL:
                assert success
                break
    else:
        raise AssertionError('ticket replay')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox'])
        page = browser.new_page(viewport={'width':1240,'height':740})
        page.set_default_timeout(6000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(URL)
        page.fill('#key','local-test')
        page.press('#key','Enter')
        page.click('[data-detail]')
        page.click('#closeModal')
        page.click('tbody tr',button='right')
        page.click('#popup button:nth-child(2)')
        lines = """()=>{let b=active.term.buffer.active;return Array.from({length:b.length},(_,i)=>b.getLine(i).translateToString(true)).join('\\n')}"""
        def expect(text):
            page.wait_for_function('()=>('+lines+')().includes('+json.dumps(text)+')')
        try:
            page.wait_for_timeout(650)
            page.keyboard.type('echo $((42*234))')
            page.keyboard.press('Enter')
            expect('9828')
            page.keyboard.type('sleep 10')
            page.keyboard.press('Enter')
            page.wait_for_timeout(150)
            page.keyboard.press('Control+c')
            page.keyboard.type('echo $((13*411))')
            page.keyboard.press('Enter')
            expect('5343')
            page.keyboard.type("printf '%s' $TERM")
            page.keyboard.press('Enter')
            expect('xterm-256color')
            page.keyboard.type("echo $((11*327))")
            page.keyboard.press('Enter')
            expect('3597')
            page.keyboard.type('stty size')
            page.keyboard.press('Enter')
            expect(page.evaluate('active.term.rows+" "+active.term.cols'))
            page.click('#maximize')
            page.wait_for_timeout(200)
            page.keyboard.type('stty size')
            page.keyboard.press('Enter')
            expect(page.evaluate('active.term.rows+" "+active.term.cols'))
            page.click('#maximize')
            page.click('[data-ssh]')
            page.wait_for_timeout(500)
            page.keyboard.type('echo $((123*456))')
            page.keyboard.press('Enter')
            expect('56088')
            assert page.locator('#tabs>div').count()==2
            page.click('[data-page="images"]')
            page.click('#tabs>div:first-child button:first-child')
            expect('9828')
            page.click('#collapse')
            page.click('#toggle')
            page.keyboard.type('exit')
            page.keyboard.press('Enter')
            page.wait_for_function("active.status==='断开'")
            page.click('#retry')
            page.wait_for_timeout(500)
            page.keyboard.type('echo $((22*33))')
            page.keyboard.press('Enter')
            expect('726')
            page.click('[data-page="devices"]')
            if os.getenv('SCREENSHOT'):
                page.screenshot(path=os.environ['SCREENSHOT'])
            page.click('[data-page="scripts"]')
            page.click('#newScript')
            page.fill('#name','Test script')
            page.fill('#body','echo first; sleep 3; echo last >&2')
            page.click('#save')
            page.wait_for_selector('[data-script]')
            page.click('[data-page="workflows"]')
            page.click('#newWorkflow')
            page.fill('#name','Example')
            page.click('#add')
            page.click('#save')
            page.wait_for_selector('[data-workflow]')
            page.click('[data-page="devices"]')
            page.check('[data-check]')
            page.click('#dispatch')
            assert 'LAB-001' in page.inner_text('.targets')
            page.on('dialog',lambda dialog:dialog.accept())
            page.select_option('#watch','0')
            page.select_option('#wf','script:1')
            page.click('#save')
            page.wait_for_selector('.output')
            job=api('/agent/checkin',{'inventory':inv})['job']
            cfg=d/'client.json'
            cfg.write_text(json.dumps({'url':URL,'token':'local-test'}))
            cmd=job['steps'][0]['body'].replace('/etc/pxe-agent.json',str(cfg))
            with subprocess.Popen(['/bin/bash','-c',cmd],stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as run:
                page.wait_for_function("document.querySelector('.output pre').textContent.includes('first')")
                assert run.poll() is None
                out=run.communicate(timeout=6)[0].decode()
                assert out=='first\nlast\n',repr(out)
            api('/agent/result',dict(device=device,job=job['id'],index=0,rc=0,output=out))
            page.wait_for_function("document.querySelector('.output pre').textContent.includes('last')")
            if os.getenv('SCREENSHOT'):
                page.screenshot(path=os.environ['SCREENSHOT'])
            page.click('.output button')
            page.click('#dispatch')
            page.select_option('#watch','new')
            page.click('#save')
            page.wait_for_function('active.outputOnly===true')
            page.click('[data-page="jobs"]')
            for table in ['jobs','jobs','workflows','scripts']:
                page.click('[data-page="'+table+'"]')
                button=page.locator('[data-remove-row]').first
                old=button.get_attribute('data-remove-row')
                button.click()
                page.wait_for_selector('[data-remove-row="'+old+'"]',state='detached')
            page.click('[data-page="devices"]')
            page.fill('#search','LAB')
            import sqlite3
            with sqlite3.connect(d/'db.sqlite') as db:
                db.execute('UPDATE devices SET seen=seen-86400')
            page.wait_for_selector('[data-offline]:visible')
            assert '离线' in page.inner_text('[data-health]')
            page.click('[data-offline]')
            page.wait_for_selector('[data-detail]',state='detached')
            page.click('#logout')
            assert page.locator('#tabs>div').count()==0
            assert not errors, errors
        except Exception:
            print(errors, page.evaluate(lines) if page.evaluate('!!active') else page.inner_text('body'))
            raise
        browser.close()


class Shell(asyncssh.SSHServerSession):
    fd = None
    def connection_made(self, chan):
        self.chan = chan

    def pty_requested(self, term_type, term_size, term_modes):
        self.size = term_size
        return True

    def shell_requested(self):
        return True

    def session_started(self):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execlpe('bash','bash','--norc','-i',dict(os.environ,PS1='test> ',TERM='xterm-256color',HISTFILE='/dev/null'))
        self.terminal_size_changed(*self.size)
        asyncio.get_running_loop().add_reader(self.fd, self.out)

    def out(self):
        try:
            chunk = os.read(self.fd, 16384)
        except OSError:
            chunk = b''
        if chunk:
            self.chan.write(chunk)
        else:
            asyncio.get_running_loop().remove_reader(self.fd)
            self.chan.exit(0)

    def data_received(self, data, datatype):
        os.write(self.fd, data)

    def terminal_size_changed(self, width, height, pw, ph):
        if self.fd is not None:
            termios.tcsetwinsize(self.fd,(height,width))

    def connection_lost(self, exc):
        if self.fd is not None:
            asyncio.get_running_loop().remove_reader(self.fd)
            os.close(self.fd)
            asyncio.get_running_loop().run_in_executor(None, os.waitpid, self.pid, 0)


class Fixture(asyncssh.SSHServer):
    def session_requested(self):
        return Shell()


async def fixture(d):
    async with await asyncssh.create_server(Fixture,'127.0.0.1',24228,encoding=None,
            line_editor=False, server_host_keys=[str(d/'host')], authorized_client_keys=str(d/'ssh_key.pub')) as server:
        (d/'ready').touch()
        await server.wait_closed()


if __name__ == '__main__':
    if len(sys.argv)>1:
        asyncio.run(fixture(Path(sys.argv[2])))
        sys.exit()
    assert os.getuid() != 0, 'Use an unprivileged test account'
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        for key in ['host','ssh_key']:
            subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(d/key)],check=True)
        # Adapt only the target port to the temporary SSH fixture.
        (d/'ssh').write_text(f"""#!/bin/bash
exec /usr/bin/ssh -p 24228 -o HostKeyAlias=127.0.0.1 "${{@:1:$#-1}}" root@127.0.0.1
""")
        (d/'ssh').chmod(0o700)
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=127.0.0.1","-keyout",str(d/"fleet.key"),"-out",str(d/"fleet.crt")],check=True,stderr=subprocess.DEVNULL)
        (d/'admin.token').write_text('local-test')
        (d/'agent.json').write_text('{"token":"local-test"}')
        env = dict(os.environ, PXE_BIND='127.0.0.1', PXE_DATA=tmp, PXE_CONF=tmp, PXE_PORT='18991',
                   PXE_WEB=tmp, PXE_DEMO='0', PATH=tmp+':'+os.environ['PATH'])
        sshd = subprocess.Popen([sys.executable, __file__, 'fixture',tmp])
        for _ in range(100):
            if (d/'ready').exists(): break
            time.sleep(.05)
        assert (d/'ready').exists()
        app = subprocess.Popen([sys.executable,'server.py'],env=env)
        try:
            test(d)
            print('PASS: OpenSSH, WS origin and replay, Chromium multi-tab, resize, reconnect, logout')
        finally:
            for proc in (app,sshd):
                proc.terminate()
                proc.wait()

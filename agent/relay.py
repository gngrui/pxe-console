"""Mirror merged output to the existing Agent and send bounded, best-effort previews."""
import codecs
import json
import os
import sys
import threading
import time
import urllib.request, urllib.parse, ssl

def main():
    job, device, key, index = sys.argv[1:]
    preview = ''
    def publish():
        with open('/etc/pxe-agent.json') as file:
            cfg = json.load(file)
        ctx=None
        if os.path.isfile('/etc/pxe-fleet.crt'):
            cfg['url']='https://'+urllib.parse.urlsplit(cfg['url']).hostname+':8088'
            ctx=ssl.create_default_context(cafile='/etc/pxe-fleet.crt')
        last = ''
        while True:
            time.sleep(.4)
            snapshot = preview
            if snapshot == last:
                continue
            payload = dict(job=job, device=device, key=key, index=index, output=snapshot)
            try:
                req = urllib.request.Request(cfg['url'].rstrip('/')+'/agent/preview',
                    json.dumps(payload).encode(), {'Content-Type':'application/json',
                    'Authorization':'Bearer '+cfg['token']})
                with urllib.request.urlopen(req, timeout=2,context=ctx) as response:
                    response.read()
                last = snapshot
            except OSError:
                time.sleep(1)

    threading.Thread(target=publish, daemon=True).start()
    decode = codecs.getincrementaldecoder('utf8')('replace')
    while chunk := os.read(0, 32768):
        preview = (preview + decode.decode(chunk))[-16000:]
        while chunk:
            chunk = chunk[os.write(1, chunk):]

if __name__ == '__main__':
    main()

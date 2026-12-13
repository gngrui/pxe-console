"""Source of the optional output relay, sent only with watched Bash steps."""
import shlex
from pathlib import Path

def wrap(body, job, device, key, index):
    source = (Path(__file__).parent/'agent'/'relay.py').read_text()
    args = shlex.join(['python3','-u','-c',source,str(job),device,key,str(index)])
    return 'exec > >(' + args + ') 2>&1\n' + body

"""Export a self-contained diagnostic for older script libraries."""
import ast
from pathlib import Path
def pick(path,names):
    text=Path(path).read_text()
    return "\n\n".join(ast.get_source_segment(text,node) for node in ast.parse(text).body
        if isinstance(node,(ast.Import,ast.ImportFrom)) or (isinstance(node,ast.Assign) and node.targets[0].id=='SUMA_MODELS') or getattr(node,'name','') in names)
code=pick('agent/redfish.py',{'records','usb','suma_model','route','suma_local','discover','network','configured','validpath','Client'}).split('\n\nLINKS =')[0]
task=Path('agent/suma_task.py').read_text().split('def task(install):')[1].split('    if code not in')[0]
script="""#!/bin/bash
# Suma BMC Redfish V1.3 — local interface diagnosis only
python3 - <<'PY_SUMA'
"""+code+'\n\ndef task():'+task+'''
    if code in (200,401,403):
        print("可进入接口核验和授权步骤。尚未验证 BIOS 读取权限。")
    else:
        print("未确认 Redfish 根资源。")
try:
    task()
except (OSError,ValueError,http.client.HTTPException,subprocess.SubprocessError) as exc:
    raise SystemExit("本机检测失败："+type(exc).__name__)
PY_SUMA
'''
Path('Suma-Redfish-check.sh').write_text(script)

from unittest.mock import patch
from pathlib import Path
import image_support
from types import SimpleNamespace
data=["usr/lib/modules/6/kernel/ngbe.ko.xz\n","squashfs-root/usr/lib/modules/6/modules.builtin\nsquashfs-root/usr/lib/modules/6/kernel/ice.ko\n","kernel/i40e.ko\n"]
with patch("image_support.subprocess.run", side_effect=[SimpleNamespace(stdout=x) for x in data]):
    r=image_support.inspect(Path("/test"),True)
    assert [x[3] for x in r["rows"][:4]]==["启动镜像","未找到","内建","仅根文件系统"]
print('PASS module inspection')

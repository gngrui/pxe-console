"""Inspect a published kernel without loading its drivers."""
import re
import subprocess

DRIVERS = [
    ("网迅 WX1860 系列","ngbe","CONFIG_NGBE","自定义内核增强项"),
    ("网迅万兆","txgbe","CONFIG_TXGBE","自定义内核默认项"),
    ("Intel X710","i40e","CONFIG_I40E","检查项"),
    ("Intel E800","ice","CONFIG_ICE","检查项"),
    ("Mellanox ConnectX","mlx5_core","CONFIG_MLX5_CORE","自定义内核默认项"),
    ("Mellanox ConnectX-3","mlx4_en","CONFIG_MLX4_EN","自定义内核默认项"),
    ("灵达 RAID / HBA","ps3stor","依源码而定","自定义内核可选项"),
    ("Broadcom NetXtreme-E","bnxt_en","CONFIG_BNXT","检查项"),
    ("Broadcom MegaRAID","megaraid_sas","CONFIG_MEGARAID_SAS","自定义内核启动检查"),
]


def inspect(folder, custom):
    def run(*cmd):
        try:
            return subprocess.run(cmd, check=True, timeout=80, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, errors="replace").stdout
        except (OSError, subprocess.SubprocessError):
            raise ValueError("无法读取镜像，请检查 lsinitramfs、unsquashfs 和镜像文件")

    boot = run("lsinitramfs", str(folder/"initrd.img"))
    releases = set(re.findall(r"(?:^|/)lib/modules/([^/\n]+)", boot, re.M))
    if len(releases) != 1:
        raise ValueError("未能识别唯一的启动内核版本")
    rel = releases.pop()
    if not re.fullmatch(r"[\w.+-]+", rel):
        raise ValueError("无效内核版本")
    squash = str(folder/"filesystem.squashfs")
    root = run("unsquashfs","-l",squash)
    builtin = None
    for prefix in ["usr/lib", "lib"]:
        path = f"{prefix}/modules/{rel}/modules.builtin"
        if "squashfs-root/"+path+"\n" in root:
            builtin = run("unsquashfs","-cat",squash,path)
            break
    def names(text):
        return set(re.findall(r"/([^/\n]+)\.ko(?:\.(?:xz|gz|zst))?$",text,re.M))
    early = names(boot)
    installed = names("\n".join(line for line in root.splitlines() if "/modules/"+rel+"/" in line))
    linked = names(builtin or "")
    rows = []
    for hw,module,cfg,note in DRIVERS:
        state = ("内建" if module in linked else "启动镜像" if module in early else
                 "仅根文件系统" if module in installed else "未找到" if builtin is not None else "内建情况未知")
        rows.append([hw,module,cfg,state,note if custom and module in (early|installed|linked) else "检查项"])
    return dict(release=rel, rows=rows)

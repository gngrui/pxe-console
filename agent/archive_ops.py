"""Shared by the library and the inline Client transfer command."""
import ctypes
import os
import shutil
import stat
import tarfile
import tempfile
import zipfile
from pathlib import Path


def publish_dir(src, dst):
    # Linux renameat2(RENAME_NOREPLACE) also protects existing empty directories.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(-100, os.fsencode(src), -100, os.fsencode(dst), 1):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(dst))


def members(src, contents):
    def walk(p):
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            raise ValueError("不支持链接或特殊文件 " + p.name)
        if '\\' in p.name or not p.name.isprintable() or p.name.startswith('.'):
            raise ValueError("不支持隐藏文件或特殊名称 " + p.name)
        if p != src or not contents:
            yield p, str(p.relative_to(src if contents else src.parent))
        if p.is_dir():
            for item in sorted(p.iterdir()):
                yield from walk(item)
    yield from walk(src)


def pack(src, output, fmt, contents=False):
    if fmt == 'zip':
        with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as z:
            for p, name in members(src, contents):
                z.write(p, name)
    elif fmt in ('tar.gz', 'tgz'):
        with tarfile.open(fileobj=output, mode='w:gz', dereference=True) as t:
            for p, name in members(src, contents):
                t.add(p, name, recursive=False)
    else:
        raise ValueError("请以 .zip 或 .tar.gz 结尾")


def unpack(src, dst):
    if dst.exists() or dst.is_symlink():
        raise ValueError("目标已存在")
    remaining = shutil.disk_usage(dst.parent).free - 64 * 1024**2
    with tempfile.TemporaryDirectory(dir=dst.parent) as work:
        stage = Path(work)/'content'
        stage.mkdir()
        seen = set()

        def extract(name, folder, mode, size, reader):
            nonlocal remaining
            path = Path(name)
            if (not name or path.is_absolute() or '\\' in name or not name.isprintable()
                    or any(x.startswith('.') for x in path.parts) or (not path.parts and not folder)):
                raise ValueError("不支持该归档路径 " + name)
            if path in seen or len(seen) >= 100000:
                raise ValueError("重复路径或条目超过 10 万")
            seen.add(path)
            target = stage/path
            if folder:
                target.mkdir(parents=True, exist_ok=True)
                return
            remaining -= size
            if size < 0 or remaining < 0:
                raise ValueError("解压空间不足")
            target.parent.mkdir(parents=True, exist_ok=True)
            with reader() as f, target.open('xb') as out:
                shutil.copyfileobj(f, out, 1024**2)
                if out.tell() != size:
                    raise ValueError("文件长度不符")
            target.chmod(0o700 if mode & 0o111 else 0o600)

        try:
            if zipfile.is_zipfile(src):
                with zipfile.ZipFile(src) as z:
                    for entry in z.infolist():
                        mode = entry.external_attr >> 16
                        if stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR) or entry.flag_bits & 1:
                            raise ValueError("不支持链接、特殊文件或加密条目")
                        extract(entry.filename, entry.is_dir(), mode, entry.file_size, lambda: z.open(entry))
            else:
                with tarfile.open(src, 'r:*') as t:
                    for entry in t:
                        if not (entry.isdir() or entry.isfile()):
                            raise ValueError("不支持链接或特殊文件")
                        extract(entry.name, entry.isdir(), entry.mode, entry.size, lambda: t.extractfile(entry))
        except (zipfile.BadZipFile, tarfile.TarError, EOFError, RuntimeError) as err:
            raise ValueError("压缩包损坏或格式不支持") from err
        publish_dir(stage, dst)

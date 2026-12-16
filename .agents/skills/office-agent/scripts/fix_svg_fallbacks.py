#!/usr/bin/env python3
"""用 SVG 同目录的同名 PNG/JPG 修复 pptxgenjs 在 Node 中生成的伪 PNG。

不光栅化任意 SVG。素材必须同时提供 foo.svg 与 foo.png（或 foo.jpg）；
make_bg.py 已满足此约定。没有匹配副本时明确失败，保留原文件。
"""
import argparse
import hashlib
import io
import os
from pathlib import Path
import tempfile
from zipfile import ZipFile

from PIL import Image


def repair(path, assets):
    replacements = {}
    companions = {}
    with ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.startswith("ppt/media/") or not name.endswith(".png"):
                continue
            data = archive.read(name)
            if data.startswith(b"\x89PNG\r\n\x1a\n"):
                continue
            digest = hashlib.sha256(data).digest()
            if digest not in companions:
                for svg in Path(assets).rglob("*.svg"):
                    if hashlib.sha256(svg.read_bytes()).digest() != digest:
                        continue
                    for ext in (".png", ".jpg", ".jpeg"):
                        fallback = svg.with_suffix(ext)
                        if fallback.is_file():
                            with Image.open(fallback) as image:
                                output = io.BytesIO()
                                image.save(output, format="PNG")
                                companions[digest] = output.getvalue()
                            break
                    break
            if digest not in companions:
                raise ValueError(f"{name} 不是有效 PNG；请在 {assets} 提供源 SVG 的同名 PNG/JPG 副本")
            replacements[name] = companions[digest]
        if not replacements:
            return 0
        path = Path(path).resolve()
        fd, temporary = tempfile.mkstemp(suffix=".pptx", dir=path.parent)
        os.close(fd)
        try:
            with ZipFile(temporary, "w") as output:
                for entry in archive.infolist():
                    output.writestr(entry, replacements.get(entry.filename, archive.read(entry.filename)))
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    return len(replacements)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx")
    parser.add_argument("--assets", required=True)
    args = parser.parse_args()
    print(f"SVG PNG fallbacks repaired: {repair(args.pptx, args.assets)}")

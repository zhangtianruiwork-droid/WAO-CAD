"""Assemble one private Windows application from verified upstream packages.

The setup helper starts this with the pinned embedded Python, in a fresh, private
build directory. No installer, registry edits or network access in this step.
"""
import hashlib
import lzma
import shutil
import struct
import sys
from pathlib import Path
from zipfile import ZipFile

root = Path.cwd()
runtime = root / "runtime"
if Path(sys.executable).resolve() != (runtime / "python.exe").resolve() or sys.version_info[:3] != (3, 11, 9):
    raise RuntimeError("Use the WAO CAD setup helper")
for filename in sorted(root.glob("*.whl")):
    # Hash verification by the launcher happens before any extraction.
    with ZipFile(filename) as wheel:
        wheel.extractall(runtime)
(runtime / "python311._pth").write_bytes(b"python311.zip\n.\n../engine\n")
if not (runtime / "cadquery_ocp_novtk/THIRD-PARTY-NOTICES.txt").is_file():
    raise RuntimeError("Missing OCP notices")
print("Packing local runtime / 正在组装本地运行库", flush=True)
rt = root / "runtime.lzma"
with lzma.open(rt, "wb", format=lzma.FORMAT_ALONE, preset=3) as dst:
    for item in sorted(runtime.rglob("*")):
        if not item.is_file():
            continue
        name = item.relative_to(root).as_posix().encode("utf-8")
        dst.write(struct.pack("<HI", len(name), item.stat().st_size) + name)
        with item.open("rb") as src:
            shutil.copyfileobj(src, dst)
    dst.write(bytes(6))

with (root / "assembled.exe").open("xb") as dst:
    dst.write((root / "host.bin").read_bytes())
    digest = hashlib.sha256()
    length = 0
    for chunk in (rt, root / "core.lzma"):
        data = struct.pack("<Q", chunk.stat().st_size) + chunk.read_bytes()
        digest.update(data)
        length += len(data)
        dst.write(data)
    dst.write(struct.pack("<Q", length) + digest.digest() + b"WAOPK002")

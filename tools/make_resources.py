"""Compile WAO PE resources with the Windows SDK. The supplied .ico needs no conversion."""
import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent


def sdk_compiler():
    found = shutil.which("rc.exe")
    if found:
        return found
    root = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    compilers = list((root / "Windows Kits/10/bin").glob("10.*/x64/rc.exe"))
    if not compilers:
        raise SystemExit("Windows SDK rc.exe required. Run from an x64 developer prompt.")
    return max(compilers, key=lambda p: tuple(map(int, p.parents[1].name.split("."))))


def refresh_icon():
    """Convert the existing favicon to multi-resolution ICO. Optional build dependency only."""
    import pymupdf

    sizes = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
    header = bytearray(struct.pack("<HHH", 0, 1, len(sizes)))
    pngs = bytearray()
    with pymupdf.open(stream=(ROOT / "web/favicon.svg").read_bytes(), filetype="svg") as doc:
        page = doc[0]
        for size in sizes:
            matrix = pymupdf.Matrix(size / page.rect.width, size / page.rect.height)
            pixmap = page.get_pixmap(matrix=matrix, alpha=True)
            assert pixmap.width == size and pixmap.height == size
            png = pixmap.tobytes("png")
            offset = 6 + len(sizes) * 16 + len(pngs)
            header += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0,
                                  1, 32, len(png), offset)
            pngs += png
    (TOOLS / "wao.ico").write_bytes(header + pngs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-icon", action="store_true",
                        help="Reconvert web/favicon.svg using PyMuPDF")
    options = parser.parse_args()
    if options.refresh_icon or not (TOOLS / "wao.ico").exists():
        refresh_icon()
    subprocess.run([sdk_compiler(), "/nologo", "/fo", ROOT / "wao.res", "wao.rc"],
                   cwd=TOOLS, check=True)
    print("WAO CAD resource bytes:", (ROOT / "wao.res").stat().st_size)

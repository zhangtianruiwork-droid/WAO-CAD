"""Stage the private Windows worker runtime from CPython and two pinned offline wheels."""
import argparse
import hashlib
import importlib.util
import marshal
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runtime"
WHEELS = {
    "cadquery_ocp_novtk-8.0.1.2.0-cp311-cp311-win_amd64.whl":
        "9d2b820e4673baef7e5be7a4f25cc3df25b57620b9ef1d489a11578a33c1f764",
    "cadquery_ocp_proxy-8.0.1.2.0-py3-none-any.whl":
        "8b72d2a3c70d4da65e076dab6b526cce754a6f8a63c1c6881954ae034299be8c",
}
BINARIES = (
    "python.exe python311.dll python3.dll vcruntime140.dll vcruntime140_1.dll LICENSE.txt"
).split()
DLLS = (
    "_bz2.pyd _decimal.pyd _elementtree.pyd _hashlib.pyd _lzma.pyd _queue.pyd "
    "_socket.pyd _sqlite3.pyd _ssl.pyd _uuid.pyd libcrypto-3.dll libssl-3.dll "
    "pyexpat.pyd select.pyd sqlite3.dll unicodedata.pyd"
).split()
PACKAGES = {
    "collections", "concurrent", "email", "encodings", "html", "http", "importlib",
    "json", "logging", "re", "sqlite3", "tomllib", "urllib", "xml",
}


def library(base, dest):
    """zipimport bytecode with stable virtual source names and no build-machine paths."""
    lib = base / "Lib"
    modules = list(lib.glob("*.py"))
    for pkg in PACKAGES:
        modules.extend((lib / pkg).rglob("*.py"))
    with zipfile.ZipFile(dest / "python311.zip", "w") as archive:
        for path in sorted(modules):
            name = path.relative_to(lib).as_posix()
            if "/test/" in name or "/tests/" in name:
                continue
            code = compile(path.read_bytes(), "python311.zip/" + name, "exec", dont_inherit=True)
            # Standard PEP 552 timestamp header with no .py files in this private archive.
            data = importlib.util.MAGIC_NUMBER + bytes(12) + marshal.dumps(code)
            archive.writestr(zipfile.ZipInfo(name + "c"), data, zipfile.ZIP_DEFLATED, 9)
    (dest / "python311._pth").write_bytes(b"python311.zip\n.\n../engine\n")


def stage(wheels):
    if sys.version_info[:2] != (3, 11) or sysconfig.get_platform() != "win-amd64":
        sys.exit("Use a complete CPython 3.11 x64 installation on Windows")
    if OUT.exists():
        sys.exit("runtime already exists. To rebuild, stage in a clean source tree.")
    for name, digest in WHEELS.items():
        with (wheels / name).open("rb") as wheel:
            if hashlib.file_digest(wheel, "sha256").hexdigest() != digest:
                sys.exit(f"Incorrect wheel digest for {name}")
    base = Path(sys.base_prefix)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        dest = Path(tmp) / "runtime"
        dest.mkdir()
        for name in BINARIES:
            shutil.copyfile(base / name, dest / name)
        for name in DLLS:
            shutil.copyfile(base / "DLLs" / name, dest / name)
        library(base, dest)
        for name in WHEELS:
            with zipfile.ZipFile(wheels / name) as wheel:
                wheel.extractall(dest)
        notices = dest / "licenses"
        notices.mkdir()
        for name in ("LICENSE_LGPL_21.txt", "OCCT_LGPL_EXCEPTION.txt", "OCP-Apache-LICENSE.txt"):
            shutil.copyfile(ROOT / "licenses" / name, notices / name)
        (notices / "RUNTIME.txt").write_text(
            f"WAO worker uses CPython {sys.version.split()[0]} x64 (see ../LICENSE.txt).\n"
            "Standard library is a bytecode subset for this application only.\n"
            "CPython source and license: https://www.python.org/downloads/source/\n"
            "Open CASCADE Technology: https://github.com/Open-Cascade-SAS/OCCT\n"
            "CadQuery OCP: https://github.com/CadQuery/OCP\n"
            "Binary wheels and SHA-256 digests:\n"
            + "".join(f"{k} {v}\n" for k, v in WHEELS.items()), encoding="utf8")
        dest.rename(OUT)
    print("Staged bytes:", sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()))


SMOKE = """
import sys, pathlib, os, json, ssl, http.client, urllib.request, sqlite3, subprocess, decimal
import domain
assert sys.flags.isolated and sys.flags.no_site
assert domain.DB == pathlib.Path.cwd()
assert domain.APP == pathlib.Path(sys.executable).parent.parent / 'engine'
assert ssl.create_default_context().verify_mode == ssl.CERT_REQUIRED
assert not any('site-packages' in p for p in sys.path)
print(sys.version, ssl.OPENSSL_VERSION, sqlite3.sqlite_version)
for name, req in [
    ('initialize', {}), ('verify', {}), ('intent', {'text': '孔数改为 6'}),
    ('commit', {'base': 'R0001', 'changes': {'count': 6}}), ('verify', {}),
    ('measure', {'dx': 0.02, 'dy': 0.01, 'reading_min': 0.01, 'reading_max': 0.02}),
    ('exports', {}),
]:
    res = domain.dispatch(name, req)
    assert res['ok'], (name, res)
    print(name, res.get('revision', ''), 'ok')
assert all(pathlib.Path(f).stat().st_size > 0 for f in res['files'].values())
"""


def test():
    with tempfile.TemporaryDirectory(prefix="test-离线-", dir=ROOT) as cwd:
        env = {k: v for k, v in os.environ.items()
               if k.upper() in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "COMSPEC")}
        env.update(PATH=str(Path(env["SYSTEMROOT"]) / "System32"), WAO_DATA=cwd,
                   PYTHONPATH=str(Path(cwd) / "untrusted"))
        subprocess.run([OUT / "python.exe", "-B", "-X", "utf8", "-c", SMOKE],
                       env=env, cwd=cwd, timeout=180, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheels", type=Path, default=ROOT / "wheels")
    parser.add_argument("--test", action="store_true", help="Smoke test after staging")
    parser.add_argument("--test-only", action="store_true", help="Smoke test an existing runtime")
    args = parser.parse_args()
    if not args.test_only:
        stage(args.wheels)
    if args.test or args.test_only:
        test()

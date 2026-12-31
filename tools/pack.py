"""Pack the locally built Windows executable. No project or credential directories included."""
from pathlib import Path
import tempfile
import sys, os, hashlib, struct, lzma, shutil, json, subprocess, zipfile
root = Path(__file__).resolve().parents[1]
os.chdir(root)
dest = Path(os.getenv('WAO_DIST',root/'dist')).resolve()
dest.mkdir(exist_ok=True,parents=True)
def compress(target, files):
    with lzma.open(target, 'wb', format=lzma.FORMAT_ALONE, preset=6) as out:
        for path in sorted(files):
            if not path.is_file() or '__pycache__' in path.parts or path.suffix == '.pyc':
                continue
            name = path.as_posix().encode('utf-8')
            out.write(struct.pack('<HI',len(name),path.stat().st_size)+name)
            with path.open('rb') as f: shutil.copyfileobj(f,out,1024*1024)
        out.write(bytes(6))
    print(target, target.stat().st_size, flush=True)

def licenses():
    records = json.loads(subprocess.check_output(['cargo','metadata','--offline','--locked','--format-version','1','--filter-platform','x86_64-pc-windows-msvc']))
    records['packages'] += json.loads(subprocess.check_output(['cargo','metadata','--manifest-path','independent/Cargo.toml','--offline','--locked','--format-version','1','--filter-platform','x86_64-pc-windows-msvc']))['packages']
    seen=set()
    with Path('licenses/rust-notices.txt').open('w',encoding='utf-8') as out:
        for package in records['packages']:
            if not package.get('source') or package['id'] in seen: continue
            seen.add(package['id'])
            print(package['name'],package['version'],package.get('license'),package.get('repository'),file=out)
            for item in sorted(Path(package['manifest_path']).parent.iterdir()):
                if item.name.upper().startswith(('LICENSE','LICENCE','COPYING','NOTICE')) and item.is_file():
                    print(item.name,item.read_text(encoding='utf-8',errors='replace'),file=out)

rt = Path('target/runtime.lzma')
rt.parent.mkdir(exist_ok=True)
if '--runtime' in sys.argv or not rt.exists(): compress(rt,Path('runtime').rglob('*'))
if '--runtime-only' in sys.argv: sys.exit(0)
licenses()
files = [Path('engine')/s for s in ('domain.py','gauge.py','drawing.py','intent.py','kernel.py','check/__init__.py','check/wao-check.exe','design.exe','intent.exe','metrology.exe','bridge.py','studio.py','studio.exe','assembly3.py','assembly3.exe','sketch.py','sketch.exe','manufacture3.py','manufacture3.exe','projection.py','surface.py','native_model.py','wao-io.exe')]
if Path('engine/SwBridge.exe').is_file() and os.environ.get('WAO_NO_COM')!='1': files.append(Path('engine/SwBridge.exe'))
files += [p for p in Path('engine').glob('native_*.py') if p not in files]
files += [Path('LICENSE'), Path('THIRD_PARTY.md')] if Path('THIRD_PARTY.md').exists() else [Path('LICENSE')]
files += list(Path('web').glob('*')) + list(Path('licenses').rglob('*'))
assert all(p.exists() for p in files),[str(p) for p in files if not p.exists()]
core=Path('target/core.lzma')
compress(core, files)
output=dest/'WAO-CAD-7.0-x64.exe'
payload=b''.join(struct.pack('<Q',p.stat().st_size)+p.read_bytes() for p in (rt,core))
# Publish only a complete payload. An interrupted pack must not truncate a working EXE.
with tempfile.TemporaryDirectory(prefix="wao-pack-",dir=dest) as work:
    staged=Path(work)/output.name
    with staged.open('wb') as exe:
        exe.write(Path('target/release/wao-cad.exe').read_bytes())
        exe.write(payload)
        exe.write(struct.pack('<Q',len(payload))+hashlib.sha256(payload).digest()+b'WAOPK002')
    os.replace(staged,output)
print(output,output.stat().st_size,hashlib.sha256(output.read_bytes()).hexdigest())


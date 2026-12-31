"""Build on Windows x64 in an MSVC developer shell. Need Rust, Windows SDK and CPython 3.11 x64."""
from pathlib import Path
import argparse, os, sys, subprocess

root=Path(__file__).resolve().parents[1]
os.chdir(root)
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--with-sw',action='store_true',help='Include optional SOLIDWORKS desktop adapter (requires local PIA at build time).')
parser.add_argument('--offline',action='store_true',help='Use the local wheel folder and cargo cache.')
parser.add_argument('--wheels',default='wheels',type=Path)
parser.add_argument('--dist',default='dist',type=Path)
opts=parser.parse_args()
os.environ['WAO_DIST']=str(opts.dist.resolve())
# Avoid publishing user and local workspace names in panic/source-location metadata.
prefix = f'--remap-path-prefix={root}=/wao'
if 'RUSTFLAGS' not in os.environ and 'CARGO_ENCODED_RUSTFLAGS' not in os.environ:
    os.environ['CARGO_ENCODED_RUSTFLAGS'] = f'--remap-path-prefix={Path.home()}=/build'
def run(*args):
    print('>',*args,flush=True)
    subprocess.run(list(map(str,args)),check=True)
def py(*args):
    run(sys.executable,'-B','-X','utf8',*args)

if sys.platform!='win32' or sys.version_info[:2]!=(3,11):
    raise RuntimeError('Build with Windows x64 CPython 3.11')
if not opts.offline:
    run('cargo','fetch','--manifest-path','independent/Cargo.toml','--target','x86_64-pc-windows-msvc','--locked')
    run('cargo','fetch','--target','x86_64-pc-windows-msvc','--locked')
    if not Path('runtime').is_dir():
        py('-m','pip','download','--only-binary=:all:','--no-deps','-d',opts.wheels,
           'cadquery-ocp-novtk==8.0.1.2.0','cadquery-ocp-proxy==8.0.1.2.0')
py('tools/make_resources.py')
if opts.with_sw: py('tools/build_sw.py')
else: os.environ['WAO_NO_COM']='1'
import shutil
run('cargo','test','--manifest-path','independent/Cargo.toml','--release','--offline','--locked')
run('cargo','rustc','--manifest-path','independent/Cargo.toml','--release','--offline','--locked','--','-C','target-feature=+crt-static',prefix)
shutil.copyfile('independent/target/release/wao-io.exe','engine/wao-io.exe')
for src in ['build_design','build_intent','build_metrology','check/build_compat','build_studio','build_assembly3','sketch_build','manufacture_build']:
    py('engine/'+src+'.py')
if not Path('runtime').is_dir():
    py('tools/stage_runtime.py','--wheels',opts.wheels,'--test')
else:py('tools/stage_runtime.py','--test-only')
run('cargo','test','--release','--locked','--offline')
run('cargo','rustc','--release','--locked','--offline','--','-C','target-feature=+crt-static',prefix)
py('tools/pack.py','--runtime')


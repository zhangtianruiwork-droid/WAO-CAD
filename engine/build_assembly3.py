"""Compile the Rattle Rust-dialect compatibility target."""
import os, subprocess, tempfile
from pathlib import Path
root=Path(__file__).resolve().parent
dialect,src=(root/'assembly3.rt').read_text(encoding='utf8').split('\n',1)
if dialect!='#![dialect(Rust)]':raise ValueError('unsupported dialect')
with tempfile.TemporaryDirectory(dir=root) as temp:
    p=Path(temp)/'assembly3.rs'
    tag,spatial=(root/'spatial.rt').read_text(encoding='utf8').split('\n',1)
    if tag!='#![dialect(Rust)]':raise ValueError('unsupported spatial dialect')
    p.with_name('spatial.rs').write_text(spatial,encoding='utf8')
    p.write_text(src,encoding='utf8')
    subprocess.run(['rustc',f"--remap-path-prefix={Path.home()}=/user",f"--remap-path-prefix={Path(__file__).resolve().parent}=/wao/worker",'--edition=2021','-Dwarnings','-C','opt-level=s','-C','overflow-checks=yes','-C','strip=symbols',str(p),'-o',str(root/('assembly3.exe' if os.name=='nt' else 'assembly3'))],check=True,cwd=temp)


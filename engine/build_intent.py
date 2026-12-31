"""Compile the Rust-compatible subset of intent.rt. No native Rattle proof."""
from pathlib import Path
import os
import subprocess
import tempfile

app = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(dir=app) as tmp:
    source = (app / 'intent.rt').read_text(encoding='utf-8')
    if not source.startswith('#![dialect(Rust)]\n'):
        raise SystemExit('Expected Rust dialect')
    src = Path(tmp) / 'intent.rs'
    src.write_text(source.split('\n',1)[1], encoding='utf-8')
    binary = app / ('intent.exe' if os.name=='nt' else 'intent')
    subprocess.run(['rustc',f"--remap-path-prefix={Path.home()}=/user",f"--remap-path-prefix={Path(__file__).resolve().parent}=/wao/worker",'--edition=2021','-Dwarnings','-C','opt-level=2',
                    '-C','debuginfo=0','-C','strip=symbols',str(src),'-o',str(binary)],
                   cwd=tmp,check=True)

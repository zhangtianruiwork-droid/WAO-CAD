"""Build only the Rust-dialect compatibility target. Does not run a prover."""
from pathlib import Path
import os, subprocess, tempfile
here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(dir=here) as tmp:
    src=Path(tmp)/'design.rs'
    code=(here/'design.rt').read_text(encoding='utf-8')
    if not code.startswith('#![dialect(Rust)]\n'): raise SystemExit('Expected Rust dialect')
    src.write_text(code.split('\n',1)[1],encoding='utf-8')
    subprocess.run(['rustc',f"--remap-path-prefix={Path.home()}=/user",f"--remap-path-prefix={Path(__file__).resolve().parent}=/wao/worker",'--edition=2021','-Dwarnings','-C','opt-level=2','-C','debuginfo=0','-C','strip=symbols',str(src),'-o',str(here/('design.exe' if os.name=='nt' else 'design'))],cwd=tmp,check=True)


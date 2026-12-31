"""Windows Rust-dialect compatibility target. No Rattle proof is executed."""
from pathlib import Path
import os, subprocess, tempfile
here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(dir=here) as temp:
    dialect,body=(here/'sketch.rt').read_text(encoding='utf8').split('\n',1)
    if dialect!='#![dialect(Rust)]':raise ValueError('Unexpected dialect')
    current=Path(temp)/'sketch.rs'
    current.write_text(body,encoding='utf8')
    subprocess.run(['rustc',f"--remap-path-prefix={Path.home()}=/user",f"--remap-path-prefix={Path(__file__).resolve().parent}=/wao/worker",'--edition=2021','-Dwarnings','-C','opt-level=2','-C','strip=symbols',
                    '-C','target-feature=+crt-static',str(current),'-o',
                    str(here/('sketch.exe' if os.name=='nt' else 'sketch'))],cwd=temp,check=True)

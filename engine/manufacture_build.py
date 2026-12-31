"""Compile the Rattle Rust-dialect fabrication planner for this OS with rustc."""
from pathlib import Path
import tempfile,os,subprocess
here=Path(__file__).resolve().parent
header,code=(here/'manufacture3.rt').read_text(encoding='utf8').split('\n',1)
if header!='#![dialect(Rust)]': raise SystemExit('Expected Rust dialect')
with tempfile.TemporaryDirectory(dir=here) as tmp:
    src=Path(tmp)/'manufacture3.rs'
    src.write_text(code,encoding='utf8')
    subprocess.run(['rustc',f"--remap-path-prefix={Path.home()}=/user",f"--remap-path-prefix={Path(__file__).resolve().parent}=/wao/worker",'--edition=2021','-Dwarnings','-C','opt-level=s','-C','strip=symbols',
        '-C','panic=abort','-C','target-feature=+crt-static',str(src),'-o',
        str(here/('manufacture3.exe' if os.name=='nt' else 'manufacture3'))],cwd=tmp,check=True)

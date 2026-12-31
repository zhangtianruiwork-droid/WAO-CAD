"""Compile the .rt Rust-dialect body with rustc, without running a Rattle prover."""
from pathlib import Path
import os
import subprocess
import tempfile


def build():
    base=Path(__file__).resolve().parent
    header,body=(base/'metrology.rt').read_text(encoding='utf-8').split('\n',1)
    if header!='#![dialect(Rust)]':
        raise ValueError("Unexpected dialect declaration")
    name='metrology.exe' if os.name=='nt' else 'metrology'
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        target=Path(tmp)/name
        (Path(tmp)/'metrology.rs').write_text(body,encoding='utf-8')
        subprocess.run(['rustc',f"--remap-path-prefix={Path.home()}=/user",f"--remap-path-prefix={Path(__file__).resolve().parent}=/wao/worker",'--edition=2021','-Dwarnings','-O','-C','overflow-checks=yes',
                        'metrology.rs','-o',name],check=True,cwd=tmp)
        os.replace(target,base/name)
    print('rustc-compat built:',base/name)


if __name__=='__main__':
    build()

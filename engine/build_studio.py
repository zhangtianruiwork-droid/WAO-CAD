"""Build the Rust-dialect compatibility executable. No proofs are implied."""
from pathlib import Path
import os, subprocess, tempfile
here = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(dir=here) as tmp:
    src = Path(tmp)/'studio.rs'
    for name in ['studio','surface']:
        dialect, code = (here/(name+'.rt')).read_text(encoding='utf8').split('\n', 1)
        if dialect != '#![dialect(Rust)]':
            raise ValueError('Expected Rust dialect')
        (Path(tmp)/(name+'.rs')).write_text(code, encoding='utf8')
    subprocess.run(['rustc',f"--remap-path-prefix={Path.home()}=/user",f"--remap-path-prefix={Path(__file__).resolve().parent}=/wao/worker", '--edition=2021', '-Dwarnings', '-C', 'opt-level=s',
                    '-C', 'panic=abort', '-C', 'strip=symbols', str(src), '-o',
                    str(here/('studio.exe' if os.name=='nt' else 'studio'))], cwd=tmp, check=True)


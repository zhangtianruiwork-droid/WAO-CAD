"""Generate the Windows or Linux compatibility executable from the single .rt source."""
import os
from pathlib import Path
import subprocess
import tempfile


def build():
    base = Path(__file__).resolve().parent
    header, body = (base / "src/main.rt").read_text(encoding="utf-8").split("\n", 1)
    if header != "#![dialect(Rust)]":
        raise ValueError("Unexpected dialect; refusing to strip the header.")
    filename = "wao-check.exe" if os.name == "nt" else "wao-check"
    with tempfile.TemporaryDirectory(dir=base) as temp:
        folder = Path(temp)
        (folder / "wao_check.rs").write_text(body, encoding="utf-8")
        subprocess.run(["rustc",f"--remap-path-prefix={Path.home()}=/user",f"--remap-path-prefix={Path(__file__).resolve().parent}=/wao/worker", "--edition=2021", "-Dwarnings", "-C", "overflow-checks=yes",
                        "-O", "wao_check.rs", "-o", filename], cwd=folder, check=True)
        os.replace(folder / filename, base / filename)
    print("rustc-compat built (no native Rattle verification):", base / filename)


if __name__ == "__main__":
    build()

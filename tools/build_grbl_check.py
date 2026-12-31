"""Build a developer-only, disconnected test parser using the official Grbl sources.

Requires Git, Python 3 and a Visual Studio x64 developer command prompt.
Obtain the reference tree separately as described in POST.md.
No upload, firmware image, controller connection or serial port access.
"""
from pathlib import Path
import argparse
import subprocess
import shutil,hashlib

ROOT=Path(__file__).resolve().parents[1]
EXPECTED='40eb439bf2afc4c6f3003836c396e183ba72c45b'
def build(repo):
    src=(repo/'grbl').resolve()
    # Check a clean, fixed snapshot including headers without trusting repository configuration.
    items=sorted([*src.glob('*.h'),src/'gcode.c',src/'nuts_bolts.c'])
    sha=hashlib.sha256()
    for path in items:
        sha.update(path.name.encode('ascii')+b'\0'+path.read_bytes().replace(b'\r\n',b'\n')+b'\0')
    if sha.hexdigest()!='b6d504eda1c840acff6e70e6d04a6cbecba5427a74307b4a0ad9cfe4ab07b44d':
        raise SystemExit('Use the unmodified Grbl v1.1h.20190825 source checkout')
    compiler=shutil.which('cl.exe')
    if not compiler:
        raise SystemExit('Run in an x64 Visual Studio developer shell with MSVC.')
    d=ROOT/'target'/'grbl-check'
    for n in ['avr/io.h','avr/pgmspace.h','avr/interrupt.h','avr/wdt.h','util/delay.h']:
        f=d/n
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text('#define _delay_ms(x) ((void)0)\n#define _delay_us(x) ((void)0)\n',encoding='ascii')
    subprocess.run([compiler,'/nologo','/TC','/std:c11','/O2','/Gy','/I.','/I'+str(src),
                    str(ROOT/'tools'/'grbl_offline.c'),str(src/'gcode.c'),str(src/'nuts_bolts.c'),
                    '/Fe:parse.exe','/link','/OPT:REF'],check=True,cwd=d)
    sample=b'G17 G21 G40 G49 G54 G80 G90 G94\nM0\nS6000 M3\nG4 P3\nG1 X10 Y-10 Z40 F1900\nM5\nM9\nM2\n'
    out=subprocess.run([d/'parse.exe'],input=sample,check=True,capture_output=True)
    if out.stdout.strip()!=b'5,10,-10,40,1900':
        raise SystemExit('Unexpected parser motion trace')
    print(out.stderr.decode().strip(),EXPECTED)
    print('WAO_GRBL_PARSER='+str(d/'parse.exe'))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source',type=Path,default=ROOT/'target'/'official-grbl')
    build(ap.parse_args().source.resolve())


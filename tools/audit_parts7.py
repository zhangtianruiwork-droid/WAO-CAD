"""Optional reference data generation, requires local SW and PIA. Never distributed.
Run once from the project root. New folder for each run. Rebuilding from the
resulting .SLDPRT trees uses only wao-io and OCCT, without this helper.
"""
import json,os,sys,subprocess,tempfile,winreg
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def compile_generator():
    cls=winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,r'SldWorks.Application\CLSID')
    path=winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,r'CLSID\%s\LocalServer32'%cls).strip()
    home=Path(path[:path.lower().index('.exe')+4].strip('"')).parent
    pia=home/'SolidWorks.Interop.sldworks.dll'
    if not pia.is_file():pia=home/'api'/'redist'/pia.name
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    src=ROOT/'target'/'Cross7.cs'
    exe=src.with_suffix('.exe')
    template=(ROOT/'engine'/'SwBridge.cs').read_text(encoding='utf8')
    helpers=(ROOT/'tools'/'audit_parts7.cs').read_text(encoding='utf8')
    src.write_text(template[:template.index(' static void Work(')]+helpers+template[template.index(' static void MarshalRelease'):],encoding='utf8')
    subprocess.run([csc,'/nologo','/optimize+','/platform:x64','/r:System.Web.Extensions.dll','/link:'+str(pia),'/out:'+str(exe),src],check=True)
    return exe

import shutil,hashlib
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def compare(src,dest):
    tool=compile_generator()
    with tempfile.TemporaryDirectory(prefix='reference7-',dir=ROOT/'target',ignore_cleanup_errors=True) as td:
        hashes={}
        for f in sorted(src.glob('*/*.SLDPRT')):
            if f.parent.name in ('assembly','drawing') or f.stem!=f.parent.name.removesuffix("Return"):continue
            name=f.parent.name+'.SLDPRT'
            hashes[name]=sha(f)
            shutil.copyfile(f,Path(td)/name)
        assert hashes
        r=json.loads(subprocess.check_output([tool],input=json.dumps(dict(folder=td)).encode(),timeout=480))
        for name,h in hashes.items():assert sha(Path(td)/name)==h
        r['sha256']=hashes
        dest.write_text(json.dumps(r,indent=2,ensure_ascii=False),encoding='utf8')
        assert r['ok'],r.get('message')
        for name in sorted(hashes):
            row=r[name];print(name, row.get('openWarnings'),row.get('message'))
            for phase in ('initial','forced'):
                if phase in row:
                    d=row[phase]
                    print(phase,d['faceCount'],d['volume_mm3'],d.get('precisionVolumes'),d['box_mm'][-1],flush=True)
if __name__=='__main__':compare(Path(sys.argv[1]),Path(sys.argv[2]))

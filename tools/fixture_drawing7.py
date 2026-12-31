"""Optional developer fixture. Creates or reads test data using an installed SW under target/draw7."""
import json, os, sys, subprocess, tempfile, winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "target" / "draw7"

def compile_generator():
    TARGET.mkdir(parents=True,exist_ok=True)
    cls=winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,r'SldWorks.Application\CLSID')
    path=winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,r'CLSID\%s\LocalServer32'%cls).strip()
    home=Path(path[:path.lower().index('.exe')+4].strip('"')).parent
    pia=home/'SolidWorks.Interop.sldworks.dll'
    if not pia.is_file():pia=home/'api'/'redist'/pia.name
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    src=TARGET/'Draw7.cs'
    exe=src.with_suffix('.exe')
    template=(ROOT/'engine'/'SwBridge.cs').read_text(encoding='utf8')
    helpers=(ROOT/'tools'/'fixture_drawing7.cs').read_text(encoding='utf8')
    helpers=helpers.replace('// fixture plate creation inserted here',template[template.index('  var m=(IModelDoc2)sw.NewDocument'):template.index('  var a=(IModelDoc2)sw.NewDocument')])
    src.write_text(template[:template.index(' static void Work(')]+helpers+template[template.index(' static void MarshalRelease'):],encoding='utf8')
    subprocess.run([csc,'/nologo','/optimize+','/platform:x64','/r:System.Web.Extensions.dll','/link:'+str(pia),'/out:'+str(exe),src],check=True)
    return exe

if __name__=='__main__':
    exe=compile_generator()
    if len(sys.argv)<2:sys.exit()
    if sys.argv[1]=='--run':
        folder=Path(tempfile.mkdtemp(prefix='views-',dir=TARGET))
        req=dict(folder=str(folder))
    else:
        file=Path(sys.argv[1]).resolve()
        if not file.is_relative_to(TARGET) or file.suffix.lower()!='.slddrw':raise ValueError('Only target/draw7 drawing fixtures')
        folder=file.parent
        req=dict(folder=str(folder),file=file.name)
    print(folder,flush=True)
    result=json.loads(subprocess.check_output([exe],input=json.dumps(req).encode()))
    (folder/'reference.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(result.get("message") or result.get("base") or result.get("after"),flush=True)
    if not result['ok']:sys.exit(1)

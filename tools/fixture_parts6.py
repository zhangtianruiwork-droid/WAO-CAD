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
    src=ROOT/'target'/'Parts6.cs'
    exe=src.with_suffix('.exe')
    template=(ROOT/'engine'/'SwBridge.cs').read_text(encoding='utf8')
    helpers=(ROOT/'tools'/'fixture_parts6.cs').read_text(encoding='utf8')
    src.write_text(template[:template.index(' static void Work(')]+helpers+template[template.index(' static void MarshalRelease'):],encoding='utf8')
    subprocess.run([csc,'/nologo','/optimize+','/platform:x64','/r:System.Web.Extensions.dll','/link:'+str(pia),'/out:'+str(exe),src],check=True)
    return exe

if __name__=='__main__':
    exe=compile_generator()
    if '--run' in sys.argv:
        folder=Path(tempfile.mkdtemp(prefix='parts6-',dir=ROOT/'target'))
        print(folder,flush=True)
        req=dict(folder=str(folder))
        if '--extra' in sys.argv:req['extra']=True
        result=json.loads(subprocess.check_output([exe],input=json.dumps(req).encode()))
        print(result,flush=True)
        (folder/'reference.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
        if not result['ok']:sys.exit(1)
        for file in folder.glob('*.SLDPRT'):
            target=folder/file.stem
            target.mkdir()
            file.rename(target/file.name)
            req=dict(folder=str(target),file=file.name)
            response=json.loads(subprocess.check_output([ROOT/'engine'/'wao-io.exe'],input=json.dumps(req).encode()))
            print(file.name,response.get('ok'),str(response.get('message',''))[:140])

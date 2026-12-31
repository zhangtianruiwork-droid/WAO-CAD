"""Create or audit only synthetic native test fixtures in disposable local folders.
Requires licensed SOLIDWORKS 2026 and Windows .NET Framework C# compiler.
"""
import json,os,sys,tempfile,time,subprocess,shutil,hashlib,winreg
from pathlib import Path
root=Path(__file__).resolve().parents[1]
work=root/'target/nest7'
work.mkdir(exist_ok=True,parents=True)
def build():
    cls=winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,r'SldWorks.Application\CLSID')
    path=winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,r'CLSID\%s\LocalServer32'%cls).strip()
    home=Path(path[:path.lower().index('.exe')+4].strip('"')).parent
    pia=home/'SolidWorks.Interop.sldworks.dll'
    if not pia.is_file():pia=home/'api'/'redist'/pia.name
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    shared=(root/'engine/SwBridge.cs').read_text(encoding='utf8')
    output=shared[:shared.index(' static void Fixture(')]
    output+=' static void MakePlate(){\n'+shared[shared.index('  var m=(IModelDoc2)sw.NewDocument(Template(1)'):shared.index('  var a=(IModelDoc2)sw.NewDocument(Template(2)')]+' }\n'
    output+=(root/'tools/fixture_nest7.cs').read_text(encoding='utf8')
    output+=shared[shared.index(' static void MarshalRelease()'):]
    src=work/'NestFixture.cs'
    exe=work/'NestFixture.exe'
    src.write_text(output,encoding='utf8')
    subprocess.run([csc,'/nologo','/optimize+','/platform:x64','/r:System.Web.Extensions.dll','/link:'+str(pia),'/out:'+str(exe),src],cwd=root,check=True)
    return exe
def test(action,folder,files):
    exe=build()
    if action=='build':return
    if action in ('create','planes','coupled'):folder.mkdir(exist_ok=False)
    else:assert action=='audit' and folder.is_dir()
    if action=='coupled' and not files:files=['Coupled.SLDASM']
    if action=='planes' and not files:files=['Flush.SLDASM','Spacing.SLDASM','Slide.SLDASM']
    names=files or ['Chain.SLDASM','Block.SLDASM','Unit.SLDASM','Tray.SLDASM','Nest.SLDASM']
    with tempfile.TemporaryDirectory(dir=work,ignore_cleanup_errors=True) as tmp:
        isolated=Path(tmp)
        if action=='audit':
            for f in folder.glob('*.SLD*'):
                if f.suffix.lower() in ('.sldprt','.sldasm'):shutil.copyfile(f,isolated/f.name)
        else:isolated=folder
        payload=dict(folder=str(isolated.resolve()),action=action,files=','.join(names))
        p=subprocess.run([exe],input=json.dumps(payload).encode(),capture_output=True,check=True,timeout=240)
        r=json.loads(p.stdout)
        print('SW',r['revisionNumber'] if 'revisionNumber' in r else '?')
        for f in names:
            if f in r:
                a=r[f]
                a['sha256']=hashlib.sha256((folder/f).read_bytes()).hexdigest()
                print(f,len(a['before']['components']),a['warnings'],a['rebuilt'])
        (folder/'audit.json').write_text(json.dumps(r,indent=2,ensure_ascii=False),encoding='utf8')
        assert r['ok'],r.get('message')
if __name__=='__main__':test(sys.argv[1],Path(sys.argv[2]).resolve(),sys.argv[3:])

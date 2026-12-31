"""Compile only the Windows COM adapter. Use the PIA from a locally installed SDK."""
from pathlib import Path
import winreg,subprocess,os
base=Path(__file__).resolve().parents[1]
if 'WAO_SW_DIR' in os.environ:
    home=Path(os.environ['WAO_SW_DIR'])
else:
    cls=winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,r'SldWorks.Application\CLSID')
    path=winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,r'CLSID\%s\LocalServer32'%cls).strip()
    home=Path(path[:path.lower().index('.exe')+4].strip('"')).parent
pia=home/'SolidWorks.Interop.sldworks.dll'
if not pia.is_file():pia=home/'api'/'redist'/pia.name
csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
import sys
src=base/'engine'/'SwBridge.cs'
exe=base/'engine'/'SwBridge.exe'
if '--fixture' in sys.argv:
    code=src.read_text(encoding='utf8')
    code=code.replace('string p=Dest("Plate.SLDPRT");SaveAs(m,p);',
        'string orig=m.ConfigurationManager.ActiveConfiguration.Name;m.AddConfiguration3("QA-config","","",0);Require(m.ShowConfiguration2(orig),"default configuration");string p=Dest("Plate.SLDPRT");SaveAs(m,p);')
    code=code.replace('SaveAs(dr,Dest("Plate.SLDDRW"));',
        'string original=Sheet(dr).GetName();Require(dd.NewSheet3("QA-sheet",12,13,1,1,true,"",.42,.297,""),"second sheet");Require(dd.ActivateSheet(original),"first sheet");SaveAs(dr,Dest("Plate.SLDDRW"));')
    (base/'target').mkdir(exist_ok=True)
    src=base/'target'/'SwFixture.cs'
    src.write_text(code,encoding='utf8')
    exe=base/'target'/'SwFixture.exe'
subprocess.run([csc,'/nologo','/optimize+','/platform:x64','/r:System.Web.Extensions.dll','/link:'+str(pia),'/out:'+str(exe),src],cwd=base,check=True)

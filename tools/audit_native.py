"""Independent SOLIDWORKS readback of generated QA samples, on disposable copies."""
from pathlib import Path
import json, hashlib, tempfile, sys, subprocess, time
def audit(src):
    src=Path(src)
    assert src.suffix.lower() in {'.sldprt','.sldasm','.slddrw'}
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(dir=root/'target',prefix='check-sw-',ignore_cleanup_errors=True) as work:
        for i in range(60):
            if b'sldworks.exe' not in subprocess.check_output(['tasklist','/FI','IMAGENAME eq SLDWORKS.exe','/NH']).lower():break
            time.sleep(1)
        else:raise RuntimeError('Active instance. Aborted.')
        data=src.read_bytes()
        copy=Path(work)/src.name
        copy.write_bytes(data)
        if src.suffix.lower()!='.sldprt':
            for p in src.parent.iterdir():
                if p.suffix.lower()=='.sldprt':(Path(work)/p.name).write_bytes(p.read_bytes())
        p=subprocess.run([root/'engine'/'SwBridge.exe'],input=json.dumps({'folder':work,'file':src.name,'action':'audit','export':'yes'}).encode(),capture_output=True,check=True,timeout=200)
        r=json.loads(p.stdout)
        assert r.get('ok') and r['fullRebuild'] and copy.read_bytes()==data and src.read_bytes()==data,r
        r['tested_sha256']=hashlib.sha256(data).hexdigest()
        return r
if __name__=='__main__':
    for s in sys.argv[1:]:
        r=audit(s)
        Path(s+'.audit.json').write_text(json.dumps(r,indent=2,ensure_ascii=False),encoding='utf8')
        print(s,r.get('volume_mm3'),r.get('components'),r.get('sheets'),r['features'][-2:],r['openWarnings'],flush=True)
"""Offline migration from a 6.x native archive including continued edits."""
import sys,tempfile,subprocess,os,json,hashlib
from pathlib import Path
old,new,src=[Path(x).resolve() for x in sys.argv[1:4]]
def call(exe,home,*args,payload=None,expected=True):
    p=subprocess.run([exe,*args],input=None if payload is None else json.dumps(payload).encode(),env={**os.environ,'WAO_HOME':str(home),'AXIS_HOME':str(home)},capture_output=True,timeout=220)
    assert (p.returncode==0)==expected,p.stderr[:280].decode(errors='replace')
    return json.loads(p.stdout) if expected else None
def snapshot(path):
    return {str(x.relative_to(path)):hashlib.sha256(x.read_bytes()).hexdigest() for x in path.rglob('*') if x.is_file()}
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    before=Path(tmp)/'v6'
    after=Path(tmp)/'v7'
    opened=call(old,before,'--open-native','old',src)
    v=call(old,before,'--call','native_commit',payload=dict(id='old',base='N0001',edit=dict(type='dimension',name='D1@AxisBase',value=18)))
    assert opened['ok'] and v['revision']=='N0002' and not v['stale']
    original=snapshot(before/'projects')
    stat=call(new,after,'--import-v6',before)
    assert stat['native_archives']==2
    assert all(snapshot(after/'projects').get(k)==d for k,d in original.items() if not k.startswith('native-stage'))
    call(new,after,'--import-v6',before,expected=False)
    r=call(new,after,'--call','native_commit',payload=dict(id='old',base='N0002',edit=dict(type='dimension',name='D1@AxisBase',value=15)))
    assert r['ok'] and r['cache']['status']=='refreshed' and r['nativeVolume']==48000 and r['revision']=='N0003',r.get('message')
    assert call(new,after,'--call','native_verify',payload=dict(id='old',revision='N0002'))['ok']
    assert original==snapshot(before/'projects')
    print('PASS v6 import, no overwrites and continued editing',r['revision'],r['nativeVolume'])

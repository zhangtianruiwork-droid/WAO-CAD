"""Exercise the published standalone package with stale 5.x files and multi-view samples."""
import hashlib,json,os,sys,tempfile,subprocess,shutil
from pathlib import Path
from test_assembly6 import RENAMES,SHIFT
exe,old,pack,dest=map(lambda a:Path(a).resolve(),sys.argv[1:5])
dest.mkdir(parents=True,exist_ok=True)
report={}
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def cli(*args,expect=True):
    p=subprocess.run([exe,*args],env=env,check=True,capture_output=True,timeout=240)
    r=json.loads(p.stdout)
    assert r['ok']==expect,(args,r.get('message'))
    return r
def api(action,expect=True,**k):return cli('--call','native_'+action,json.dumps(k),expect=expect)
def opened(project,p,*refs):
    r=cli('--open-native',project,p,*refs)
    assert r['engine']=='rust' and r['hashes'][p.name]==sha(p) and r['revision']=='N0001'
    return r
def commit(project,edit,expect=True,base='N0001'):
    return api('commit',expect,id=project,base=base,edit=edit)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    env={**os.environ,'WAO_HOME':tmp}
    root=Path(tmp)/'projects/native'
    for p in sorted(old.glob('*/*.SLDPRT')):
        key=p.stem.lower()
        if key!=p.parent.name.lower():continue
        a=opened(key,p)
        assert a['stale'] and a['cache']['status']=='outdated'
        v=commit(key,dict(type='repair'))
        assert v['cache']['status']=='refreshed'
        assert not v['stale'] and v['verified'] and abs(v['nativeVolume']-a['rebuild']['volume'])<1e-4
        assert all(a[k]==v[k] for k in ['records','configurations','dimensions','sketches'])
        commit(key,dict(type='repair'),False,'N0002')
        path=root/key/'N0002'/p.name
        assert api('verify',id=key)['revision']=='N0002'
        assert sha(path)==v['hashes'][p.name] and sha(root/key/'N0001'/p.name)==sha(p)
        shutil.copy(path,dest/p.name)
        again=opened(key+'again',dest/p.name)
        assert not again['stale'] and again['nativeVolume']==v['nativeVolume']
        report[key]=dict(cache=v['cache'],sha256=sha(path))
        print('PASS repair',key,a['nativeVolume'],v['nativeVolume'],flush=True)
    assert {'mount','plate'}<=set(report)
    for p in sorted(pack.glob('*.SLD*')):
        if p.suffix.upper() not in ['.SLDASM','.SLDDRW']:continue
        ident=p.stem.lower()+'doc'
        ref=pack/'Plate.SLDPRT'
        a=opened(ident,p,ref)
        if p.suffix.upper()=='.SLDASM':
            group=a['translation_groups']['Plate-4' if ident=='linedoc' else 'Plate-3']
            assert len(group)==(2 if ident=='lockdoc' else 1)
            edit=dict(type='translate',name=group[0],value=SHIFT)
            v=commit(ident,edit)
            assert v['position_cache_verified'] and not v['stale']
            for c in v['components']:
                before=next(k for k in a['components'] if k['name']==c['name'])
                diff=[y[3]-x[3] for x,y in zip(before['transform'][:3],c['transform'][:3])]
                assert max(abs(i-j) for i,j in zip(diff,SHIFT if c['name'] in group else [0]*3))<1e-6
        else:
            commit(ident,dict(type='sheets',changes=[RENAMES[0],dict(name='QA-other',value='QA-panel')]),False)
            v=commit(ident,dict(type='sheets',changes=RENAMES))
            assert v['sheets'][1:]==[r['value'] for r in RENAMES]
            assert len(v['drawing_views'])==len(a['drawing_views'])>=3
        path=root/ident/'N0002'/p.name
        assert sha(root/ident/'N0002'/ref.name)==sha(ref)
        out=dest/'sets';out.mkdir(exist_ok=True)
        for src in [path,ref]:shutil.copy(src,out/src.name)
        again=opened(ident+'again',out/p.name,out/ref.name)
        assert api('verify',id=ident)['revision']=='N0002'
        keys=['components','mates','assembly_box_mm','sheets','drawing_views','sheet_formats']
        assert all(v.get(k)==again.get(k) for k in keys)
        report[ident]=dict(sha256=sha(path),**{k:v[k] for k in keys if k in v})
        print('PASS',p.name,v['writeReport'],flush=True)
    drw=pack/'Plate.SLDDRW'
    v=opened('scale',drw,pack/'Plate.SLDPRT')
    for i,n,d in [(1,1,2),(0,3,1),(2,1,1)]:
        v=commit('scale',dict(type='sheetScale',name=v['sheets'][i],numerator=n,denominator=d),base=v['revision'])
        assert v['sheet_formats'][i]['scale']==[n,d]
    output=dest/'scale';output.mkdir(exist_ok=True)
    for src in [root/'scale'/'N0004'/drw.name,pack/'Plate.SLDPRT']:shutil.copy(src,output/src.name)
    chk=opened('checkscale',output/drw.name,output/'Plate.SLDPRT')
    assert [s['scale'] for s in chk['sheet_formats']]==[[3,1],[1,2],[1,1]]
    assert chk['drawing_views']==v['drawing_views']
    report['scale']=dict(sha256=sha(output/drw.name),formats=v['sheet_formats'])
    print('PASS scale',v['sheet_formats'],flush=True)
    assert not list(Path(tmp).rglob('SwBridge.exe'))
    assert not (root.parent/'R0001').exists()
(dest/'results.json').write_text(json.dumps(dict(exe=sha(exe),results=report),indent=2,ensure_ascii=False),encoding='utf8')

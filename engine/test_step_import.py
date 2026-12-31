"""STEP-derived feature workflows under the same worker used in production."""
import hashlib, math, os, tempfile, zipfile
from pathlib import Path
import studio

def call(op,good=True,**kw):
    out=studio.dispatch('studio_'+op,dict(id='derived',**kw))
    assert out['ok']==good,(op,out.get('message'))
    return out

def seed(raw):
    digest=hashlib.sha256(raw).hexdigest()
    path=studio.ROOT.parent/'imports'
    path.mkdir(exist_ok=True)
    (path/(digest+'.step')).write_bytes(raw)
    return dict(op='add',shape='step',asset=digest,name='导入实体')

def run():
    import kernel as k
    # Build source fixtures locally, no user drawings needed.
    k.export(k.cylinder(40,0,10),'one.step')
    k.export(k.compound([k.cylinder(20,0,10),k.cylinder(12,0,10,40,0)]),'two.step')
    raw=Path('one.step').read_bytes()
    base=seed(raw)
    bad=seed(b'not a model')
    multiple=seed(Path('two.step').read_bytes())
    large=seed(b'0'*(12*1024*1024+1))
    box=dict(op='add',shape='box',w=30,d=40,h=2)
    hole=dict(op='cut',shape='cylinder',diameter=10,h=12,z=-1)
    for case in [[{**base,'asset':'../one.step'}],[dict(base,path='one.step')],
                 [dict(base,asset='f'*64)],[box,base],[large],[multiple],[bad]]:
        call('commit',False,features=case)
    v=call('preview',features=[base],mesh=True)
    assert v['mesh']['flange']['positions'] and math.isclose(v['report']['volume_mm3'],4000*math.pi)
    first=call('commit',features=[base,hole])
    assert first['revision']=='P0001' and math.isclose(first['report']['volume_mm3'],3750*math.pi)
    paths=call('exports')['files']
    assert Path(paths['source.step']).read_bytes()==raw
    with zipfile.ZipFile(paths['project.zip']) as z: assert z.read('source.step')==raw
    # Preserved originals support editing and restoration independently of cache files.
    (studio.ROOT.parent/'imports'/(base['asset']+'.step')).write_bytes(b'bad source')
    assert not studio.dispatch('studio_preview',dict(id='tamper',features=[base]))['ok']
    changed=call('commit',base='P0001',features=[base,dict(hole,diameter=14)])
    assert math.isclose(changed['report']['volume_mm3'],3510*math.pi)
    restored=call('restore',base='P0002',revision='P0001')
    assert restored['features']==[base,hole]
    assert call('verify')['step']['source_sha256']==base['asset']
    Path(call('exports')['files']['source.step']).write_bytes(b'tampered')
    call('verify',False)
    print('STEP import, cut, archive, edits, restore, recheck, invalid inputs and file integrity passed.',flush=True)

if __name__=='__main__':
    here=Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            os.chdir(tmp)
            studio.ROOT=Path(tmp).resolve()/'studio'
            run()
        finally:
            os.chdir(here)


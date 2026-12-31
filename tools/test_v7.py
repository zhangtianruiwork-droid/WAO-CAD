"""End-to-end native tests via the packaged Windows application, without COM.
python -B tools/test_v7.py EXE sample-root fresh-output-dir
sample-root/{parts,assembly,drawing} contain the supplied original documents.
"""
from pathlib import Path
from urllib.parse import quote
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import json,sys,hashlib,math,io
import test_studies as t
from test_native import request

def sha(b):return hashlib.sha256(b).hexdigest()
exe,fixtures,out=[Path(a).resolve() for a in sys.argv[1:4]]
out.mkdir(exist_ok=False,parents=True)
report=dict(exe=sha(exe.read_bytes()),checks={})
def record(name,**rows):
    report['checks'][name]=rows
    (out/'results.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    print('PASS',name,flush=True)
def open_set(ident,*paths):
    for p in paths:request('/native-upload',p.read_bytes(),**{'X-Project':ident,'X-File':quote(p.name)})
    return request('/native-open',dict(id=ident,file=paths[0].name,files=[p.name for p in paths]))
def edit(r,ok=True,**op):
    return t.api('native_commit',expected=ok,id=r['id'],base=r['revision'],edit=op)
def export(r,folder):
    base='/native/'+r['id']+'/'+r['revision']+'/'
    t.api('native_verify',id=r['id'],revision=r['revision'])
    folder.mkdir()
    data=t.http(base+'package.zip')[2]
    with ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        for f,h in r['hashes'].items():
            raw=z.read(f)
            assert h==sha(raw)
            if f.lower().endswith(('.sldprt','.sldasm','.slddrw','.svg','.dxf','.step')):
                (folder/f).write_bytes(raw)
                if f.startswith('views.'):assert t.http(base+f)[2]==raw
    return folder/r['file']

def test_part(tag,depth,end_faces,donor=None):
    key=tag.lower()
    src=fixtures/'parts'/(tag+'.SLDPRT')
    others=[fixtures/'parts'/(donor+'.SLDPRT'),fixtures/'parts'/'Oval.SLDPRT'] if donor else []
    a=open_set(key,src,*others)
    assert a.get('rebuild',{}).get('ok'),a.get('rebuildWarning')
    assert a['cache']['status']=='volume_matched',a['cache']
    op=dict(type='dimension',name='D1@AxisBase',value=depth)
    if donor:
        edit(a,False,**op)
        edit(a,False,**op,variant='Oval.SLDPRT')
        edit(a,False,**op,variant='../'+donor+'.SLDPRT')
        assert t.api('native_inspect',id=key)['revision']=='N0001'
        op['variant']=donor+'.SLDPRT'
    b=edit(a,**op)
    assert not b['stale'] and b['verified'] and b['revision']=='N0002'
    assert b['rebuild']['faces']==end_faces and a['records']==b['records']
    assert b['cache']['status']=='refreshed' and b['rebuild']['step_error_mm3']<1e-4
    if donor:assert b['cache']['topology']['to_faces']==end_faces
    export_path=export(b,out/tag)
    again=open_set(key+'back',export_path)
    assert again['cache']['status']=='volume_matched' and not again['stale']
    assert again['dimensions']==b['dimensions'] and again['records']==b['records']
    assert again['rebuild']['faces']==end_faces
    assert abs(again['rebuild']['volume']-b['nativeVolume'])<1e-4
    assert a['hashes'][src.name]==sha(src.read_bytes())
    assert t.http('/native/'+key+'/N0001/primary')[2]==src.read_bytes()
    if tag.startswith('Row'):assert abs(b['nativeVolume']-(3200*depth-27*math.pi*min(depth,14)))<1e-4
    if tag=='Oval':assert abs(b['nativeVolume']-1000*math.pi*depth)<1e-4
    if donor and tag in ('Wave','Row'):
        c=edit(b,type='dimension',name='D1@AxisBase',value=11,variantRevision='N0001')
        assert c['cache']['topology']['source']=='N0001' and c['cache']['topology']['reference_sha256']==a['hashes'][src.name]
        assert c['rebuild']['faces']==a['rebuild']['faces']
        assert not any('axis-reference' in n for n in c['hashes'])
        z=export(c,out/(tag+'Return'))
        again=open_set(key+'return',z)
        assert again['rebuild']['faces']==a['rebuild']['faces'] and not again['stale']
        record(tag+'Return',volume_mm3=c['nativeVolume'],old_faces=end_faces,faces=again['rebuild']['faces'],cache=c['cache'])
    record(tag,volume_mm3=b['nativeVolume'],old_faces=a['rebuild']['faces'],faces=end_faces,depth=depth,
           step_error_mm3=b['rebuild']['step_error_mm3'],sha256=sha(export_path.read_bytes()),
           cache=b['cache'],primary_only_reopen=True)

def test_drawing():
    path=fixtures/'drawing'
    r=open_set('drawing',path/'Plate.SLDDRW',path/'Plate.SLDPRT')
    ds=r['drawing_dimensions']
    assert r['drawing_linked_editable'] and len(ds)==2
    d=next(x for x in ds if x['view']=='TopAxis')
    link=next(x for x in r['drawing_links'] if x['view']=='TopAxis')
    edit(r,False,type='drawingTolerance',name=d['name'],lower_mm=.6,upper_mm=-.4)
    b=edit(r,type='drawingTolerance',name=d['name'],lower_mm=-.29,upper_mm=.31)
    a=edit(b,type='drawingRefresh',model='Plate.SLDPRT',partEdit=dict(type='dimension',name=link['driver_name'],value=17))
    assert a['linked_part']['sha256']==a['hashes']['Plate.SLDPRT']!=r['hashes']['Plate.SLDPRT']
    path=export(a,out/'drawing')
    for f in ['views.svg','views.dxf']:assert (path.parent/f).stat().st_size>200
    back=open_set('drawingback',path,path.with_name('Plate.SLDPRT'))
    d=next(x for x in back['drawing_dimensions'] if x['view']=='TopAxis')
    for k,v in dict(nominal_mm=17,upper_mm=.31,lower_mm=-.29,model_mm=17).items():assert abs(d[k]-v)<1e-6,d
    assert not back['drawing_refreshable']
    record('drawing',links=back['drawing_links'],dims=back['drawing_dimensions'],hashes=a['hashes'])

def test_nest():
    r=open_set('assembly',*[fixtures/'assembly'/n for n in ('Nest.SLDASM','Block.SLDASM','Unit.SLDASM','Plate.SLDPRT')])
    assert r['leaf_instances']==12 and r['assembly_depth']==3
    xyz=[32,-4,11]
    a=edit(r,type='translate',name='Block-2',value=xyz)
    assert a['assembly_solver']['residual_mm']<1e-6
    path=export(a,out/'assembly')
    back=open_set('assemblyback',path,*[path.with_name(n) for n in ('Block.SLDASM','Unit.SLDASM','Plate.SLDPRT')])
    assert back['assembly_tree']==a['assembly_tree']
    moved=0
    for start,end in zip(r['assembly_tree'],back['assembly_tree']):
        delta=[b[3]-a[3] for a,b in zip(start['world'],end['world'])]
        if math.dist(delta,[0,0,0])>1e-6:
            assert math.dist(delta,xyz)<1e-6
            moved+=1
    assert moved==15,moved
    record('assembly',solver=back['assembly_solver'],moved=moved,leaf_instances=back['leaf_instances'],hashes=a['hashes'])

with TemporaryDirectory(prefix='axis7-system-',ignore_cleanup_errors=True) as tmp,t.server(exe,Path(tmp)):
    assert not list(Path(tmp).rglob('SwBridge.exe'))
    jobs=dict(Spline=lambda:test_part('Spline',17.5,6),Oval=lambda:test_part('Oval',11,3),
              Row=lambda:test_part('Row',16,12,'RowDeep'),Wave=lambda:test_part('Wave',16,8,'WaveDeep'),
              RowDeep=lambda:test_part('RowDeep',10,9,'Row'),WaveDeep=lambda:test_part('WaveDeep',11,7,'Wave'),
              drawing=test_drawing,assembly=test_nest)
    errors=[]
    for name in sys.argv[4:] or jobs:
        try:jobs[name]()
        except Exception as error:
            import traceback
            traceback.print_exc()
            errors.append(name)
    assert not errors,errors

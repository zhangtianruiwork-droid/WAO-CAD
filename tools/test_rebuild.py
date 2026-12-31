"""Validate rebuilt cadmpeg timelines, without launching any CAD product.
runtime\python.exe -B -X utf8 tools\test_rebuild.py [Plate.SLDPRT.json Mount.SLDPRT.json]
If the two private fixtures are missing, only synthetic tests run.
"""
import copy,json,math,sys,tempfile
from pathlib import Path
import native_model
ROOT=Path(__file__).resolve().parents[1]

def indexed(items):return {v['id']:v for v in items}
def near(a,b,rel=1e-9):assert math.isclose(a,b,rel_tol=rel,abs_tol=1e-7),(a,b)

def invoke(design,success=True):
    with tempfile.TemporaryDirectory(prefix='axis-rebuild-') as tmp:
        folder=Path(tmp)
        file=folder/'design.json'
        raw=json.dumps(dict(design=design,diagnostics=[],writeReport={}),ensure_ascii=False).encode()
        file.write_bytes(raw)
        try:
            result=native_model.rebuild(folder)
        except ValueError as exc:
            assert not success,str(exc)
            assert not (folder/'WAO.step').exists() and not (folder/'preview.json').exists()
            return None
        assert success and result['ok'] and result['solids']==1 and result['step_error_mm3']<1e-4
        assert sum(result['surface_counts'].values())==result['faces']
        assert all(len(v)==3 and all(map(math.isfinite,v)) for v in result['vertices_mm'])
        assert len(result['inertia_mm5'])==6 and len(result['centroid_mm'])==3
        assert file.read_bytes()==raw
        assert (folder/'WAO.step').read_bytes().startswith(b'ISO-10303-21;')
        tris=json.loads((folder/'preview.json').read_bytes())['triangles']
        assert 0<len(tris)==result['triangles']<=30000
        assert all(len(row)==9 and all(math.isfinite(v) for v in row) for row in tris)
        return result

def load(file):
    obj=json.loads(Path(file).read_bytes())
    assert obj['units']['length']=='millimeter'
    return obj['design']

def actual(plate_path,mount_path):
    plate=load(plate_path)
    a=invoke(plate)
    assert a['size']==[80,40,12] and len(a['features'])==1 and a['features'][0]['shape']=='box'
    assert len(a['vertices_mm'])==8 and a['surface_counts']=={'plane':6}
    assert sorted(v['z'] for v in a['horizontal_mm'])==[0.,12.]
    for f in a['horizontal_mm']:
        near(f['area'],3200)
        assert f['xy']==[-40.,-20.,40.,20.]
    near(math.dist(a['centroid_mm'],[0.,0.,6.]),0.)
    for q,j in zip(a['inertia_mm5'],[5580800.,20940800.,25600000.,0.,0.,0.]):near(q,j)
    near(a['volume'],38400.)
    plate['parameters'][0]['value']['value']=17.5
    changed=invoke(plate)
    assert changed['size']==[80,40,17.5]
    near(changed['volume'],80*40*17.5)
    print('PASS Plate',a['size'],a['volume'],'driver at 17.5 mm',changed['volume'],flush=True)
    mount=load(mount_path)
    m=invoke(mount)
    assert m['size']==[150,90,30] and len(m['operations'])==14 and len(m['features'])==15 and m['features'][1]['op']=='fillet'
    bottoms=[f for f in m['horizontal_mm'] if math.isclose(f['z'],15.)]
    assert len(bottoms)==6 and len({tuple(f['xy']) for f in bottoms})==6
    for f in bottoms:near(f['area'],4*math.pi)
    v=(150*90-(4-math.pi)*10**2)*12+math.pi*(33**2*18-18**2*30-(24**2-18**2)*7-4*5**2*12-6*2**2*15)
    near(m['volume'],v)
    original=181572.47580654884  # Reference 4.0 mounting plate BRep report (mm^3).
    near(m['volume'],original)
    # Shift the start of the recess. The model above the old top plane is empty.
    params=indexed(mount['parameters'])
    op=next(x['definition']['operation']['value'] for x in mount['features'] if x['name']=='AXIS_04_Cut')
    params[op['origin']['value']['value']]['value']['value']=24.
    moved=invoke(mount)
    near(moved['volume'],original+math.pi*(24**2-18**2))
    assert moved['features'][4]['z']==24.
    print('PASS Mount',m['size'],m['volume'],'difference from 4.0',abs(m['volume']-original),'shifted recess',moved['volume'],flush=True)

def synthetic():
    def xyz(x,y,z):return dict(x=x,y=y,z=z)
    plane=dict(origin=xyz(10,20,30),x_axis=xyz(1,0,0),y_axis=xyz(0,1,0),z_axis=xyz(0,0,1))
    def entity(typ,**value):
        return dict(sketch='profile',definition=dict(kind='free',value=dict(kind=typ,value=value)))
    q=[dict(u=u,v=v) for u,v in ((0,0),(40,0),(0,30))]
    edges=[entity('line',start=q[0],end=q[1]),entity('line',start=q[2],end=q[0]),entity('line',start=q[2],end=q[1])]
    edges.append(entity('circle',center={'u':5,'v':6},radius=2))
    extrude=dict(profile=dict(picks=dict(kind='named',value=[dict(target=dict(kind='sketch',value='profile'))])),
        direction=dict(kind='profile_normal'),origin=dict(kind='offset',value=dict(kind='number',value=5)),
        span=dict(kind='between',start=dict(kind='at_origin'),end=dict(kind='amount',value=dict(kind='number',value=-7))),
        output=dict(body=dict(kind='solid'),boolean=dict(kind='new_body')))
    d=dict(parameters=[],features=[dict(id='base',name='synthetic',definition=dict(operation=dict(kind='extrude',value=extrude)))],
        containers=[dict(kind='ordered',value=dict(members=[dict(kind='feature',value='base')]))],
        sketches=[dict(id='profile',solve=dict(status='current'),plane=dict(resolved=plane))],sketch_entities=edges)
    a=invoke(d)
    near(a['volume'],(600-4*math.pi)*7)
    assert a['size']==[40,30,7] and len(a['features'])==2 and a['features'][0]['shape']=='polygon'
    # Right triangle prism has negative xy covariance. Its centroidal
    # off-diagonal moment is positive; the sign flips if x is mirrored.
    simple=json.loads(json.dumps(d))
    simple['sketch_entities'].pop()
    prism=invoke(simple)
    near(math.dist(prism['centroid_mm'],[10+40/3,30,31.5]),0.)
    near(prism['inertia_mm5'][3],600*7*40*30/36)
    for e in simple['sketch_entities']:
        v=e['definition']['value']['value']
        for key in ('start','end'):v[key]['u']*=-1
    near(invoke(simple)['inertia_mm5'][3],-600*7*40*30/36)
    # Endpoints are signed distances against and along the profile normal.
    two=copy.deepcopy(simple)
    sweep=two['features'][0]['definition']['operation']['value']
    sweep['span']['start']=dict(kind='amount',value=dict(kind='literal',value=3))
    sweep['span']['end']=dict(kind='amount',value=dict(kind='literal',value=8))
    sweep['direction']['reversed']=True
    both=invoke(two)
    near(both['volume'],600*11)
    near(both['bbox'][2],17)
    near(both['bbox'][5],28)
    plane.update(y_axis=xyz(0,0,1),z_axis=xyz(0,-1,0))
    b=invoke(d)
    near(a['volume'],b['volume']);assert b['size']==[40,7,30] and b['features'] is None
    bad=copy.deepcopy(d);bad['sketch_entities'].pop(0);invoke(bad,False)
    bad=copy.deepcopy(d);bad['features'][0]['definition']['operation']['kind']='loft';invoke(bad,False)
    bad=copy.deepcopy(d);bad['features'][0]['definition']['operation']['value']['draft']=1;invoke(bad,False)
    bad=copy.deepcopy(d);bad['sketch_entities'][0]['definition']['value']['kind']='spline';invoke(bad,False)
    bad=copy.deepcopy(d);bad['containers'][0]['kind']='unordered';invoke(bad,False)
    print('PASS nested cut loop, reversed endpoints, custom plane, negative depth and unsupported operations')

def equations():
    from native_equations import Parameters
    def param(key,val,text,refs=None):
        return dict(id=key,kind=dict(kind='quantity',value=dict(length=1,angle=0)),
                    value=dict(kind='number',value=val),definition=dict(kind='expression',
                    value=dict(kind='neutral',value=dict(text=text,measures=[],refs=[
                    dict(target=dict(kind='parameter',value=r)) for r in (refs or [])]))))
    p=param('depth',4,'4[mm]')
    q=param('offset',0,'-($0 * 2 - 1[cm]) / 2',['depth'])
    r=param('length',0,'$0 + $1 + 1[in]',['depth','offset'])
    drive=dict(kind='parameter',value='length')
    params=Parameters(indexed([p,q,r]))
    near(params.scalar(drive),30.4)
    assert len(params.equations)==2 and all(e['changed'] for e in params.equations)
    for expr,refs in [('$0 * 2',['length']),('$0 / 0',['depth']),('$0 + 90[deg]',['depth']),
                      ('$2',['depth']),('$0',['unknown']),('1e999[mm]',[]),('run(7)',[]),
                      ('3[mm] +',[]),('('*40+'2[mm]'+')'*40,[])]:
        bad=param('length',9,expr,refs)
        try:Parameters(indexed([p,bad])).scalar(drive)
        except ValueError:pass
        else:raise AssertionError('unsafe fallback to cached equation value: '+expr)
    print('PASS unit conversion, nested arithmetic, cycles, missing refs, syntax and dimension errors')

if __name__=='__main__':
    paths=list(map(Path,sys.argv[1:])) or [ROOT/'target'/f for f in ['Plate.SLDPRT.json','AXIS-CAD-4.0-Mount.SLDPRT.json']]
    if len(sys.argv)>1 or all(p.is_file() for p in paths):actual(*paths)
    else:print('Private native samples not supplied. Running synthetic checks only.')
    synthetic()
    equations()


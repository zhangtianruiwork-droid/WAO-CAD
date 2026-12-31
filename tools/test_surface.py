"""Run in the private runtime with --engine, or in CPython with a path to the packaged EXE."""
import copy, math, json, os, sys, tempfile, zipfile
from pathlib import Path

def close(a,b,eps=1e-7):
    assert math.isclose(a,b,abs_tol=eps,rel_tol=eps),(a,b)

def run(api):
    desc=api('studio_describe')['nurbs']
    example=desc['example']
    def feature(s):return {'shape':'nurbs','op':'add','surface':s}
    def evaluate(s,**extra):return api('studio_surface',surface=s,**extra)
    center=evaluate(example)['analysis']
    close(center['point'][2],40/3)
    close(center['gaussian_per_mm2'],0.00015625)
    flat=copy.deepcopy(example)
    flat['poles'][1][1]=[0,0,0,1]
    flat['trim']=[.1,.9,.2,.7]
    r=api('studio_preview',id='plate',features=[feature(flat)],mesh=True)
    close(r['report']['volume_mm3'],120*.8*80*.5*5)
    assert r['report']['step']['valid']
    if sys.argv[1]=='--engine':assert r['mesh']['flange']['normals']
    else:assert 'mesh' not in r  # Public API suppresses desktop-only display geometry.
    close(evaluate(flat)['analysis']['gaussian_per_mm2'],0)
    # An independently evaluable quadratic paraboloid: z=(x^2+y^2)/200, at the origin.
    parab=copy.deepcopy(flat)
    for i,row in enumerate(parab['poles']):
        for j,p in enumerate(row):
            p[2]=((1 if i!=1 else -1)*3600+(1 if j!=1 else -1)*1600)/200
    a=evaluate(parab,probe=[0.5,0.5])['analysis']
    close(a['point'][2],0)
    close(a['principal_per_mm'][0],.01)
    close(a['principal_per_mm'][1],.01)
    close(a['gaussian_per_mm2'],.0001)
    print('PASS rational center, curvature and exact rectangular domain trim',flush=True)
    K=[0,0,0,0,.5,1,1,1,1]
    for typ in ['crown','saddle','wing']:
        z=[[0,0,0,0,0],[0,13,26,18,0],[0,28,43,23,0],[0,14,20,10,0],[0,0,0,0,0]]
        def pole(i,j):
            a,b=i-2,j-2
            if typ=='crown':return [36*a,24*b,z[i][j],1.7 if i==j==2 else 1]
            if typ=='wing':return [36*a+4*b,24*b,10+4*a*b+2*b*b+11*(1-abs(a)/2),1+.15*(2-abs(a))]
            return [36*a,24*b,6*a*b,1]
        s=dict(degree=[3,3],knots=[K,K],poles=[[pole(i,j) for j in range(5)]for i in range(5)],trim=[0,1,0,1],thickness=6)
        built=api('studio_commit',id=typ,features=[feature(s)])
        assert built['report']['surface']['occt_probe_error_mm']<1e-7
        assert api('studio_verify',id=typ)['step']['valid']
        print(typ,built['report']['volume_mm3'],flush=True)
        if typ=='crown':crown=s
    new=crown
    for refine in [['u',.32],['v',.73],['u',.5]]:
        new=evaluate(new,refine=refine)['surface']
    assert evaluate(new)['analysis']['continuity']==['C1','C2']
    for x,y in [[0,0],[1,1],[.5,.73],[.35,.7],[.94,.02],[.17,.27]]:
        a,b=[evaluate(model,probe=[x,y])['analysis'] for model in [new,crown]]
        for k in ['point','normal','principal_per_mm']:
            for q,w in zip(a[k],b[k]):close(q,w)
    print('PASS shape-preserving U/V insertions, repeated knots and endpoint derivatives',flush=True)
    new['trim']=[.06,.94,.08,.94]
    hole=dict(op='cut',shape='cylinder',diameter=8,h=80,z=-20)
    saved=api('studio_commit',id='crown',base='P0001',features=[feature(new),hole])
    assert saved['report']['trace'][1]['delta_mm3']<0
    close(saved['report']['trace'][1]['delta_mm3'],-math.pi*16*6,2e-5)
    assert api('studio_verify',id='crown')['step']['valid']
    api('studio_commit',False,id='crown',base='P0001',features=[feature(new)])
    old=api('studio_restore',id='crown',revision='P0001',base='P0002')
    assert old['revision']=='P0003' and old['features']==[feature(crown)]
    with zipfile.ZipFile(api('studio_exports',id='crown',revision='P0002')['files']['project.zip']) as z:
        assert z.testzip() is None
        assert 'part.step' in z.namelist() and 'part.stl' in z.namelist()
        spec=json.loads(z.read('spec.json'))
        assert spec['features'][0]['surface']['knots']==new['knots']
        assert b'B_SPLINE_SURFACE' in z.read('part.step')
    print('PASS downstream cut through trimmed surface, version conflict, restore and STEP/STL package',flush=True)
    for s in [dict(crown,trim=[.5,.3,.1,.8]),dict(crown,degree=[6,3]),dict(crown,knots=[[0]*9,K]),dict(crown,thickness=-1),dict(crown,poles=[[[]]])]:
        api('studio_surface',False,surface=s)
    bad=copy.deepcopy(crown);bad['poles'][1][1][3]=0
    api('studio_surface',False,surface=bad)
    bad=copy.deepcopy(crown);bad['poles'][0],bad['poles'][1]=bad['poles'][1],bad['poles'][0]
    api('studio_surface',False,surface=bad)
    api('studio_surface',False,surface=new,refine=['u',.5])
    api('studio_surface',False,surface=new,probe=[0,0])
    api('studio_commit',False,id='crown',base='P0003',features=[feature(crown),feature(flat)])
    assert api('studio_inspect',id='crown')['revision']=='P0003'
    print('PASS invalid weights, folds, knot vectors, trims, domains and operation order',flush=True)
    # Split in homogeneous coordinates, including a pre-existing internal knot.
    for model in [crown,example]:
        pair=evaluate(model,refine=['split',.5])
        a=pair['analysis']['seams'][0]
        assert a['sampled']=='G2' and a['gap_mm']<1e-8 and a['normal_deg']<1e-6
        left=pair['surface']
        for u in [.1,.5,.85]:
            part=left if u<=.5 else left['patches'][0]
            x=evaluate(part,probe=[2*u if u<=.5 else 2*u-1,.3])['analysis']['point']
            y=evaluate(model,probe=[u,.3])['analysis']['point']
            for p,q in zip(x,y):close(p,q)
    split=pair['surface']
    edited=copy.deepcopy(split)
    edited['patches'][0]['poles'][1][1][2]+=6
    assert evaluate(edited)['analysis']['seams'][0]['sampled']=='G0'
    api('studio_surface',False,surface={**edited,'join':'G1'})
    joined=evaluate({**edited,'join':'G1'},refine=['match',1])
    assert joined['analysis']['seams'][0]['normal_deg']<1e-6
    edited['patches'][0]['poles'][0][1][2]+=1
    api('studio_surface',False,surface=edited)
    refined=evaluate(split,refine=['v',.6])['surface']
    assert refined['knots'][1]==refined['patches'][0]['knots'][1]
    triple=evaluate(split,refine=['split',.4])['surface']
    actual=api('studio_preview',id='triple',features=[feature(triple)])['report']
    close(actual['volume_mm3'],48000,1e-6)
    assert len(actual['surface']['seams'])==2 and actual['step']['valid']
    print('PASS exact splits, three fused patches, G0/G1/G2 tests, shared knots and tangent alignment',flush=True)
    def area(loop):return abs(sum(x*b-y*a for (x,y),(a,b) in zip(loop,loop[1:]+loop[:1])))/2
    outline=[[-49,-34],[42,-34],[53,-22],[53,8],[42,29],[15,29],[4,21],[-45,21],[-52,15]]
    holes=[dict(center=[-24,0],diameter=9),dict(points=[[20,-8],[31,-8],[34,5],[19,5]])]
    trimmed={**split,'join':'G2','outline':outline,'holes':holes}
    volume=5*(area(outline)-math.pi*4.5**2-area(holes[1]['points']))
    report=api('studio_commit',id='cover',features=[feature(trimmed)])['report']
    close(report['volume_mm3'],volume,1e-6)
    assert report['surface']['holes']==2 and report['surface']['patch_count']==2
    assert api('studio_verify',id='cover')['step']['valid']
    edited=copy.deepcopy(trimmed);edited['holes'][0]['diameter']=10
    r=api('studio_commit',id='cover',base='P0001',features=[feature(edited)])
    close(r['report']['volume_mm3'],volume-math.pi*5*(25-4.5**2),1e-6)
    assert api('studio_restore',id='cover',base='P0002',revision='P0001')['features']==[feature(trimmed)]
    for patch in [{'outline':[[0,0],[2,2],[3,0],[0,2]]},{'holes':[holes[0],holes[0]]},{'holes':[dict(center=[150,0],diameter=5)]}]:
        api('studio_preview',False,id='badtrim',features=[feature({**trimmed,**patch})])
    print('PASS concave XY boundary, polygon and circular holes, expected volume, STEP checks and history',flush=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='axis-nurbs-') as folder:
        if sys.argv[1]=='--engine':
            os.environ['WAO_DATA']=folder
            import studio
            def direct(name,expected=True,**payload):
                a=studio.dispatch(name,payload)
                assert a['ok']==expected,(name,str(a)[:440])
                return a
            run(direct)
        else:
            from test_studies import server,api,http
            with server(Path(sys.argv[1]).resolve(),Path(folder)):
                for suffix in ['html','js','css']:
                    assert http('/surface.'+suffix)[0]==200
                run(api)


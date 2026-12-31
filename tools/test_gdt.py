"""End-to-end GD&T regression. All measurements below are synthetic fixtures."""
from pathlib import Path
import sys, json, csv, math, tempfile, base64, xml.etree.ElementTree as ET

def check(info,run):
    assert len(info['kinds'])==14
    s,folder=run(info['example'])
    assert s['pending']==2 and s['pass']==s['fail']==0
    def near(x,y):assert math.isclose(x,y,abs_tol=1e-8),(x,y)
    datum=[dict(id='A',feature='底面',anchor=[40,96]),dict(id='B',feature='中心孔',size=dict(type='hole',min=10,max=10.2))]
    def frame(kind,**extras):
        r=dict(kind=kind,feature=kind,tol=.05)
        if kind not in ['straightness','flatness','circularity','cylindricity']:r.update(refs=['A'])
        return {**r,**extras}
    ring=[[1,0,0],[0,1.01,0],[-1,0,0],[0,-1,0]]
    pts=[[0,0,0],[1,0,1],[1,1,1],[0,1,0],[.5,.5,.51]]
    hole=dict(type='hole',min=8,max=8.2,actual=8.05)
    pos=frame('position',modifier='MMC',refs=['A','B'],size=hole,basic=[20,30],points=[[20.03,30.04,0]],anchor=[70,20])
    rows=[
        frame('straightness',points=[[0,0,0],[5,.02,0],[10,0,0]],feature='=C1,"A" <x>'),
        frame('flatness',points=pts),frame('circularity',points=ring,basic=[0,0]),
        frame('cylindricity',points=ring+[[1,0,5]],basic=[0,0]),
        frame('line_profile',offsets=[-.026,.006]),
        frame('surface_profile',offsets=[.012,-.009]),
        frame('angularity',normal=[1,0,-1],points=pts),
        frame('perpendicularity',normal=[1,0,0],points=pts),
        frame('parallelism',normal=[0,0,1],points=pts),
        pos,frame('concentricity',measured=.03),frame('symmetry',measured=.075),
        frame('circular_runout',points=ring,basic=[0,0]),
        frame('total_runout',points=ring+[[1.06,0,2]],basic=[0,0]),
        {**pos,'lower':dict(tol=.02,refs=['A'],measured=.01)},
        {**pos,'refs':['B:M']},
        {**pos,'modifier':'LMC','size':dict(type='shaft',min=8,max=8.2,actual=8.01)},
        {**pos,'size':{**hole,'actual':8.3}}, {**pos,'size':{**hole,'actual':None}}]
    opts=dict(standard='ISO',frames=rows,datums=datum)
    result,folder=run(opts)
    a=result['rows']
    assert result['count']==20==sum(result[key] for key in ('pending','review','pass','fail'))
    assert {v['kind'] for v in a}==set(info['kinds'])
    near(a[1]['measured'],.01/math.sqrt(2))
    near(a[4]['measured'],.052)
    near(a[9]['measured'],.1);near(a[9]['allowed'],.1);near(a[9]['virtual_boundary'],7.95)
    near(a[12]['measured'],.01);near(a[13]['measured'],.06)
    assert [v['status'] for v in a]==['PASS','PASS','REVIEW','REVIEW','FAIL','PASS','PASS','FAIL','FAIL','PASS','PASS','FAIL','PASS','FAIL','PASS','REVIEW','REVIEW','FAIL','FAIL','PENDING'],a
    near(a[16]['ref_boundaries'][0]['size_boundary_mm'],10.)
    near(a[17]['allowed'],.06)
    near(a[17]['virtual_boundary'],7.95)
    svg=ET.parse(folder/'tolerance.svg').getroot()
    img=svg.find('{http://www.w3.org/2000/svg}image')
    assert svg.attrib['height']=='1188mm'
    assert ET.fromstring(base64.b64decode(img.attrib['href'].split(',')[1])).tag.endswith('svg')
    with (folder/'inspection.csv').open(encoding='utf-8-sig') as f:
        csvrows=list(csv.reader(f))
        assert len(csvrows)==21 and csvrows[1][2].startswith("'=")
        assert all(len(row)==16 for row in csvrows)
    data=json.loads((folder/'controls.json').read_bytes())
    assert len(data['definition']['frames'])==len(rows)
    assert data['result']['count']==20
    print('PASS 14 controls, MMC/LMC, coordinate and width calculations, compound frames, material references, SVG, CSV, JSON',flush=True)
    small={**opts,'standard':'ASME','frames':[pos]}
    assert run(small)[0]['pass']==1
    invalid=[
        {**small,'frames':[frame('concentricity')]},{**small,'frames':[frame('symmetry')]},
        {**opts,'frames':[frame('flatness',refs=['A'])]},{**opts,'frames':[frame('position',refs=['C'])]},
        {**opts,'frames':[dict(pos,measured=.01)]},{**opts,'frames':[dict(pos,lower={'tol':.1})]},
        {**opts,'frames':[frame('position',modifier='MMC')]},{**opts,'frames':[frame('flatness',points=[[0,0,0]]*4)]},
        {**opts,'frames':[dict(pos,refs=['A:M'])]},{**small,'datums':datum*2},{**opts,'frames':[]},
        {**small,'frames':[dict(pos,anchor=[0,800])]}]
    for item in invalid:run(item,False)
    print('PASS ASME subset and 12 invalid input checks')
    # Right handed 3-2-1 targets. Local X maps to world Y, local Y to -X.
    frame321=[
        dict(id='A',feature='primary',targets=[[5,7,11],[5,8,11],[4,7,11]]),
        dict(id='B',feature='secondary',targets=[[5,7,13],[5,9,13]]),
        dict(id='C',feature='tertiary',targets=[[2,7,18]])]
    a321=frame('position',refs=['A','B','C'],setup='321',points=[[2,9.02,11]],basic=[2,3])
    anchored=dict(standard='ISO',datums=frame321,frames=[a321])
    a=run(anchored)[0]['rows'][0]
    near(a['measured'],.04)
    assert a['alignment']['origin']==[5.,7.,11.] and a['alignment']['x']==[0.,1.,0.]
    degenerate=[dict(frame321[0],targets=[[0,0,0],[0,0,1],[0,0,2]]),*frame321[1:]]
    run(dict(anchored,datums=degenerate),False)
    run(dict(anchored,frames=[dict(a321,refs=['A','B'])]),False)
    # One uniform shift for all sites, even when individual errors are opposite.
    datums=[datum[0],dict(datum[1],size={**datum[1]['size'],'actual':10.1})]
    float_site=frame('position',refs=['A','B:M'],shift=True,points=[[.07,0,1],[10.06,0,1]],nominals=[[0,0],[10,0]])
    contrary=dict(float_site,points=[[.07,0,1],[9.93,0,1]])
    floating=frame('position',tol=.24,points=[[.07,0,1],[10.09,0,1]],
                   nominals=[[0,0],[10,0]],lower={'translate':True,'tol':.06,'refs':['A']})
    advanced=dict(standard='ISO',datums=datums,frames=[
        float_site,contrary,floating,
        frame('flatness',measured=.045,uncertainty=.01),
        frame('flatness',measured=.061,uncertainty=.01),
        frame('flatness',measured=.04,uncertainty=.01),
        {**pos,'size':{**hole,'uncertainty':.001}},
        {**pos,'size':{**hole,'actual':8.201,'uncertainty':.002}}])
    adv,_=run(advanced); a=adv['rows']
    assert [v['status'] for v in a]==['PASS','FAIL','PASS','PASS','REVIEW','FAIL','PASS','REVIEW','REVIEW'],a
    near(a[0]['translation']['xy'][0],.05);near(a[0]['measured'],.04)
    near(a[1]['measured'],.14)
    near(a[2]['measured'],.18);near(a[3]['measured'],.02)
    near(a[3]['translation']['xy'][0],.08)
    near(a[4]['reading_interval'][1],.055)
    near(a[7]['allowed_interval'][0],.099)
    for f in [dict(float_site,nominals=[[0,0]]),dict(float_site,refs=['A','B']),dict(floating,lower={'tol':.04,'translate':True,'measured':.01}),dict(floating,uncertainty=-1)]:
        run(dict(advanced,frames=[f]),False)
    print('PASS 3-2-1 setup, bounded material datum shift, nested common translation, uncertainty guard bands')

if __name__=='__main__':
    from test_studies import api,server
    with tempfile.TemporaryDirectory(prefix='axis-gdt-') as tmp, server(Path(sys.argv[1]).resolve(),Path(tmp)):
        built=api('studio_commit',id='plate',features=[dict(op='add',shape='box',w=96,d=74,h=12)])
        part=dict(id=built['id'],revision=built['revision'])
        drawing=api('eng_drawing',**part,options={})
        def run(opts,success=True):
            r=api('eng_gdt',success,**part,options={**opts,'drawing':drawing['job']})
            if success:
                assert api('eng_verify',**part,job=r['job'])['source_match']
                return r['summary'],Path(r['folder'])
        info=api('quality_describe')
        check(info,run)
        prior=api('eng_runs',**part)['runs']
        assert len(prior)==6
        svg=Path(drawing['folder'])/'drawing.svg'
        raw=svg.read_bytes()
        svg.write_bytes(raw+b' ')
        run(info['example'],False)
        svg.write_bytes(raw)
        assert api('eng_runs',**part)['runs']==prior
        print('PASS parent artifact digest enforced')


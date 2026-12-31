"""Closed kinematics, native engine and step readbacks. Pass EXE path for packaged HTTP tests."""
import os,sys,json,math,zipfile,tempfile,csv,io
from pathlib import Path
from copy import deepcopy
from contextlib import contextmanager

def near(a,b,tol=1e-7):
    assert math.isclose(a,b,abs_tol=tol,rel_tol=tol),(a,b)

def test(api):
    examples=api('asm_describe')['linkage']['examples']
    four,six,sld=[deepcopy(examples[k]) for k in ('four','six','slider')]
    run=lambda p:api('asm_linkage',params=p)
    for kind,p in examples.items():
        r=run(p);frames=r['frames']
        assert len(frames)==181 and r['summary']['missing']==0
        for frame in frames:
            assert frame['status']=='ok'
            for member in r['members']:
                a,b=member['a'],member['b']
                near(math.dist(frame['xy'][a],frame['xy'][b]),member['span'])
        for i in [17,45,120]:
            f=frames[i];dt=frames[i+1]['time']-f['time']
            for j in range(len(r['labels'])):
                for k in range(2):
                    vm=(frames[i+1]['xy'][j][k]-frames[i-1]['xy'][j][k])/(2*dt)
                    am=(frames[i+1]['v'][j][k]-frames[i-1]['v'][j][k])/(2*dt)
                    assert abs(vm-f['v'][j][k])<.45 and abs(am-f['acc'][j][k])<5
        print(kind,r['summary'],flush=True)
    f=run(sld)['frames']
    for i in (0,90,180):
        assert f[i]['reversals']==[3]
        near(f[i]['xy'][3][0],99+(42 if i!=90 else -42))
        near(f[i]['xy'][3][1],0)
    near(f[0]['acc'][3][0],-(42+42**2/99)*math.pi**2)
    mod=deepcopy(four);mod['joints'][0]['branch']=-1
    near(run(mod)['frames'][0]['xy'][3][1],-run(four)['frames'][0]['xy'][3][1])
    mod=deepcopy(four);mod['drive'].update(start=360,end=0)
    a=run(four)['frames'][47];b=run(mod)['frames'][-48]
    for k in range(2):
        near(a['v'][3][k],-b['v'][3][k]);near(a['acc'][3][k],b['acc'][3][k])
    mod=deepcopy(four);mod['joints'][0].update(r=75,s=60)
    singular=run(mod)['frames'][90]
    assert singular['status']=='singular' and singular['acc'] is None and singular['v'] is None
    mod['joints'][0].update(r=75,s=60.001)
    assert run(mod)['frames'][90]['status']=='near'
    mod['joints'][0].update(r=74)
    assert run(mod)['frames'][90]['status']=='unreachable'
    api('asm_linkage_commit',False,id='loop',params=mod)
    for invalid in [dict(pose=181),dict(frame=8),dict(checks=99),dict(drive={**four['drive'],'a':'b'}),
        dict(joints=[{**four['joints'][0],'branch':0}]),dict(grounds=[{'key':'<','x':3,'y':5}])]:
        api('asm_linkage',False,params={**four,**invalid})
    print('Branch, derivatives, reversals, toggle and rejection tests passed.',flush=True)
    sample=six
    sample['bindings']={}
    r=run(sample)
    for i,m in enumerate(r['members']):
        p=api('studio_commit',id='test-rod-'+str(i),features=m['features'])
        sample['bindings'][m['key']]=dict(part=p['id'],revision=p['revision'],z=m['z'],span=m['span'])
    preview=api('asm_linkage_preview',params=sample)
    assert preview['report']['status']=='clear_at_samples'
    collision=deepcopy(sample)
    collision['bindings']['crank']['z']=0
    assert api('asm_linkage_preview',params=collision)['report']['status']=='interference'
    bad=deepcopy(sample);bad['bindings']['crank']['span']+=.5
    api('asm_linkage_preview',False,params=bad)
    name='closed6'
    c=api('asm_linkage_commit',id=name,name='six-bar test',params=sample)
    assert c['revision']=='A0001' and c['report']['step']['valid']
    assert len(c['report']['frames'])==sample['checks'] and c['plan']['total_dof']==1
    x=api('asm_verify',id=name)
    assert x['step']['solids']==6
    assert api('asm_inspect',id=name)['params']==sample
    frames=r['frames']
    for mat,m in zip(c['plan']['pose']['matrices'],r['members']):
        for k in range(2):
            near(mat[4*k+3],frames[sample['pose']]['xy'][m['a']][k])
            near(mat[4*k+3]+mat[4*k]*m['span'],frames[sample['pose']]['xy'][m['b']][k])
    assert api('asm_list')['projects'][0]['linkage']
    path=Path(api('asm_exports',id=name)['files']['project.zip'])
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        assert json.loads(z.read('spec.json'))['params']==sample
        assert len(z.read('trace.csv').splitlines())==181*len(r['labels'])+1
    api('asm_linkage_commit',False,id=name,params=sample)
    api('asm_commit',False,id=name,base='A0001',instances=c['instances'])
    updated=api('asm_linkage_commit',id=name,base='A0001',params={**sample,'pose':35})
    assert updated['revision']=='A0002' and updated['instances']!=c['instances']
    restored=api('asm_restore',id=name,base='A0002',revision='A0001')
    assert restored['params']==sample and restored['revision']=='A0003' and restored['report']['step']['valid']
    assert restored['instances']==c['instances'] and len(restored['history'])==3
    print('PASS closed six-bar collision, saved poses, XDE/STEP, ZIP trajectory, conflict and restore.',flush=True)

def direct(home):
    os.environ['WAO_DATA']=str(home)
    import assembly3,studio
    def api(op,expected=True,**data):
        res=(assembly3 if op.startswith('asm_') else studio).dispatch(op,data)
        assert res['ok'] is expected,(op,str(res)[:500])
        return res
    test(api)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        if len(sys.argv)>1:
            from test_studies import server,api,http
            with server(Path(sys.argv[1]).resolve(),Path(folder)):
                for suffix in ('html','js','css'):
                    assert http('/linkage.'+suffix)[0]==200
                test(api)
        else:direct(Path(folder))


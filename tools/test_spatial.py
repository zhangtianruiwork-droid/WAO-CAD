"""AXIS 5, direct engine or packaged spatial linkage acceptance.
Only temporary storage is used. Parameters are synthetic mathematical fixtures.
"""
import csv,io,math,os,tempfile,sys,zipfile
from pathlib import Path
from copy import deepcopy

def near(x,y,eps=1.e-7):
    assert math.isclose(x,y,abs_tol=eps,rel_tol=min(eps,1e-8)),(x,y)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return [x-y for x,y in zip(a,b)]

def run(api):
    samples=api('asm_describe')['spatial']['examples']
    def solve(p):return api('asm_linkage',params=p)
    for k,p in samples.items():
        r=solve(p)
        print(k,r['summary'],flush=True)
        frames=r['frames']
        assert all(f['status']=='ok' and f['dof']==1 and f['locked']==0 for f in frames)
        for f in frames:
            x=f['xyz']
            near(dot(sub(x[1],x[0]),p['drive']['axis']),0.)
            for m in r['members']:
                near(math.dist(x[m['a']],x[m['b']]),m['span'])
            for j,s in enumerate(p['stages'],1):
                v=sub(x[2*j+1],x[2*j]);n=s['axis']
                if s['type']=='rocker':near(dot(n,v),0.)
                else:near(abs(dot(n,v)),math.hypot(*v)*math.hypot(*n))
            near(f['torque'],f['load']+f['gravity']+f['inertia'])
            near(f['power'],f['torque']*f['omega'])
        for i in range(1,len(frames)-1):
            a,b,c=frames[i-1:i+2]
            dt=c['time']-a['time']
            for j in range(len(r['labels'])):
                for t in range(3):
                    near((c['xyz'][j][t]-a['xyz'][j][t])/dt,b['v'][j][t],.05)
                    near((c['v'][j][t]-a['v'][j][t])/dt,b['acc'][j][t],.3)
            # Energy-rate relation, including endpoint force and opposing drag.
            def energy(f):return f['kinetic']+f['potential']-.001*dot(f['xyz'][-1],p['force'])
            near((energy(c)-energy(a))/dt+p['drag']*abs(b['omega']),b['power'],.0003)
        # A proper rigid rotation of every input vector and coordinate preserves
        # torque and rotates all positions, velocities and accelerations.
        def turn(v):return [v[1],v[2],v[0]]
        q=deepcopy(p)
        for spec in [q,q['drive'],*q['stages']]:
            for key in ('force','gravity','origin','center','axis','reference'):
                if key in spec:spec[key]=turn(spec[key])
        for a,b in zip(frames,solve(q)['frames']):
            near(a['torque'],b['torque'])
            for field in ('xyz','v','acc'):
                for v,w in zip(a[field],b[field]):near(math.dist(turn(v),w),0.)
        if k!='compound':
            other=deepcopy(p);other['stages'][0]['branch']*=-1
            branch=solve(other)['frames']
            assert all(f['status']=='ok' for f in branch)
            assert math.dist(branch[0]['xyz'][-1],frames[0]['xyz'][-1])>1.
    p=deepcopy(samples['compound'])
    p['stages']*=3
    p['drive']['steps']=21
    six=solve(p)
    assert six['summary']['passive_spins']==six['summary']['loops']==6
    assert all(f['dof']==1 and f['locked']==0 for f in six['frames'])
    api('asm_linkage',False,params={**p,'stages':p['stages']+[p['stages'][0]]})
    p=deepcopy(samples['rssp']);p.update(gravity=[0,0,0],force=[200,0,0],payload=0,drag=0)
    p['drive'].update(length=40,mass=0,axis=[0,0,1],rpm=60,steps=361)
    s=p['stages'][0];s.update(length=100,axis=[1,0,0],center=[0,0,0],mass=0,out_mass=0)
    f=solve(p)['frames']
    assert f[0]['reversals']==[0] and f[180]['reversals']==[0]
    near(f[90]['torque'],8.);near(f[90]['power'],16.*math.pi)
    near(f[90]['v'][3][0],-80.*math.pi)
    near(f[90]['acc'][3][0],1600/math.sqrt(8400)*(2*math.pi)**2)
    p['payload']=.25;s['out_mass']=.75
    near(solve(p)['frames'][90]['torque'],8.-.04*.001*f[90]['acc'][3][0])
    p['payload']=0;p['force']=[0,0,0];s['out_mass']=0
    p['drive'].update(alpha=5,mass=1.5)
    for f in solve(p)['frames']:
        near(f['inertia'],1.5*.04**2/3*5)
        near(math.radians(f['theta']),2*math.pi*f['time']+2.5*f['time']**2)
    p['drive'].update(axis=[0,1,0],alpha=0)
    p['gravity']=[0,0,-10]
    near(solve(p)['frames'][0]['gravity'],-.3)
    p['drive'].update(start=360,end=0)
    near(solve(p)['frames'][0]['omega'],-2*math.pi)
    p['drive'].update(axis=[0,0,1],start=0,end=360)
    s.update(type='rocker',axis=[0,0,1],center=[120,0,0],radius=60)
    f=solve(p)['frames'][180]
    assert f['status']=='singular' and f['locked']==1 and f['dof']==2 and f['v'] is None and f['torque'] is None
    s['length']=100.001;assert solve(p)['frames'][180]['status']=='near'
    s['length']=99;assert solve(p)['frames'][180]['status']=='unreachable'
    api('asm_linkage_commit',False,id='bad',params=p)
    s['center']=[40,0,0];s['length']=60
    assert solve(p)['frames'][0]['status']=='indeterminate'
    for change in [dict(alpha=-50),dict(axis=[1,0,0]),dict(mass=-1),dict(steps=1000)]:
        api('asm_linkage',False,params={**p,'drive':{**p['drive'],**change}})
    api('asm_linkage',False,params={**p,'stages':[{**s,'from':1}]})
    print('PASS closure, analytic derivatives, prescribed acceleration, energy and load torque, branch limits and Jacobian rank.',flush=True)
    p=deepcopy(samples['compound']);solved=solve(p)
    p['bindings']={}
    for m in solved['members']:
        pid='sp-'+m['key']
        res=api('studio_commit',id=pid,name=pid,features=m['features'])
        p['bindings'][m['key']]=dict(part=pid,revision=res['revision'],span=m['span'])
    before=api('asm_linkage_preview',params=p)
    print('OCCT',before['report']['status'],[e['collisions'] for e in [before['report']]+before['report']['frames'] if e['collisions']],flush=True)
    assert before['report']['status']=='clear_at_samples'
    for m,tr in zip(solved['members'],before['plan']['pose']['matrices']):
        pts=solved['frames'][p['pose']]['xyz']
        for j in range(3):
            near(tr[4*j+3],pts[m['a']][j])
            near(tr[4*j+3]+m['span']*tr[4*j],pts[m['b']][j])
    invalid=deepcopy(p);invalid['bindings']['rod1']['span']+=1
    api('asm_linkage_preview',False,params=invalid)
    faulty=deepcopy(p);faulty['bindings']['out2']['pivot']=[8,0,0]
    assert api('asm_linkage_preview',params=faulty)['report']['status']=='interference'
    first=api('asm_linkage_commit',id='spatial',params=p)
    assert first['spatial'] and first['linkage'] and first['report']['step']['valid']
    assert api('asm_inspect',id='spatial')['params']==p
    assert api('asm_verify',id='spatial')['step']['solids']==5
    assert api('asm_list')['projects'][0]['spatial']
    files=api('asm_exports',id='spatial')['files']
    with zipfile.ZipFile(files['project.zip']) as z:
        assert z.testzip() is None
        rows=list(csv.reader(io.StringIO(z.read('trace.csv').decode('utf-8-sig'))))
        assert len(rows)==181*6+1 and all(len(x)==len(rows[0]) for x in rows)
        near(float(rows[1][rows[0].index('torque_Nm')]),solved['frames'][0]['torque'])
    r=api('asm_linkage_commit',id='spatial',base='A0001',params={**p,'pose':50})
    assert r['instances']!=first['instances']
    api('asm_linkage_commit',False,id='spatial',base='A0001',params=p)
    restore=api('asm_restore',id='spatial',base='A0002',revision='A0001')
    assert restore['revision']=='A0003' and restore['params']==p and restore['instances']==first['instances']
    print('PASS pinned 3D placements, STEP readback, collision checks, CSV, versions and restored parameters.',flush=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='space-') as t:
        if len(sys.argv)>1:
            from test_studies import server,api,http
            with server(Path(sys.argv[1]).resolve(),Path(t)):
                for suffix in ('html','css','js'):assert http('/spatial.'+suffix)[0]==200
                run(api)
        else:
            os.environ['WAO_DATA']=t
            import assembly3,studio
            def direct(op,expected=True,**args):
                v=(assembly3 if op.startswith('asm_') else studio).dispatch(op,args)
                assert v['ok']==expected,(op,str(v)[:250])
                return v
            run(direct)

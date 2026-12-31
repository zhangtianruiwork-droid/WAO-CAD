"""Black-box tests for the WAO engineering studies in a fresh packaged EXE.

Run with CPython 3.11+, without -O:
    python -B -X utf8 tools/test_studies.py [path-to-exe]
Uses only local HTTP, the standard library, and its own temporary WAO_HOME.
No real operator projects are opened. No machine is driven.
"""
import csv
import hashlib
import http.client as client
import io
import json
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from contextlib import contextmanager

ROOT=Path(__file__).resolve().parents[1]
EXE=ROOT/'dist'/'WAO-CAD-7.0-x64.exe'
HOST='127.0.0.1'
ARTIFACTS={
    'drawing':{'drawing.svg','drawing.dxf','elements.csv'},
    'process':{'process.csv'},
    'fea':{'field.json','elements.csv'},
    'cam':{'field.json','toolpath.csv','simulation.nc'},
}

def close(a,b,atol=1e-6,rtol=1e-8):
    assert math.isfinite(a) and math.isclose(a,b,rel_tol=rtol,abs_tol=atol),(a,b,atol,rtol)

def vec(a,b,tol=1e-6):
    assert len(a)==len(b),(a,b)
    for x,y in zip(a,b):close(x,y,tol)

def same_json(a,b):
    """Allow changes in final decimal representation when the host reparses JSON."""
    if type(a) in (float,int) and type(b) in (float,int):
        if type(a) is type(b) is int:assert a==b,(a,b)
        else:close(a,b,1e-15,1e-14)
    elif isinstance(a,dict):
        assert set(a)==set(b)
        for key in a:same_json(a[key],b[key])
    elif isinstance(a,list):
        assert len(a)==len(b)
        for x,y in zip(a,b):same_json(x,y)
    else:assert a==b,(a,b)

def rows(data):
    return list(csv.reader(io.StringIO(data.decode('utf-8-sig'),newline='')))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def http(path,body=None,*,timeout=180):
    conn=client.HTTPConnection(HOST,PORT,timeout=timeout)
    try:
        headers={'Origin':f'http://{HOST}:{PORT}','Content-Type':'application/json'}
        payload=None if body is None else json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
        conn.request('GET' if body is None else 'POST',path,payload,headers)
        r=conn.getresponse()
        return r.status,r.headers,r.read()
    finally:
        conn.close()

def api(op,expected=True,**payload):
    code,_,data=http('/api/'+op,payload)
    assert code==200,(op,code,data[:480])
    res=json.loads(data)
    assert res.get('ok') is expected,(op,str(payload)[:300],str(res)[:480])
    return res

@contextmanager
def server(exe,home):
    global PORT
    with socket.socket() as sock:
        sock.bind((HOST,0))
        PORT=sock.getsockname()[1]
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('WAO_')}
    env['WAO_HOME']=str(home)
    proc=subprocess.Popen([str(exe),'--serve','--port',str(PORT)],cwd=home,env=env,
                          stdin=subprocess.DEVNULL)
    try:
        deadline=time.monotonic()+165
        while time.monotonic()<deadline:
            if proc.poll() is not None:raise RuntimeError(f'--serve exited {proc.returncode}')
            try:
                code,_,raw=http('/ping',timeout=3)
            except (OSError,client.HTTPException):
                time.sleep(.3)
                continue
            assert code==200 and json.loads(raw)['app']=='wao-7'
            break
        else:raise TimeoutError('Failed to start packaged WAO service')
        yield
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=20)

def study(home,part,mode,opts):
    v=api('eng_'+mode,**part,options=opts)
    job=v['job']
    assert re.fullmatch('J[0-9a-fA-F]{16}',job)
    assert v['mode']==mode and v['options']==opts and v['id']==part['id'] and v['revision']==part['revision']
    assert v['summary']['warnings'],mode
    ident=dict(**part,job=job)
    inspected=api('eng_inspect',**ident)
    same_json(inspected,v)
    check=api('eng_verify',**ident)
    assert check['changed']==[] and check['source_match']
    local=home/'projects'/'studies'/part['id']/part['revision']/job
    assert Path(v['folder']).resolve()==local.resolve()
    assert local.resolve().is_relative_to(home)
    source=home/'projects'/'studio'/part['id']/part['revision']
    assert set(v['source'])=={'spec.json','plan.json','report.json','mesh.json','part.step'}
    for n,sha in v['source'].items():assert digest((source/n).read_bytes())==sha,n
    prefix='/study/{id}/{revision}/{job}/'.format(**ident)
    manifest=json.loads((local/'manifest.json').read_bytes())
    names=ARTIFACTS[mode]|{'input.json','result.json','study.zip'}
    assert set(v['files'])==set(manifest)==names,(mode,v['files'])
    blobs={}
    for name in sorted(names):
        code,h,data=http(prefix+name+'?download')
        assert code==200 and data and data==(local/name).read_bytes(),name
        assert 'attachment' in h.get('Content-Disposition','') and name in h['Content-Disposition']
        assert digest(data)==manifest[name],name
        blobs[name]=data
    with zipfile.ZipFile(io.BytesIO(blobs['study.zip'])) as z:
        assert z.testzip() is None
        assert set(z.namelist())==names-{'study.zip'}
        for name in z.namelist():assert z.read(name)==blobs[name],name
    req=json.loads(blobs['input.json'])
    assert req['options']==opts and req['id']==part['id'] and req['revision']==part['revision']
    portable=json.loads(blobs['result.json'])
    assert 'folder' not in portable
    same_json(portable,{k:val for k,val in v.items() if k!='folder'})
    assert http(prefix+'manifest.json')[0]==404
    return v,blobs

def drawing(v,blobs,dims,scale,holes):
    s=v['summary']
    assert s['projection']=='third-angle' and s['scale']==scale
    vec(s['dimensions_mm'],dims)
    assert s['hole_faces']==holes,s
    svg=ET.fromstring(blobs['drawing.svg'])
    assert svg.tag=='{http://www.w3.org/2000/svg}svg'
    assert [svg.get(x) for x in ('width','height','viewBox')]==['420mm','297mm','0 0 420 297']
    texts=[n.text or '' for n in svg.findall('.//{*}text')]
    text='\n'.join(texts)
    for token in ['主视图','俯视图','右视图','轴测图',scale,v['revision'],v['options']['title'],v['options']['finish']]:
        assert token in text,(token,text[:240])
    assert ('±'+str(v['options']['tolerance'])+' mm') in text
    assert not svg.findall('.//{*}script')
    outlines=[p for p in svg.findall('.//{*}path') if p.get('class') in ('edge','hide')]
    assert len(outlines)==s['curves'] and len(outlines)>=12
    if not v['options']['hidden']:assert all(p.get('class')=='edge' for p in outlines)
    if holes:assert any(p.get('class')=='hide' for p in outlines)
    # Independently infer scale from the actual SVG front-view segments in paper units.
    vertices=[]
    for path in outlines:
        assert 'NaN' not in path.get('d','') and 'inf' not in path.get('d','').lower()
        for x,y in re.findall(r'[ML]([0-9.+-]+),([0-9.+-]+)',path.get('d','')):
            if float(x)<170 and 144<float(y)<246:vertices.append((float(x),float(y)))
    a,b=map(float,scale.split(':'))
    assert vertices
    for axis,expected in [(0,dims[0]),(1,dims[2])]:
        pts=[p[axis] for p in vertices]
        close(max(pts)-min(pts),expected*a/b,atol=2e-3)
    # DXF uses model units even when SVG is reduced. Extract the same view.
    lines=blobs['drawing.dxf'].decode().splitlines()
    assert lines[-2:]==['0','EOF'] and '$INSUNITS' in lines and 'LWPOLYLINE' in lines
    vertices=[]
    for i in range(0,len(lines)-3,2):
        if lines[i]=='10' and lines[i+2]=='20':
            x,y=float(lines[i+1]),float(lines[i+3])
            if x*a/b<170 and 144<297-y*a/b<246:vertices.append([x,y])
    for axis,expected in [(0,dims[0]),(1,dims[2])]:
        pts=[p[axis] for p in vertices]
        close(max(pts)-min(pts),expected,atol=.002)
    cyl=rows(blobs['elements.csv'])
    assert cyl[0]==['face','internal','diameter','length','x0','y0','z0','x1','y1','z1']
    internal=[r for r in cyl[1:] if r[1]=='true']
    assert len(internal)==holes
    for r in cyl[1:]:
        assert len(r)==10 and float(r[2])>0
        xyz=list(map(float,r[4:]))
        close(float(r[3]),math.dist(xyz[:3],xyz[3:]),atol=1e-4)
    if holes:
        assert sorted(round(float(r[2]),4) for r in internal)==[4]*6+[10]*4+[36,48]
    print('drawing',v['id'],scale,'curves',len(outlines),'internal faces',holes,flush=True)

def process(v,blobs,dims,holes):
    s=v['summary']
    opts=v['options']
    stock=[i+2*opts['allowance'] for i in dims]
    vec(s['stock_mm'],stock)
    density={'steel':7850,'aluminum':2700}[opts['material']]
    close(s['mass_g'],v['volume_mm3']*density/1e6)
    close(s['stock_mass_g'],math.prod(stock)*density/1e6)
    close(s['utilization_pct'],100*v['volume_mm3']/math.prod(stock))
    assert s['hole_faces']==holes and s['suggestions']==opts['suggestions']
    seq=rows(blobs['process.csv'])
    assert seq[0]==['序号','工序','内容','检验'] and len(seq)==len(s['steps'])+1
    assert len(seq)>=5 and s['steps'][0][0]=='来料复核'
    for i,r in enumerate(seq[1:],1):
        assert len(r)==4 and r[0]==str(i*10)
        expected=["'"+c if c.lstrip().startswith(('=','+','-','@')) else c for c in s['steps'][i-1]]
        assert r[1:]==expected,(r,expected)
    if opts['suggestions']:
        assert seq[-1][1]=='待审意见' and '未批准' in seq[-1][3]
        assert seq[-1][2].startswith("'="),'CSV formula not escaped'
    assert any('内圆柱面' in r[1] for r in seq)==bool(holes)
    print('process',v['id'],'rows',len(seq)-1,'mass g',s['mass_g'],flush=True)

def fea(v,blobs,exact=False):
    s=v['summary']
    field=json.loads(blobs['field.json'])
    xyz,disp,cells,vm=(field[k] for k in ('coords','displacement','cells','stress'))
    assert len(xyz)==len(disp)==s['nodes'] and len(cells)==len(vm)==s['cells']
    assert len(field['fixed'])>=4 and len(field['loaded'])>=4
    assert not set(field['fixed']).intersection(field['loaded'])
    assert s['iterations']>0 and 0<=s['relative_residual']<=1e-7
    assert s['strain_energy_Nmm']>0 and s['max_displacement_mm']>0 and s['max_von_mises_MPa']>0
    close(max(vm),s['max_von_mises_MPa'])
    close(max(math.hypot(*u) for u in disp),s['max_displacement_mm'],atol=1e-10)
    for i in field['fixed']:vec(disp[i],[0,0,0],1e-12)
    force=v['options']['force']
    vec(s['reaction_N'],[-f for f in force],max(1e-5,math.hypot(*force)*1e-6))
    close(s['strain_energy_Nmm'],.5*sum(x*y for x,y in zip(force,s['tip_mm'])),atol=1e-9)
    volume=math.prod(s['step_mm'])*len(cells)
    close(s['volume_error_pct'],100*(volume/v['volume_mm3']-1))
    data=rows(blobs['elements.csv'])
    assert len(data)==len(cells)+1 and data[0][-1]=='von_Mises_MPa'
    for i,(r,conn) in enumerate(zip(data[1:],cells)):
        assert int(r[0])==i+1 and len(r)==11 and len(set(conn))==8
        assert min(conn)>=0 and max(conn)<len(xyz)
        pos=[sum(xyz[j][k] for j in conn)/8 for k in range(3)]
        vec(list(map(float,r[1:4])),pos)
        sx,sy,sz,xy,yz,zx,value=map(float,r[4:])
        independent=math.sqrt(((sx-sy)**2+(sy-sz)**2+(sz-sx)**2)/2+3*(xy**2+yz**2+zx**2))
        close(value,independent,1e-8);close(value,vm[i],1e-8)
        if exact:vec([sx,sy,sz,xy,yz,zx,value],[10,0,0,0,0,0,10],5e-5)
    if exact:
        # Uniform traction, zero Poisson coupling. Every node should reproduce u(x)=Fx/(EA).
        force=4000.;area=400.;young=200000.;length=80.
        u=force*length/(young*area)
        close(s['max_von_mises_MPa'],force/area,5e-5)
        close(s['max_displacement_mm'],u,1e-8)
        vec(s['tip_mm'],[u,0,0],1e-8)
        close(s['strain_energy_Nmm'],force*u/2,1e-5)
        close(s['volume_error_pct'],0.,1e-5)
        for pos,d in zip(xyz,disp):vec(d,[u*(pos[0]+40)/80,0,0],1e-8)
    print('fea',v['id'],'cells',s['cells'],'residual',s['relative_residual'],'volume error %',s['volume_error_pct'],
          'tip mm',s['tip_mm'],'peak MPa',s['max_von_mises_MPa'],'reaction N',s['reaction_N'],flush=True)

def cam(v,blobs,block=False):
    s=v['summary'];opts=v['options']
    field=json.loads(blobs['field.json'])
    stock=field['stock'];safe=field['safe'];moves=field['moves']
    vec(stock,s['stock'])
    close(safe,stock[5]+opts['clearance'])
    close(safe,s['safe_z_mm']);close(field['tool'],opts['diameter'])
    assert len(moves)==s['points'] and s['passes']>0 and 0<s['pitch_mm']<=opts['pitch']+1e-8
    assert math.ceil((stock[5]-stock[2])/opts['stepdown'])==s['layers']
    assert moves[0][0]==0 and moves[-1][0]==3
    csv_rows=rows(blobs['toolpath.csv'])
    assert csv_rows[0]==['i','motion','x_mm','y_mm','z_mm','mm_min'] and len(csv_rows)==len(moves)+1
    nc=blobs['simulation.nc'].decode().splitlines()
    assert len(nc)>=len(moves) and 'SIMULATION' in nc[0]
    assert all(line.startswith('(') and line.endswith(')') for line in nc if line.strip()),'NC must be inert'
    names=['rapid','plunge','feed','retract']
    speed=[opts['rapid'],opts['plunge'],opts['feed'],opts['rapid']]
    totals=[0.,0.,0.,0.]
    active=[]
    for i,(k,pos) in enumerate(moves):
        r=csv_rows[i+1];x,y,z=pos
        assert len(r)==6 and int(r[0])==i+1 and r[1]==names[k]
        vec(list(map(float,r[2:5])),pos,1e-5);close(float(r[-1]),speed[k],.0051)
        assert stock[0]-1e-6<=x<=stock[3]+1e-6 and stock[1]-1e-6<=y<=stock[4]+1e-6
        assert stock[2]-1e-6<=z<=safe+1e-6
        if k in (0,3):close(z,safe)
        if i==0:continue
        last,a=moves[i-1];length=math.dist(pos,a)
        assert length>0
        totals[k]+=length
        if k==0:close(a[2],safe)
        if k==1:
            assert last in (0,3) and z<a[2]
            vec(a[:2],pos[:2])
        if k==2:
            assert last==1 and z<=stock[5]+1e-6
            vec(a[1:],pos[1:]);active.append(z)
            if block:
                # Distance of the entire horizontal cutting segment to the exact block outline.
                dx=max(0,min(x,a[0])-40,-40-max(x,a[0]))
                dy=max(0,abs(y)-10)
                assert math.hypot(dx,dy)+1e-5>=opts['diameter']/2,(a,pos)
        if k==3:
            assert last==2 and z>a[2]
            vec(a[:2],pos[:2])
    assert len(active)==s['passes'] and sorted(active,reverse=True)==active
    close(sum(totals),s['length_mm']);close(totals[2],s['feed_length_mm'])
    close(totals[0]+totals[3],s['travel_mm'])
    close(sum(dist/f for dist,f in zip(totals,speed)),s['minutes'])
    print('cam',v['id'],'passes',s['passes'],'length mm',s['length_mm'],'minutes',s['minutes'],flush=True)

def invalid(part):
    before=api('eng_runs',**part)
    cases=[
        ('fea',{'resolution':7}),('fea',{'resolution':16.5}),('fea',{'poisson':.49}),
        ('fea',{'young':0}),('fea',{'force':[0,0,0]}),('fea',{'force':[1,2]}),
        ('fea',{'force':[1,'0',2]}),('fea',{'fixed':'A'}),('fea',{'force':[0,0,1e11]}),
        ('cam',{'diameter':4,'pitch':4}),('cam',{'resolution':0}),
        ('cam',{'stepdown':0}),('cam',{'margin':.1,'diameter':2}),('cam',{'resolution':40.1}),
        ('drawing',{'hidden':'yes'}),('drawing',{'material':'x'}),('drawing',{'title':'a'*31}),
        ('drawing',{'note':'a\nb'}),('drawing',{'options':1}),('drawing',{'tolerance':0}),
        ('process',{'suggestions':['x']*9}),('process',{'suggestions':[False]}),
        ('fea',['x']),('process',{'material':False}),
    ]
    for mode,options in cases:
        v=api('eng_'+mode,False,**part,options=options)
        assert v.get('message'),v
    for bad in ({},{'id':'block'},{'id':'block','revision':'R0001'},{'id':'block','revision':'P9999'}):
        api('eng_fea',False,**bad)
    for job in ('','J123','not-a-job','J'+'z'*16,'J0000000000000000'):
        api('eng_verify',False,**part,job=job)
    assert api('eng_runs',**part)==before
    print('Malformed and out-of-range requests rejected without adding history.',flush=True)

def tamper(home,job):
    part={k:job[k] for k in ('id','revision','job')}
    loc=home/'projects'/'studies'/part['id']/part['revision']/part['job']
    for file in ('elements.csv','study.zip','input.json'):
        path=loc/file
        old=path.read_bytes()
        try:
            path.write_bytes(old+b'\n')
            check=api('eng_verify',False,**part)
            assert check['source_match'] and check['changed']==[file],check
        finally:path.write_bytes(old)
    source=home/'projects'/'studio'/part['id']/part['revision']/'part.step'
    old=source.read_bytes()
    try:
        source.write_bytes(old+b'\n')
        check=api('eng_verify',False,**part)
        assert not check['source_match'] and not check['changed'],check
    finally:source.write_bytes(old)
    assert api('eng_verify',**part)['ok']
    print('Output and source-byte changes detected, integrity restored.',flush=True)

def mount():
    def hole(x,y):
        return dict(op='cut',shape='cylinder',diameter=10,x=x,y=y,z=-1,h=14,pattern=dict(type='linear',count=2,dx=118,dy=0))
    return [
        dict(op='add',shape='box',w=150,d=90,h=12),
        dict(op='fillet',radius=10,edges='vertical'),
        dict(op='add',shape='cylinder',diameter=66,h=18,z=12),
        dict(op='cut',shape='cylinder',diameter=36,z=-1,h=32),
        dict(op='cut',shape='cylinder',diameter=48,z=23,h=8),
        hole(-59,-30),hole(-59,30),
        dict(op='cut',shape='cylinder',diameter=4,x=28.5,z=15,h=16,pattern=dict(type='polar',count=6,cx=0,cy=0)),
    ]

def run(home):
    desc=api('eng_describe')
    assert desc['length']=='mm' and desc['force']=='N' and desc['stress']=='MPa'
    for name in ARTIFACTS:assert 'eng_'+name in desc
    exact_q=None
    for label,features,shape,scale,holes in [
        ('block',[dict(op='add',shape='box',w=80,d=20,h=20)],(80,20,20),'1:1',0),
        ('mount',mount(),(150,90,30),'1:2',12),
    ]:
        solid=api('studio_commit',id=label,name=label,features=features)
        part=dict(id=label,revision=solid['revision'])
        assert part['revision']=='P0001'
        assert not api('eng_runs',**part)['runs']
        block=label=='block'
        jobs=[]
        def execute(mode,**opts):
            result=study(home,part,mode,opts)
            jobs.append(result[0])
            return result
        drawing(*execute('drawing',tolerance=.02,title='QA <&> "A3"',finish='Ra 3.2',hidden=not block),shape,scale,holes)
        process(*execute('process',material='steel' if block else 'aluminum',allowance=2.5,
                         suggestions=['复核定位面与工装','="test,quote"']),shape,holes)
        if block:
            exact_q,data=execute('fea',young=200000,poisson=0,force=[4000,0,0],fixed='-X',resolution=16)
            fea(exact_q,data,True)
        else:
            studies=[]
            for resolution in (20,32):
                job,blobs=execute('fea',material='aluminum',fixed='-X',force=[0,0,-100],resolution=resolution)
                fea(job,blobs)
                studies.append(job['summary'])
                assert studies[-1]['tip_mm'][2]<0
            assert studies[1]['cells']>studies[0]['cells']
            print('Mesh sensitivity: peak displacement (mm)',[s['max_displacement_mm'] for s in studies],flush=True)
        cam(*execute('cam',resolution=120,diameter=6,pitch=2.5,stepdown=4,margin=9,clearance=8,
                     leave=.3,feed=500,plunge=120,rapid=2400),block)
        history=api('eng_runs',**part)['runs']
        assert [item['job'] for item in history]==[j['job'] for j in reversed(jobs)]
        assert [item['mode'] for item in history]==[j['mode'] for j in reversed(jobs)]
        if block:
            invalid(part)
            tamper(home,exact_q)
            new=api('studio_commit',id='block',base='P0001',features=[dict(op='add',shape='box',w=90,d=20,h=20)])
            assert new['revision']=='P0002'
            assert api('eng_runs',id='block',revision='P0002')['runs']==[]
            api('eng_inspect',False,id='block',revision='P0002',job=exact_q['job'])
            assert api('eng_verify',**part,job=exact_q['job'])['source_match']
    return exact_q

def main(exe):
    if not __debug__:raise RuntimeError('Assertions required. Do not run with -O.')
    if not exe.is_file():raise FileNotFoundError(exe)
    print('Testing',exe,digest(exe.read_bytes()),flush=True)
    with tempfile.TemporaryDirectory(prefix='axis_studies_') as tmp:
        home=Path(tmp).resolve()
        with server(exe,home):
            result=run(home)
        with server(exe,home):
            args={k:result[k] for k in ('id','revision','job')}
            same_json(api('eng_inspect',**args),result)
            assert api('eng_verify',**args)['source_match']
            assert len(api('eng_runs',id=args['id'],revision=args['revision'])['runs'])==4
            assert len(api('eng_runs',id='mount',revision='P0001')['runs'])==5
        print('PASS engineering. Reopen preserved 9 studies and separated revisions.',flush=True)

if __name__=='__main__':main(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else EXE)


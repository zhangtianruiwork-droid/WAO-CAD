"""Integration tests for the installed AXIS 3 application, no external services.

Usage: python -B -X utf8 tools/test_v3.py <path to AXIS 3 exe>
"""
import io, json, math, os, socket, subprocess, sys, tempfile, time, zipfile
import http.client as client
from pathlib import Path
from copy import deepcopy


class Local:
    def __init__(self,port):
        self.port=port
        self.origin=f'http://127.0.0.1:{port}'

    def http(self,path,data=None,origin=None,timeout=200):
        conn=client.HTTPConnection('127.0.0.1',self.port,timeout=timeout)
        try:
            headers={'Origin':origin or self.origin}
            raw=None
            if data is not None:
                headers.update({'X-WAO':'workbench','Content-Type':'application/json'})
                raw=json.dumps(data,ensure_ascii=False).encode('utf8')
            conn.request('GET' if data is None else 'POST',path,raw,headers)
            res=conn.getresponse()
            return res.status,res.read()
        finally:
            conn.close()

    def get(self,path):
        status,raw=self.http(path)
        assert status==200 and raw,(status,path,raw[:250])
        return raw

    def api(self,op,valid=True,**args):
        status,raw=self.http('/api/'+op,args)
        value=json.loads(raw)
        assert status==200 and value.get('ok')==valid,(op,status,raw[:440])
        return value

    def wait(self,child):
        deadline=time.monotonic()+180
        while time.monotonic()<deadline:
            if child.poll() is not None:
                raise RuntimeError(f'WAO exited early: {child.returncode}')
            try:
                status,raw=self.http('/ping',timeout=2)
            except (OSError,client.HTTPException):
                time.sleep(.25)
                continue
            assert status==200 and json.loads(raw)['app']=='wao-7',(status,raw[:100])
            return
        raise TimeoutError('No /ping returned for AXIS 3')

    def assets(self):
        paths=['/','/favicon.svg','/style.css','/app.js','/viewer.js','/vendor.js','/sketch.js','/sketch.css',
               '/assist.js','/assist.css']
        for stem in ('studio','assembly','manufacture','engineering'):
            paths.extend('/'+stem+'.'+ext for ext in ('html','js','css'))
        for p in paths:assert len(self.get(p))>30,p
        spec=json.loads(self.get('/openapi.json'))
        for op in ['studio_solve','fab_plan','fab_describe','asm_list','asm_commit','asm_verify','asm_restore','asm_exports','asm_solve','asm_describe','asm_inspect','asm_preview']:
            assert spec['paths']['/api/'+op]['post']['operationId']=='cad_'+op
        for bad in ['/assembly-file/../A0001/assembly.step','/assembly-file/demo/P0001/bom.csv',
                    '/assembly-file/demo/A0001/history.sqlite','/assembly-file/bad%2Fname/A0001/bom.csv',
                    '/studio-file/pin/P0001/../part.step','/assembly-file/demo/A0001/record.json']:
            assert self.http(bad)[0]!=200,bad
        assert self.http('/api/not_a_tool',{})[0]==404
        for path,body in [('/api/asm_commit',{}),('/api/asm_list',{}),('/openapi.json',None)]:
            assert self.http(path,body,origin='https://example.invalid')[0]==403
        print('PASS HTTP assets, commands, foreign origins and route validation',flush=True)

    def studio(self):
        api=self.api
        assert not api('studio_list')['projects']
        sk=dict(profile='polygon',points=[[0,0],[32,0],[31,20],[0,20]],constraints=[
            dict(type='fixed',refs=[0],value=[0,0]),
            dict(type='horizontal',refs=[0,1]),dict(type='vertical',refs=[1,2]),
            dict(type='horizontal',refs=[2,3]),dict(type='vertical',refs=[3,0]),
            dict(type='dx',refs=[0,1],value=40),dict(type='dy',refs=[1,2],value=24)])
        solved=api('studio_solve',sketch=sk)
        assert solved['status']=='fully' and solved['dof']==0
        assert math.dist(solved['points'][2],[40,24])<1e-6
        bad=deepcopy(sk)
        bad['constraints'].append(dict(type='dx',refs=[0,1],value=85))
        api('studio_solve',False,sketch=bad)
        shape=dict(op='add',shape='sketch',sketch=sk,mode='extrude',h=8)
        a=api('studio_commit',id='plate',name='工作台面',features=[shape])
        assert a['revision']=='P0001' and math.isclose(a['report']['volume_mm3'],40*24*8,rel_tol=1e-7)
        sk['constraints'][-2]['value']=50
        b=api('studio_commit',id='plate',base='P0001',features=[shape],note='拉长 10 mm')
        assert b['revision']=='P0002' and math.isclose(b['report']['volume_mm3'],50*24*8,rel_tol=1e-7)
        assert api('studio_verify',id='plate',revision='P0002')['step']['valid']
        assert api('studio_commit',False,id='plate',base='P0001',features=[shape])['code']=='REVISION_CONFLICT'
        p=api('studio_commit',id='pin',name='圆销',features=[dict(op='add',shape='cylinder',diameter=6,h=10)])
        assert p['revision']=='P0001' and p['report']['step']['valid']
        assert json.loads(self.get('/studio-file/pin/P0001/mesh.json'))['flange']['positions']
        assert self.get('/studio-file/plate/P0002/part.step').startswith(b'ISO-10303-21')
        print('PASS constraints, conflict rejection, physical parametric edit, STEP and mesh',flush=True)

    def fab(self):
        self.api('fab_describe')
        self.api('fab_plan',False,kind='sheet',params={'k':1.25})
        self.api('fab_plan',False,kind='fastener',params={'size':'M129'})
        for kind in ('sheet','weldment','surface','fastener'):
            spec=self.api('fab_plan',kind=kind,params={})
            assert spec['features'] and spec['geometry']
            if kind=='sheet':assert 'CIRCLE' in spec['documents']['dxf']
            if kind=='weldment':assert spec['geometry']['cuts']
            preview=self.api('studio_preview',id='trial',features=spec['features'])
            report=preview['report']
            assert report['valid'] and report['step']['valid'] and report['volume_mm3']>0
            if 'expected_mm3' in spec['geometry']:
                assert math.isclose(spec['geometry']['expected_mm3'],report['volume_mm3'],rel_tol=1e-6)
            print('PASS fab',kind,'volume mm3',report['volume_mm3'],flush=True)

    def assembly(self,home):
        api=self.api
        demo=api('asm_describe')['example']
        assert len(api('asm_solve',instances=demo)['plan']['order'])==3
        assert api('asm_preview',instances=demo)['report']['status']=='clear_at_samples'
        assert not api('asm_list')['projects']
        support=dict(key='stand',part='plate',revision='P0002')
        pin=dict(key='rod',part='pin',revision='P0001',
                 mate=dict(type='slider',parent='stand',target=[10,12,8]),
                 pattern=dict(type='linear',count=3,delta=[15,0,0]),
                 drive=dict(field='z',start=-2,end=2,steps=3))
        items=[support,pin]
        plan=api('asm_solve',instances=items)['plan']
        assert plan['total_dof']==1 and len(plan['order'])==4
        api('asm_solve',False,instances=[support,dict(pin,xyz=[1,0,0])])
        api('asm_solve',False,instances=[dict(support,part='../bad')])
        check=api('asm_preview',instances=items)
        assert not check['saved'] and not check['report']['collisions']
        hits=check['report']['frames'][0]['collisions']
        assert len(hits)==3 and all(math.isclose(h['volume_mm3'],18*math.pi,rel_tol=1e-6) for h in hits)
        assert not api('asm_list')['projects']
        made=api('asm_commit',id='demo',name='销与底板',instances=items)
        assert made['revision']=='A0001' and made['report']['step']['solids']==4
        assert made['report']['status']=='interference'
        assert api('asm_commit',False,id='demo',instances=items)['code']=='REVISION_CONFLICT'
        assert api('asm_verify',id='demo')['step']['valid']
        exports=api('asm_exports',id='demo')['files']
        for file in ['assembly.step','spec.json','report.json','plan.json','bom.csv','motion.csv','project.zip']:
            path=Path(exports[file]).resolve()
            raw=self.get('/assembly-file/demo/A0001/'+file)
            assert path.is_relative_to(home) and path.read_bytes()==raw
            if file=='assembly.step':assert raw.startswith(b'ISO-10303-21')
            if file=='project.zip':
                with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    assert archive.testzip() is None and 'components/plate-P0002.step' in archive.namelist()
        clean=api('asm_commit',id='demo',base='A0001',instances=demo)
        assert clean['revision']=='A0002' and clean['report']['status']=='clear_at_samples'
        old=api('asm_restore',id='demo',base='A0002',revision='A0001')
        assert old['revision']=='A0003' and old['instances']==items
        assert len(api('asm_inspect',id='demo')['history'])==3
        assert api('asm_verify',id='demo')['step']['solids']==4
        assert api('asm_list')['projects'][0]['revision']=='A0003'
        print('PASS pinned parts, mate solve, analytical sampled collision, XDE, history, restore, downloads',flush=True)


def main(exe):
    if not __debug__:raise RuntimeError('Assertions are required. Do not use -O.')
    if not exe.is_file():raise FileNotFoundError(exe)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        app=Local(sock.getsockname()[1])
    with tempfile.TemporaryDirectory(prefix='axis3-test-') as temp:
        home=Path(temp).resolve()
        env={k:v for k,v in os.environ.items() if not k.upper().startswith('WAO_')}
        env['WAO_HOME']=str(home)
        print('Testing',exe,exe.stat().st_size,'bytes',flush=True)
        with subprocess.Popen([str(exe),'--serve','--port',str(app.port)],cwd=home,env=env,stdin=subprocess.DEVNULL) as child:
            try:
                app.wait(child)
                app.assets()
                app.studio()
                app.fab()
                app.assembly(home)
            finally:
                child.terminate()
                child.wait(timeout=15)
    print('PASS v3 integration',flush=True)

if __name__=='__main__':main(Path(sys.argv[1]).resolve())

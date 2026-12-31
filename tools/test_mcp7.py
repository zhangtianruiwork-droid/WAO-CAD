"""Run a local design round-trip over the EXE's stdin/stdout MCP endpoint.

Run python tools/test_mcp7.py WAO.EXE native-examples/v7 output.json.
Only the named, local demo folders are opened. No model endpoint is needed.
"""
import hashlib,json,sys,os,subprocess,tempfile
from pathlib import Path
exe,root,report=map(lambda p:Path(p).resolve(),sys.argv[1:])
evidence={'sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'calls':[]}
def write():
    report.write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf8')
def run(home):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('WAO_')}
    env['WAO_HOME']=home
    def add(key,area,*files):
        r=subprocess.run([exe,'--open-native',key,*[root/area/f for f in files]],capture_output=True,env=env,cwd=home,timeout=240,check=True)
        obj=json.loads(r.stdout)
        assert obj['ok'] and obj['revision']=='N0001' and obj['engine']=='rust'
    add('plate','parts','Wave.SLDPRT','WaveDeep.SLDPRT')
    add('nest','assembly','Nest.SLDASM','Block.SLDASM','Unit.SLDASM','Plate.SLDPRT')
    add('sheet','drawing','Plate.SLDDRW','Plate.SLDPRT')
    for ro in [True,False,True]:
        mode='--mcp-readonly' if ro else '--mcp'
        proc=subprocess.Popen([exe,mode],env=env,cwd=home,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        try:
            counter=0
            def send(method,params,notify=False):
                nonlocal counter
                counter+=1
                req=dict(jsonrpc='2.0',method=method,params=params)
                if not notify:req['id']=counter
                proc.stdin.write((json.dumps(req)+'\n').encode())
                proc.stdin.flush()
                if notify:return
                r=json.loads(proc.stdout.readline())
                assert r['id']==counter
                return r
            hello=send('initialize',dict(protocolVersion='2025-06-18',capabilities={},clientInfo=dict(name='offline-lab',version='1')))
            assert hello['result']['serverInfo']['version']=='7.0.2'
            send('notifications/initialized',{},True)
            tools={t['name']:t for t in send('tools/list',{})['result']['tools']}
            evidence[mode]=len(tools)
            assert ('cad_native_commit' in tools)==(not ro)
            if not ro:assert 'partEdit' in tools['cad_native_commit']['description']
            def call(op,ok=True,**kwargs):
                msg=send('tools/call',dict(name='cad_native_'+op,arguments=kwargs))
                if 'error' in msg:
                    assert not ok and msg['error']['code']==-32602
                    data={'ok':False,'code':-32602}
                else:
                    data=msg['result']['structuredContent']
                    assert data['ok']==ok and msg['result']['isError']==(not ok),str(data)[:400]
                evidence['calls'].append(dict(mode=mode,op=op,input=kwargs,ok=data['ok'],revision=data.get('revision'),code=data.get('code')))
                return data
            assert len(call('list')['projects'])==3
            if ro:
                call('commit',False,id='plate',base='N0001',edit=dict(type='dimension',name='D1@AxisBase',value=16))
                assert call('inspect',id='plate')['revision']==('N0002' if 'results' in evidence else 'N0001')
                if 'results' in evidence:
                    for k,r in evidence['results'].items():
                        assert call('verify',id=k,revision=r['rev'])['ok']
                        saved=call('inspect',id=k)
                        assert saved['hashes'][saved['file']]==r['sha256']
            else:
                def save(row,**edit):
                    return call('commit',id=row['id'],base=row['revision'],edit=edit)
                part=call('inspect',id='plate')
                p=save(part,type='dimension',name='D1@AxisBase',value=16,variant='WaveDeep.SLDPRT')
                assert p['cache']['topology']['to_faces']==8
                call('commit',False,id='plate',base='N0001',edit=dict(type='restore',revision='N0001'))
                nest=save(call('inspect',id='nest'),type='translate',name='Block-2',value=[32,-4,11])
                assert nest['assembly_depth']==3 and nest['assembly_solver']['residual_mm']<1e-6
                doc=call('inspect',id='sheet')
                dimension=next(d for d in doc['drawing_dimensions'] if d['view']=='TopAxis')
                rev=save(doc,type='drawingTolerance',name=dimension['name'],lower_mm=-.29,upper_mm=.31)
                item=rev['drawing_links'][0]
                dr=save(rev,type='drawingRefresh',model=item['model'],partEdit=dict(type='dimension',name=item['driver_name'],value=17))
                d=next(x for x in dr['drawing_dimensions'] if x['view']=='TopAxis')
                assert abs(d['nominal_mm']-17)<1e-7 and abs(d['upper_mm']-.31)<1e-7 and abs(d['lower_mm']+.29)<1e-7
                evidence['results']={row['id']:dict(rev=row['revision'],sha256=row['hashes'][row['file']]) for row in (p,nest,dr)}
        finally:
            proc.stdin.close()
            proc.wait(timeout=60)
    write()
    print('PASS MCP',len(evidence['calls']),'calls, 3 native projects, 4 edits, conflict and read-only rejections, fresh processes')
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:run(tmp)

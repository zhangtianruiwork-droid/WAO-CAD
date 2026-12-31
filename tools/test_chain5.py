"""Stress a single continuous 27-parameter edit history with real Mount.SLDPRT.
Usage: python tools/test_chain5.py <standalone.exe> native-examples/input/Mount.SLDPRT <empty output directory>
"""
import tempfile,sys,hashlib,json,math,os
from pathlib import Path
import test_studies as t
from test_native import request
exe,part,dest=(Path(k).resolve() for k in sys.argv[1:4])
dest.mkdir(exist_ok=True,parents=True)
sha=lambda x:hashlib.sha256(x).hexdigest()
raw=part.read_bytes()
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp,t.server(exe,Path(tmp)):
    assert not list(Path(tmp).rglob('SwBridge.exe'))
    request('/native-upload',raw,**{'X-Project':'chain','X-File':part.name})
    a=request('/native-open',dict(id='chain',file=part.name,files=[part.name]))
    assert a['engine']=='rust' and a['rebuild']['ok']
    current=a
    def params(v):return {d['name']:d['value'] for d in v['dimensions']}
    expected=params(a)
    assert len(expected)==27
    audit=[]
    for key in sorted(expected,key=lambda k:(k.split('@')[-1],k)):
        candidate=expected[key]+0.25
        status,_,body=t.http('/api/native_commit',dict(id='chain',base=current['revision'],edit=dict(type='dimension',name=key,value=candidate)))
        change=json.loads(body)
        if not change['ok']:
            same=t.api('native_inspect',id='chain')
            assert same['revision']==current['revision'] and params(same)==expected
            print("REJECT",key,change['message'][:120],flush=True)
            audit.append(dict(key=key,target=candidate,ok=False,message=change['message'][:240]))
            continue
        expected[key]=candidate
        assert params(change)==expected,(key,params(change))
        assert not change['stale'] and math.isclose(change['nativeVolume'],change['rebuild']['volume'],abs_tol=1e-4)
        assert change['verified'] and change['rebuild']['ok'] and change['rebuild']['step_error_mm3']<1e-4
        assert len(change['records'])==32 and len(change['sketches'])==14
        assert t.api('native_verify',id='chain')['hashes']
        current=change
        audit.append(dict(key=key,target=candidate,ok=True,revision=current['revision'],volume=current['rebuild']['volume'],step_difference=current['rebuild']['step_error_mm3'],sha256=current['hashes'][part.name]))
        print(key,current['revision'],current['rebuild']['volume'],flush=True)
    out=t.http('/native/chain/'+current['revision']+'/primary')[2]
    assert sha(out)==audit[[i for i,a0 in enumerate(audit) if a0['ok']][-1]]['sha256']
    (dest/part.name).write_bytes(out)
    step=t.http('/native/chain/'+current['revision']+'/WAO.step')[2]
    assert sha(step)==current['hashes']['WAO.step']
    (dest/'WAO.step').write_bytes(step)
    (dest/'edits.json').write_text(json.dumps(dict(source=sha(raw),exe=sha(exe.read_bytes()),edits=audit,values=expected,volume=current['rebuild']['volume'],sha256=sha(out)),ensure_ascii=False,indent=2),encoding='utf8')
    assert raw==part.read_bytes()==t.http('/native/chain/N0001/primary')[2]
    request('/native-upload',out,**{'X-Project':'again','X-File':part.name})
    new=request('/native-open',dict(id='again',file=part.name,files=[part.name]))
    assert params(new)==expected and not new['stale'] and math.isclose(new['rebuild']['volume'],current['rebuild']['volume'],abs_tol=.00001)
    assert len(audit)==27 and all(z['ok'] for z in audit)
    print('verified edits',sum(x['ok'] for x in audit),'rejected',sum(not x['ok'] for x in audit),'volume',new['rebuild']['volume'])

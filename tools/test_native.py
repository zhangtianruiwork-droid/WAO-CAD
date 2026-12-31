"""Windows x64 licensed closed SOLIDWORKS, isolated synthetic projects only."""
import json,sys,hashlib,time,zipfile,io,subprocess,http.client
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote
import test_studies as t
def request(path,obj,**extra):
    headers={'Origin':f'http://{t.HOST}:{t.PORT}','Content-Type':'application/json','X-WAO':'workbench'}
    if type(obj)==bytes:headers['Content-Type']='application/octet-stream'
    else:obj=json.dumps(obj).encode()
    headers.update(extra)
    c=http.client.HTTPConnection(t.HOST,t.PORT,timeout=220)
    try:
        c.request('POST',path,obj,headers)
        r=c.getresponse()
        v=json.loads(r.read())
        assert v['ok'],v
        return v
    finally:c.close()
def idle():
    for i in range(45):
        s=subprocess.check_output(['tasklist','/FI','IMAGENAME eq SLDWORKS.exe','/NH'])
        if b'sldworks.exe' not in s.lower():return
        time.sleep(1)
    raise RuntimeError('SOLIDWORKS is already open. Close it before native tests.')
def test(exe,dest):
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    with TemporaryDirectory(prefix='axis4-com-',dir=Path(__file__).resolve().parents[1]/'target',ignore_cleanup_errors=True) as root,t.server(exe,Path(root)):
        root=Path(root)
        idle()
        for page in ['native.html','native.js','native.css']:
            assert t.http('/'+page)[0]==200
        bridge=next(root.glob('app-*/engine/SwBridge.exe'))
        if len(sys.argv)>3 and sys.argv[3]=='--extended':
            bridge=Path(__file__).resolve().parents[1]/'target'/'SwFixture.exe'
        fixture=root/'sw-fixture';fixture.mkdir()
        if len(sys.argv)>3 and sys.argv[3]!="--extended":
            # Optional previously generated test geometry. Never open or modify source files directly.
            for name in ('Plate.SLDPRT','Pair.SLDASM','Plate.SLDDRW'):(fixture/name).write_bytes((Path(sys.argv[3])/name).read_bytes())
        else:
            msg=subprocess.run([bridge],input=json.dumps({'action':'fixture','folder':str(fixture)}).encode(),capture_output=True,timeout=190,check=True)
            assert json.loads(msg.stdout)['ok'],msg.stdout
        original={p.name:digest(p) for p in fixture.iterdir() if p.is_file()}
        result=[]
        for key,filename in [('plate','Plate.SLDPRT'),('pair','Pair.SLDASM'),('sheet','Plate.SLDDRW')]:
            idle()
            for name in dict.fromkeys([filename,'Plate.SLDPRT']):
                request('/native-upload',(fixture/name).read_bytes(),**{'X-Project':key,'X-File':quote(name)})
            a=request('/native-open',{'engine':'desktop','id':key,'file':filename,'files':list(dict.fromkeys([filename,'Plate.SLDPRT']))})
            assert a['revision']=='N0001' and original[filename]==a['sourceHashes'][filename]
            if key=='plate':
                d=next(d for d in a['dimensions'] if d['editable'] and abs(d['value']-12)<1e-6)
                edit=dict(type='dimension',name=d['name'],value=18)
                t.close(a['volume_mm3'],38400)
            elif key=='pair':
                assert len(a['components'])==2 and all(c['state']!=0 and c['local'] for c in a['components'])
                edit=dict(type='suppression',name=next(c['name'] for c in a['components'] if c['name'].endswith('-2')),value='suppress')
            else:
                assert len(a['views'])>=2
                edit=dict(type='scale',numerator=1,denominator=2)
            print(key,'read',a['active'],a['revisionNumber'],edit,flush=True)
            idle()
            b=request('/api/native_commit',dict(id=key,base=a['revision'],edit=edit))
            assert b['verified'] and b['revision']=='N0002' and b['history']==['N0001','N0002']
            assert b['hashes'][filename]!=original[filename]
            assert t.api('native_verify',id=key)['hashes']
            assert t.api('native_verify',id=key,revision='N0001')['hashes']
            t.api('native_commit',False,id=key,base='N0001',edit=edit)
            assert t.api('native_inspect',id=key)['edit']==edit
            for p,h in original.items():assert digest(fixture/p)==h
            if key=='plate':
                t.close(b['volume_mm3'],57600)
                t.close(next(x['value'] for x in b['dimensions'] if x['name']==d['name']),18)
                v=request('/native-exchange',dict(id=key,revision='N0002',target='independent'))
                t.close(v['report']['volume_mm3'],57600,1e-3)
                assert t.api('studio_verify',id='independent')['step']['valid']
            elif key=='pair':assert [c['state'] for c in b['components']].count(0)==1
            else:assert b['scale']==[1,2] and b['exchange']=='WAO.pdf'
            code,_,data=t.http('/native/'+key+'/N0002/package.zip?download')
            assert code==200
            with zipfile.ZipFile(io.BytesIO(data)) as arc:
                assert arc.testzip() is None and filename in arc.namelist()
                assert arc.read(b['exchange']).startswith(b'%PDF' if key=='sheet' else b'ISO-10303-21')
            if dest:
                dest.mkdir(exist_ok=True,parents=True)
                (dest/(key+'.zip')).write_bytes(data)
            print('PASS',key,b.get('volume_mm3',b.get('scale','suppression')),flush=True)
            result.append(dict(id=key,edit=edit,verified=b['verified'],source=a['hashes'][filename],saved=b['hashes'][filename]))
        assert len(t.api('native_list')['projects'])==3
        t.api('studio_commit',id='mount',features=t.mount())
        t.api('native_build',False,id='reject',part='independent',revision='P0001')
        idle()
        rebuilt=request('/api/native_build',dict(id='rebuilt',part='mount',revision='P0001'))
        assert rebuilt['verified'] and rebuilt['comparison']['ok'] and len(rebuilt['dimensions'])>=13
        assert t.api('native_verify',id='rebuilt')['ok']
        print('PASS feature reconstruction',len(rebuilt['dimensions']),rebuilt['comparison'],flush=True)
        result.append(dict(id='rebuilt',dimensions=len(rebuilt['dimensions']),comparison=rebuilt['comparison']))
        if dest:(dest/'rebuilt.zip').write_bytes(t.http('/native/rebuilt/N0001/package.zip?download')[2])
        idle()
        r=request('/api/native_commit',dict(id='rebuilt',base='N0001',edit=dict(type='property',name='WAO_Project',value='Audit-4')))
        assert r['verified'] and r['properties']['WAO_Project']=='Audit-4'
        print('PASS native text property',flush=True)
        idle()
        f=root/'projects/native/plate/N0002/Plate.SLDPRT'
        blob=f.read_bytes()
        f.write_bytes(blob[:-1])
        t.api('native_verify',False,id='plate')
        f.write_bytes(blob)
        assert t.api('native_verify',id='plate')['ok']
        for k,target in [('plate','QA-config'),('sheet','QA-sheet')]:
            info=t.api('native_inspect',id=k)
            if target in info.get('configurations',info.get('sheets',[])):
                idle()
                change=dict(type='activate',name=target)
                current=request('/api/native_commit',dict(id=k,base='N0002',edit=change))
                assert current['verified'] and current['active']==target and current['revision']=='N0003'
                result.append(dict(id=k,edit=change,verified=True))
                print('PASS switched',target,flush=True)
        idle()
        if dest:(dest/'readback.json').write_text(json.dumps(dict(exe=digest(exe),results=result),indent=2),encoding='utf8')
        print('PASS native editing, unchanged originals, stale version rejection, independent STEP and integrity checks.')
if __name__=='__main__':test(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None)

"""Real input -> packaged Rust engine -> local native copies. No COM adapter.
python -B -X utf8 tools/test_independent.py <EXE> <fixture folder> <empty outputs>
Fixtures: Plate.SLDPRT, Mount.SLDPRT, Pair.SLDASM, Plate.SLDDRW
"""
import hashlib,sys,tempfile,shutil,json,io,zipfile,subprocess
from pathlib import Path
from urllib.parse import quote
import test_studies as t
from test_native import request
def assert_idle():
    assert b'sldworks.exe' not in subprocess.check_output(['tasklist','/FI','IMAGENAME eq SLDWORKS.exe','/NH']).lower()
def check(exe,fixtures,out):
    digest=lambda b:hashlib.sha256(b).hexdigest()
    out.mkdir(exist_ok=True,parents=True)
    results=dict(exe=digest(exe.read_bytes()),tests={})
    with tempfile.TemporaryDirectory(prefix='axis5-native-',ignore_cleanup_errors=True) as tmp,t.server(exe,Path(tmp)):
        assert_idle()
        home=Path(tmp)
        for p in home.glob('app-*/engine/SwBridge.exe'):p.rename(p.with_suffix('.disabled'))
        assert not list(home.rglob('SwBridge.exe'))
        assert list(home.rglob('wao-io.exe'))
        for page in ['native.html','native.js','native.css','native-preview.js']:assert t.http('/'+page)[0]==200
        def create(k,p,refs=()):
            items=[p,*refs]
            for file in items:
                request('/native-upload',file.read_bytes(),**{'X-Project':k,'X-File':quote(file.name)})
            v=request('/native-open',dict(id=k,file=p.name,files=[x.name for x in items]))
            assert v['engine']=='rust' and v['revision']=='N0001'
            assert t.http('/native/'+k+'/N0001/primary?download')[2]==p.read_bytes()
            return v
        def change(v,kind,name,value):
            edit=dict(type=kind,name=name,value=value)
            b=t.api('native_commit',id=v['id'],base=v['revision'],edit=edit)
            assert b['verified'] and b['engine']=='rust' and b['history'][-2]==v['revision']
            t.api('native_commit',False,id=v['id'],base=v['revision'],edit=edit)
            assert t.api('native_verify',id=v['id'])['hashes']
            assert t.api('native_inspect',id=v['id'])['revision']==b['revision']
            return b
        def deliver(v):
            k=v['id'];folder=out/k;folder.mkdir(exist_ok=True)
            base='/native/'+k+'/'+v['revision']+'/'
            raw=t.http(base+'package.zip?download')[2]
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                assert z.testzip() is None
                for file,sha in v['hashes'].items():
                    assert Path(file).name==file and digest(z.read(file))==sha
                    (folder/file).write_bytes(z.read(file))
                assert z.read(v['file'])==t.http(base+'primary?download')[2]
                assert z.read('design.json')==t.http(base+'design.json')[2]
                (folder/'summary.json').write_bytes(z.read('summary.json'))
                assert json.loads(z.read('summary.json'))['revision']==v['revision']
            results['tests'][k]=dict(sha256=v['hashes'][v['file']],revision=v['revision'],name=v['file'],features=len(v['records']),sketches=len(v['sketches']),parameters=len(v['dimensions']),volume=v.get('rebuild',{}).get('volume'),diagnostics=v['loss_count'],stale=v['stale'])
            print('PASS',k,results['tests'][k],flush=True)
            return folder/v['file']
        for k,file,dim,value,vol,newname,oldname in [
            ('plate','Plate.SLDPRT','D1@AxisBase',18,57600,'AxisHead','AxisBase'),
            ('mount','Mount.SLDPRT','D19@AXIS_04_Cut',24,182364.15715525384,'AXIS_04_Hol','AXIS_04_Cut')]:
            p=fixtures/file
            v=create(k,p)
            assert v.get('rebuild',{}).get('ok'),v.get('rebuildWarning')
            assert (len(v['sketches']),len(v['dimensions']))==((2,1) if k=='plate' else (14,27))
            t.close(v['rebuild']['volume'],38400 if k=='plate' else 181572.47580655,1e-4)
            for edit in [dict(type='dimension',name=dim,value=0),dict(type='rename',name=oldname,value='../bad'),dict(type='property',name='x',value='y')]:
                t.api('native_commit',False,id=k,base='N0001',edit=edit)
            b=change(v,'dimension',dim,value)
            assert not b['stale'] and b['rebuild']['ok'] and b['cache']['status']=='refreshed'
            t.close(b['nativeVolume'],vol,1e-4)
            t.close(b['rebuild']['volume'],vol,1e-4)
            c=change(b,'rename',oldname,newname)
            assert not c['stale'] and c['rebuild']['ok']
            assert c['hashes'][file]!=v['hashes'][file]
            t.close(c['rebuild']['volume'],vol,1e-4)
            assert c['rebuild']['step_error_mm3']<1e-4
            assert t.http('/native/'+k+'/N0001/primary')[2]==p.read_bytes()
            saved=deliver(c)
            assert (saved.parent/'WAO.step').read_bytes().startswith(b'ISO-10303')
            assert json.loads((saved.parent/'preview.json').read_bytes())['triangles']
            again=create(k+'again',saved)
            t.close(again['nativeVolume'],vol,1e-4)
            assert not again['stale'] and any(r['name']==newname for r in again['records'])
            t.close(again['rebuild']['volume'],vol,1e-4)
            assert t.http('/native/'+k+'again/N0001/WAO.step')[0]==200
            for mode in ['history','step']:
                target=k+mode
                creation=request('/native-exchange',dict(id=k,revision=c['revision'],target=target,mode=mode))
                t.close(creation['report']['volume_mm3'],vol,1e-4)
                assert t.api('studio_verify',id=target)['step']['valid']
                if mode=='history':assert len(creation['features'])==(1 if k=='plate' else 15)
        p=fixtures/'Plate.SLDPRT'
        v=create('sheet',fixtures/'Plate.SLDDRW',[p])
        assert len(v['sheets'])==2 and 'QA-sheet' in v['sheets']
        b=change(v,'rename','QA-sheet','QA-draft')
        assert 'QA-draft' in b['sheets']
        sheet=deliver(b)
        assert len(json.loads((sheet.parent/'preview.json').read_bytes())['sheets'])==2
        assert (sheet.parent/'sheet.png').read_bytes().startswith(b'\x89PNG')
        v=create('pair',fixtures/'Pair.SLDASM',[p])
        assert len(v['components'])==2 and all(z['local'] for z in v['components'])
        if v.get('translation'):
            b=change(v,'translate','Plate-2',[10,0,0])
            before=next(z for z in v['components'] if z['name']=='Plate-2')
            after=next(z for z in b['components'] if z['name']=='Plate-2')
            t.close(after['transform'][0][3]-before['transform'][0][3],10)
            v=b
        pair=deliver(v)
        assert len(json.loads((pair.parent/'preview.json').read_bytes())['triangles'])==24
        assert (pair.parent/'Plate.SLDPRT').read_bytes()==p.read_bytes()
        assert v.get('translation')=='Plate-2' and v['revision']=='N0002'
        assert_idle()
        import os
        cli=subprocess.run([str(exe),'--open-native','fromcli',str(fixtures/'Plate.SLDPRT')],env={**os.environ,'WAO_HOME':str(home)},capture_output=True,check=True)
        assert json.loads(cli.stdout)['engine']=='rust'
        restore=t.api('native_commit',id='plate',base='N0003',edit=dict(type='restore',revision='N0001'))
        assert restore['revision']=='N0004' and restore['verified'] and restore['rebuild']['volume']==38400
        assert t.http('/native/plate/N0004/primary')[2]==(fixtures/'Plate.SLDPRT').read_bytes()
        assert_idle()
        stale=home/'projects/native/plate/N0003/design.json'
        stale.write_bytes(b'{}')
        t.api('native_verify',False,id='plate',revision='N0003')
        assert t.api('native_verify',id='plate')['revision']=='N0004'
        assert t.http('/native/plate/N0003/primary')[0]==404
        print('PASS reimport, OCCT, editable derivatives, stale revision, tamper detection, no desktop adapter')
    (out/'readback.json').write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding='utf8')
if __name__=='__main__':check(*(Path(x).resolve() for x in sys.argv[1:4]))

"""Run the frozen WAO CAD v7 standalone executable against nine audited assemblies.

No SOLIDWORKS automation. Each published output must be byte-identical to the
copy independently opened and rebuilt in the recorded SOLIDWORKS 2026 audit.
All generated files, including temporary WAO_HOME and temp folders, are
confined to target/nest7/final.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from test_nest7 import compare_audit,near,CASES,SHIFT
from test_nest7_planes import CASES as PLANES

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'target/nest7'
OUT=BASE/'final'
EXE=ROOT/'target/standalone/WAO-CAD-7.0-x64.exe'
FINGERPRINT=os.getenv('WAO_EXPECT_SHA256') or hashlib.sha256(EXE.read_bytes()).hexdigest()


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def dump(p,obj):
    p.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding='utf8')


def audit_lookup(folder,main):
    record=json.loads((folder/'audit.json').read_bytes())
    assert record['ok'] and record['revisionNumber']=='34.0.0'
    assert record[main]['sha256']==sha(folder/main)
    return record[main]


def samples():
    for name,(who,depth,leaves,dof,moved) in CASES.items():
        refs=['Plate.SLDPRT']
        if name in ('Nest','Tray','Unit'):refs.append('Block.SLDASM')
        if name in ('Nest','Tray'):refs.append('Unit.SLDASM')
        checked=BASE/'test'/('unit' if name=='Unit' else 'edited')
        yield name,'assembly',BASE/'input',checked,refs,who,SHIFT,dof,depth,leaves,moved
    for name,(dof,_,xyz,follower) in PLANES.items():
        coupled=name=='Coupled'
        sample='coupled' if coupled else 'planes'
        source=BASE/('coupled' if coupled else 'planes2')
        yield name,sample,source,BASE/(sample+'-edited'),['Plate.SLDPRT'],'Plate-2',xyz,dof,1,3,2 if any(follower) else 1


def check_engine_summary(data,dof,depth,leaves):
    assert data['engine']=='rust' and data['position_cache_verified'] and not data['stale']
    assert data['assembly_depth']==depth and data['leaf_instances']==leaves and not data['assembly_errors']
    s=data['assembly_solver']
    assert s['solved'] and s['rank']+s['dof']==6*len(data['components'])
    assert s['dof']==dof and max(s['cycle_residual_mm'],s['residual_mm'])<1e-7


def run():
    OUT.mkdir(parents=True,exist_ok=True)
    assert sha(EXE)==FINGERPRINT
    started=time.monotonic()
    report=dict(ok=False,executable=EXE.name,exe_sha256=FINGERPRINT,started=datetime.datetime.now().isoformat(),
                method='WAO_HOME isolated. Standalone CLI. Original and edited bytes and model contents checked against the existing 34.0.0 COM audits. No live COM.',
                cases={},calls=0,accepted=0,refused=0,reopened=0)
    dest=OUT/'files'
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='session-',dir=OUT,ignore_cleanup_errors=True) as tmp:
        isolated=Path(tmp)
        home=isolated/'app'
        env={**os.environ,'WAO_HOME':str(home),'TEMP':tmp,'TMP':tmp}
        ledger=home/'projects/native'
        assert not home.exists()

        def cli(*args,ok=True):
            report['calls']+=1
            proc=subprocess.run([EXE,*args],cwd=isolated,env=env,capture_output=True,timeout=240)
            if proc.returncode!=0:
                raise RuntimeError((args,proc.returncode,proc.stderr.decode('utf8','replace')[:300]))
            r=json.loads(proc.stdout)
            assert r.get('ok')==ok,(args,r.get('message'))
            return r

        def request(op,params,ok=True):
            return cli('--call','native_'+op,json.dumps(params,separators=(',',':')),ok=ok)

        for name,sample,source,comparison,refs,who,xyz,dof,depth,leaves,moved in samples():
            folder=ROOT/'target/samples7'/sample
            key='test'+name.lower()
            main=name+'.SLDASM'
            package=[main,*refs]
            inp={f:sha(folder/f) for f in package}
            assert all(inp[f]==sha(source/f) for f in package)
            prior=audit_lookup(source,main)
            opened=cli('--open-native',key,*(folder/f for f in package))
            assert opened['revision']=='N0001'
            assert all(opened['hashes'][f]==inp[f] for f in package)
            check_engine_summary(opened,dof,depth,leaves)
            compare_audit(opened,prior)
            first=ledger/key/'N0001'
            case=dict(original_sha256=inp[main],original_COM_matched=True,depth=depth,leaves=leaves,
                      occurrences=len(opened['assembly_tree']),dof=dof,refused=[])
            report['cases'][name]=case
            def attempt(target,shift,ok):
                body=dict(id=key,base='N0001',edit=dict(type='translate',name=target,value=shift))
                v=request('commit',body,ok)
                if not ok:
                    assert not (ledger/key/'N0002').exists()
                    assert all(sha(first/f)==inp[f] for f in package)
                    case['refused'].append(dict(name=target,delta_mm=shift,message=v['message']))
                    report['refused']+=1
                return v
            if name in PLANES:
                attempt('Plate-2',[0,0,5],False)
                if name=='Slide':attempt('Plate-2',[24,1,0],False)
            else:
                attempt(opened['components'][0]['name'],xyz,False)
                if name=='Nest':attempt('Unit-1/Block-1/Plate-2',xyz,False)

            model=attempt(who,xyz,True) if who else opened
            revision='N0002' if who else 'N0001'
            assert model['revision']==revision
            if who:
                assert model['verified']
                report['accepted']+=1
            verified=request('verify',dict(id=key,revision=revision))
            assert verified['revision']==revision and verified['hashes']
            check_engine_summary(model,dof,depth,leaves)
            published=ledger/key/revision
            output=dest/name
            output.mkdir(exist_ok=True)
            for file in package:
                assert sha(first/file)==sha(folder/file)==inp[file]
                assert model['hashes'][file]==sha(published/file)
                if file!=main:assert sha(published/file)==inp[file]
                shutil.copyfile(published/file,output/file)
            audited=comparison if who else source
            audit=audit_lookup(audited,main)
            for f in package:
                assert (output/f).read_bytes()==(audited/f).read_bytes(),(name,'audit bytes',f)
            compare_audit(model,audit)
            reopened=cli('--open-native',key+'copy',*(output/f for f in package))
            check_engine_summary(reopened,dof,depth,leaves)
            compare_audit(reopened,audit)
            report['reopened']+=1
            assert opened['mates']==model['mates']==reopened['mates']
            assert model['assembly_tree']==reopened['assembly_tree']
            assert opened['references']==reopened['references']
            shifted=[]
            for prev,post in zip(opened['assembly_tree'],reopened['assembly_tree']):
                path=prev['path']
                assert path==post['path']
                if prev['depth']>1:assert prev['local']==post['local']
                if name in PLANES:
                    delta={'Plate-1':[0,0,0],'Plate-2':xyz,'Plate-3':PLANES[name][3]}[path]
                else:
                    delta=xyz if who and path.split('/')[0] in opened['translation_groups'][who] else [0,0,0]
                near([a[3]-b[3] for a,b in zip(post['world'],prev['world'])],delta)
                if any(delta):shifted.append(path)
            assert len(shifted)==moved
            if who:
                info=json.loads((published/'design.json').read_bytes())
                assert info['design']==json.loads((first/'design.json').read_bytes())['design']
                assert info['writeReport']['xml_bounds_updated'] and info['writeReport']['bounds_updated']==7
                assert set(info['writeReport']['moved_paths'])==set(shifted)
                case['writeReport']=info['writeReport']
            case.update(output_sha256=sha(output/main),revision=revision,changed=bool(who),byte_identical_to_COM_audit=True,
                        initial_and_forced_rebuild_matched=True,reopened=True,reference_hashes={f:sha(output/f) for f in refs},
                        moved_instances=moved,assembly_solver=reopened['assembly_solver'],assembly_box_mm=reopened['assembly_box_mm'],
                        mates=reopened['mates'],hash_verification=True)
            dump(OUT/'report.json',report)
            print('PASS',name,revision,moved,'instances moved, existing COM audit and standalone reopen matched',flush=True)
        assert report['accepted']==8 and report['reopened']==9 and report['refused']==11
        assert sha(EXE)==FINGERPRINT
    report.update(ok=True,seconds=round(time.monotonic()-started,2))
    dump(OUT/'report.json',report)
    print('PASS standalone',report['calls'],'calls,',report['accepted'],'edits,',report['refused'],'refusals,',report['reopened'],'reopens')


if __name__=='__main__':
    run()

"""WAO v7 native assembly regression.

Run on Windows with no SOLIDWORKS installed. Only the optional companion
fixture_nest7.py needs SOLIDWORKS, to generate fixtures or audit results.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'target/nest7'
NAMES=['Chain','Block','Unit','Tray','Nest']
FILES=[n+'.SLDASM' for n in NAMES]+['Plate.SLDPRT']
SHIFT=[32,-4,11]
CASES={
 # target, depth, number of visible solids, top level DoF, moved occurrences
 'Chain':('Plate-3',1,5,12,3),
 'Block':(None,1,2,0,0),
 'Unit':('Block-1',2,6,18,3),
 'Tray':('Unit-2',3,15,18,9),
 'Nest':('Block-2',3,12,6,15),
}


def near(a,b):
    assert len(a)==len(b) and all(abs(x-y)<1e-7 for x,y in zip(a,b)),(a,b)


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def compare_audit(v,a):
    assert a['rebuilt'] and a['warnings']==0
    for phase in ('before','after'):
        data=a[phase]
        near([1000*x for x in data['bounds']],v['assembly_box_mm'])
        actual={n['name']:n for n in data['components']}
        assert len(actual)==len(v['assembly_tree'])
        for n in v['assembly_tree']:
            c=actual[n['path']]
            assert c['part'].casefold()==n['file'].casefold() and c['local'] and c['config']==n['configuration'],c
            t=c['pose']
            expected=n['world']
            near([t[i]*1000 for i in range(9,12)],[r[3] for r in expected])
            near(t[:9],[r[j] for j in range(3) for r in expected])
            if n['depth']==1:
                count=sum(n['name'] in m['components'] for m in v['mates'])
                assert c['mates']==count
                assert c['fixedPosition']==any(n['name'] in g['fixed'] for g in v['assembly_solver']['groups'])


def run(args):
    source=args.fixtures
    expected=json.loads((source/'audit.json').read_bytes())
    tests={}
    args.out.mkdir(parents=True,exist_ok=True)
    for name,(target,depth,leaves,dof,moved) in CASES.items():
        main=name+'.SLDASM'
        with tempfile.TemporaryDirectory(dir=args.out) as d:
            folder=Path(d)
            for f in FILES:shutil.copyfile(source/f,folder/f)
            assert expected[main]['sha256']==digest(folder/main)

            def call(edit=None,ok=True,files=FILES):
                for f in ('preview.json','design.json'):
                    if (folder/f).is_file():(folder/f).unlink()
                payload=dict(file=main,folder=str(folder.resolve()),files=files,edit=edit)
                p=subprocess.run([args.io],input=json.dumps(payload).encode(),capture_output=True,timeout=180,check=True)
                v=json.loads(p.stdout)
                assert v['ok']==ok,(name,edit,v.get('message'))
                return v

            def move(who,xyz=SHIFT):return dict(type='translate',name=who,value=xyz)

            def refuse(edit,files=FILES):
                before=digest(folder/main)
                result=call(edit,False,files)
                assert digest(folder/main)==before
                return result['message']

            a=call()
            assert a['assembly_depth']==depth and a['leaf_instances']==leaves and not a['assembly_errors']
            assert a['position_cache_verified'] and a['assembly_solver']['dof']==dof
            assert a['assembly_solver']['rank']+dof==6*len(a['components'])
            assert a['assembly_solver']['solved'] and a['assembly_solver']['residual_mm']<1e-7
            assert len(json.loads((folder/'preview.json').read_bytes())['triangles'])>=leaves*12
            compare_audit(a,expected[main])
            original_design=json.loads((folder/'design.json').read_bytes())['design']
            fixed=a['components'][0]['name']
            tests[name]=dict(depth=depth,leaves=leaves,dof=dof,count=len(a['assembly_tree']),source_COM=True,
                             source_sha256=digest(folder/main),fixed_refused=refuse(move(fixed)))
            if target:
                if name=='Nest':
                    assert a['translation_groups'][target]==['Block-2','Block-3','Unit-1']
                    assert a['subassembly_solvers']['Block.SLDASM']['solver']['dof']==0
                    assert a['subassembly_solvers']['Unit.SLDASM']['solver']['dof']==18
                    tests[name]['no_partial_write']=refuse(move(target),[f for f in FILES if f!='Unit.SLDASM'])
                    tests[name]['nested_target_refused']=refuse(move('Block-2/Plate-1'))
                    shutil.copyfile(source/'Block.SLDASM',folder/'Unit.SLDASM')
                    tests[name]['mismatch_refused']=refuse(move(target))
                    shutil.copyfile(source/'Unit.SLDASM',folder/'Unit.SLDASM')
                b=call(move(target))
                assert b['verified'] and b['position_cache_verified']
                proof=json.loads((folder/'design.json').read_bytes())
                assert proof['design']==original_design
                write=proof['writeReport']
                assert write['bounds_updated']==7 and write['xml_bounds_updated'] and write['thumbnail_unchanged']
                assert write['mate_endpoints_updated']==(4 if name in ('Chain','Nest') else 0)
                assert write['members']==(8 if name in ('Chain','Nest') else 7)
                assert len(set(write['moved_paths']))==moved
                c=call()
                assert a['mates']==b['mates']==c['mates']
                assert a['translation_groups']==c['translation_groups']
                assert a['references']==c['references'] and b['assembly_tree']==c['assembly_tree']
                assert b['assembly_solver']==c['assembly_solver']
                assert c['assembly_solver']['residual_mm']<1e-7
                for x,y in zip(a['assembly_tree'],c['assembly_tree']):
                    assert x['path']==y['path']
                    if x['depth']>1:assert x['local']==y['local']
                    moving=x['path'].split('/')[0] in a['translation_groups'][target]
                    assert moving==(x['path'] in write['moved_paths'])
                    near([r[3]-q[3] for r,q in zip(y['world'],x['world'])],SHIFT if moving else [0,0,0])
                for f in FILES:
                    if f!=main:assert digest(source/f)==digest(folder/f)
                outname='unit' if name=='Unit' else 'edited'
                part=args.out/outname
                part.mkdir(exist_ok=True)
                for f in FILES:
                    if f==main or not (part/f).is_file():shutil.copyfile(folder/f,part/f)
                tests[name].update(moved=moved,report=write,edited_sha256=digest(folder/main))
                if args.compare:
                    ext=args.compare/outname
                    audit=json.loads((ext/'audit.json').read_bytes())[main]
                    assert digest(folder/main)==digest(ext/main)==audit['sha256']
                    compare_audit(c,audit)
                    tests[name]['edited_COM']=True
                undo=call(move(a['translation_groups'][target][-1],[-x for x in SHIFT]))
                near(a['assembly_box_mm'],undo['assembly_box_mm'])
                for x,y in zip(a['assembly_tree'],undo['assembly_tree']):
                    near([r[3] for r in x['world']],[r[3] for r in y['world']])
                tests[name]['reverse']=True
            print('PASS',name,tests[name]['count'],'occurrences,',dof,'DoF,',moved,'moved')
    result=dict(ok=True,tests=tests,engine_sha256=digest(args.io),external_audit=bool(args.compare))
    (args.out/'nest7.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixtures',type=Path,default=WORK/'input')
    ap.add_argument('--io',type=Path,default=ROOT/'engine/wao-io.exe')
    ap.add_argument('--out',type=Path,default=WORK/'test')
    ap.add_argument('--compare',type=Path,help='Output directory from earlier tests independently audited with COM')
    run(ap.parse_args())

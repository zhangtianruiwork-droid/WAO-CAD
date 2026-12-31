"""Native orthogonal datum mates. No COM dependency. Optional external audit check."""
import argparse
from pathlib import Path
import shutil
import json
import subprocess
from test_nest7 import WORK,ROOT,near,compare_audit,digest

CASES={
    'Flush':(9,5,[24,5,0],[0,0,0]),
    'Spacing':(6,4,[24,-7,0],[0,0,0]),
    'Slide':(2,2,[24,0,0],[0,0,0]),
    'Coupled':(6,4,[24,5,0],[24,0,0])
}

def run(args):
    folder=args.out.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    reference=json.loads((args.fixtures/'audit.json').read_bytes())
    edited=json.loads((args.compare/'audit.json').read_bytes()) if args.compare else {}
    results={}
    plate='Plate.SLDPRT'
    shutil.copyfile(args.fixtures/plate,folder/plate)
    for name,(dof,t_dof,xyz,coupled) in CASES.items():
        main=name+'.SLDASM'
        if main not in reference:continue
        shutil.copyfile(args.fixtures/main,folder/main)
        def call(delta=None,ok=True):
            before=digest(folder/main)
            op=dict(type='translate',name='Plate-2',value=delta) if delta else None
            data=dict(file=main,edit=op,folder=str(folder),files=[plate,main])
            p=subprocess.run([args.io],input=json.dumps(data).encode(),capture_output=True,check=True,timeout=180)
            v=json.loads(p.stdout)
            assert v['ok']==ok,(name,v.get('message'),delta)
            if not ok:assert before==digest(folder/main)
            return v
        v=call()
        assert not v['assembly_errors'] and v['position_cache_verified']
        assert v['assembly_solver']['dof']==dof
        assert v['assembly_solver']['translation_dof']==t_dof
        assert v['assembly_solver']['residual_mm']<1e-7
        assert reference[main]['sha256']==digest(folder/main)
        compare_audit(v,reference[main])
        old_design=json.loads((folder/'design.json').read_bytes())['design']
        refused=call([0,0,5],False)['message']
        if name=='Slide':
            assert v['translation_axes']['Plate-2']=={'x':['Plate-2'],'y':[],'z':[]}
            call([12,2,0],False)
        if name=='Coupled':
            assert v['translation_axes']['Plate-2']=={'x':['Plate-2','Plate-3'],'y':['Plate-2'],'z':[]}
        updated=call(xyz)
        assert updated['verified'] and updated['position_cache_verified']
        info=json.loads((folder/'design.json').read_bytes())
        assert info['design']==old_design
        again=call()
        assert v['mates']==updated['mates']==again['mates']
        assert again['components']==updated['components']
        assert again['assembly_solver']==updated['assembly_solver']
        assert again['assembly_solver']['residual_mm']<1e-7
        for a,b in zip(v['components'],again['components']):
            shift=[u[3]-v[3] for u,v in zip(b['transform'],a['transform'])]
            near(shift,{'Plate-1':[0.,0.,0.],'Plate-2':xyz,'Plate-3':coupled}[a['name']])
        if args.compare:
            assert digest(folder/main)==digest(args.compare/main)==edited[main]['sha256']
            compare_audit(again,edited[main])
        results[name]=dict(dof=dof,translation_dof=t_dof,delta_mm=xyz,coupled_delta_mm=coupled,refused=refused,
                           source_COM=True,edited_COM=bool(args.compare),sha256=digest(folder/main),report=info['writeReport'])
        print('PASS',name,'dof',dof,'translate',xyz,'follower',coupled,'external audit',bool(args.compare))
    assert set(results) in ({'Coupled'},{'Flush','Spacing','Slide'})
    assert digest(folder/plate)==digest(args.fixtures/plate)
    (folder/'nest7_planes.json').write_text(json.dumps(dict(ok=True,engine_sha256=digest(args.io),results=results),ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixtures',type=Path,default=WORK/'planes2')
    ap.add_argument('--out',type=Path,default=WORK/'planes-edited')
    ap.add_argument('--compare',type=Path)
    ap.add_argument('--io',type=Path,default=ROOT/'engine/wao-io.exe')
    run(ap.parse_args())

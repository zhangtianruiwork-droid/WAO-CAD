"""Offline-only EXE acceptance tests for the two three-axis post templates.

No machine connection, no cloud access, no existing project directory. A separate
strict decoder replays each emitted command numerically against the CAM record.
This is not a controller emulator or a physical-machine validation.
"""
from pathlib import Path
import hashlib
import os,subprocess,csv
import json
import math
import re
import sys
import tempfile
from test_studies import api,server,study,ARTIFACTS,mount,vec,close

ARTIFACTS['post']={'program.nc','post.json','replay.json','trajectory.csv'}
MOVE=re.compile(r'G1 X(-?\d+\.\d{4}) Y(-?\d+\.\d{4}) Z(-?\d+\.\d{4}) F(\d+\.\d{3})')

def replay(blobs,s,options,path,cam_options):
    raw=blobs['program.nc']
    digest=hashlib.sha256(raw).hexdigest()
    info=json.loads(blobs['post.json'])
    assert info['machine_connection'] is False
    assert info['cam']==options['cam'] and info['options']==options
    assert s['program_sha256']==digest==info['summary']['program_sha256']
    lines=raw.decode('ascii').splitlines()
    assert len(lines)==s['lines'] and all(0<len(x)<=78 for x in lines)
    assert all(re.fullmatch(r'\([^()]*\)',t) for t in lines[:4])
    assert 'MANUALLY PRELOAD T1' in lines[1] and 'REQUIRE G54 START' in lines[2]
    pre=['M5','M9','G17 G21 G40 G49 G54 G80 G90 G94']
    if options['controller']=='linuxcnc':
        pre+=['G61.1']
    else:
        assert 'GRBL 1.1' in lines[0] and all('G61.1' not in x for x in lines)
    pre+=['M0',f"S{options['rpm']} M3",'G4 P3']
    assert lines[4:4+len(pre)]==pre
    assert lines[-3:]==['M5','M9','M2']
    motion=lines[4+len(pre):-3]
    assert len(motion)==len(path['moves'])==s['moves']
    xyz=[]
    times=[]
    speeds=[min(cam_options['rapid'],options['maxfeed']),cam_options['plunge'],cam_options['feed']]
    speeds.append(speeds[0])
    for command,(kind,expected) in zip(motion,path['moves']):
        match=MOVE.fullmatch(command)
        assert match,command
        x,y,z,rate=map(float,match.groups())
        assert 0<rate<=options['maxfeed']
        close(rate,speeds[kind],1e-6,0)
        p=[x,y,z]
        vec(p,expected,5.01e-5)
        if xyz:times.append(math.dist(p,xyz[-1])/rate)
        xyz.append(p)
        for v,off,lo,hi in zip(p,options['offset'],options['limits'][:3],options['limits'][3:]):
            assert lo<v+off<hi
    vec(s['first'],xyz[0])
    vec(s['last'],xyz[-1])
    close(s['last'][2],path['safe'],5.01e-5,0)
    bounds=[func(p[j] for p in xyz)+options['offset'][j] for func in (min,max) for j in range(3)]
    vec(s['bounds'],bounds,1e-8)
    close(s['minutes'],sum(times))
    machine=json.loads(blobs["replay.json"])
    if os.environ.get("WAO_TEST_PLAYBACK")=="1":
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path_file=Path(folder)/"replay.json"
            path_file.write_bytes(blobs["replay.json"])
            subprocess.run(["node",str(Path(__file__).with_name("test_machine_view.cjs")),str(path_file)],timeout=60,check=True)
    assert machine["summary"]["blocks"]==len(motion)==len(machine["trace"])
    report=machine["summary"]
    assert report["sampled_gouges"]==0 and report["estimated_removed_mm3"]>0
    assert all(k>0 for k in report["min_travel_margin_mm"])
    assert len(machine['final_heights'])==math.prod(report['grid'])
    assert all(goal is None or z>=goal-1e-4 for z,goal in zip(machine["final_heights"],machine["target_heights"]))
    elapsed=3.
    table=list(csv.reader(blobs['trajectory.csv'].decode().splitlines()))
    assert len(table)==len(motion)+1
    for i,frame in enumerate(machine["trace"]):
        vec(frame,list(map(float,table[i+1])),1e-7)
        assert int(frame[0])==i+len(pre)+5
        vec(frame[2:5],xyz[i])
        vec(frame[5:8],[a+b for a,b in zip(xyz[i],options["offset"])])
        dt,peak,acc,ta=frame[10],frame[12],frame[13],frame[14]
        if i:
            length=math.dist(xyz[i],xyz[i-1])
            close(frame[9],length)
            close(peak,acc*ta)
            close(length,(dt-ta)*peak)
            assert peak<=frame[8]/60+1e-6
        elapsed+=dt
        close(frame[11],elapsed)
    close(elapsed,report["seconds"])
    assert elapsed>3+sum(times)*60
    parser=os.environ.get('WAO_GRBL_PARSER')
    if parser and options['controller']=='grbl':
        result=subprocess.run([parser],input=raw,capture_output=True,check=True,timeout=45)
        parsed=[list(map(float,row.split(','))) for row in result.stdout.decode('ascii').splitlines()]
        assert len(parsed)==len(motion)
        errs=[]
        for i,(row,x,y,z,feed) in enumerate(parsed):
            assert int(row)==machine["trace"][i][0]
            close(feed,machine["trace"][i][8],1e-3)
            errs.extend(abs(a-b) for a,b in zip([x,y,z],path['moves'][i][1]))
        assert max(errs)<0.0001
        print('PASS original Grbl parser',result.stderr.decode().strip(),'max position error',max(errs))
        fail=subprocess.run([parser],input=raw.replace(b'G17 G21',b'G999 G21'),capture_output=True,timeout=20)
        assert fail.returncode!=0
    print('PASS',s['controller'],len(motion),'positions,',s['passes'],'passes,',digest,flush=True)

def checks(home):
    part=api('studio_commit',id='plate',features=mount())
    part=dict(id=part['id'],revision=part['revision'])
    cam=dict(resolution=160,diameter=6,pitch=2.5,stepdown=3,margin=9,clearance=8,leave=.4,feed=500,plunge=120,rapid=2400)
    job,cam_files=study(home,part,'cam',cam)
    assert all(t.startswith('(') for t in cam_files['simulation.nc'].decode('ascii').splitlines())
    path=json.loads(cam_files['field.json'])
    tool=dict(number=1,diameter=6,stickout=50,holder=25)
    cfg=dict(cam=job['job'],rpm=6000,controller='linuxcnc',tool=tool,limits=[-300,-250,-120,300,250,120],
             offset=[35,-15,-60],maxfeed=1900,maxrpm=12000,clamp=1,boxes=[[150,140,0,160,150,50]])
    keys=[]
    for kind in ['linuxcnc','grbl']:
        opts={**cfg,'controller':kind}
        if kind=='grbl':opts.update(machine=dict(speed=[3000,3000,2000],acceleration=[260,230,140],flute=40,shank=8))
        out,files=study(home,part,'post',opts)
        replay(files,out['summary'],opts,path,cam)
        keys.append(dict(**part,job=out['job']))
    before=api('eng_runs',**part)
    # The first long horizontal cut crosses x=0. Endpoint-only checks would miss
    # this box and the elevated holder collision directly above it.
    failures=[
        dict(cam=out['job']),dict(controller='fanuc'),dict(controller='grbl\nG0'),
        dict(rpm=13000),dict(rpm=0),dict(rpm=6000.1),dict(maxfeed=100),dict(offset=[400,0,0]),
        dict(limits=[-10,-10,-1,10,10,1]),dict(limits=[0]*6),dict(clamp=-1),
        dict(tool={**tool,'diameter':5.9}),dict(tool={**tool,'number':100}),
        dict(tool={**tool,'holder':4}),dict(tool={**tool,'stickout':12}),
        dict(boxes=[[0,0,0,0,1,1]]),dict(boxes=[[0,-54,26,1,-53,28]]),
        dict(boxes=[[0,-46,90,1,-45,91]]),dict(boxes=None),dict(boxes=cfg['boxes']*65)
    ]
    machine=opts['machine']
    failures.extend(dict(machine={**machine,**bad}) for bad in [
        dict(speed=[100,3000,3000]),dict(acceleration=[300,0,150]),dict(flute=12),
        dict(flute=70),dict(shank=5),dict(shank=40),dict(speed=[5,9])])
    for case in failures:
        api('eng_post',False,**part,options={**cfg,**case})
    for key in cfg:
        api('eng_post',False,**part,options={k:v for k,v in cfg.items() if k!=key})
    assert before==api('eng_runs',**part)
    # Reject edits of source CAM data; only touch this test's disposable files.
    source=Path(job['folder'])/'field.json'
    original=source.read_bytes()
    source.write_bytes(original+b' ')
    api('eng_post',False,**part,options=cfg)
    for ref in keys:
        issue=api('eng_verify',False,**ref)
        assert issue['source_match'] and not issue['parent_match'] and 'parent' in issue['changed']
    source.write_bytes(original)
    assert api('eng_verify',**part,job=job['job'])['source_match']
    # Even valid JSON with a different manifest digest must not be relinked.
    meta=source.with_name('manifest.json')
    saved=meta.read_bytes()
    meta.write_bytes(saved+b' ')
    assert not api('eng_verify',False,**keys[0])['parent_match']
    meta.write_bytes(saved)
    assert api('eng_verify',**keys[0])['parent_match']
    nc=Path(out['folder'])/'program.nc'
    original=nc.read_bytes()
    nc.write_bytes(original+b'\n')
    assert 'program.nc' in api('eng_verify',False,**keys[-1])['changed']
    nc.write_bytes(original)
    nextpart=api('studio_commit',id='plate',base=part['revision'],features=[dict(op='add',shape='box',w=60,d=20,h=10)])
    api('eng_post',False,id='plate',revision=nextpart['revision'],options=cfg)
    print('PASS post rejects unsupported input, mismatch, limits, swept collision and tampering.')
    return keys

if __name__=='__main__':
    exe=Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix='axis-post-') as temp:
        home=Path(temp).resolve()
        with server(exe,home):
            keys=checks(home)
        with server(exe,home):
            for ref in keys:
                assert api('eng_verify',**ref)['source_match']
                assert api('eng_inspect',**ref)['mode']=='post'
        print('PASS post after reopen, independent offline replay only.')


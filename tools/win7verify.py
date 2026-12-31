"""Verify signed-off results from an offline guest. Reads a closed virtual FAT disk only."""
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from win7qa import PyFatFS, BASE, EXTRA, OFFSET, EXPECTED, ISO_SHA, digest, plan

def sha(data):
    return hashlib.sha256(data).hexdigest()

def near(a,b,tol=1e-4):
    assert math.isclose(a,b,abs_tol=tol,rel_tol=0),(a,b,tol)

def document_checks(key, a, b, r, data):
    trio=[a,b,r]
    if key in ('plate','mount','spline','row','thick'):
        assert a['records']==b['records']==r['records']
        dim='D19@AXIS_04_Cut' if key=='mount' else 'D1@AxisBase'
        values=[next(d['value'] for d in v['dimensions'] if d['name']==dim) for v in trio]
        changes={'mount':(23,24),'plate':(12,18),'spline':(12,17.5),'row':(12,16),'thick':(12,17)}
        x,y=changes[key]
        near(values[0],x)
        near(values[1],y)
        near(values[2],y)
        for v in trio:
            rebuilt=v['rebuild']
            assert rebuilt['ok'] and rebuilt['solids']==1 and v['stale'] is False
            near(rebuilt['volume'],v['nativeVolume'])
            assert 0<=rebuilt['step_error_mm3']<max(0.0001,5e-6*rebuilt['volume'])
        assert b['cache']['status']=='refreshed' and r['cache']['status']=='volume_matched'
        near(b['nativeVolume'],r['nativeVolume'])
        if key in ('plate','thick'):
            near(a['nativeVolume'],38400)
            near(r['nativeVolume'],3200*y)
        if key=='mount':
            near(a['nativeVolume'],181572.47580655)
            near(r['nativeVolume'],182364.15715525384)
        if key=='row':
            assert [v['rebuild']['faces'] for v in trio]==[9,12,12]
        assert a['nativeVolume']!=r['nativeVolume']
        data.update(parameter=dim,mm=values,records=len(r['records']),
            sketches=len(r['sketches']),dimensions=len(r['dimensions']),
            native_mm3=[v['nativeVolume'] for v in trio],
            rebuilt_mm3=[v['rebuild']['volume'] for v in trio],
            faces=[v['rebuild']['faces'] for v in trio],
            step_error_mm3=[v['rebuild']['step_error_mm3'] for v in trio],
            cache=[v['cache']['status'] for v in trio])
    elif key=='pair':
        xs=[next(c['transform'][0][3] for c in v['components'] if c['name']=='Plate-2') for v in trio]
        near(xs[1]-xs[0],10)
        near(xs[1],xs[2])
        for v in trio:
            assert len(v['components'])==2 and all(c['local'] for c in v['components'])
        data.update(moved='Plate-2',x_mm=xs)
    elif key=='sheet':
        assert 'QA-sheet' in a['sheets'] and 'QA-draft' in b['sheets']
        assert b['sheets']==r['sheets'] and len(r['sheets'])==2
        data['sheets']=[v['sheets'] for v in trio]
    elif key=='slide':
        for v in trio:
            assert v['assembly_solver']['dof']==2
            assert v['translation_axes']['Plate-2']=={'x':['Plate-2'],'y':[],'z':[]}
            assert len(v['mates'])==4
        poses=[{c['name']:[row[3] for row in c['transform'][:3]] for c in v['components']} for v in trio]
        for cur in poses[1:]:
            for name,xyz in cur.items():
                for i,p in enumerate(xyz):
                    near(p-poses[0][name][i],24 if i==0 and name=='Plate-2' else 0,1e-7)
        data.update(mates=len(r['mates']),free_dof=r['assembly_solver']['dof'],shift_mm=[24,0,0])
    elif key=='nest':
        group=['Block-2','Block-3','Unit-1']
        for v in trio:
            s=v['assembly_solver']
            assert v['assembly_depth']==3 and v['leaf_instances']==12 and len(v['assembly_tree'])==18
            assert s['rank']==s['rows']==18 and s['dof']==6 and s['residual_mm']<1e-7
            assert v['position_cache_verified'] and v['translation_groups']['Block-2']==group
        assert a['mates']==b['mates']==r['mates']
        assert b['assembly_tree']==r['assembly_tree']
        before={x['path']:x for x in a['assembly_tree']}
        moved=0
        for item in r['assembly_tree']:
            path=item['path']
            move=path.split('/')[0] in group
            moved+=int(move)
            for i,dx in enumerate([32,-4,11] if move else [0,0,0]):
                near(item['world'][i][3]-before[path]['world'][i][3],dx,1e-7)
        assert moved==15
        data.update(depth=3,leaves=12,instances=18,moved=moved,shift_mm=[32,-4,11],
                    constraint_rank=s['rank'],residual_mm=s['residual_mm'],free_dof=s['dof'])
    elif key in ('tol','views','joint'):
        def dims(v,name):
            d=next(t for t in v['drawing_dimensions'] if t['name']==name)
            return [d[f] for f in ('nominal_mm','lower_mm','upper_mm')]
        top=[dims(v,'RD1@TopAxis') for v in trio]
        front=[dims(v,'RD1@FrontAxis') for v in trio]
        for row in front:
            for x,y in zip(row,[80,-0.16,0.16]):
                near(x,y)
        if key=='tol':
            for row,want in zip(top,[[12,-0.13,0.27],[12,-0.29,0.31],[12,-0.29,0.31]]):
                for x,y in zip(row,want):
                    near(x,y)
        else:
            near(top[1][0],17)
            near(top[2][0],17)
            assert a['drawing_links'][0]['driver_name']=='D1@AxisBase'
            for v in (b,r):
                link=next(x for x in v['drawing_links'] if x['view']=='TopAxis')
                assert link['cached_mm']==link['projected_mm']==[115,72,195,89]
                assert link['status']=='bounds_match'
                near(link['driver_mm'],17)
            data['updated_top_cached_mm']=link['cached_mm']
        data.update(top_mm=top,front_mm=front)
    else:
        raise AssertionError(key)

def verify(tag,exe):
    if not __debug__:
        raise RuntimeError('Do not disable Python assertions')
    assert re.fullmatch(r'[a-zA-Z0-9_-]+',tag)
    launch=json.loads(Path(tag+'.json').read_bytes())
    assert launch['status']==0 and launch['hashes']['source.iso']==ISO_SHA
    for path,h in EXPECTED.items():
        assert launch['hashes'][path]==h
    assert launch['hashes']['boot.iso']==digest('boot.iso')
    meta=json.loads(Path('inputs.json').read_bytes())
    cases=dict(BASE)
    if meta['mode']=='full':
        cases.update(EXTRA)
    elif meta['mode']=='probe':
        cases={'plate':BASE['plate']}
    out=Path(tag+'-results')
    out.mkdir(exist_ok=True)
    with PyFatFS('qa.img',offset=OFFSET,read_only=True) as fs:
        def locate(path):
            at='.'
            for leaf in path.split('/'):
                children=fs.listdir(at)
                names=[item for item in children if item.casefold()==leaf.casefold()]
                if len(names)!=1:
                    raise FileNotFoundError((path,at,children))
                at=names[0] if at=='.' else at+'/'+names[0]
            return at
        def read(path):
            return fs.readbytes(locate(path))
        def readtext(path):
            return read(path).decode('utf-8').replace('\r','')
        def report(key):
            return json.loads(read('REPORTS/'+key+'.json'))
        oslog=readtext('OS.TXT')
        log=readtext('RUN.TXT')
        for f in ['OS.TXT','RUN.TXT','PLAN.TXT','ERR.TXT']:
            (out/f).write_bytes(read(f))
        for f in fs.listdir('REPORTS'):
            assert re.fullmatch(r'[a-z0-9-]+\.(json|err)',f,re.I)
            (out/f).write_bytes(read('REPORTS/'+f))
        assert plan(cases)==readtext('PLAN.TXT')
        assert readtext('ERR.TXT').strip()==''
        if meta['mode']=='full':
            assert launch['fixture_sha256']==meta['inputs']
            assert launch['seed_sha256']['WAO.EXE']==digest(exe)
            assert launch['hashes']['boot.wim']==digest('boot.wim')
            assert launch['boot_wim_inventory']['solidworks_matches']==0
            assert launch['args'][launch['args'].index('-nic')+1]=='none'
            for n,h in launch['seed_sha256'].items():
                assert sha(read(n))==h,n
        assert 'WinVOS' in oslog and '[Version 10.0.26100.10068]' in oslog
        marks=['SW_REG_EXIT','SW_REG32_EXIT','SW_FILE_EXIT','SW_DISK_EXIT']
        assert all(m+'=1' in oslog for m in marks)
        assert oslog.count('File Not Found')==2
        assert oslog.count('unable to find the specified registry key or value')==2
        assert 'NT_KERNEL=10.0.26100 WINE=false' in log
        assert 'END failures=0' in log and 'CODE=0' in log
        assert sha(read('WAO.EXE'))==digest(exe)
        assert sha(read('TEST.EXE'))==digest('test.exe')
        for inp,hashvalue in meta['inputs'].items():
            assert sha(read(inp))==hashvalue
        versions=readtext('REPORTS/version.json').strip()
        assert versions.startswith('WAO CAD 7.' if meta['mode']=='full' else 'WAO CAD ')
        status={k:int(v) for k,v in re.findall(r'^RET ([a-z-]+) (-?\d+) ',log,re.M)}
        result={'sha256':digest(exe),'version':versions,'launch':launch,
                'guest':'Microsoft Windows 10.0.26100.10068 x64 Validation OS',
                'isolation':{'nt_kernel':'10.0.26100','wine':False,
                'no_solidworks_checks':{m:1 for m in marks},'network':False,
                'media':['read-only boot.iso','new FAT32 image']},
                'launcher_sha256':digest('test.exe'),'guest_os_log':oslog,'guest_run_log':log,
                'input_archive_sha256':meta.get('zip_sha256'),'mode':meta['mode'],'attempted_calls':len(status),'checks':{}}
        assert status['version']==0
        for key,(filename,edit,refs) in cases.items():
            keys=[key+'-'+op for op in ('open','edit','verify','reopen')]
            assert all(status[name]==0 for name in keys)
            a,b,integrity,r=map(report,keys)
            assert all(v.get('ok') is True for v in [a,b,integrity,r]),key
            assert all(v['engine']=='rust' for v in [a,b,r])
            assert a['id']==b['id']==key and r['id']==key+'-copy'
            assert a['revision']==r['revision']=='N0001'
            assert b['revision']==integrity['revision']=='N0002'
            assert b['history']==['N0001','N0002']
            assert b['verified'] is True and integrity['hashes'] is True
            assert 'EMPTY_PROJECTS '+key in log.splitlines()
            fresh='fresh/'+key+'/'
            confirmed=[filename] if key=='row' else [filename,*refs]
            assert sorted(fs.listdir(locate(fresh[:-1])))==sorted(confirmed)
            orig=meta['inputs']['cases/'+key+'/'+filename]
            assert a['hashes'][filename]==orig and b['hashes'][filename]!=orig
            for f in confirmed:
                assert sha(read(fresh+f))==r['hashes'][f]==b['hashes'][f]
                if f!=filename and key!='joint':
                    assert a['hashes'][f]==r['hashes'][f]
                (out/key).mkdir(exist_ok=True)
                (out/key/f).write_bytes(read(fresh+f))
            data={'file':filename,'edit':edit,'verify':True,'input':orig,'saved':r['hashes'][filename],
                  'reopened_files':confirmed,'reopened_project':r['id']}
            document_checks(key,a,b,r,data)
            if key=='nest':
                assert 'negative-lock' in status
                refusal=report('negative-lock')
                assert refusal['ok'] is False
                data.update(fixed_instance_rejected=True,reason=refusal.get('message'))
            if key=='slide':
                for name in ('y','z'):
                    assert 'negative-'+name in status
                    refusal=report('negative-'+name)
                    assert refusal['ok'] is False
                    data['refused_'+name]=refusal.get('message')
            if key=='joint':
                assert a['drawing_linked_editable'] is True
                assert a['hashes']['Plate.SLDPRT']!=b['hashes']['Plate.SLDPRT']
                data.update(linked_model_sha256=b['hashes']['Plate.SLDPRT'])
            if key=='views':
                assert a['hashes']['Plate.SLDPRT']==result['checks']['thick']['saved']
                data['same_drawing_as_joint']=data['saved']==result['checks']['joint']['saved']
                data['same_part_as_joint']=a['hashes']['Plate.SLDPRT']==result['checks']['joint']['linked_model_sha256']
                assert data['top_mm'][-1]==result['checks']['joint']['top_mm'][-1]
            result['checks'][key]=data
            print('PASS',key)
        assert len(status)==1+4*len(cases)+int('nest' in cases)+2*int('slide' in cases)
    dest=Path(tag+'-evidence.json')
    dest.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')
    print(len(cases),'cases',len(status),'calls',dest)
    return result

if __name__=='__main__':
    verify(*sys.argv[1:])

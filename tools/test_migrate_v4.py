"""python -B -X utf8 tools/test_migrate_v4.py <4.0 EXE> <5.0 EXE> [directory of QA package ZIPs]

Black-box migration test in temporary working directories. Close all WAO processes
before running. No SOLIDWORKS invocation. Optional ZIPs are trusted AXIS 4 native
QA packages, only used as opaque archives. Default fixture uses placeholder bytes
and does not test any proprietary file parser.
"""
import hashlib,io,json,os,re,subprocess,sys,tempfile,zipfile
from pathlib import Path
from test_studies import mount

def sha(blob):return hashlib.sha256(blob).hexdigest()
def encoded(d):return json.dumps(d,ensure_ascii=False,allow_nan=False).encode()
def snapshot(root):return {p.relative_to(root):sha(p.read_bytes()) for p in root.rglob('*') if p.is_file()}

def cli(exe,home,cmd,arg,body=None,expected=True):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('WAO_')}
    env['WAO_HOME']=env['AXIS_HOME']=str(home)
    p=subprocess.run([exe,cmd,arg],input=encoded(body) if body else b'',capture_output=True,
                      env=env,cwd=home.parent,timeout=240)
    if not expected:
        assert p.returncode!=0,(cmd,p.stdout[:240])
        return
    assert p.returncode==0,(cmd,p.stderr[:600].decode('utf-8','replace'))
    res=json.loads(p.stdout)
    assert res['ok'],str(res)[:400]
    return res

def v4_fixture(exe,home):
    def api(op,**kw):return cli(exe,home,'--call',op,kw)
    api('studio_commit',id='mount',features=mount())
    ref=dict(id='mount',revision='P0001')
    drawing=api('eng_drawing',**ref)
    policy=api('quality_describe')
    api('eng_gdt',**ref,options={**policy['example'],'drawing':drawing['job']})
    cam=api('eng_cam',**ref,options=dict(resolution=80,diameter=6,pitch=2.5,stepdown=3,margin=9,clearance=8,leave=.4))
    api('eng_post',**ref,options={**policy['post'],'cam':cam['job']})
    api('eng_multi',**ref,options=dict(material='steel',resolution=24,fixed='-X',force=[0,0,-60],compare=True,
                                    amps=125,watts=5,h=10,duration=60,steps=16))
    api('studio_commit',id='surface',features=[dict(op='add',shape='nurbs',surface=api('studio_describe')['nurbs']['example'])])
    config=api('asm_describe')['linkage']['examples']['four']
    solved=api('asm_linkage',params=config)
    config['bindings']={}
    for m in solved['members']:
        pid='rod-'+m['key']
        r=api('studio_commit',id=pid,features=m['features'])
        config['bindings'][m['key']]=dict(part=pid,revision=r['revision'],z=m['z'],span=m['span'])
    api('asm_linkage_commit',id='fourbar',params=config)
    print('PASS AXIS 4 geometry, GDT, CAM, post, multiphysics and linkage fixture generation',flush=True)

def archive(projects,blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        assert z.testzip() is None
        summary=json.loads(z.read('summary.json'))
        pid,rev=summary['id'],summary['revision']
        assert re.fullmatch(r'[a-z][a-z0-9_-]{0,23}',pid) and re.fullmatch(r'N\d{4,11}',rev)
        folder=projects/'native'/pid/rev
        folder.mkdir(parents=True)
        for name in z.namelist():
            assert Path(name).name==name and ':' not in name and not Path(name).is_reserved()
            assert name not in ('..','manifest.json','package.zip')
            with (folder/name).open('xb') as file:file.write(z.read(name))
    (folder/'package.zip').write_bytes(blob)
    (folder/'manifest.json').write_bytes(encoded({k.name:v for k,v in snapshot(folder).items()}))
    return folder/'summary.json'

def placeholder():
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        files={'零件.SLDPRT':b'not-a-document; migration hash fixture only'}
        for k,v in files.items():z.writestr(k,v)
        z.writestr('summary.json',encoded(dict(id='qa',revision='N0001',file=next(iter(files)),
                                                hashes={k:sha(v) for k,v in files.items()})))
    return b.getvalue()

def main(old_exe,new_exe,qa_dir=None):
    if not __debug__:raise ValueError('Run without -O')
    assert old_exe.is_file() and new_exe.is_file()
    with tempfile.TemporaryDirectory(prefix='axis-transfer-') as tmp:
        old=Path(tmp)/'old';old.mkdir()
        new=Path(tmp)/'new'
        src=old/'projects';dst=new/'projects'
        v4_fixture(old_exe,old)
        packages=[p.read_bytes() for p in qa_dir.glob('*.zip')] if qa_dir else [placeholder()]
        assert packages,'No QA archive found'
        summaries=[archive(src,p) for p in packages]
        before=snapshot(src)
        upload=src/'native-stage'/'unfinished'
        upload.mkdir(exist_ok=True,parents=True)
        (upload/'test.SLDPRT').write_bytes(b'uncommitted')
        def migrate(expected=True):return cli(new_exe,new,'--import-v4',old,expected=expected)
        original=summaries[0].read_bytes()
        summaries[0].write_bytes(original+b' ')
        migrate(False)
        assert not dst.exists()
        summaries[0].write_bytes(original)
        receipt=migrate()
        assert receipt['native_archives']==len(packages) and receipt['skipped_upload_cache'] and receipt['copied_only']
        assert before==snapshot(dst) and len(before)==receipt['files']
        assert all(sha((src/k).read_bytes())==v for k,v in before.items())
        assert (upload/'test.SLDPRT').read_bytes()==b'uncommitted'
        migrate(False)
        assert before==snapshot(dst),'Existing destination was modified'
        print('PASS v4 import, corruption rejection, no overwrite, upload cache omitted,',
              len(before),'files,',len(packages),'native archives, byte digests match')

if __name__=='__main__':
    if len(sys.argv) not in (3,4):raise SystemExit(__doc__)
    main(*[Path(p).resolve() for p in sys.argv[1:]])

"""Black-box trial of a pinned WAO standalone build, with no external CAD processes.

python -X utf8 -B tools/test_drawing7_final.py target/draw7/views-XXXXX
The input folder is produced separately with tools/fixture_drawing7.py.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from test_drawing7 import digest, streams, changed, DE, DL, PM, VB, DRAW, PART, EDIT, ROOT

EXPECTED = os.getenv('WAO_EXPECT_SHA256')
COPY_FIELDS = ['revision','hashes','drawing_linked_editable','drawing_dimensions',
               'drawing_links','drawing_projection','drawing_exports','writeReport','verified']


def local_trial(exe, fixtures, work, archive, report):
    home = work / 'home'
    env = dict(os.environ, WAO_HOME=str(home))
    calls = report['checks']

    def cli(*args, expect=True):
        p = subprocess.run([exe,*args],env=env,capture_output=True,timeout=240)
        try:
            result = json.loads(p.stdout)
        except (ValueError,UnicodeError):
            raise RuntimeError('Unexpected CLI output ' + repr((args,p.returncode,p.stdout[:180],p.stderr[:260])))
        assert result['ok'] is expect,(args,p.returncode,result.get('message'))
        return result

    def api(op, expect=True, **body):
        return cli('--call','native_'+op,json.dumps(body),expect=expect)

    def run_case(key,source,mode):
        print('Testing',key,flush=True)
        src = work / key
        src.mkdir()
        shutil.copyfile(fixtures/(source+'.SLDDRW'),src/DRAW)
        shutil.copyfile(fixtures/PART,src/PART)
        src_hashes = {f:digest(src/f) for f in (DRAW,PART)}
        base = home/'projects'/'native'/key
        case = dict(name=key,source=source,mode=mode,source_sha256=src_hashes,events=[])
        calls.append(case)

        def record(v, action, previous=None):
            d = base / v['revision']
            assert v['ok'] and d.is_dir() and v['engine']=='rust'
            hashes = {f:digest(d/f) for f in (DRAW,PART,'views.svg','views.dxf')}
            for f in (DRAW,PART):
                assert v['hashes'][f] == hashes[f]
            assert v['drawing_projection']['views'] == 2
            assert len(ET.parse(d/'views.svg').findall('.//{http://www.w3.org/2000/svg}path[@class="MODEL"]')) == 8
            assert (d/'views.dxf').read_text(encoding='ascii').count('0\nLINE\n8\nMODEL\n')==8
            event = dict(action=action,sha256=hashes,**{k:v[k] for k in COPY_FIELDS if k in v})
            if previous:
                before=base/previous['revision']
                delta=changed(streams(before/DRAW),streams(d/DRAW))
                assert delta == ({DE,DL,PM} if action=='drawingTolerance' else
                                 {DE,DL,VB} if mode=='blank' else {DE,DL,PM,VB})
                assert (previous['hashes'][PART]==hashes[PART])==(action=='drawingTolerance' or mode=='reverse')
                event['changed_members']=sorted(delta)
                assert v['verified']
            case['events'].append(event)
            return v

        current = record(cli('--open-native',key,src/DRAW,src/PART),'open')
        assert current['revision']=='N0001' and current['drawing_linked_editable']
        assert len(current['drawing_dimensions']) == (0 if mode=='blank' else 2)
        if mode=='plain':
            assert all(x['kind']=='none' and not x['editable'] for x in current['drawing_dimensions'])

        def reject(edit, old=None):
            revisions = sorted(p.name for p in base.glob('N*'))
            snapshot = {p.name:digest(p) for p in (base/current['revision']).iterdir() if p.is_file()}
            r=api('commit',False,id=key,base=old or current['revision'],edit=edit)
            assert r.get('message')
            assert revisions == sorted(p.name for p in base.glob('N*'))
            assert snapshot == {p.name:digest(p) for p in (base/current['revision']).iterdir() if p.is_file()}
            case['events'].append(dict(action='reject',edit=edit,base=old or current['revision'],
                                       reason=r['message'],unchanged=True))

        def commit(edit):
            return record(api('commit',id=key,base=current['revision'],edit=edit),edit['type'],current)

        if mode in ('blank','plain'):
            reject(EDIT)
        if mode=='bilateral':
            reject(dict(EDIT,lower_mm=-.123))
            reject(dict(EDIT,upper_mm=-.1))
            reject(dict(EDIT,lower_mm=-12))
            reject(dict(EDIT,name='missing'))
            current=commit(EDIT)
            assert current['drawing_dimensions'][1]['limit_mm']==[11.71,12.31]
            reject(EDIT)
            reject(dict(EDIT,upper_mm=.39),'N0001')
        if mode=='symmetric':
            sym=dict(EDIT,name='RD1@FrontAxis')
            reject(sym)
            current=commit(dict(sym,lower_mm=-.2,upper_mm=.2))
            assert current['drawing_dimensions'][0]['limit_mm']==[79.8,80.2]

        def link(n):
            return dict(type='drawingRefresh',model=PART,partEdit=dict(type='dimension',name='D1@AxisBase',value=n))

        if mode=='bilateral':
            reject(link(8))
            reject(dict(link(17),model='Missing.SLDPRT'))
        edit = dict(type='drawingRefresh') if mode=='reverse' else link(17)
        current=commit(edit)
        depth=12 if mode=='reverse' else 17
        assert not current['drawing_refreshable']
        assert all(v['cached_mm']==v['projected_mm'] for v in current['drawing_links'])
        assert current['drawing_links'][1]['cached_mm']==[115,89-depth,195,89]
        if mode!='blank':
            assert current['drawing_dimensions'][1]['nominal_mm']==depth
        if mode=='symmetric':
            assert current['drawing_dimensions'][0]['limit_mm']==[79.8,80.2]
        if mode=='bilateral':
            assert current['drawing_dimensions'][1]['limit_mm']==[16.71,17.31]
        checked=api('verify',id=key)
        assert checked['revision']==current['revision'] and checked['hashes']
        case['verify']=checked
        assert src_hashes=={f:digest(src/f) for f in (DRAW,PART)}
        dest=archive/key
        shutil.copytree(base/current['revision'],dest)
        manifest=json.loads((dest/'manifest.json').read_bytes())
        assert all(digest(dest/f)==h for f,h in manifest.items())
        case['archived_manifest_verified']=True
        reopened=cli('--open-native',key+'2',dest/DRAW,dest/PART)
        assert reopened['drawing_dimensions']==current['drawing_dimensions']
        assert reopened['drawing_links']==current['drawing_links']
        case['reopened']=True
        case['passed']=True
        print('PASS',key,current['revision'],flush=True)

    for key,source,mode in [('dual7','Plate','bilateral'),('symmetric7','Plate','symmetric'),
                            ('plain7','Dims','plain'),('blank7','Blank','blank'),
                            ('other7','Other','alternate'),('deep7','Deep','reverse'),
                            ('high7','High','reverse')]:
        run_case(key,source,mode)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('fixtures',type=Path)
    parser.add_argument('--exe',type=Path,default=ROOT/'target/standalone/WAO-CAD-7.0-x64.exe')
    args=parser.parse_args()
    exe=args.exe.resolve()
    sha=digest(exe)
    assert not EXPECTED or sha==EXPECTED,sha
    root=ROOT/'target/draw7/final'
    root.mkdir(parents=True,exist_ok=True)
    destination=Path(tempfile.mkdtemp(prefix='run-',dir=root))
    print(destination,flush=True)
    now=lambda:datetime.now(timezone.utc).isoformat()
    report=dict(started_utc=now(),standalone=exe.name,sha256=sha,archive=destination.name,
                isolated_axis_home=True,checks=[],passed=False)
    try:
        with tempfile.TemporaryDirectory(prefix='axis-home-',dir=root,ignore_cleanup_errors=True) as folder:
            local_trial(exe,args.fixtures.resolve(),Path(folder),destination,report)
        assert digest(exe)==sha
        report['rejections']=sum(e['action']=='reject' for c in report['checks'] for e in c['events'])
        report['open_checks']=len(report['checks'])*2
        report['successful_commits']=sum(e['action'] in ('drawingTolerance','drawingRefresh') for c in report['checks'] for e in c['events'])
        report['passed']=True
    except Exception as exc:
        report['error']=str(exc)
        raise
    finally:
        report['finished_utc']=now()
        doc=json.dumps(report,ensure_ascii=False,indent=2)
        (destination/'report.json').write_text(doc,encoding='utf8')
        if report['passed']:
            (root/'report.json').write_text(doc,encoding='utf8')
    print('PASS',len(report['checks']),'projects and',report['rejections'],'rejections')


if __name__=='__main__':
    main()

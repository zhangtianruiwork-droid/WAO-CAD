"""Independent AXIS 6 assembly/drawing regression, using only fixture6 outputs.

Run with --create to ask the local SOLIDWORKS adapter to create a new fixture
directory. Without --create or --audit no COM process is started. A separate
--audit can verify the changed copies on a workstation with SOLIDWORKS.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ('Plate.SLDPRT', 'Line.SLDASM', 'Lock.SLDASM', 'Plate.SLDDRW')
DRAWING = FILES[-1]
SHIFT = [6, 5, -2]
RENAMES = [
    dict(name='QA-sheet', value='QA-panel'),
    dict(name='QA-other', value='QA-details-2026'),
]


def call(exe, folder, ok=True, **request):
    obj = dict(request, folder=str(folder.resolve()))
    p = subprocess.run([exe], input=json.dumps(obj).encode(), capture_output=True, timeout=180)
    data = json.loads(p.stdout.decode('utf-8-sig'))
    assert data['ok'] == ok, (request, data.get('message'))
    return data


def components(data):
    return {x['name']: x for x in data['components']}


def coords(x):
    return [row[3] for row in x['transform'][:3]]


def near(a, b):
    assert len(a) == len(b) and all(abs(x-y) < 1e-7 for x,y in zip(a,b)), (a,b)


def audit_assembly(data, model):
    assert data['fullRebuild']
    for result in (data['initial'], data):
        near(result['assembly_box_mm'], model['assembly_box_mm'])
        assert set(components(result)) == set(components(model))
        for name, item in components(result).items():
            assert item['part'] == 'Plate.SLDPRT'
            assert item['local'] and item['fixedPosition'] == (name == 'Plate-1')
            assert item['mateCount'] == sum(name in m['components'] for m in model.get('mates', []))
            near([v*1000 for v in item['matrix'][9:12]], coords(components(model)[name]))


def audit_drawing(data, model):
    assert data['fullRebuild'] and data['sheets'] == model['sheets'] == data['initial']['sheets']
    assert len(data['sheetAudit']) == 3
    for i, sheet in enumerate(data['sheetAudit']):
        assert sheet['name'] == model['sheets'][i] and len(sheet['views']) == 1
        near(sheet['scale'], model['sheet_formats'][i]['scale'])
        view = sheet['views'][0]
        assert view['name'] == model['drawing_views'][i]['view']
        assert view['model'] == 'Plate.SLDPRT'
        near([view['scale']], [sheet['scale'][0]/sheet['scale'][1]])
        near(view['position'], [0.14 if i else 0.09, 0.10])


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(args, folder):
    checks = []
    saved = {}
    for f in FILES:
        shutil.copyfile(args.fixtures/f, folder/f)
    original_part = digest(folder/FILES[0])

    def io(f, op=None, ok=True):
        return call(args.io, folder, ok, file=f, files=list(FILES), edit=op)

    def reject(f, op):
        h0 = digest(folder/f)
        io(f, op, False)
        assert digest(folder/f) == h0
        checks.append(f'{f} refused unchanged {op["type"]}')

    def record(f, model, verify):
        saved[f] = dict(sha256=digest(folder/f), edits=model.get('writeReport'))
        if args.audit:
            audit = call(args.bridge, folder, action='audit', file=f)
            verify(audit, model)
            saved[f]['audit'] = audit
            checks.append(f'{f} SOLIDWORKS initial and forced rebuild')
        if args.compare:
            assert (args.compare/f).read_bytes() == (folder/f).read_bytes()
            verify(json.loads((args.compare/(f+'.audit.json')).read_bytes()), model)
            checks.append(f'{f} exact match to audited fixture')

    for f, name, group, box in [
        ('Line.SLDASM', 'Plate-4', ['Plate-4'], [-40,-20,-6,366,80,54]),
        ('Lock.SLDASM', 'Plate-3', ['Plate-3','Plate-4'], [-40,-20,-6,366,85,54]),
    ]:
        before = io(f)
        assert len(components(before)) == 4 and 'Plate-1' not in before['translations']
        assert before['translation_groups'][name] == group and before['position_cache_verified']
        for invalid, delta in [('Plate-1', SHIFT), ('Plate-5', SHIFT), (name, [0,0,0]), (name, [10001,0,0])]:
            reject(f, dict(type='translate',name=invalid,value=delta))
        out = io(f, dict(type='translate',name=name,value=SHIFT))
        assert out['verified'] and out['position_cache_verified']
        # v7 also moves the two cached transforms of each affected Lock mate.
        assert out['writeReport']['members'] == (8 if f=='Lock.SLDASM' else 7)
        proof=json.loads((folder/'design.json').read_bytes())['writeReport']
        assert proof['xml_bounds_updated'] and proof['bounds_updated']==7
        assert proof['mate_endpoints_updated']==(2 if f=='Lock.SLDASM' else 0)
        after = io(f)
        assert before['references'] == out['references'] == after['references']
        assert before.get('mates') == after.get('mates')
        assert out['components'] == after['components']
        assert out['assembly_box_mm'] == after['assembly_box_mm']
        near(after['assembly_box_mm'], box)
        for key, item in components(before).items():
            d = SHIFT if key in group else [0]*3
            near(coords(components(after)[key]), [x+y for x,y in zip(coords(item),d)])
        checks.append(f'{f} expected transforms, references, constraints, displays and bounds')
        record(f, out, audit_assembly)
        # A second transaction must pick up the new placement and the new extents.
        restored = io(f,dict(type='translate',name=group[-1],value=[-x for x in SHIFT]))
        near(restored['assembly_box_mm'], before['assembly_box_mm'])
        for key,item in components(restored).items():
            near(coords(item), coords(components(before)[key]))
        checks.append(f'{f} round-trip group edit')

    before = io(DRAWING)
    assert len(before['sheets']) == len(before['drawing_views']) == len(before['sheet_formats']) == 3
    assert 'Plate.SLDPRT' in before['references']
    for bad in ('QA-sheet', 'Q', 'bad/name', 'QA-panel', 'QA-other'):
        reject(DRAWING, dict(type='sheets',changes=[RENAMES[0],dict(name='QA-other', value=bad)]))
    out = io(DRAWING,dict(type='sheets',changes=RENAMES))
    after = io(DRAWING)
    assert out['verified'] and after['sheets'] == [before['sheets'][0],'QA-panel','QA-details-2026']
    assert after['references'] == before['references']
    for key in ('drawing_views', 'sheet_formats'):
        assert after[key] == out[key]
        for i,a in enumerate(after[key]):
            assert a == dict(before[key][i], sheet=after['sheets'][i])
    checks.append('Two-sheet transaction preserves all three references, formats and scales')
    record(DRAWING, out, audit_drawing)
    shutil.copyfile(args.fixtures/DRAWING, folder/DRAWING)
    for i,n,d in [(1,1,2),(0,3,1),(2,1,1)]:
        reject(DRAWING,dict(type='sheetScale',name=before['sheets'][i],numerator=n,denominator=0))
        change = dict(type='sheetScale',name=before['sheets'][i],numerator=n,denominator=d)
        out = io(DRAWING,change)
        assert out['verified'] and out['sheet_formats'][i]['scale'] == [n,d]
        assert out['drawing_views'] == before['drawing_views']
        checks.append(f'Sheet {i+1} scale {n}/{d} and view references')
    assert [x['scale'] for x in io(DRAWING)['sheet_formats']] == [[3,1],[1,2],[1,1]]
    if args.audit:
        audit_drawing(call(args.bridge,folder,action='audit',file=DRAWING),out)
    if args.compare:
        p=args.compare.parent/'editscale'/DRAWING
        assert p.read_bytes() == (folder/DRAWING).read_bytes()
        audit_drawing(json.loads(p.with_suffix('.SLDDRW.audit.json').read_bytes()),out)
        checks.append('Exact match to audited three-scale drawing')
    assert digest(folder/FILES[0]) == original_part
    print(json.dumps(dict(ok=True, checks=checks, results=saved), ensure_ascii=True))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--io',type=Path,default=ROOT/'engine/wao-io.exe')
    p.add_argument('--bridge',type=Path,default=ROOT/'engine/SwBridge.exe')
    p.add_argument('--fixtures',type=Path,default=ROOT/'target/asm6/fixture')
    p.add_argument('--create',action='store_true')
    p.add_argument('--audit',action='store_true')
    p.add_argument('--compare',type=Path,help='Directory of earlier audit JSON and corresponding CAD files')
    args=p.parse_args()
    if args.create:
        args.fixtures.mkdir(parents=True,exist_ok=True)
        if any(args.fixtures.iterdir()):
            raise ValueError('create requires an empty fixture directory')
        call(args.bridge,args.fixtures,action='fixture6')
    with tempfile.TemporaryDirectory(dir=ROOT/'target') as temp:
        run(args,Path(temp))


if __name__ == '__main__':
    main()

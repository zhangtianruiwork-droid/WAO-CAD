"""Independent WAO 7 SLDDRW integration tests. Never loads COM.

python -X utf8 -B tools/test_drawing7.py target/draw7/views-XXXXX --exe target/draw7/wao-io.exe
Use tools/fixture_drawing7.py --run only on an authorized reference machine.
The synthetic 80 x 40 x 12 mm plate is the fixture used by these tests.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zlib

ROOT = Path(__file__).resolve().parents[1]
PART, DRAW = 'Plate.SLDPRT', 'Plate.SLDDRW'
DE, DL, PM, VB = ['Contents/' + n for n in ['Definition','DisplayLists','PMISemanticDataDB','VBLists']]
REFRESH = dict(type='drawingRefresh')
EDIT = dict(type='drawingTolerance', name='RD1@TopAxis', lower_mm=-.29, upper_mm=.31)


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def streams(file):
    """Compare the fixture's original, uncompressed members, including opaque data."""
    raw = file.read_bytes()
    offset = 0
    found = {}
    while True:
        offset = raw.find(bytes.fromhex('140006000800'), offset+1)
        if offset < 0 or offset + 26 > len(raw):
            break
        _, crc, size, length, n = struct.unpack_from('<5I', raw, offset+6)
        if size > len(raw) or length > 20 << 20 or n>65535:
            continue
        start = offset + 26 + n
        try:
            decoder = zlib.decompressobj(-15)
            data = decoder.decompress(raw[start:start+size],length+1)
            if not decoder.eof or decoder.unused_data:
                continue
        except zlib.error:
            continue
        if len(data) != length or zlib.crc32(data) != crc:
            continue
        name = bytes((v<<4 & 255) | (v>>4) for v in raw[offset+26:start]).decode("ascii","backslashreplace")
        assert name not in found
        found[name] = data
    assert len(found) > 20 and DE in found and DL in found and VB in found
    return found


def changed(before,after):
    assert before.keys() == after.keys()
    return {k for k in before if before[k] != after[k]}


def invoke(exe, dst, edit=None, main=DRAW, expect=True, **kw):
    req = dict(folder=str(dst),file=main,files=[PART,DRAW],edit=edit)
    req.update(kw)
    original = digest(dst/main)
    data = json.loads(subprocess.check_output([exe], input=json.dumps(req).encode(),timeout=120))
    assert data['ok'] == expect, (req, data.get('message'))
    if not expect or (not edit and not kw.get('action')):
        assert digest(dst/main) == original
    return data


def resized(exe, folder, depth):
    invoke(exe,folder,dict(type='dimension',name='D1@AxisBase',value=depth),main=PART)
    # Analytic geometric oracle for the exact solid. The host also tests the
    # production route using its own independent history reconstruction.
    volume = 3200 * depth
    model = dict(faces=6, volume=volume, area=2*(3200+120*depth), centroid_mm=[0,0,depth/2],
        inertia_mm5=[volume*(40**2+depth**2)/12, volume*(80**2+depth**2)/12, volume*8000/12,0,0,0],
        horizontal_mm=[dict(xy=[-40,-20,40,20],area=3200,z=z) for z in [0,depth]])
    status = invoke(exe,folder,main=PART,action='synchronize',target=model)
    assert status['cache']['native_mm3'] == volume


def check_artifacts(v, dst, depth, hi, lo):
    assert v['drawing_exports'] == ['views.svg','views.dxf']
    assert v['drawing_projection']['views'] == 2
    tree = ET.parse(dst/'views.svg')
    assert len(tree.findall('.//{http://www.w3.org/2000/svg}path[@class="MODEL"]')) == 8
    mark = f'{depth:.2f}  +{hi:.2f} / {lo:.2f}'
    assert mark in ''.join(tree.getroot().itertext())
    dxf = (dst/'views.dxf').read_text(encoding='ascii')
    assert dxf.endswith('0\nEOF\n') and dxf.count('0\nLINE\n8\nMODEL\n') == 8 and mark in dxf


def project(exe, src, dest):
    dest.mkdir()
    for filename in (DRAW, PART):
        shutil.copyfile(src/filename,dest/filename)
    res = invoke(exe,dest)
    assert res['drawing_linked_editable'] and not res['drawing_refreshable']
    assert [d['nominal_mm'] for d in res['drawing_dimensions']] == [80,12]
    assert res['drawing_links'][0]['driver_name']=='D1@AxisBase'
    check_artifacts(res,dest,12,.27,-.13)
    # Refuse writes on missing, ambiguous, unsupported, or invalid data.
    failures = [dict(EDIT,name='missing'),dict(EDIT,upper_mm=-.1),dict(EDIT,lower_mm=-12),
                dict(EDIT,lower_mm=-.123),dict(EDIT,name='RD1@FrontAxis'),REFRESH]
    for bad in failures:
        invoke(exe,dest,bad,expect=False)
    invoke(exe,dest,REFRESH,files=[DRAW],expect=False)
    invoke(exe,dest,REFRESH,files=[DRAW,PART,PART],expect=False)
    before = streams(dest/DRAW)
    tol = invoke(exe,dest,EDIT)
    after = streams(dest/DRAW)
    assert changed(before,after)=={DE,DL,PM}
    assert b'12 +/-0.31/0.29' in after[PM]
    for k in (DE,DL):
        assert '0.31'.encode('utf-16le') in after[k] and '0.29'.encode('utf-16le') in after[k]
    check_artifacts(tol,dest,12,.31,-.29)
    assert invoke(exe,dest)['drawing_dimensions'][1]['limit_mm']==[11.71,12.31]
    invoke(exe,dest,EDIT,expect=False)
    resized(exe,dest,17)
    pending = invoke(exe,dest)
    assert pending['drawing_refreshable']
    assert pending['drawing_dimensions'][1]['nominal_mm']==12
    assert pending['drawing_dimensions'][1]['model_mm']==17
    check_artifacts(pending,dest,17,.31,-.29)
    part_hash = digest(dest/PART)
    updated = invoke(exe,dest,REFRESH)
    assert digest(dest/PART) == part_hash
    final = streams(dest/DRAW)
    assert changed(after,final)=={DE,DL,VB,PM}
    assert b'17 +/-0.31/0.29' in final[PM]
    assert struct.pack('>d',.017) in final[PM] and struct.pack('<d',.017) in final[DE]
    assert struct.pack('<f',.017) in final[VB] and struct.pack('<f',.012) not in final[VB]
    check_artifacts(updated,dest,17,.31,-.29)
    opened = invoke(exe,dest)
    assert opened['drawing_dimensions'][1]['limit_mm']==[16.71,17.31]
    assert not opened['drawing_refreshable']
    assert all(x['cached_mm']==x['projected_mm'] for x in opened['drawing_links'])
    assert opened['drawing_links'][1]['projected_mm']==[115,72,195,89]
    return dict(original=digest(src/DRAW),edited=digest(dest/DRAW),part=part_hash,
                dimensions=opened['drawing_dimensions'],links=opened['drawing_links'],
                rejections=len(failures)+3,streams=sorted(changed(after,final)))


def variants(exe, source, folder):
    results = {}
    for key in ['Blank','Dims','Other','Deep','High','Plate']:
        d = folder/key
        d.mkdir()
        up = key not in ('Deep','High')
        shutil.copyfile(source/(key+'.SLDDRW'),d/DRAW)
        shutil.copyfile((folder/'editing' if up else source)/PART,d/PART)
        initial=invoke(exe,d)
        assert initial['drawing_refreshable']
        assert len(initial['drawing_dimensions'])==(0 if key=='Blank' else 2)
        if key=='Plate':
            sym=invoke(exe,d,dict(EDIT,name='RD1@FrontAxis',upper_mm=.2,lower_mm=-.2))
            assert sym['drawing_dimensions'][0]['limit_mm']==[79.8,80.2]
        if key=='Dims':
            assert all(not dim['editable'] for dim in initial['drawing_dimensions'])
            invoke(exe,d,EDIT,expect=False)
        before=streams(d/DRAW)
        updated=invoke(exe,d,REFRESH)
        delta=changed(before,streams(d/DRAW))
        assert delta==({DE,DL,VB} if key=='Blank' else {DE,DL,VB,PM})
        opened=invoke(exe,d)
        assert all(x['cached_mm']==x['projected_mm'] for x in opened['drawing_links'])
        assert not opened['drawing_refreshable']
        if key!='Blank':
            assert opened['drawing_dimensions'][1]['nominal_mm']==(17 if up else 12)
        if key=='Plate':
            assert opened['drawing_dimensions'][0]['limit_mm']==[79.8,80.2]
        results[key]=updated['writeReport']
    return results


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('--exe',type=Path,default=ROOT/'engine'/'wao-io.exe')
    args=parser.parse_args()
    exe=args.exe.resolve()
    src=args.source.resolve()
    root=ROOT/'target'/'draw7'
    root.mkdir(exist_ok=True,parents=True)
    dst=Path(tempfile.mkdtemp(prefix='regression-',dir=root))
    print(dst,flush=True)
    result=project(exe,src,dst/'editing')
    result['variants']=variants(exe,src,dst)
    result['worker']=digest(exe)
    result['ok']=True
    (dst/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')
    print('PASS native drawing updates, independent readback, projections, rejection cases and',len(result['variants']),'variants')

"""Compare the final app's native outputs and an external audit of the same bytes.
python tools/compare_parts7.py native-examples/v7/parts target/first-release
Pass --offline with the shipped measurement report to compare file contents
and SHA-256 without accessing SOLIDWORKS. No COM calls are made here.
"""
import hashlib,sys,math,struct,json,zlib
from pathlib import Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def directory(p):
    b=p.read_bytes()
    # Enumerate the local data members of these known laboratory fixtures.
    # Independent of AXIS's central directory implementation.
    pos=8
    out={}
    while True:
        pos=b.find(bytes.fromhex('140006000800'),pos)
        if pos<0:break
        offset=pos-4
        pos+=1
        h=struct.unpack_from('<I5H3I2H',b,offset)
        crc,length,n,name,extra=h[6:]
        start=offset+30+name+extra
        if n>32*1024*1024 or start+length>len(b):continue
        d=zlib.decompressobj(-15)
        try:data=d.decompress(b[start:start+length],n+1)
        except zlib.error:continue
        if not d.eof or len(data)!=n or zlib.crc32(data)!=crc:continue
        tag=bytes((v>>4)|(v<<4&255) for v in b[offset+30:offset+30+name]).decode()
        assert tag not in out
        out[tag]=data
        pos=start+length
    assert len(out)>=40
    return out
def verify(source,run):
    checks=json.loads((run/'results.json').read_bytes())['checks']
    audit=json.loads((run/'reference.json').read_bytes())
    result={'revision':audit['revisionNumber'],'files':{}}
    assert audit['ok'] and len(audit['sha256'])==8
    active=set('Contents/CMgr Contents/Config-0 Contents/Config-0-LWDATA Contents/Config-0-ModelHeader Contents/Config-0-Partition Contents/Config-0-ResolvedFeatures Contents/DisplayLists Contents/PMISemanticDataDB Header2 docProps/ISolidWorksInformation.xml swXmlContents/Features swXmlContents/KeyWords'.split())
    for name,digest in audit['sha256'].items():
        k=Path(name).stem
        base=k.removesuffix('Return')
        filename=base+'.SLDPRT'
        before=source/filename
        target=run/k/filename
        case=checks[k]
        assert digest==sha(target)==case.get('sha256',digest)
        old=directory(before);new=directory(target)
        assert old.keys()==new.keys()
        touched={key for key in old if old[key]!=new[key]}
        assert touched<=active and 'Contents/Config-0-Partition' in touched
        assert 'Contents/CMgr' in touched and 'Contents/DisplayLists' in touched
        assert case['cache']['binary_mass_records']==2
        row=audit[name]
        assert row['openWarnings']==0 and row['rebuilt']
        start,end=row['initial'],row['forced']
        for key in ('features','dimensions','equations','configurations','active'):
            assert start[key]==end[key],(k,key)
        v=case['volume_mm3']
        height=case.get('depth',11)
        for phase in (start,end):
            assert phase['massStatus']==[0,0,0] and phase['faceCount']==case['faces']
            assert abs(phase['box_mm'][-1]-height)<1e-6
            dim=next(q for q in phase['dimensions'] if q['name'].startswith('D1@AxisBase@'))
            assert dim['unit']=='mm' and abs(dim['value']-height)<1e-6
            assert max(abs(t/v-1) for t in phase['precisionVolumes']+[phase['volume_mm3']])<2e-5
        delta=abs(end['precisionVolumes'][2]-v)
        result['files'][k]=dict(sha256=digest,faces=case['faces'],height=height,axis_mm3=v,sw_mm3=end['volume_mm3'],
            sw_level2_mm3=end['precisionVolumes'][2],delta_mm3=delta,ppm=delta/v*1e6,
            unchanged_members=len(old)-len(touched),changed_members=sorted(touched),warnings=row['openWarnings'])
        print('PASS',k,case['faces'],'faces',len(old)-len(touched),'unchanged members',round(delta,8),'mm3')
    return result
if __name__=='__main__':
    source,run=map(Path,sys.argv[1:3])
    result=verify(source,run)
    if '--offline' in sys.argv:
        assert json.loads((run/'comparison.json').read_bytes())==result
    else:(run/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')

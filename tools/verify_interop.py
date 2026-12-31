"""Open independently generated, synthetic native files with the desktop
application in a separate verification step. Never writes to those documents."""
from audit_native import audit
from pathlib import Path
import json,sys,math
def verify(out):
    tests=json.loads((out/'readback.json').read_bytes())
    result={}
    for key,case in tests['tests'].items():
        p=out/key/case['name']
        r=audit(p)
        assert r['tested_sha256']==case['sha256']
        assert r['openWarnings']==0,(key,r['openWarnings'])
        obs=dict(file=case['name'],sha256=r['tested_sha256'],version=r['revisionNumber'],fullRebuild=r['fullRebuild'],warnings=r['openWarnings'])
        if key in ('plate','mount'):
            value,dim=(18,'D1@AxisHead@') if key=='plate' else (24,'D19@AXIS_04_Hol@')
            observed=next(x for x in r['dimensions'] if x['name'].startswith(dim))
            assert math.isclose(observed['value'],value,abs_tol=1e-7)
            assert math.isclose(r['volume_mm3'],case['volume'],abs_tol=0.0001)
            assert math.isclose(r['initial']['volume_mm3'],case['volume'],abs_tol=0.0001)
            assert r['initial']['box_mm']==r['box_mm']
            assert len(r['dimensions'])==case['parameters']
            obs.update(parameters=len(r['dimensions']),dimension=observed,initial_mm3=r['initial']['volume_mm3'],rebuilt_mm3=r['volume_mm3'],error_mm3=abs(r['volume_mm3']-case['volume']),names=r['features'],configs=r['configurations'])
        if key=='sheet':
            assert 'QA-draft' in r['sheets'] and len(r['sheets'])==2 and len(r['views'])>=2
            obs.update(sheets=r['sheets'],views=r['views'])
        if key=='pair':
            cs={v['name']:v for v in r['components']}
            assert len(cs)==2 and all(c['local'] for c in cs.values())
            assert abs(cs['Plate-2']['matrix'][9]-.13)<1e-8 and abs(cs['Plate-1']['matrix'][9])<1e-8
            obs.update(components=cs)
        result[key]=obs
        print('PASS',key,r['revisionNumber'],r.get('volume_mm3'),r['openWarnings'],flush=True)
    (out/'desktop-check.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')
if __name__=='__main__':verify(Path(sys.argv[1]).resolve())

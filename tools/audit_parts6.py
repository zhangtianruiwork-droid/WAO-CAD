"""Use disposable copies and a second reader for 8 saved prismatic parts."""
from audit_native import audit
from pathlib import Path
import hashlib,json,sys
record,folder,output=(Path(p) for p in sys.argv[1:4])
cases=json.loads(record.read_bytes())['tests']
report={}
for key,case in cases.items():
    if not case.get('edited_sha256'):continue
    path=folder/(key+'.SLDPRT')
    a=audit(path)
    before=a['initial']
    eq=before['equations']
    v=case['edited_volume']
    report[key]=dict(sha256=a['tested_sha256'],initial=before['volume_mm3'],rebuilt=a['volume_mm3'],native=v,
        equations=eq,feature_names=a['features'],open_warnings=a['openWarnings'],revision=a['revisionNumber'])
    print(key,report[key]['initial'],report[key]['rebuilt'],v,eq,a['openWarnings'],flush=True)
    output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    assert case['edited_sha256']==a['tested_sha256'] and not a['openWarnings'] and a['fullRebuild']
    assert max(abs(x['volume_mm3']-v) for x in [a,before])<1e-4
    for model in (a,before):
        assert any(d['name'].startswith('D1@AxisBase@') and abs(d['value']-case['edited_height'])<1e-6 for d in model['dimensions'])
    assert a['equations']==eq and a['features']==before['features']
    if key in ('Independent','Constant'):assert any('D1@Seed' in f for f in eq)
assert len(report)==8

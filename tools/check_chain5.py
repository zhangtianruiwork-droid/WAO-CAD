"""Optional desktop qualification of the final independently edited file."""
from audit_native import audit
from pathlib import Path
import json,sys
folder=Path(sys.argv[1])
chain=json.loads((folder/'edits.json').read_bytes())
audit_result=audit(folder/'Mount.SLDPRT')
expected=chain['values']
observed={x['name'].rsplit('@',1)[0]:x['value'] for x in audit_result['dimensions']}
assert audit_result['tested_sha256']==chain['sha256']
errors={k:[v,observed.get(k)] for k,v in expected.items() if k not in observed or abs(observed[k]-v)>1e-7}
volume_delta=abs(chain['volume']-audit_result['volume_mm3'])
result=dict(sha256=chain['sha256'],desktop_version=audit_result['revisionNumber'],mismatches=errors,openWarnings=audit_result['openWarnings'],forceRebuild=audit_result['fullRebuild'],values=observed,initialVolume=audit_result['initial']['volume_mm3'],rebuiltVolume=audit_result['volume_mm3'],difference=volume_delta)
(folder/'desktop-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print('chain',len(observed),errors,volume_delta,audit_result['openWarnings'])
assert len(observed)==len(expected)==27 and not errors and abs(result['initialVolume']-result['rebuiltVolume'])<1e-4 and volume_delta<0.0001 and audit_result['openWarnings']==0
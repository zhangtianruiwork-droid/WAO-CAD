"""Re-decode saved files in isolation and compare extracted design graphs.
Usage: python -B tools/audit_design6.py target/fixtures target/finalnative target/chain target/parts6-edited target/parts6-524xqrxx target/parts6-j57qek81
Outputs a JSON report on stdout. Differences are retained for review.
"""
from pathlib import Path
import re,sys,json,shutil,subprocess,tempfile,hashlib
root=Path(__file__).resolve().parents[1]
def read(src):
    with tempfile.TemporaryDirectory(dir=root/'target') as dr:
        path=Path(dr)/src.name
        shutil.copyfile(src,path)
        request=json.dumps(dict(folder=dr,file=path.name)).encode()
        state=json.loads(subprocess.check_output([root/'engine'/'wao-io.exe'],input=request))
        assert path.read_bytes()==src.read_bytes() and state['ok']
        raw=json.loads((Path(dr)/'design.json').read_bytes())['design']
        return raw,state
def norm(tree):
    # Offsets in the package are provenance locators. Compression shifts them.
    s=json.dumps(tree,ensure_ascii=False,sort_keys=True)
    s=re.sub(r'(#(?:markers:|relation-row:)?)[0-9]+:',r'\1@:',s)
    s=re.sub(r'(%23markers%3A)\d+(%3A)',r'\1@\2',s)
    s=re.sub(r'(resolved-features#)\d+',r'\1@',s)
    return json.loads(s)
def differences(a,b,path=''):
    if a==b:return
    if isinstance(a,dict) and isinstance(b,dict) and a.keys()==b.keys():
        for k in a:yield from differences(a[k],b[k],path+'/'+k)
    elif isinstance(a,list) and isinstance(b,list) and len(a)==len(b):
        for i,(x,y) in enumerate(zip(a,b)):yield from differences(x,y,path+'/'+str(i))
    else:yield dict(path=path,before=str(a)[:150],after=str(b)[:150])
def compare(src,dst,rename=None):
    x,a=read(src);y,b=read(dst)
    assert a['nativeEquations']==b['nativeEquations'] and a['sketches']==b['sketches']
    assert a['configurations']==b['configurations']
    original=a['records']
    if rename:
        for r in original:
            if r['name']==rename[0]:r['name']=rename[1]
    assert original==b['records']
    x=norm(x);y=norm(y)
    # Preserve the deltas between decoded operation graphs even if the file
    # remains usable. A missing selection is not equivalent to an explicit one.
    counts={k:len(v) for k,v in x.items() if isinstance(v,list) and v}
    fields=['features','containers','sketches','sketch_entities','sketch_constraints','configurations','parameters','names']
    assert all(len(x[k])==len(y[k]) for k in fields)
    delta=list(differences({k:x[k] for k in fields},{k:y[k] for k in fields}))
    return dict(name=dst.name,sha256=hashlib.sha256(dst.read_bytes()).hexdigest(),counts=counts,
                equations=b['nativeEquations'],volume_mm3=b['nativeVolume'],changes=delta,
                scopes_changed=x['scopes']!=y['scopes'],evaluations_changed=x['evaluations']!=y['evaluations'])
if __name__=='__main__':
    examples,edited,chain,more,*folders=map(Path,sys.argv[1:])
    report={}
    for name,rename in [('Plate',('AxisBase','AxisHead')),('Mount',('AXIS_04_Cut','AXIS_04_Hol'))]:
        file=name+'.SLDPRT'
        report[name]=compare(examples/file,edited/name.lower()/file,rename)
    report['chain']=compare(examples/'Mount.SLDPRT',chain/'Mount.SLDPRT')
    for f in sorted(more.glob('*.SLDPRT')):
        p=next(folder/f.stem/f.name for folder in folders if (folder/f.stem/f.name).is_file())
        report[f.stem]=compare(p,f)
    print(json.dumps(report,ensure_ascii=False,indent=2))

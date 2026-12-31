"""Compare the Rust /preview and /intent adapters with the commit worker's Python reference.

Run from the x64 MSVC developer shell, after cargo fetch and runtime staging.
No user project data is opened. The harness is created in target/ and removed on exit.
"""
from pathlib import Path
import json, subprocess, os, tempfile, math, random
root=Path(__file__).resolve().parents[1]
harness='''
use std::{env,io::{self,BufRead},path::PathBuf};
use serde_json::Value;
type Result<T> = std::result::Result<T,Box<dyn std::error::Error + Send + Sync>>;
struct App {root:PathBuf,data:PathBuf,desc:Value}
#[path="__FILE__"]mod flange;
fn main()->Result<()>{
    let mut lines=io::stdin().lock().lines();
    let app=App{root:env::current_dir()?,data:PathBuf::from(env::var("WAO_DATA")?),desc:serde_json::from_str(&lines.next().unwrap()?)?};
    for cmd in lines{
        let (op,body):(String,Value)=serde_json::from_str(&cmd?)?;
        println!("{}",flange::preflight(&app,&op,&body)?);
    }
    Ok(())
}'''
def compare(a,b,path=''):
    if type(a) in (int,float) and type(b) in (int,float):
        assert math.isclose(a,b,abs_tol=1e-10,rel_tol=1e-13),(path,a,b)
    elif type(a)==dict:
        assert isinstance(b,dict) and a.keys()==b.keys(),(path,a,b)
        for k in a: compare(a[k],b[k],path+'/'+k)
    elif type(a)==list:
        assert type(b)==list and len(a)==len(b),(path,a,b)
        for i,(x,y) in enumerate(zip(a,b)): compare(x,y,path+'/'+str(i))
    else:assert type(a)==type(b) and a==b,(path,a,b)
def encode(v):return json.dumps(v,ensure_ascii=False)
def run():
    with tempfile.TemporaryDirectory(dir=root/'target') as scratch:
        folder=Path(scratch)
        data=folder/'isolated'
        src=folder/'flange_test.rs'
        src.write_text(harness.replace('__FILE__',(root/'src/flange.rs').as_posix()),encoding='utf8')
        (folder/'Cargo.toml').write_text('''[package]
name = "axis-flange-compare"
version = "0.1.0"
edition = "2021"
[[bin]]
name = "flange-test"
path = "flange_test.rs"
[dependencies]
serde_json = "1"
''',encoding='utf8')
        exe=folder/'target/debug/flange-test.exe'
        subprocess.run(['cargo','build','--offline','--target-dir',folder/'target'],cwd=folder,check=True)
        env={**os.environ,'WAO_DATA':str(data)}
        def live(req):
            p=subprocess.run([root/'runtime/python.exe','-B','-X','utf8',root/'engine/bridge.py'],cwd=folder,
                              input=encode(req).encode(),capture_output=True,env=env,check=True)
            return json.loads(p.stdout)
        desc=live(['describe',{}])
        assert live(['initialize',{}])['ok']
        assert live(['commit',{'base':'R0001','changes':{'thickness':16,'material':'aluminum'}}])['ok']
        bad=data/'R0010'
        bad.mkdir()
        (bad/'record.json').write_text('{}')
        requests=[['preview',q] for q in [{},{'base':'R0001'},{'base':'R0002'},{'changes':None},{'changes':{'folly':42}},
                  {'changes':{'outer':120}},{'changes':{'bore':True}},{'changes':{'count':16.2}},
                  {'changes':{'journal':28.01,'rpm':1200,'position':.125}},{'changes':{'tol':.0011}},
                  {'changes':{'material':'stainless','thickness':16.0}},{'changes':{'material':'bad'}},
                  {'changes':{'journal':27.96,'offset':-6.125,'tol':.02}},{'changes':{'pcd':165,'outer':90}},
                  {'changes':{'boss':80,'bore':55,'hole':15,'fillet':5,'thickness':8}},
                  {'changes':{'count':6,'thickness':12.345}}]]
        requests.extend([['intent',{'text':v}] for v in ['把孔数改为 10，厚度改为 16 mm','圆角 R2，材料 45 钢','孔数 1 0','x\n1','删除零件','转速 12.5 rpm','材料改为 6061 铝','孔数 6','厚度 8','',None]])
        requests.append(['intent',dict(base='R0001',text='孔数 6')])
        requests.append(['intent',dict(text='孔数 6，分度圆直径 165 mm')])
        rng=random.Random(124)
        for _ in range(12):
            requests.append(['preview',{'changes':dict(count=rng.randint(3,16),hole=rng.randint(5000,16000)/1000,
                      pcd=rng.randint(65000,104000)/1000,outer=rng.randint(90000,179999)/1000)}])
        p=subprocess.run([exe],cwd=root,input=('\n'.join(map(encode,[desc,*requests]))+'\n').encode(),capture_output=True,env=env)
        assert p.returncode==0,p.stderr.decode('utf8','replace')
        lines=p.stdout.splitlines()
        assert len(lines)==len(requests)
        for req,line in zip(requests,lines):
            compare(live(req),json.loads(line),str(req))
        print(len(requests),'Rust/Python preflight agreement cases passed')
if __name__=='__main__':run()


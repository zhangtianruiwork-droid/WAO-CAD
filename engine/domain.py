"""Versioned local CAD workspace. SQLite serializes writers across UI, MCP and CLI."""
import os, sys, sqlite3, json, math, subprocess, tempfile, csv, shutil, zipfile
from pathlib import Path
from decimal import Decimal
from datetime import datetime
from contextlib import closing
import check

APP=Path(__file__).resolve().parent
DB=Path(os.getenv("WAO_DATA",APP/"projects")).resolve()
DB.mkdir(parents=True,exist_ok=True)
FIELDS={
 'outer':('法兰外径',90,180,110),'thickness':('底板厚度',8,30,14),
 'pcd':('分度圆直径',55,165,86),'count':('阵列孔数',3,16,8),
 'hole':('安装孔径',5,16,9),'bore':('中心孔径',30,65,40),
 'boss':('凸台直径',42,90,54),'rise':('凸台高度',6,30,12),
 'fillet':('外缘圆角',0,5,2),'bush':('轴套内径',16,56,28),
 'journal':('转轴直径',15,56,27.9),'offset':('轴向偏移',-8,8,0),
 'rpm':('每分钟转数',1,3000,60),'tol':('对称尺寸公差',0.001,0.5,0.02),
 'position':('孔位置度直径',0.001,1,0.1),'runout':('端面圆跳动',0.001,1,0.05)}
MATERIALS={'steel':'45 钢','aluminum':'6061 铝','stainless':'304 不锈钢'}
DEFAULT={**{k:v[3] for k,v in FIELDS.items()},'material':'steel'}
PARTS=['flange','sleeve','shaft']
NAMES=['凸台法兰','翻边轴套','横孔转轴']
FILES=['assembly.step','flange.step','sleeve.step','shaft.step','drawing.svg','flange.dxf','bom.csv','motion.csv','report.json','spec.json','plan.json','record.json','project.zip']
LABELS={'OUTER_WEB':'孔距外缘直边不足 3 mm，请减小分度圆、孔径或圆角。','INNER_WEB':'孔距凸台不足 3 mm，请增大分度圆或减小凸台。','HOLE_SPACING':'相邻孔净距不足 3 mm，请减少孔数或孔径。','COLLAR_SEAT':'翻边外侧支承余量不足 1 mm，请增大凸台。','FILLET_LIMIT':'两圆角之间至少保留 1 mm 直边。','SLEEVE_WALL':'轴套壁厚不足 2 mm，请减小轴套内径。','INTERFERENCE':'名义轴径大于轴套内径，存在实体干涉。','FIT_RISK':'最坏尺寸下可能过盈。','LINE_FIT':'极限尺寸下间隙为零。','THIN_SLEEVE':'考虑公差后，轴套壁厚可能低于 2 mm。','POSITION_RISK':'考虑位置度后，孔边余量可能低于 3 mm。','DEEP_HOLE':'安装孔深径比超过本示例建议值 3，需复核加工方案。'}
def dump(v):
    return json.dumps(v,ensure_ascii=False,allow_nan=False,indent=2)
def save(file,v):
    file.write_text(dump(v),encoding='utf8')
def read(f):
    return json.loads(f.read_bytes())
def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')
def database():
    db=sqlite3.connect(DB/'index.sqlite',timeout=60,isolation_level=None)
    db.execute('create table if not exists versions (seq integer primary key, id text unique, meta text)')
    db.execute('create table if not exists events (seq integer primary key, stamp text, name text, info text)')
    return db
def lookup(db,rev=None):
    if rev is not None and (not isinstance(rev,str) or not rev): raise ValueError("需要版本号")
    row=db.execute('select meta from versions order by seq desc limit 1' if rev is None else 'select meta from versions where id=?',() if rev is None else (rev,)).fetchone()
    if row is None and rev is not None: raise ValueError("找不到版本")
    return json.loads(row[0]) if row else None
def event(db,action,data):
    try: encoded=dump(data)
    except (ValueError,TypeError):
        encoded=dump({'ok':False,'code':'INVALID_INPUT','message':'非有限数值或非法字段已拒绝'})
    db.execute('insert into events(stamp,name,info) values(?,?,?)',(stamp(),action,encoded))
def validated(base,changes):
    if not isinstance(changes,dict) or set(changes)-set(DEFAULT): raise ValueError("操作只接受参数表中的字段")
    p={**base,**changes}
    for k,(title,lo,hi,_) in FIELDS.items():
        val=p[k]
        if type(val) not in (int,float) or not lo<=val<=hi or (k in ['rpm','count'] and int(val)!=val):
            raise ValueError(f"{title}须在 {lo} 到 {hi} 之间"+('，取整数' if k in ['count','rpm'] else ''))
        if Decimal(str(val))*1000 % 1: raise ValueError(f"{title}最多保留 3 位小数")
        if k in ['count','rpm']: p[k]=int(val)
    if p['material'] not in MATERIALS: raise ValueError("未知材料")
    return p
def plan(p,volumes=(0,0,0)):
    exe=APP/('design.exe' if os.name=='nt' else 'design')
    if sys.platform=='linux' and (APP/'design-native').exists(): exe=APP/'design-native'
    args=[p[k] for k in FIELDS]+[list(MATERIALS).index(p['material']),*volumes]
    res=subprocess.run([str(exe),*map(str,args)],timeout=6,capture_output=True,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    v=json.loads(res.stdout)
    v['engine']='rattle-native' if exe.name=='design-native' else 'rustc-compat'
    return v
def run_occt(folder,p,verify=False):
    env=dict(os.environ)
    deps=[APP/'runtime']
    for path in deps:
        if (path/'OCP').is_dir():
            env['PYTHONPATH']=str(path)+os.pathsep+env.get('PYTHONPATH','')
            break
    proc=subprocess.run([sys.executable,'-B','-X','utf8',str(APP/'kernel.py')]+(['verify'] if verify else []),
         input=dump(p).encode(),cwd=folder,env=env,capture_output=True,timeout=90,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if proc.returncode:
        msg=read(folder/'error.json')['message'] if (folder/'error.json').exists() else proc.stderr.decode(errors='ignore')[-320:]
        raise RuntimeError(msg)
    return read(folder/('verify.json' if verify else 'report.json'))
def csvfile(f,header,rows):
    with f.open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream); w.writerow(header);w.writerows(rows)
def create(folder,p,rule,meta):
    import drawing
    inst=plan(p)
    save(folder/'spec.json',p)
    save(folder/'plan.json',inst)
    rep=run_occt(folder,p)
    volumes=[rep['parts'][item]['volume_mm3'] for item in PARTS]
    inst=plan(p,volumes)
    save(folder/'plan.json',inst)
    if rep['plan_source']!='plan.json':raise RuntimeError('缺少特征定义')
    if inst['manufacturing']['deep_hole']:rule['warnings'].append('DEEP_HOLE')
    collision=any(a['volume_mm3']>1e-5 for a in rep['interferences'])
    meta['status']='interference' if collision else 'review' if rule['warnings'] else 'passed'
    meta['mass_g']=inst['total_g']
    mats=[MATERIALS[p['material']],'锡青铜','45 钢']
    rows=[['AX-0'+str(i+1),NAMES[i],mats[i],1,inst['density'][i],round(volumes[i],5),round(inst['mass_g'][i],4)] for i in range(3)]
    rep.update(dict(bom=rows,checks=rule,revision=meta['revision'],status=meta['status'],time=meta['time'],unit='mm',scope='标称几何与示例规则。形位公差需输入实测数据。',geometry_engine='Open CASCADE 8.0',feature_engine=inst['engine']))
    csvfile(folder/'bom.csv',['件号','名称','材料','数量','密度 kg/m³','体积 mm³','质量 g'],rows)
    csvfile(folder/'motion.csv',['time_s','angle_deg','x_mm','y_mm','z_mm'],inst['motion']['samples'])
    save(folder/'report.json',rep); save(folder/'record.json',meta)
    drawing.generate(p,rep,folder,meta['revision'])
    with zipfile.ZipFile(folder/'project.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for f in FILES[:-1]:z.write(folder/f,f)
def inspect(meta):
    folder=DB/meta['revision']
    data=read(folder/'plan.json')
    data['motion'].pop('samples',None)
    return dict(ok=True,**meta,report=read(folder/'report.json'),plan=data)
def change(db,cmd,req):
    writing=cmd!='preview'
    if writing:db.execute('begin immediate')
    latest=lookup(db)
    if cmd=='initialize' and latest:return inspect(latest)
    base=req.get('base')
    if latest and ((writing and not base) or (base is not None and base!=latest['revision'])):
        return dict(ok=False,code='REVISION_CONFLICT',message='版本已更新。请重新读取最新版本后再提交。',latest=latest['revision'])
    old=latest['spec'] if latest else DEFAULT
    source=None
    if cmd=='restore':
        source=req.get('revision')
        if not source:raise ValueError("需要恢复的版本号")
        patch=lookup(db,source)['spec']
    else:patch=req.get('changes',{})
    p=validated(old,patch)
    changes={k:v for k,v in p.items() if v!=old[k]}
    rule=check.evaluate(p)
    if rule['fail']:
        return dict(ok=False,code='DESIGN_RULE',message=' '.join(LABELS[k] for k in rule['fail']),checks=rule,spec=p)
    if not writing:
        info=plan(p)
        return dict(ok=True,checks=rule,spec=p,changes=changes,features=info['features'],mates=info['mates'],manufacturing=info['manufacturing'],saved=False)
    if latest and not changes and cmd!='restore' and cmd!='new':
        return dict(ok=False,code='NO_CHANGE',message='参数和当前版本一致。')
    seq=db.execute('select coalesce(max(seq),0)+1 from versions').fetchone()[0]
    while (DB/f'R{seq:04}').exists():seq+=1
    rev=f'R{seq:04}'
    default_note='初始设计' if not latest else '、'.join(FIELDS[k][0] if k in FIELDS else '材料' for k in changes)+'调整'
    meta=dict(revision=rev,base=latest['revision'] if latest else None,source=source,time=stamp(),
        actor=str(req.get('actor','local'))[:36],note=str(req.get('note') or default_note).strip()[:150],
        changes=changes if latest else p,spec=p)
    with tempfile.TemporaryDirectory(dir=DB) as tmp:
        target=Path(tmp)/'model';target.mkdir()
        create(target,p,rule,meta)
        target.rename(DB/rev)
    db.execute('insert into versions values(?,?,?)',(seq,rev,dump(meta)))
    return inspect(meta)
def process(db,cmd,req):
    if cmd=='describe':
        return dict(ok=True,unit='mm',parameters=FIELDS,default=DEFAULT,materials=MATERIALS,labels=LABELS,
          schema={k:{'label':v[0],'min':v[1],'max':v[2],'default':v[3],'integer':k in ['count','rpm']} for k,v in FIELDS.items()},
          protocol=1,commands=['describe','inspect','preview','commit','history','restore','verify','measure','exports','audit','intent'])
    if cmd=='intent':
        import intent
        text=req.get('text','')
        if not isinstance(text,str) or not text.strip() or len(text)>500:raise ValueError('请输入 1–500 字的更改指令')
        parsed=intent.parse(text)
        result=change(db,'preview',{'base':req.get('base'),'changes':parsed['changes']})
        result['parsed']=parsed
        return result
    if cmd in ['initialize','commit','preview','restore']:return change(db,cmd,req)
    if cmd=='history':return dict(ok=True,versions=[json.loads(t[0]) for t in db.execute('select meta from versions order by seq desc')])
    if cmd=='audit':return dict(ok=True,events=[dict(time=t,name=n,data=json.loads(i)) for t,n,i in db.execute('select stamp,name,info from events order by seq desc limit 150')])
    meta=lookup(db,req.get('revision'))
    if not meta:raise ValueError('项目尚未初始化')
    rev=meta['revision'];folder=DB/rev
    if cmd=='inspect':return inspect(meta)
    if cmd=='exports':return dict(ok=True,revision=rev,files={k:str(folder/k) for k in FILES},status=meta['status'])
    if cmd=='measure':
        import gauge
        q=[req[v] for v in ('dx','dy','reading_min','reading_max')]
        if not all(type(v) in (float,int) and abs(v)<1e4 for v in q):raise ValueError('实测输入无效')
        result=gauge.measure(meta['spec'],*q)
        return dict(ok=True,revision=rev,measurement=result)
    if cmd=='verify':
        with tempfile.TemporaryDirectory(dir=DB) as t:
            for name in FILES[:4]+['report.json']:shutil.copyfile(folder/name,Path(t)/name)
            v=run_occt(Path(t),meta['spec'],True)
            return dict(ok=True,revision=rev,step=v,model_status=meta['status'])
    raise ValueError('命令无效')
def dispatch(command,args):
    with closing(database()) as db:
        try:
            if not isinstance(args,dict):raise ValueError('应传入 JSON 对象')
            result=process(db,command,args)
            db.commit()
        except Exception as e:
            db.rollback()
            result=dict(ok=False,code='INVALID_INPUT' if isinstance(e,(ValueError,TypeError,KeyError)) else 'EXECUTION_FAILED',message=str(e)[:460])
        if command in ['commit','restore','measure','verify','initialize']:
            event(db,command,dict(request={k:v for k,v in args.items() if k in ['changes','actor','revision','note','base','dx','dy','reading_min','reading_max']} if isinstance(args,dict) else {},
               ok=result['ok'],revision=result.get('revision'),code=result.get('code'),message=result.get('message'),measurement=result.get('measurement')))
        return result
if __name__=='__main__':
    cmd=sys.argv[1] if len(sys.argv)>1 else 'describe'
    data=dispatch(cmd,json.loads(sys.argv[2]) if len(sys.argv)>2 else {})
    print(dump(data))
    sys.exit(0 if data['ok'] else 1)


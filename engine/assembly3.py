"""AXIS 3 assembly adapter. The Rust-dialect worker is authoritative for poses.
All OCCT operations run in an isolated timed subprocess on locally staged inputs.
"""
import csv, hashlib, json, math, os, re, shutil, sqlite3, subprocess, sys, tempfile, zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

APP=Path(__file__).resolve().parent
DATA=Path(os.getenv('WAO_DATA',APP/'projects')).resolve()
ROOT=DATA/'assemblies'
FILES=['assembly.step','spec.json','plan.json','report.json','bom.csv','motion.csv','project.zip']
MODES=['ground','free','rigid','planar','coaxial','hinge','slider','ball']
AXES=['x','y','z','rx','ry','rz']
CORE={'$flange':'凸台法兰','$sleeve':'翻边轴套','$shaft':'横孔转轴'}
ZERO=[0,0,0]
DEMO=[
 dict(key='base',part='$flange',revision='R0001',color='#91abc8'),
 dict(key='bushing',part='$sleeve',revision='R0001',mate=dict(type='rigid',parent='base'),color='#e59c44'),
 dict(key='spindle',part='$shaft',revision='R0001',mate=dict(type='hinge',parent='bushing'),color='#637a9b',
      drive=dict(field='rz',start=0,end=360,steps=9))
]
SCHEMA=dict(ok=True,example=DEMO,unit='mm, degrees',commands={
 'asm_solve':'instances -> plan with row-major 3x4 poses and kinematic samples, no Boolean checks.',
 'asm_preview':'instances -> solve + exact Boolean interference at current and sampled poses. No version created.',
 'asm_commit':'id, instances, name?, note?, base required for updates. Interference is reported and stored, never hidden.',
 'asm_inspect':'id, revision? for full editable record, report and plan.',
 'asm_list':'All current assembly IDs.', 'asm_restore':'id, base, revision, note? to append a restored version.',
 'asm_exports':'id, revision? for export paths.', 'asm_verify':'id, revision? to remeasure assembly STEP.'},
 instance='key (unique lowercase ID), part (studio_list ID), revision (P0001 etc), xyz?, rpy?, mate?, color? (#rrggbb), pattern?, drive?. Also $flange, $sleeve, $shaft from R0001.',
 mate='type ground (default) or free is world-based. All other types require parent key. target and pivot are parent and child local XYZ origins. axis and local are their extrinsic XYZ Euler rotations, in degrees. Vectors default to [0,0,0].',
 convention='Tworld = Tparent * frame(target,axis) * frame(xyz,rpy) * inverse(frame(pivot,local)). Locked coordinates of xyz/rpy must be zero. Use target and pivot for static offsets. No cycles. References bind the first instance of a pattern.',
 axes=dict(ground='fixed world xyz and rpy',free='x y z rx ry rz',rigid='none',planar='x y rz',coaxial='z rz',hinge='rz',slider='z',ball='rx ry rz'),
 pattern='Optional linear {type:"linear",count,delta:[x,y,z]} or polar {type:"polar",count,center:[x,y,z]}. Parent-frame Z axis, equally spaced over 360 degrees, count includes seed.',
 drive='At most one instance with {field:"rz", start:0, end:180, steps:7} for any unlocked field. 2-16 samples, no continuous collision guarantee.',
 limits='1-256 declarations, <=512 expanded, <=4096 broad-phase pairs per pose, <=1800 exact checks across all poses, 96 MiB unique STEP inputs, 150 s worker timeout. Interference threshold >1e-6 mm³.',
 files=FILES)

def require(test,message):
    if not test: raise ValueError(message)
def save(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')
def read(path):return json.loads(Path(path).read_bytes())
def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def keys(x,allowed):
    require(isinstance(x,dict),'需要 JSON 对象')
    bad=set(x)-set(allowed.split())
    require(not bad,'不支持字段 '+', '.join(sorted(bad))[:100])
def text(x,n=64):
    require(isinstance(x,str) and len(x)<=n and all(ord(c)>=32 for c in x),f'文字限 {n} 字且不能含控制符')
    return x.strip()
def ident(x):
    require(isinstance(x,str) and re.fullmatch('[a-z][a-z0-9_-]{0,23}',x) and
            not re.fullmatch('con|prn|aux|nul|com[0-9]|lpt[0-9]',x),'编号须为小写字母开头的 1–24 位字母、数字、_ 或 -，避开保留名')
    return x
def num(x):
    require(type(x) in (int,float) and -1e7<=x<=1e7,'数值超出范围')
    return x
def vec(x,k):
    a=x.get(k,ZERO)
    require(isinstance(a,list) and len(a)==3,f'{k} 需要三个坐标')
    return [num(v) for v in a]

def source(part,revision):
    if part in CORE:
        require(revision=='R0001','示例基体只使用版本 R0001')
        folder=DATA/'R0001'
        file=folder/(part[1:]+'.step')
        stats=read(folder/'report.json')['parts'][part[1:]]
        title=CORE[part]
    else:
        ident(part)
        require(isinstance(revision,str) and re.fullmatch('P[0-9]{4,11}',revision),'请指定已保存的零件版本，例如 P0001')
        folder=DATA/'studio'/part/revision
        file=folder/'part.step'
        require(file.is_file(),f'找不到零件 {part} · {revision}')
        stats=read(folder/'report.json')
        title=text(read(folder/'spec.json')['name'])
    require(file.resolve()==file.absolute() and file.is_file(),'零件必须是本机普通文件')
    return file,dict(part=part,revision=revision,name=title,bbox=stats['bbox'],volume_mm3=stats['volume_mm3'],count=0)

def prepare(items):
    require(isinstance(items,list) and 1<=len(items)<=256,'请插入 1–256 个组件')
    ids={}
    for i,x in enumerate(items):
        keys(x,'key part revision xyz rpy color mate pattern drive')
        key=ident(x['key'])
        require(key not in ids,'实例编号重复 '+key)
        ids[key]=i+1
    paths=[];bom=[];refs={};expanded=[];rows=[str(len(items))]
    driver=None
    for i,x in enumerate(items):
        key=x['key']
        require(isinstance(x['part'],str) and isinstance(x['revision'],str),'无效零件或版本')
        tag=(x['part'],x['revision'])
        if tag not in refs:
            path,stat=source(*tag)
            refs[tag]=len(bom)
            paths.append(path)
            bom.append(stat)
        ref=refs[tag]
        require(re.fullmatch('#[a-fA-F0-9]{6}',text(x.get('color','#91abc8'))),'颜色需要 #RRGGBB')
        m=x.get('mate',{})
        keys(m,'type parent target pivot axis local')
        mode=MODES.index(m.get('type','ground'))
        if mode<2:
            keys(m,'type')
            parent=0
        else:
            parent=ids.get(ident(m['parent']),0)
            require(parent>0,f'{key} 找不到配合父件')
        p=x.get('pattern')
        kind=count=0; step=ZERO
        if p is None:count=1
        else:
            keys(p,'type count delta center')
            count=p['count']
            require(type(count) is int and 2<=count<=512,'阵列数量应为 2–512')
            kind=['linear','polar'].index(p['type'])+1
            label='delta' if kind==1 else 'center'
            keys(p,'type count '+label)
            step=vec(p,label)
        drive=[0,0,0,0]
        if 'drive' in x:
            dr=x['drive']
            keys(dr,'field start end steps')
            require(type(dr['steps']) is int and 2<=dr['steps']<=16,'运动采样数应为 2–16')
            drive=[AXES.index(dr['field'])+1,num(dr['start']),num(dr['end']),dr['steps']]
            driver=dict(**dr,key=key)
        row=[parent,mode,*vec(x,'xyz'),*vec(x,'rpy'),*vec(m,'target'),*vec(m,'axis'),*vec(m,'pivot'),*vec(m,'local'),
             kind,count,*step,*bom[ref]['bbox'],*drive]
        rows.append(' '.join(map(str,row)))
        bom[ref]['count']+=count
        require(len(expanded)+count<=512,'展开实例不能超过 512 个')
        expanded.extend(dict(key=key if j==0 else f'{key}.{j+1}',seed=i,ref=ref) for j in range(count))
    require(sum(p.stat().st_size for p in paths)<=96*1024*1024,'零件源文件总计超过 96 MiB')
    exe=APP/('assembly3.exe' if os.name=='nt' else 'assembly3')
    proc=subprocess.run([str(exe)],input='\n'.join(rows).encode(),capture_output=True,
                        timeout=12,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    require(proc.returncode==0,proc.stderr.decode('utf8','replace')[:250].strip() or '配合求解失败')
    dof,pose,*frames=map(json.loads,proc.stdout.splitlines())
    require(len(pose['matrices'])==len(expanded),'求解器实例数不一致')
    plan=dict(engine='assembly3.rt / rustc-compat',unit='mm',order=expanded,bom=bom,dof=dof,total_dof=sum(dof),
              pose=pose,drive=driver,frames=frames)
    return paths,plan

def location(k,m):
    from OCP.gp import gp_Trsf
    tr=gp_Trsf()
    tr.SetValues(*m)
    return k.TopLoc_Location(tr)
def write_step(k,parts,plan):
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString as Str
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from OCP.TDataStd import TDataStd_Name
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    doc=TDocStd_Document(Str('BinXCAF'))
    tool=XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    root=tool.NewShape()
    TDataStd_Name.Set_s(root,Str('WAO-'+read('spec.json')['id']))
    defs=[]
    for model,row in zip(parts,plan['bom']):
        lab=tool.AddShape(model,False)
        TDataStd_Name.Set_s(lab,Str(row['part']+'-'+row['revision']))
        defs.append(lab)
    for m,item in zip(plan['pose']['matrices'],plan['order']):
        child=tool.AddComponent(root,defs[item['ref']],location(k,m))
        TDataStd_Name.Set_s(child,Str(item['key']))
    tool.UpdateAssemblies()
    writer=STEPCAFControl_Writer()
    writer.SetNameMode(True)
    require(writer.Transfer(doc,k.STEPControl_AsIs),'装配结构未能转换为 STEP')
    require(writer.Write('assembly.step')==k.IFSelect_RetDone,'STEP 导出失败')

def measure(k,s):
    box=k.Bnd_Box()
    k.BRepBndLib.AddOptimal_s(s,box,False,False)
    return dict(bbox=k.limits(box),volume_mm3=k.volume(s))
def check(k,expected):
    shape=k.read('assembly.step')
    require(k.BRepCheck_Analyzer(shape).IsValid(),'装配 STEP 无效')
    actual=[measure(k,s) for s in k.elements(shape,k.TopAbs_SOLID)]
    require(len(actual)==len(expected),'回读后实例数不同')
    volume=0.;max_err=0.
    for row in expected:
        candidates=[(math.dist(x['bbox'],row['bbox']),i) for i,x in enumerate(actual)
                    if math.isclose(x['volume_mm3'],row['volume_mm3'],rel_tol=5e-6,abs_tol=1e-5)]
        require(candidates,'回读后零件体积不一致')
        e,i=min(candidates)
        require(e<1e-4,'回读后零件位置不一致')
        max_err=max(e,max_err)
        volume+=actual.pop(i)['volume_mm3']
    return dict(valid=True,solids=len(expected),volume_mm3=volume,
                volume_error_mm3=abs(volume-sum(v['volume_mm3'] for v in expected)),max_bbox_error_mm=max_err)

def worker(mode):
    import kernel as k
    if mode=='verify':
        expected=read('report.json')
        require(expected['step']['sha256']==digest('assembly.step'),'STEP 与保存时的校验值不一致')
        save('verified.json',check(k,expected['solids']))
        return
    plan=read('plan.json')
    parts=[]
    for i,row in enumerate(plan['bom']):
        p=f'input-{i}.step'
        require(digest(p)==row['sha256'],'零件文件校验失败')
        shape=k.read(p)
        s=k.inspect(shape)
        require(math.dist(s['bbox'],row['bbox'])<1e-4 and math.isclose(s['volume_mm3'],row['volume_mm3'],rel_tol=5e-6,abs_tol=1e-5),'组件记录与 STEP 不一致')
        parts.append(shape)
    def evaluate(frame,static):
        solids=[parts[e['ref']].Moved(location(k,m)) for e,m in zip(plan['order'],frame['matrices'])]
        collisions=[]
        for a,b in frame['pairs']:
            common=k.boolean(k.BRepAlgoAPI_Common,solids[a],solids[b])
            amount=sum(k.volume(body) for body in k.elements(common,k.TopAbs_SOLID))
            require(math.isfinite(amount) and amount>=-1e-6,'干涉体积无效')
            if amount>1e-6:
                collisions.append(dict(a=plan['order'][a]['key'],b=plan['order'][b]['key'],volume_mm3=amount))
        data=dict(tested=len(frame['pairs']),collisions=collisions)
        if static:data['solids']=[measure(k,s) for s in solids]
        return data
    report=evaluate(plan['pose'],True)
    report['frames']=[evaluate(x,False) for x in plan['frames']]
    report['volume_mm3']=sum(x['volume_mm3'] for x in report['solids'])
    report['pairs']=len(plan['order'])*(len(plan['order'])-1)//2
    report['status']='interference' if report['collisions'] or any(x['collisions'] for x in report['frames']) else 'clear_at_samples'
    if mode=='save':
        write_step(k,parts,plan)
        report['step']=dict(**check(k,report['solids']),sha256=digest('assembly.step'))
    save('report.json',report)

def execute(folder,mode):
    p=subprocess.run([sys.executable,'-B','-X','utf8',str(APP/'assembly3.py'),mode],cwd=folder,
                     stdin=subprocess.DEVNULL,capture_output=True,timeout=150,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode:
        error=folder/'error.json'
        raise ValueError(read(error)['message'] if error.is_file() else '装配几何计算失败')
    return read(folder/('verified.json' if mode=='verify' else 'report.json'))

def sheets(folder,plan,report):
    with (folder/'bom.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        csvout=csv.writer(stream)
        csvout.writerow(['项次','零件','版本','名称','数量','单件体积 mm³','总体积 mm³','SHA-256'])
        for i,row in enumerate(plan['bom'],1):
            name=row['name']
            if name.startswith(('=','-','+','@')):name="'"+name
            csvout.writerow([i,row['part'],row['revision'],name,row['count'],row['volume_mm3'],row['count']*row['volume_mm3'],row['sha256']])
    with (folder/'motion.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        csvout=csv.writer(stream)
        csvout.writerow(['姿态','驱动轴','位移 mm 或 °','实例']+[f'T{i}{j}' for i in range(3) for j in range(4)]+['相交实例','干涉体积 mm³'])
        d=plan['drive']
        for i,(f,r) in enumerate(zip([plan['pose']]+plan['frames'],[report]+report['frames'])):
            for e,m in zip(plan['order'],f['matrices']):
                hits=[c for c in r['collisions'] if e['key'] in (c['a'],c['b'])]
                others=[c['b'] if c['a']==e['key'] else c['a'] for c in hits]
                csvout.writerow([i,d['field'] if i else '',d['start']+(d['end']-d['start'])*(i-1)/(d['steps']-1) if i else '',
                                 e['key'],*m,' '.join(others),sum(c['volume_mm3'] for c in hits)])
def database():
    ROOT.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(ROOT/'history.sqlite',timeout=180,isolation_level=None)
    db.execute('CREATE TABLE IF NOT EXISTS versions(seq INTEGER PRIMARY KEY,id TEXT,rev TEXT,meta TEXT,UNIQUE(id,rev))')
    return db
def meta(db,key,rev=None):
    if rev is None:
        row=db.execute('SELECT meta FROM versions WHERE id=? ORDER BY seq DESC LIMIT 1',(key,)).fetchone()
        return json.loads(row[0]) if row else None
    require(isinstance(rev,str) and re.fullmatch('A[0-9]{4,11}',rev),'装配版本号无效')
    row=db.execute('SELECT meta FROM versions WHERE id=? AND rev=?',(key,rev)).fetchone()
    require(row,'没有对应版本')
    return json.loads(row[0])
def history(db,key):
    return [json.loads(r[0]) for r in db.execute('SELECT meta FROM versions WHERE id=? ORDER BY seq DESC',(key,))]

# Planar closed-loop mechanisms share the assembly version store and OCCT verifier.
# The assembly3.rt worker is authoritative for closure and derivatives. Geometry
# binds the resulting frame to explicitly pinned parts; no client poses trusted.
_EX4=dict(grounds=[dict(key='a',x=0,y=0),dict(key='d',x=105,y=0)],
    drive=dict(key='b',a='a',length=30,start=0,end=360,steps=181,rpm=30),
    joints=[dict(key='c',type='rr',a='b',b='d',r=96,s=74,branch=1),
            dict(key='m',type='marker',a='b',b='c',u=44,v=24)],
    pose=18,checks=10,frame=True)
_EX6={**_EX4,'grounds':_EX4['grounds']+[dict(key='f',x=188,y=8)],
    'joints':[_EX4['joints'][0],dict(key='e',type='rr',a='c',b='f',r=92,s=82,branch=1),
              dict(key='m',type='marker',a='c',b='e',u=50,v=22)]}
_EXS={**_EX4,'drive':{**_EX4['drive'],'length':42},
    'joints':[dict(key='s',type='slider',a='b',b='d',r=99,angle=0,branch=1)],'frame':False}
SCHEMA['linkage']=dict(examples={'four':_EX4,'six':_EX6,'slider':_EXS},
    solve='asm_linkage({params}) -> labels, members with recipes, frames, summary. px/py in mm and derivatives in mm/s and mm/s². Drive angles and guide angle in degrees. Speeds assume constant rpm in sweep direction. Singular frames have null derivatives.',
    definition='grounds: 1..12 fixed {key,x,y}. drive: {key,a:ground,length,start,end,steps:2..361,rpm}. joints: 1..12 in construction order. rr intersects circles at a,b with radii r,s. slider intersects circle at a (r) with world guide through fixed b at angle. branch ±1 selects the sign along the left normal (rr) or guide (slider). marker uses signed u,v along/across a rigid member a→b. Keys start lowercase and have at most ten lowercase letters or digits. frame optional base plate between first two fixed points.',
    save='For each member create a studio part with its features or use an existing part. Bind params.bindings[member.key]={part,revision,z?,pivot?:[x,y],angle?:deg,span?:mm}. Local datum pivot aligns with first endpoint, local angle aligns with link direction. span declares datum spacing, checked if set. Custom hole positions must be verified by user. asm_linkage_preview and asm_linkage_commit compute OCCT intersections at pose (zero-based) and a separate checks sweep (2..16). Reopen via asm_inspect, edit params and commit with base. STEP captures static pose. See trace.csv in project.zip.',
    limits='A single crank drives planar RR and R-prismatic dyads. Requires a realizable selected branch at each saved sample. No continuous collision test, dynamics, general spatial linkage or overconstrained branch solver.')

# A revolute crank and one or more spatial two-sphere dyads. All physical
# closure, derivatives, Jacobian ranks and generalized work are in spatial.rt.
_SPR=dict(spatial=True,drive=dict(origin=[0,0,0],axis=[0,.8,1],reference=[1,0,0],length=26,
        mass=.12,start=0,end=360,rpm=30,alpha=0,steps=181),
    stages=[dict(type='rocker',center=[118,0,62],axis=[.3,.52,1],length=120,radius=68,
                 branch=-1,**{'from':0},mass=.22,out_mass=.16)],
    gravity=[0,0,-9.80665],force=[-4,1,-12],payload=.4,drag=.025,pose=18,checks=10)
_SPS={**_SPR,'stages':[dict(type='slider',center=[105,-12,14],axis=[1,.15,.3],
        length=112,branch=1,**{'from':0},mass=.24,out_mass=.18)]}
_SPD={**_SPR,'stages':_SPR['stages']+[dict(type='slider',center=[225,40,5],axis=[1,.23,-.16],
        length=155,branch=1,**{'from':1},mass=.2,out_mass=.18)]}
SCHEMA['spatial']=dict(examples={'rssr':_SPR,'rssp':_SPS,'compound':_SPD},
    invoke='Set params.spatial=true. Reuse asm_linkage, asm_linkage_preview and asm_linkage_commit. Outputs xyz, v, acc, DOF, singularities, torque and power. Save with pinned parts in params.bindings. Use asm_inspect for parameters and history.',
    kinematics='drive.origin, axis, reference are world vectors. Reference is projected normal to axis to define zero. Crank angle degrees, rpm initial speed magnitude, alpha signed change of speed in rad/s². Angular sign follows sweep. Each stage.from is 0 (crank) or 1-based prior stage. length is coupler length. Rocker endpoint on circle center,axis,radius. Slider endpoint on line center + t*axis. branch ±1 fixes assembly mode.',
    dynamics='mm, kg, s. Stage mass is uniform rod, out_mass is rocker rod or slider point. gravity m/s². payload kg and force N at last output, drag opposing crank N m. Ideal spherical joints, massless ground, no axial spin inertia. Instantaneous inverse dynamics along prescribed motion.',
    bindings='Use members[].features with studio_commit. Each binding is {part,revision,span,pivot?:[x,y,z],roll?:deg}. Local +X aligns A to B, or slider guide. Local pivot maps to A. No automatic fit of bearing surfaces.',
    limits='1..6 dyads, 2..361 frames, 2..16 independent collision poses. No continuous collision inference. Passive twist of ball-ended couplers is excluded from point DOF.')
def space_solve(p):
    keys(p,'spatial drive stages gravity force payload drag pose checks bindings')
    require(p.get('spatial') is True,'空间模式应为 true')
    d=p['drive'];stages=p['stages']
    keys(d,'origin axis reference length mass start end rpm alpha steps')
    require(type(stages) is list and 1<=len(stages)<=6,'空间闭环支持 1–6 组支链')
    steps=d['steps'];checks=p.get('checks',10);pose=p.get('pose',0)
    require(type(steps) is int and 2<=steps<=361 and type(checks) is int and 2<=checks<=16 and
            type(pose) is int and 0<=pose<steps,'轨迹 2–361 个姿态，干涉 2–16 个姿态，保存帧索引从 0 开始')
    def point(obj,k):
        require(k in obj,k+' 缺少三维向量')
        v=vec(obj,k);require(max(map(abs,v))<=1e5,k+' 数值过大')
        return v
    def bounded(value,lo,hi,k):
        require(lo<=num(value)<=hi,f'{k} 范围为 {lo}–{hi}')
        return value
    def size(value):return bounded(value,.01,3000,'长度 mm')
    def mass(value):return bounded(value,0,1e4,'质量 kg')
    start=bounded(d['start'],-3600,3600,'起始角')
    stop=bounded(d['end'],-3600,3600,'终止角')
    require(1e-6<=abs(stop-start)<=720,'驱动角跨度超限')
    rows=['SPACE5',len(stages),steps,*point(d,'origin'),*point(d,'axis'),*point(d,'reference'),
        size(d['length']),mass(d['mass']),start,stop,bounded(d['rpm'],.01,6000,'转速'),
        bounded(d['alpha'],-10000,10000,'角加速度'),*point(p,'gravity'),*point(p,'force'),
        mass(p['payload']),bounded(p['drag'],0,1e5,'阻力矩')]
    labels=['o','b'];links=[]
    def link(key,role,a,b,span,axis=None):
        # Clearance proxies leave ball joints open and omit pins/casings.
        radius=min(2,span*.055) if span else 4
        gap=4*radius
        features=([dict(op='add',shape='box',w=9,d=8,h=8,z=-4)] if not span else
                  [dict(op='add',shape='cylinder',x=gap,diameter=2*radius,h=span-2*gap,rotation=[0,90,0])] if span>=2 else [])
        links.append(dict(key=key,role=role,a=a,b=b,span=span,axis=axis,features=features))
    link('crank','crank',0,1,d['length'],d['axis'])
    for i,s in enumerate(stages,1):
        slide=s['type']=='slider'
        require(slide or s['type']=='rocker','支链仅支持 rocker 或 slider')
        keys(s,'type from center axis length mass out_mass branch'+('' if slide else ' radius'))
        src=s['from'];sign=s['branch']
        require(type(src) is int and 0<=src<i,'支链只能连接曲柄或已求解的输出')
        require(type(sign) is int and sign in (-1,1),'请选择 +1 或 −1 分支')
        r=size(s['length']);b=0 if slide else size(s['radius'])
        rows.extend([int(slide),src,*point(s,'center'),*point(s,'axis'),r,b,sign,mass(s['mass']),mass(s['out_mass'])])
        labels.extend(['d'+str(i),'p'+str(i)])
        link('rod'+str(i),'rod',2*src+1,2*i+1,r)
        link('out'+str(i),s['type'],2*i+int(slide),2*i+1,b,s['axis'])
    bind=p.get('bindings',{})
    require(isinstance(bind,dict) and not set(bind)-{m['key'] for m in links},'零件绑定表含未知连杆')
    for spec in bind.values():
        keys(spec,'part revision span pivot roll')
        ident(spec['part'])
        require(isinstance(spec['revision'],str) and re.fullmatch('P[0-9]{4,11}',spec['revision']),'请绑定已保存零件版本')
        if 'pivot' in spec:point(spec,'pivot')
        if 'roll' in spec:bounded(spec['roll'],-3600,3600,'滚转角')
        num(spec['span'])
    proc=subprocess.run([str(APP/('assembly3.exe' if os.name=='nt' else 'assembly3'))],
        input=' '.join(map(str,rows)).encode(),capture_output=True,timeout=12,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    require(proc.returncode==0,proc.stderr.decode('utf8','replace')[:220].strip() or '空间机构求解失败')
    frames=list(map(json.loads,proc.stdout.splitlines()))
    require(len(frames)==steps,'求解器姿态数有误')
    ok=[q for q in frames if 'xyz' in q]
    valid=[q for q in ok if q['torque'] is not None]
    summary=dict(loops=len(stages),passive_spins=len(stages),reachable=len(ok),missing=len(frames)-len(ok),
      singular=sum(q['status']=='singular' for q in ok),near=sum(q['status']=='near' for q in ok),
      reversals=sum(bool(q['reversals']) for q in ok),max_error=max((q['error'] for q in ok),default=None),
      min_angle=min((q['angle'] for q in ok),default=None),
      peak_torque=max((abs(q['torque']) for q in valid),default=None),peak_power=max((abs(q['power']) for q in valid),default=None),
      duration=frames[-1]['time'])
    return dict(ok=True,spatial=True,engine='spatial.rt / spatial inverse dynamics',
        labels=labels,members=links,frames=frames,summary=summary)

def space_instances(params,data,frame):
    def unit(v):return [a/math.hypot(*v) for a in v]
    def dot(v,u):return sum(x*y for x,y in zip(v,u))
    def cross(v,u):return [v[(j+1)%3]*u[(j+2)%3]-v[(j+2)%3]*u[(j+1)%3] for j in range(3)]
    colors=['#1765e3','#05917e','#d08029','#9655c2','#ca5266','#5d7595']
    out=[]
    for i,m in enumerate(data['members']):
        k=m['key'];spec=params.get('bindings',{}).get(k)
        require(spec is not None,'请先创建或绑定零件 · '+k)
        require(abs(spec['span']-m['span'])<1e-6,'连杆长度已变化，请重新创建或绑定零件 · '+k)
        a,b=[frame['xyz'][m[t]] for t in ['a','b']]
        x=unit(m['axis'] if m['role']=='slider' else [r-l for r,l in zip(b,a)])
        yaw=math.atan2(x[1],x[0]);pitch=math.atan2(-x[2],math.hypot(x[0],x[1]))
        y0=[-math.sin(yaw),math.cos(yaw),0];z0=cross(x,y0)
        roll=math.radians(spec.get('roll',0))
        if m['axis'] and m['role']!='slider':
            roll+=math.atan2(-dot(y0,m['axis']),dot(z0,m['axis']))
        y=[math.cos(roll)*v+math.sin(roll)*w for v,w in zip(y0,z0)]
        basis=[x,y,cross(x,y)]
        pivot=spec.get('pivot',ZERO)
        xyz=[a[j]-sum(pivot[k]*basis[k][j] for k in range(3)) for j in range(3)]
        out.append(dict(key=k,part=spec['part'],revision=spec['revision'],xyz=xyz,
            rpy=list(map(math.degrees,(roll,pitch,yaw))),color=colors[i%len(colors)]))
    return out

def space_linked(params):
    data=space_solve(params)
    checks=params.get('checks',10);d=params['drive']
    scan=space_solve({**params,'drive':{**d,'steps':checks},'pose':0})
    for solution in (data,scan):
        for f in solution['frames']:
            if 'xyz' not in f:raise ValueError(f"{f['theta']:.5g}° 时第 {f['stage']+1} 支链无法闭合，间隙 {f['gap']:.5g} mm")
    pose=data['frames'][params.get('pose',0)]
    items=space_instances(params,data,pose)
    paths,plan=prepare(items)
    plan.update(engine=data['engine'],mechanism=data,total_dof=pose['dof'],dof=[int(i==0) for i in range(len(items))],
        drive=dict(key='crank',field='rz',start=d['start'],end=d['end'],steps=checks))
    for f in scan['frames']:
        _,p=prepare(space_instances(params,data,f))
        plan['frames'].append(p['pose'])
    return items,paths,plan

def space_trace(folder,data):
    with (folder/'trace.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['frame','time_s','angle_deg','omega_rad_s','node','x_mm','y_mm','z_mm',
            'vx_mm_s','vy_mm_s','vz_mm_s','ax_mm_s2','ay_mm_s2','az_mm_s2','point_dof','locked_dof','min_angle_deg',
            'error_mm','status','reversal_stages','torque_Nm','power_W','inertia_Nm','gravity_Nm','load_Nm','kinetic_J','potential_J'])
        blank=['']*3
        for i,f in enumerate(data['frames']):
            for j,name in enumerate(data['labels']):
                writer.writerow([i,f['time'],f['theta'],f['omega'],name,*f['xyz'][j],
                   *(f['v'][j] if f['v'] else blank),*(f['acc'][j] if f['acc'] else blank),
                   f['dof'],f['locked'],f['angle'],f['error'],f['status'],' '.join(str(n+1) for n in f['reversals']),
                   *[f.get(k) for k in ['torque','power','inertia','gravity','load','kinetic','potential']]])

def mechanism(params):
    if isinstance(params,dict) and 'spatial' in params:return space_solve(params)
    keys(params,'grounds drive joints pose checks frame bindings')
    grounds=params['grounds'];joints=params['joints'];d=params['drive']
    require(type(grounds) is list and 1<=len(grounds)<=12,'需指定 1–12 个机架基准')
    require(type(joints) is list and 1<=len(joints)<=12,'需指定 1–12 个节点')
    keys(d,'key a length start end steps rpm')
    steps=d['steps'];pose=params.get('pose',0);checks=params.get('checks',10)
    require(type(steps) is int and 2<=steps<=361 and type(pose) is int and 0<=pose<steps,'采样 2–361，保存位置从 0 开始且不能超出末帧')
    require(type(checks) is int and 2<=checks<=16,'干涉采样须为 2–16')
    start=num(d['start']);end=num(d['end']);rpm=num(d['rpm'])
    require(abs(start)<=3600 and abs(end)<=3600 and 1e-6<=abs(end-start)<=720 and 0.01<=rpm<=6000,'驱动角限 ±3600°，单次跨度不超过 720°，速度为 0.01–6000 rpm')
    labels=[];links=[];rigid=set()
    def idx(key):
        require(key in labels,'节点应引用已定义的基准或铰点')
        return labels.index(key)
    def add(key):
        require(isinstance(key,str) and re.fullmatch('[a-z][a-z0-9]{0,9}',key) and key not in labels,'节点名须唯一，以小写字母开头，限 10 个小写字母或数字')
        labels.append(key)
        return len(labels)-1
    def length(v):
        require(.01<=num(v)<=3000,'长度须为 0.01–3000 mm')
        return v
    def connect(k,role,a,b,span,angle=0):
        rigid.add(frozenset((a,b)))
        block=role=='slide'
        features=[]
        if block or span>=8:
            features=[dict(op='add',shape='box',x=span/2,w=22 if block else span+14,d=18 if block else 14,h=4),
                      dict(op='fillet',radius=2 if block else 6,edges='vertical'),
                      dict(op='cut',shape='cylinder',diameter=6,h=4)]
            if not block:features.append(dict(op='cut',shape='cylinder',x=span,diameter=6,h=4))
        links.append(dict(key=k,role=role,a=a,b=b,span=span,angle=angle,z=6*len(links),features=features))
    rows=['LINK4',len(grounds),len(joints),steps]
    for g in grounds:
        keys(g,'key x y')
        add(g['key'])
        require(max(abs(num(g['x'])),abs(num(g['y'])))<=5000,'基准坐标超出 ±5000 mm')
        rows.extend([g['x'],g['y']])
    require(type(params.get('frame',False)) is bool,'frame 需要布尔值')
    if params.get('frame'):
        require(len(grounds)>=2,'机架连板要求至少两个固定基准')
        a,b=grounds[:2]
        connect('base','base',0,1,length(math.hypot(a['x']-b['x'],a['y']-b['y'])))
    base=idx(d['a']);n=add(d['key']);drive_length=length(d['length'])
    rows.extend([base,drive_length,start,end,rpm])
    connect('crank','crank',base,n,drive_length)
    closures=0
    for item in joints:
        kind=item['type']
        keys(item,'key type a b '+{'rr':'r s branch','slider':'r angle branch','marker':'u v'}[kind])
        a=idx(item['a']);b=idx(item['b']);key=item['key'];n=add(key)
        require(a!=b,'两参考节点不能相同')
        if kind=='marker':
            require(frozenset((a,b)) in rigid,'示踪点需选择同一连杆的两端')
            u=num(item['u']);v=num(item['v'])
            require(max(abs(u),abs(v))<=3000,'示踪点偏距超出 ±3000 mm')
            rows.extend([2,a,b,u,v,1]);continue
        require(a>=len(grounds) or b>=len(grounds),'闭环必须与运动节点连接')
        branch=item['branch']
        require(type(branch) is int and branch in (-1,1),'装配分支应为 +1 或 −1')
        r=length(item['r'])
        connect('rod-'+key,'rod',a,n,r)
        if kind=='rr':
            s=length(item['s'])
            connect('arm-'+key,'arm',b,n,s)
            rows.extend([0,a,b,r,s,branch])
        else:
            require(b<len(grounds) and abs(num(item['angle']))<=3600,'滑轨原点应为机架基准，方向限 ±3600°')
            connect('slide-'+key,'slide',n,n,0,item['angle'])
            rows.extend([1,a,b,r,item['angle'],branch])
        closures+=1
    require(closures,'至少需要一项双转动或滑块闭合约束')
    bind=params.get('bindings',{})
    require(isinstance(bind,dict) and not set(bind)-{x['key'] for x in links},'绑定表含无效连杆')
    for spec in bind.values():
        keys(spec,'part revision z pivot angle span')
        if 'part' in spec or 'revision' in spec:
            ident(spec['part'])
            require(isinstance(spec['revision'],str) and re.fullmatch('P[0-9]{4,11}',spec['revision']),'请绑定已保存的零件版本')
        for k in ('span','z','angle'):
            if k in spec:num(spec[k])
        p=spec.get('pivot',[0,0])
        require(type(p) is list and len(p)==2,'零件基准点需要两个坐标')
        for v in p:num(v)
    proc=subprocess.run([str(APP/('assembly3.exe' if os.name=='nt' else 'assembly3'))],
            input=' '.join(map(str,rows)).encode(),capture_output=True,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    require(proc.returncode==0,proc.stderr.decode('utf8','replace')[:220].strip() or '闭环求解失败')
    frames=list(map(json.loads,proc.stdout.splitlines()))
    require(len(frames)==steps,'姿态数量不一致')
    for i,x in enumerate(frames):
        x['theta']=start+(end-start)*i/(steps-1)
        x['time']=abs(x['theta']-start)/(6*rpm)
    ok=[x for x in frames if 'xy' in x]
    summary=dict(loops=closures,reachable=len(ok),missing=steps-len(ok),
        singular=sum(x['status']=='singular' for x in frames),near=sum(x['status']=='near' for x in frames),
        reversals=sum(bool(x.get('reversals')) for x in frames),max_error=max((x['error'] for x in ok),default=None),
        min_angle=min((x['angle'] for x in ok),default=None),duration=frames[-1]['time'])
    return dict(ok=True,engine='assembly3.rt / planar jets',labels=labels,members=links,frames=frames,summary=summary)

def linked(params):
    if isinstance(params,dict) and 'spatial' in params:return space_linked(params)
    data=mechanism(params)
    def verify(solved):
        for f in solved['frames']:
            if 'xy' not in f:
                raise ValueError('%.5g° 的 %s 不能闭合，偏差 %.5g mm，调整尺寸、区间或分支'%(f['theta'],solved['labels'][f['joint']],f['gap']))
    verify(data)
    checks=params.get('checks',10)
    scan=mechanism({**params,'drive':{**params['drive'],'steps':checks},'pose':0})
    verify(scan)
    index=params.get('pose',0)
    colors=['#475c7b','#1864df','#0b9483','#e49835','#8a68bf','#ca587a']
    def instances(frame):
        rows=[]
        pts=frame['xy']
        for i,m in enumerate(data['members']):
            key=m['key']
            spec=params.get('bindings',{}).get(key)
            require(spec is not None,'请先生成或绑定零件 · '+key)
            keys(spec,'part revision z pivot angle span')
            if 'span' in spec:require(abs(num(spec['span'])-m['span'])<1e-6,'连杆孔距已变，请重新生成或绑定零件 · '+key)
            x,y=pts[m['a']];u,v=pts[m['b']]
            angle=(math.degrees(math.atan2(v-y,u-x)) if m['a']!=m['b'] else m['angle'])-num(spec.get('angle',0))
            a=math.radians(angle)
            p=spec.get('pivot',[0,0])
            require(type(p) is list and len(p)==2,'零件基准点需要两个坐标')
            px,py=map(num,p)
            xyz=[x-math.cos(a)*px+math.sin(a)*py,y-math.sin(a)*px-math.cos(a)*py,num(spec.get('z',m['z']))]
            rows.append(dict(key=key,part=spec['part'],revision=spec['revision'],xyz=xyz,rpy=[0,0,angle],color=colors[i%len(colors)]))
        return rows
    items=instances(data['frames'][index])
    paths,plan=prepare(items)
    plan.update(engine='assembly3.rt / planar jets',mechanism=data,total_dof=1,
            dof=[int(x['key']=='crank') for x in items],
            drive=dict(key='crank',field='rz',start=params['drive']['start'],end=params['drive']['end'],steps=checks))
    for frame in scan['frames']:
        _,p=prepare(instances(frame))
        plan['frames'].append(p['pose'])
    return items,paths,plan

def trace(folder,data):
    if data.get('spatial'):return space_trace(folder,data)
    with (folder/'trace.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['frame','s','deg','node','x mm','y mm','vx mm/s','vy mm/s','ax mm/s2','ay mm/s2','min angle deg','max residual mm','status','reversal'])
        for i,f in enumerate(data['frames']):
            for j,name in enumerate(data['labels']):
                writer.writerow([i,f['time'],f['theta'],name,*f['xy'][j],*(f['v'][j] if f['v'] else ['','']),
                    *(f['acc'][j] if f['acc'] else ['','']),f['angle'],f['error'],f['status'],int(j in f['reversals'])])

def process(db,cmd,args):
    if cmd in ('asm_linkage','asm_linkage_preview'):
        keys(args,'params actor')
        if cmd=='asm_linkage':return mechanism(args['params'])
        items,files,plan=linked(args['params'])
        return build(None,dict(instances=items),files,plan)
    if cmd=='asm_list':
        rows=db.execute('SELECT meta FROM versions WHERE seq IN (SELECT max(seq) FROM versions GROUP BY id) ORDER BY seq DESC')
        return dict(ok=True,projects=[json.loads(x[0]) for x in rows])
    if cmd in ('asm_preview','asm_solve'):
        keys(args,'instances actor')
        files,plan=prepare(args['instances'])
        if cmd=='asm_solve':return dict(ok=True,saved=False,plan=plan)
        return build(None,{},files,plan)
    key=ident(args['id'])
    if cmd in ('asm_inspect','asm_verify','asm_exports'):
        row=meta(db,key,args.get('revision'))
        require(row,'装配不存在')
        folder=ROOT/key/row['revision']
        if cmd=='asm_verify':
            with tempfile.TemporaryDirectory(dir=ROOT) as temp:
                for f in ('assembly.step','report.json'):shutil.copyfile(folder/f,Path(temp)/f)
                return dict(ok=True,**row,step=execute(Path(temp),'verify'))
        if cmd=='asm_exports':return dict(ok=True,**row,files={f:str(folder/f) for f in FILES})
        spec=read(folder/'spec.json')
        return dict(ok=True,**row,**({'params':spec['params']} if 'params' in spec else {}),
                    instances=spec['instances'],report=read(folder/'report.json'),
                    plan=read(folder/'plan.json'),history=history(db,key),saved=True)
    require(cmd in ('asm_commit','asm_restore','asm_linkage_commit'),'未知装配操作')
    restore=cmd=='asm_restore'
    keys(args,'id base note actor '+('revision' if restore else 'name params' if cmd=='asm_linkage_commit' else 'name instances'))
    db.execute('BEGIN IMMEDIATE')
    previous=meta(db,key)
    version=previous['revision'] if previous else None
    if args.get('base')!=version:return dict(ok=False,code='REVISION_CONFLICT',latest=version,message='装配版本更新，请重新打开后提交')
    name=text(args.get('name',previous['name'] if previous else key)) or key
    params=None
    if restore:
        require(args.get('revision'),'请选择要恢复的版本')
        prior=ROOT/key/meta(db,key,args['revision'])['revision']
        old=read(prior/'spec.json')
        instances=old['instances'];name=old['name'];params=old.get('params')
    elif cmd=='asm_linkage_commit':
        require(not previous or previous.get('linkage'),'请为机构使用新的项目编号，或打开已有闭环项目')
        params=args['params']
        require(isinstance(params,dict),'请提供机构参数')
        if previous:require(previous.get('spatial',False)==params.get('spatial',False),'平面与空间机构请分别保存')
    else:
        require(not previous or not previous.get('linkage'),'请在闭环机构工作台修改，或另存为新装配以保存当前静态姿态')
        instances=args['instances']
    if params is not None:instances,files,plan=linked(params)
    else:files,plan=prepare(instances)
    if restore:
        originals=read(prior/'plan.json')['bom']
        require([digest(f) for f in files]==[r['sha256'] for r in originals],'引用零件已被修改，恢复中止')
    n=int(version[1:])+1 if version else 1
    while (ROOT/key/f'A{n:04}').exists():n+=1
    note=text(args.get('note',''),240) or ('恢复至 '+args['revision'] if restore else '更新装配' if previous else '新建装配')
    row=dict(id=key,name=name,base=version,revision=f'A{n:04}',source=args.get('revision'),count=len(plan['order']),
             actor=text(args.get('actor','local')),note=note,time=datetime.now().astimezone().isoformat(timespec='seconds'))
    extra=dict(linkage=True,params=params) if params is not None else {}
    if params and params.get('spatial'):extra['spatial']=True
    res=build(db,dict(**row,instances=instances,**extra),files,plan)
    res['history']=history(db,key)
    return res

def build(db,item,files,plan):
    writing=db is not None
    require(sum(len(f['pairs']) for f in [plan['pose']]+plan['frames'])<=1800,
            '候选相交对超过 1800 组，请减少阵列或运动采样后复检')
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        folder=Path(temp)/'work';folder.mkdir()
        for i,f in enumerate(files):
            staged=folder/f'input-{i}.step'
            shutil.copyfile(f,staged)
            plan['bom'][i]['sha256']=digest(staged)
        save(folder/'plan.json',plan)
        if writing:save(folder/'spec.json',item)
        report=execute(folder,'save' if writing else 'preview')
        if writing:
            sheets(folder,plan,report)
            with zipfile.ZipFile(folder/'project.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
                for f in FILES[:-1]:z.write(folder/f,f)
                if 'mechanism' in plan:
                    trace(folder,plan['mechanism'])
                    z.write(folder/'trace.csv','trace.csv')
                for i,r in enumerate(plan['bom']):
                    part=folder/f'input-{i}.step'
                    z.write(part,"components/"+r['part']+"-"+r['revision']+'.step')
                    part.unlink()
            row={k:v for k,v in item.items() if k not in ('instances','params')}
            row['status']=report['status']
            path=ROOT/item['id'];path.mkdir(exist_ok=True)
            folder.rename(path/item['revision'])
            db.execute('INSERT INTO versions(id,rev,meta) VALUES(?,?,?)',(item['id'],item['revision'],json.dumps(row,ensure_ascii=False)))
            db.commit()
    return dict(ok=True,saved=writing,**item,plan=plan,report=report)

def dispatch(command,args):
    try:
        if command=='asm_describe':return SCHEMA
        require(isinstance(args,dict),'参数须为对象')
        with closing(database()) as db:return process(db,command,args)
    except (ValueError,KeyError,TypeError,IndexError) as e:
        return dict(ok=False,code='INVALID_INPUT',message=('缺少字段 ' if isinstance(e,KeyError) else '')+str(e)[:350])
    except Exception as e:
        return dict(ok=False,code='ASSEMBLY_FAILED',message=str(e)[:350])

if __name__=='__main__':
    try:worker(sys.argv[1])
    except Exception as e:
        save('error.json',dict(message=str(e)[:350] or 'OCCT 计算失败'))
        sys.exit(1)

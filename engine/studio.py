"""Versioned CAD feature trees. OCCT executes in an isolated worker directory."""
import hashlib, json, math, os, re, shutil, sqlite3, subprocess, sys, tempfile, zipfile
import sketch
import surface
from contextlib import closing
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('WAO_DATA', APP/'projects')).resolve()/'studio'
FILES = ['part.step','part.stl','spec.json','plan.json','report.json','project.zip']
MAX_STEP_BYTES = 12*1024*1024
SILENT = getattr(subprocess,'CREATE_NO_WINDOW',0)
EXAMPLE = [
    dict(op='add', shape='box', w=90,d=60,h=10),
    dict(op='fillet',radius=4,edges='vertical'),
    dict(op='cut', shape='cylinder',diameter=8,x=-30,h=10,
         pattern=dict(type='linear',dx=30,dy=0,count=3)),
]
SCHEMA = dict(ok=True, unit='mm', example=EXAMPLE,
  project='id [a-z][a-z0-9_-]{0,23}, except Windows reserved names. name and actor <=64, note <=240.',
  commit='Send the full features array, id, and base=current revision for edits. Optional name. Preview never writes a revision.',
  rules='1-32 features, 64 expanded operations, 1024 expanded vertices. Start with add. Every operation must change the volume and produce one valid solid.',
  dimensions='Sizes from 0.01 to 5000. Coordinates from -5000 to 5000. Optional x,y,z default 0. Height h in local +Z. Optional rotation:[rx,ry,rz] in degrees rotates around feature origin about world X then Y then Z, before patterns. Applies to box, cylinder, polygon, revolve and sketch.',
  sketch=sketch.DESCRIPTION,
  nurbs=surface.SCHEMA,
  operations={'add | cut':'op, shape, x?, y?, z?, pattern?, name? and these shape-specific fields',
      'box':'w, d, h. XY centered at x,y. Base at z.',
      'cylinder':'diameter, h. Axis Z through x,y. Base at z.',
      'nurbs':'Rational B-spline base feature. See nurbs section and studio_surface.',
      'sketch':'sketch, mode=extrude or revolve, h for extrude. See sketch section. Optional rotation applies to all local sketch coordinates.',
      'fabrication':'Only as first feature: {op:"add",shape:"fabrication",kind:"sheet"|"weldment"|"surface"|"fastener",params:{...},name?}. Query fab_describe or use fab_plan to generate.',
      'step':'Only as first feature: {op:"add",shape:"step",asset:"64 lowercase hex SHA-256",name?}. Import a single-solid STEP through the workbench first. No paths, scale or pattern. Original modeling history is not imported.',
      'polygon':'points: 3-512 [x,y] pairs relative to x,y, implicitly closed. h.',
      'revolve':'points: 3-512 [radius,z] pairs relative to x,y,z. Full rotation around Z.',
      'fillet':'op=fillet, radius, edges=vertical|top|bottom|all, name?'},
  pattern='type=linear, dx, dy OR type=polar, cx, cy. Count field count (2-32) includes original. Polar rotates CCW over 360° about (cx,cy).',
  files=FILES, imported_file='source.step (preserved for imported models, max 12 MiB)')

def require(test, msg):
    if not test: raise ValueError(msg)

def dump(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))

def save(name,value):
    Path(name).write_text(dump(value),encoding='utf8')

def read(name):
    return json.loads(Path(name).read_bytes())

def label(s,limit=64):
    require(isinstance(s,str) and len(s)<=limit and all(ord(c)>=32 for c in s),f'文本限 {limit} 字且不能有控制字符')
    return s.strip()

def validate_keys(obj,keys):
    require(isinstance(obj,dict),'需要 JSON 对象')
    unknown=set(obj)-set(keys.split())
    require(not unknown,'不支持字段 '+', '.join(sorted(unknown))[:100])

def num(v):
    require(type(v) in (int,float) and -5000<=v<=5000,'数值应在 ±5000 范围')
    return v

def asset_id(value):
    require(isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value),'STEP 资产标识无效')
    return value

def source_bytes(path, digest):
    require(path.is_file() and path.resolve()==path.absolute(),'STEP 资产不存在或不是本机普通文件，请重新导入')
    require(0<path.stat().st_size<=MAX_STEP_BYTES,'STEP 文件不能为空且不能超过 12 MiB')
    with path.open('rb') as f:
        raw=f.read(MAX_STEP_BYTES+1)
    require(0<len(raw)<=MAX_STEP_BYTES and hashlib.sha256(raw).hexdigest()==asset_id(digest),'STEP 资产校验失败')
    return raw

def stage_source(folder,digest,key,prior):
    # Edits and restores stay reproducible even without the shared import cache.
    digest=asset_id(digest)
    if prior and prior['features'][0].get('asset')==digest:
        original=ROOT/key/prior['revision']/'source.step'
    else:
        original=ROOT.parent/'imports'/(digest+'.step')
    (folder/'source.step').write_bytes(source_bytes(original,digest))

def feature_line(f):
    require(isinstance(f,dict),'特征需要 JSON 对象')
    label(f.get('name',''))
    op=f['op']
    if f.get('shape')=='step':
        validate_keys(f,'name op shape asset')
        require(op=='add','STEP 基体只能使用 add')
        return [op,'step',asset_id(f['asset'])]
    if op=='fillet':
        validate_keys(f,'op radius edges name')
        require(f['edges'] in ('top','bottom','vertical','all'),'无效圆角边类型')
        return [op,num(f['radius']),f['edges']]
    shape=f['shape']
    require(op in ('add','cut') and shape in ('box','cylinder','polygon','revolve'),'无效形状或布尔操作')
    sizes={'box':'h w d','cylinder':'h diameter','polygon':'h points','revolve':'points'}[shape]
    validate_keys(f,'op shape x y z pattern name '+sizes)
    row=[op,shape,*[num(f.get(k,0)) for k in 'xyz']]
    for key in sizes.split():
        if key!='points':
            row.append(num(f[key]))
            continue
        points=f['points']
        require(isinstance(points,list) and 3<=len(points)<=512,'草图需 3–512 个顶点')
        row.append(len(points))
        for p in points:
            require(isinstance(p,list) and len(p)==2,'每个顶点需一对坐标')
            row.extend(map(num,p))
    if 'pattern' not in f:
        return [*row,'one']
    pattern=f['pattern']
    require(isinstance(pattern,dict) and pattern.get('type') in ('linear','polar'),'无效阵列')
    keys='dx dy' if pattern['type']=='linear' else 'cx cy'
    validate_keys(pattern,'type count '+keys)
    require(type(pattern['count']) is int,'阵列数量应为整数')
    return [*row,pattern['type'],pattern['count'],*[num(pattern.get(k,0)) for k in keys.split()]]

def rotate_pose(f):
    a=f.get('rotation',[0,0,0])
    require(isinstance(a,list) and len(a)==3 and all(type(t) in (int,float) and abs(t)<=360 for t in a),
            '工作平面需要三个角度，范围 ±360°')
    return a

def place(operation,f):
    angles=rotate_pose(f)
    if not any(angles):return
    # Undo the pattern orientation before applying local work plane rotations.
    # Restore it afterwards so rotated bore axes follow a circular pattern.
    x,y,z=[num(f.get(k,0)) for k in 'xyz']
    i=operation['instance']-1
    p=f.get('pattern',{})
    heading=0
    if p.get('type')=='linear':
        x+=i*p.get('dx',0)
        y+=i*p.get('dy',0)
    if p.get('type')=='polar':
        heading=360*i/p['count']
        c,s=math.cos(math.radians(heading)),math.sin(math.radians(heading))
        a,b=p.get('cx',0),p.get('cy',0)
        x,y=a+(x-a)*c-(y-b)*s,b+(x-a)*s+(y-b)*c
    operation['frame']=dict(origin=[x,y,z],angles=angles,pattern_angle=heading)

def planner(features):
    require(isinstance(features,list) and 1<=len(features)<=32,'请提供 1–32 个特征')
    lines=[];diagnostics=[]
    fabrication=None
    for i,f in enumerate(features,1):
        try:
            require(isinstance(f,dict),'特征需要 JSON 对象')
            if f.get('shape')=='nurbs':
                validate_keys(f,'op shape name surface')
                label(f.get('name',''))
                require(i==1 and f.get('op')=='add','自由曲面必须是第一项')
                lines.append(surface.line(f['surface']))
                continue
            if f.get('shape')=='fabrication':
                require(i==1 and f.get('op')=='add','制造基体必须是第一项')
                from manufacture3 import plan as fab_plan
                fabrication=fab_plan(f)
                lines.append('add fabrication')
                continue
            if f.get('shape') in ('sketch','box','cylinder','polygon','revolve'):
                rotate_pose(f)
                f=dict(f)
                f.pop('rotation',None)
                if f['shape']=='sketch':
                    require(set(f)<={'op','shape','name','x','y','z','h','mode','sketch','pattern'},'草图特征字段无效')
                    f,solution=sketch.resolve(f)
                    diagnostics.append(dict(index=i,**solution))
            lines.append(' '.join(map(str,feature_line(f))))
        except (ValueError,KeyError) as exc: raise ValueError(f'特征 {i}：{exc}') from exc
    operations=compile_lines(lines)
    if fabrication is not None: operations[0]=fabrication
    for operation in operations:
        if operation.get('shape') in ('polygon','cylinder','revolve'):
            place(operation,features[operation['index']-1])
    require(sum(len(op.get('points',())) for op in operations)<=1024,'展开草图超过 1024 个顶点')
    return dict(engine='rattle-native' if use_native() else 'rustc-compat',operations=operations,sketches=diagnostics)

def use_native():
    return sys.platform=='linux' and (APP/'studio-native').is_file()

def compile_lines(lines):
    exe=APP/('studio.exe' if os.name=='nt' else 'studio')
    if sys.platform=='linux' and (APP/'studio-native').is_file(): exe=APP/'studio-native'
    res=subprocess.run([str(exe)],input='\n'.join(lines).encode(),capture_output=True,timeout=8,creationflags=SILENT)
    require(not res.returncode,res.stderr.decode('utf8','replace')[:260].strip() or '特征规划失败')
    return json.loads(res.stdout)

def imported(k,digest):
    from OCP.TopoDS import TopoDS_Iterator
    from OCP.TopAbs import TopAbs_COMPSOLID, TopAbs_COMPOUND
    source_bytes(Path('source.step'),digest)
    try:
        shape=k.read('source.step')
        # Keep an optional singleton compound wrapper, reject stray wires,
        # shells and assembly siblings instead of silently dropping geometry.
        while shape.ShapeType() in (TopAbs_COMPOUND,TopAbs_COMPSOLID):
            it=TopoDS_Iterator(shape)
            require(it.More(),'空集合')
            shape=it.Value()
            it.Next()
            require(not it.More(),'复合实体')
        require(shape.ShapeType()==k.TopAbs_SOLID,'非实体')
        k.inspect(shape)
    except Exception as error:
        raise ValueError('仅支持包含一个有效封闭实体的 STEP 文件，请先拆分装配体或检查文件') from error
    return shape

def primitive(k,p):
    if p['shape']=='nurbs':
        return surface.build(k,p)
    if p['shape']=='fabrication':
        from manufacture3 import build as fabricate
        return fabricate(k,p)
    if p['shape']=='step':
        return imported(k,p['asset'])
    if 'frame' in p:
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
        from OCP.gp import gp_Trsf
        base=dict(p)
        frame=base.pop('frame')
        body=primitive(k,base)
        origin=k.gp_Pnt(*frame['origin'])
        a,b,c=frame['angles']
        q=frame['pattern_angle']
        total=gp_Trsf()
        for axis,degrees in [((0,0,1),-q),((1,0,0),a),((0,1,0),b),((0,0,1),c+q)]:
            if not degrees:continue
            rotation=gp_Trsf()
            rotation.SetRotation(k.gp_Ax1(origin,k.gp_Dir(*axis)),math.radians(degrees))
            total.PreMultiply(rotation)
        return BRepBuilderAPI_Transform(body,total,True).Shape()
    x,y,z=p.get('x',0),p.get('y',0),p['z']
    if p['shape']=='cylinder':
        return k.cylinder(p['diameter'],z,p['h'],x,y)
    revolved=p['shape']=='revolve'
    polygon=k.BRepBuilderAPI_MakePolygon()
    for a,b in p['points']:
        polygon.Add(k.gp_Pnt(x+a,y,z+b) if revolved else k.gp_Pnt(a,b,z))
    polygon.Close()
    face=k.BRepBuilderAPI_MakeFace(polygon.Wire(),True).Face()
    if revolved:
        return k.BRepPrimAPI_MakeRevol(face,k.gp_Ax1(k.gp_Pnt(x,y,z),k.gp_Dir(0,0,1))).Shape()
    return k.BRepPrimAPI_MakePrism(face,k.gp_Vec(0,0,p['h'])).Shape()

def fillet(k,body,step,box):
    from OCP.GeomAbs import GeomAbs_Line
    builder=k.BRepFilletAPI_MakeFillet(body)
    mode=step['edges']
    edges=[]
    for item in k.elements(body,k.TopAbs_EDGE):
        edge=k.TopoDS.Edge(item)
        if k.BRep_Tool.Degenerated_s(edge) or any(edge.IsSame(e) for e in edges): continue
        curve=k.BRepAdaptor_Curve(edge)
        if mode=='vertical' and not (curve.GetType()==GeomAbs_Line and abs(curve.Line().Direction().Z())>1-1e-9): continue
        if mode in ('top','bottom'):
            bounds=k.Bnd_Box()
            k.BRepBndLib.AddOptimal_s(edge,bounds,False,False)
            plane=box[5 if mode=='top' else 2]
            if max(abs(z-plane) for z in k.limits(bounds)[2::3])>1e-5:continue
        edges.append(edge)
        builder.Add(step['radius'],edge)
    require(edges,'未找到可用圆角边')
    builder.Build()
    require(builder.IsDone(),'圆角失败，请检查半径和相邻特征')
    return builder.Shape()

def build(k,plan):
    body=None
    trace=[]
    for p in plan['operations']:
        try:
            if p['op']=='fillet':
                body=fillet(k,body,p,stats['bbox'])
            else:
                shape=primitive(k,p)
                op=k.BRepAlgoAPI_Cut if p['op']=='cut' else k.BRepAlgoAPI_Fuse
                body=shape if body is None else k.boolean(op,body,shape)
            stats=k.inspect(body)
            vol=stats['volume_mm3']
            delta=vol-(trace[-1]['volume_mm3'] if trace else 0)
            if p['op']=='cut':require(delta<0,'切除未改变实体，请检查位置或深度')
            if p['op']=='add':require(delta>0,'添加未改变实体，请检查是否完全重叠')
            require(abs(delta)>1e-9,'体积变化过小，可能为重复操作')
            trace.append(dict(index=p['index'],instance=p.get('instance',1),volume_mm3=vol,delta_mm3=delta))
        except Exception as exc:
            reason=str(exc).replace('Expected one solid per part','操作必须形成单个相连实体')
            raise ValueError(f"特征 {p['index']} · 实例 {p.get('instance',1)}：{reason or '几何运算失败'}") from exc
    report=dict(**stats,trace=trace,engine=plan['engine'],unit='mm',sketches=plan.get('sketches',[]))
    if plan['operations'][0]['shape']=='nurbs':
        report['surface']=plan['operations'][0]['analysis']
    if plan['operations'][0]['shape']=='step':
        report['source_sha256']=plan['operations'][0]['asset']
    return body,report

def check_step(k,expected):
    stat=k.inspect(k.read('part.step'))
    for field in ('volume_mm3','area_mm2'):
        require(math.isclose(stat[field],expected[field],rel_tol=5e-6,abs_tol=1e-5),f'STEP 回读 {field} 不一致')
    require(math.dist(stat['bbox'],expected['bbox'])<1e-4,'STEP 回读包围盒不一致')
    stat['volume_error_mm3']=abs(stat['volume_mm3']-expected['volume_mm3'])
    return stat

def worker(mode):
    import kernel as k
    from OCP.StlAPI import StlAPI_Writer
    if mode=='verify':
        expected=read('report.json')
        actual=check_step(k,expected)
        if 'source_sha256' in expected:
            original=imported(k,expected['source_sha256'])
            require(math.isclose(k.volume(original),expected['trace'][0]['volume_mm3'],rel_tol=5e-6,abs_tol=1e-5),
                    '原始实体体积与建模记录不符')
            actual['source_sha256']=expected['source_sha256']
        save('verify.json',actual)
        return
    body,report=build(k,read('plan.json'))
    k.export(body,'part.step')
    report['step']=check_step(k,report)
    if mode!='stats':
        save('mesh.json',dict(flange=k.mesh(body)))
    if mode=='save':
        stl=StlAPI_Writer()
        stl.ASCIIMode=False
        require(stl.Write(body,'part.stl'),'STL 导出失败')
    save('report.json',report)

def execute(folder,mode):
    proc=subprocess.run([sys.executable,'-B','-X','utf8',str(APP/'studio.py'),mode],cwd=folder,stdin=subprocess.DEVNULL,
                        capture_output=True,timeout=90,creationflags=SILENT)
    if proc.returncode:
        if (folder/'error.json').is_file(): raise ValueError(read(folder/'error.json')['message'])
        raise RuntimeError('OCCT 几何操作失败，请检查特征尺寸或相交情况')
    return read(folder/('verify.json' if mode=='verify' else 'report.json'))

def database():
    ROOT.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(ROOT/'history.sqlite',timeout=60,isolation_level=None)
    db.execute('CREATE TABLE IF NOT EXISTS versions(seq INTEGER PRIMARY KEY,id TEXT,rev TEXT,meta TEXT,UNIQUE(id,rev))')
    return db

def meta(db,project,rev=None):
    if rev is None:
        row=db.execute('SELECT meta FROM versions WHERE id=? ORDER BY seq DESC LIMIT 1',(project,)).fetchone()
    else:
        require(isinstance(rev,str) and re.fullmatch('P[0-9]{4,}',rev),'版本号无效')
        row=db.execute('SELECT meta FROM versions WHERE id=? AND rev=?',(project,rev)).fetchone()
        require(row,'找不到版本')
    return json.loads(row[0]) if row else None

def listing(record):
    fields={k:record[k] for k in ('id','name','revision','time','note','actor','base','source')}
    return dict(fields,root_shape=record['features'][0].get('shape'))

def history(db,key):
    return [listing(json.loads(v)) for v, in db.execute('SELECT meta FROM versions WHERE id=? ORDER BY seq DESC',(key,))]

def process(db,cmd,args):
    if cmd=='studio_list':
        rows=db.execute('SELECT meta FROM versions WHERE seq IN (SELECT max(seq) FROM versions GROUP BY id) ORDER BY seq DESC')
        return dict(ok=True,projects=[listing(json.loads(v)) for v, in rows])
    key=args['id']
    require(isinstance(key,str) and re.fullmatch('[a-z][a-z0-9_-]{0,23}',key)
            and not re.fullmatch('con|prn|aux|nul|com[0-9]|lpt[0-9]',key),'无效 ID，请使用小写字母开头的 1–24 位英文小写字母、数字、_ 或 -，避开系统保留名')
    if cmd in ('studio_verify','studio_exports','studio_inspect'):
        item=meta(db,key,args.get('revision'))
        require(item,'找不到项目')
        rev=item['revision']
        folder=ROOT/key/rev
        digest=item['features'][0].get('asset')
        if cmd=='studio_exports':
            files=FILES+(['source.step'] if digest else [])
            return dict(ok=True,id=key,revision=rev,files={f:str(folder/f) for f in files})
        if cmd=='studio_verify':
            with tempfile.TemporaryDirectory(dir=ROOT) as path:
                for f in ('part.step','report.json'):shutil.copyfile(folder/f,Path(path)/f)
                if digest:
                    require(read(Path(path)/'report.json').get('source_sha256')==digest,'原始 STEP 标识与版本记录不符')
                    stage_source(Path(path),digest,key,item)
                return dict(ok=True,id=key,revision=rev,step=execute(Path(path),'verify'))
        return dict(ok=True,**item,report=read(folder/'report.json'),saved=True,history=history(db,key))
    require(cmd in ('studio_commit','studio_restore','studio_preview'),'未知零件命令')
    restore=cmd=='studio_restore'
    writing=cmd!='studio_preview'
    validate_keys(args,'id base note actor '+('revision' if restore else 'name features '+('' if writing else 'mesh')))
    if writing: db.execute('BEGIN IMMEDIATE')
    latest=meta(db,key)
    version=latest['revision'] if latest else None
    if (writing or args.get('base') is not None) and args.get('base')!=version:
        return dict(ok=False,code='REVISION_CONFLICT',latest=version,message='版本已更新，请重新加载当前零件后再提交。')
    if restore:require(args.get('revision'),'请选择恢复版本')
    source=meta(db,key,args['revision']) if restore else args
    name=label(source.get('name',latest['name'] if latest else key)) or key
    features=source['features']
    plan=planner(features)
    stamp=datetime.now().astimezone().isoformat(timespec='seconds')
    revision=None
    if writing:
        index=int(version[1:])+1 if version else 1
        (ROOT/key).mkdir(exist_ok=True)
        while (ROOT/key/f'P{index:04}').exists(): index+=1
        revision=f'P{index:04}'
    note=label(args.get('note',''),240) or ('恢复至 '+args['revision'] if restore else '重建零件' if latest else '新建零件')
    item=dict(id=key,name=name,revision=revision,time=stamp,base=version,note=note,
              source=args.get('revision'),actor=label(args.get('actor','local')),features=features)
    extra={}
    with tempfile.TemporaryDirectory(dir=ROOT) as path:
        folder=Path(path)/'build'
        folder.mkdir()
        digest=plan['operations'][0].get('asset')
        if digest:stage_source(folder,digest,key,source if restore else latest)
        save(folder/'plan.json',plan)
        save(folder/'spec.json',item)
        include_mesh=args.get('mesh',False)
        require(type(include_mesh) is bool,'mesh 应为布尔值')
        report=execute(folder,'save' if writing else 'mesh' if include_mesh else 'stats')
        if writing:
            with zipfile.ZipFile(folder/'project.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
                for f in FILES[:-1]:archive.write(folder/f,f)
                if digest:archive.write(folder/'source.step','source.step')
            folder.rename(ROOT/key/revision)
            db.execute('INSERT INTO versions(id,rev,meta) VALUES (?,?,?)',(key,revision,dump(item)))
            db.commit()
        elif include_mesh:extra['mesh']=read(folder/'mesh.json')
    return dict(ok=True,**item,report=report,saved=writing,history=history(db,key),**extra)

def dispatch(command,args):
    try:
        if command=='studio_describe': return SCHEMA
        require(isinstance(args,dict),'需要参数对象')
        if command=='studio_surface':
            op=compile_lines([surface.line(args['surface'],args)])[0]
            return dict(ok=True,surface=op['surface'],analysis=op['analysis'])
        if command=='studio_solve':
            validate_keys(args,'actor sketch')
            return sketch.solve(args['sketch'])
        with closing(database()) as db:
            return process(db,command,args)
    except (ValueError,TypeError,KeyError) as exc:
        return dict(ok=False,code='INVALID_INPUT',message=('缺少字段 ' if isinstance(exc,KeyError) else '')+str(exc)[:450])
    except Exception as exc:
        return dict(ok=False,code='EXECUTION_FAILED',message=str(exc)[:450])

if __name__=='__main__':
    try:
        worker(sys.argv[1])
    except Exception as exc:
        save('error.json',dict(message=str(exc)[:460]))
        sys.exit(1)


"""Fabrication parameter library and OCCT adapter. Shapes are created by the studio worker only."""
from pathlib import Path
import csv,io,json,math,os,subprocess,sys

HERE=Path(__file__).resolve().parent
NAMES=dict(sheet='折弯钣金',weldment='方管焊架',surface='多截面放样',fastener='公制紧固件')
# field descriptor = label, default value and range, or enumeration
FORM={
 'sheet':{
    'profile':['截面','U',['U','L','Z']],
    'state':['状态','folded',['folded','flat']],
    'width':['中部直段',100,10,2500],
    'length':['纵向长度',160,10,2500],
    'left':['左直段',32,1,1000],
    'right':['右直段',42,1,1000],
    'thickness':['板厚',2,.2,20],
    'radius':['内弯半径',3,.2,80],
    'angle':['折弯角',90,15,120,'°'],
    'k':['K 因子',.42,0,1,''],
    'hole':['四孔直径',8,0,100],
    'inset':['孔心边距',15,.1,1000]},
 'weldment':{
    'type':['骨架','cage',['frame','stand','cage']],
    'width':['外宽 X',750,40,5000],
    'depth':['外深 Y',450,40,5000],
    'height':['外高 Z',520,40,5000],
    'side':['方管边长',32,5,250],
    'wall':['方管壁厚',2,.3,20],
    'ribs':['顶面加强梁',2,0,12,'根'],
    'stock':['原料定尺',6000,100,15000],
    'kerf':['每刀锯缝',2.5,0,10]},
 'surface':{
    'mode':['过渡方式','smooth',['smooth','ruled']],
    'wall':['截面向内缩进',3,0,200],
    'profiles':['截面列表',[[120,86,0,0,0,0,'ellipse'],[88,70,44,6,0,5,'ellipse'],[74,52,84,22,0,25,'ellipse'],[82,61,124,32,0,35,'ellipse']],'sections']},
 'fastener':{
    'type':['紧固件','socket',['bolt','socket','nut','washer']],
    'size':['规格','M8',['M5','M6','M8','M10','M12','M16']],
    'length':['杆长',30,3,300]}
}
PROFILE=['width','depth','z','x','y','rotation_degrees','shape=ellipse|rectangle']
DESC=dict(ok=True,unit='mm',names=NAMES,forms=FORM,
  schema='Each field descriptor is [label, default, min, max, optional unit] or [label, default, choices]. Missing fields use defaults. For partial changes, merge your edits with the saved params first.',
  surface_profiles=PROFILE,
  rules='Surface uses 2 to 8 ordered sections with increasing z. wall=0 makes a solid, otherwise an inset loft is removed. Sheet lengths are straight tangents, not overall dimensions. Thread meshes are cosmetic only.',
  usage='Send kind and params to fab_plan. Use its features as the first studio feature for studio_preview or studio_commit. Never drop subsequent edits when modifying a saved part.')
def need(ok,msg):
    if not ok:raise ValueError(msg)

def plan(feature):
    need(isinstance(feature,dict) and set(feature)<=set('op shape kind params name'.split()),'工艺特征字段有误')
    need(feature.get('op')=='add' and feature.get('shape')=='fabrication','工艺件只能作为初始基体')
    kind=feature['kind']
    need(isinstance(kind,str) and kind in FORM,'不支持的工艺类型')
    fields=FORM[kind]
    raw=feature.get('params',{})
    need(isinstance(raw,dict) and set(raw)<=set(fields),'存在未定义的工艺参数')
    p={k:raw.get(k,fd[1]) for k,fd in fields.items()}
    args=[kind]
    def checked(x):
        need(type(x) in (int,float) and -1e6<=x<=1e6,'工艺参数需为有限数值')
        return x
    for k,fd in fields.items():
        v=p[k]
        if k=='profiles':
            need(isinstance(v,list) and 2<=len(v)<=8,'请提供 2–8 个放样截面')
            args.append(len(v))
            for row in v:
                need(isinstance(row,list) and len(row)==7 and row[6] in ('ellipse','rectangle'),'截面字段应为宽、深、Z、X、Y、转角、类型')
                args.extend(checked(a) for a in row[:6])
                args.append(int(row[6]=='rectangle'))
        elif isinstance(fd[2],list):
            need(v in fd[2],fd[0]+'不合法')
            args.append(fd[2].index(v))
        else:
            need(fd[2]<=checked(v)<=fd[3],f'{fd[0]}范围为 {fd[2]}–{fd[3]}')
            args.append(v)
    exe=HERE/('manufacture3.exe' if os.name=='nt' else 'manufacture3')
    proc=subprocess.run([str(exe)],input=(' '.join(map(str,args))+'\n').encode(),capture_output=True,
                        timeout=6,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    need(not proc.returncode,proc.stderr.decode('utf8','replace')[:200].strip() or '工艺参数规划失败')
    return dict(op='add',shape='fabrication',kind=kind,params=p,geometry=json.loads(proc.stdout),index=1,instance=1)

def sheet(k,p,g):
    from OCP.GC import GC_MakeArcOfCircle
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakeEdge
    L=p['length'];th=p['thickness'];flat=p['state']=='flat'
    if flat:
        shape=BRepPrimAPI_MakeBox(k.gp_Pnt(-g['flat_width']/2,-L/2,0),g['flat_width'],L,th).Shape()
    else:
        wire=BRepBuilderAPI_MakeWire()
        def pt(point):return k.gp_Pnt(point[0],-L/2,point[1])
        def line(a,b):wire.Add(BRepBuilderAPI_MakeEdge(pt(a),pt(b)).Edge())
        def arc(a,b,c):wire.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(pt(a),pt(b),pt(c)).Value()).Edge())
        left,right=g['sides']
        two=p['profile']!='L'
        a,b=left
        c,d=right
        if two:
            line(a[3],a[2]);arc(a[2],a[1],a[0])
        line(a[0],c[0])
        arc(c[0],c[1],c[2]);line(c[2],c[3]);line(c[3],d[3]);line(d[3],d[2]);arc(d[2],d[1],d[0])
        line(d[0],b[0])
        if two:
            arc(b[0],b[1],b[2]);line(b[2],b[3]);line(b[3],a[3])
        else:line(b[0],a[0])
        face=k.BRepBuilderAPI_MakeFace(wire.Wire(),True).Face()
        shape=k.BRepPrimAPI_MakePrism(face,k.gp_Vec(0,L,0)).Shape()
    for fx,fy,x,y in g['holes']:
        tool=k.cylinder(p['hole'],-1,th+2,fx-g['flat_width']/2 if flat else x,y)
        shape=k.boolean(k.BRepAlgoAPI_Cut,shape,tool)
    return shape

def weldment(k,p,g):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    a=p['side'];th=p['wall']
    def box(origin,dims):
        return BRepPrimAPI_MakeBox(k.gp_Pnt(*origin),*dims).Shape()
    body=None
    for x,y,z,axis,length in g['cuts']:
        i=int(axis);origin=[x,y,z]
        dims=[a]*3;dims[i]=length
        hole=[c+th for c in origin];hole[i]=origin[i]-1
        small=[a-2*th]*3;small[i]=length+2
        member=k.boolean(k.BRepAlgoAPI_Cut,box(origin,dims),box(hole,small))
        body=member if body is None else k.boolean(k.BRepAlgoAPI_Fuse,body,member)
    return body

def surface(k,p,g):
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakeEdge
    from OCP.gp import gp_Elips,gp_Ax2
    def loft(shrink):
        maker=BRepOffsetAPI_ThruSections(True,g['ruled'],1e-7)
        maker.CheckCompatibility(False)
        for a,b,z,x,y,twist,kind in g['sections']:
            a-=shrink;b-=shrink
            if kind==1:
                wire=k.BRepBuilderAPI_MakePolygon()
                c=math.cos(twist);s=math.sin(twist)
                for u,v in [(a,b),(-a,b),(-a,-b),(a,-b)]:
                    wire.Add(k.gp_Pnt(x+u*c-v*s,y+u*s+v*c,z))
                wire.Close()
            else:
                # Four matching quadrants, independent of the choice of major axis.
                turn=math.pi/2 if b>a else 0
                axis=gp_Ax2(k.gp_Pnt(x,y,z),k.gp_Dir(0,0,1),k.gp_Dir(math.cos(twist+turn),math.sin(twist+turn),0))
                ellipse=gp_Elips(axis,max(a,b),min(a,b))
                wire=BRepBuilderAPI_MakeWire()
                for i in range(4):
                    u=math.pi/4+i*math.pi/2-turn
                    wire.Add(BRepBuilderAPI_MakeEdge(ellipse,u,u+math.pi/2).Edge())
            maker.AddWire(wire.Wire())
        maker.Build()
        need(maker.IsDone(),'放样失败，请减小曲率或调整截面顺序')
        return maker.Shape()
    body=loft(0)
    if p['wall']>0:body=k.boolean(k.BRepAlgoAPI_Cut,body,loft(p['wall']))
    return body

def fastener(k,p,g):
    def hexagonal(flat,z,h):
        wire=k.BRepBuilderAPI_MakePolygon()
        rad=flat/math.sqrt(3)
        for i in range(6):
            ang=i*math.pi/3
            wire.Add(k.gp_Pnt(rad*math.cos(ang),rad*math.sin(ang),z))
        wire.Close()
        return k.BRepPrimAPI_MakePrism(k.BRepBuilderAPI_MakeFace(wire.Wire(),True).Face(),k.gp_Vec(0,0,h)).Shape()
    ty=p['type'];span=g['span'];h=g['head_height']
    head=(hexagonal if ty in ('bolt','nut') else k.cylinder)(span,0,h)
    if ty in ('nut','washer'):
        return k.boolean(k.BRepAlgoAPI_Cut,head,k.cylinder(g['bore'],-1,h+2))
    if ty=='socket':
        head=k.boolean(k.BRepAlgoAPI_Cut,head,hexagonal(g['socket'],h-g['depth'],g['depth']+1))
    shaft=k.cylinder(g['diameter'],-p['length'],p['length'])
    return k.boolean(k.BRepAlgoAPI_Fuse,head,shaft)

def build(k,operation):
    kind=operation['kind'];p=operation['params'];g=operation['geometry']
    result={'sheet':sheet,'weldment':weldment,'surface':surface,'fastener':fastener}[kind](k,p,g)
    if 'expected_mm3' in g:
        need(math.isclose(k.volume(result),g['expected_mm3'],rel_tol=1e-6,abs_tol=1e-5),'实体体积与解析值不符，检查尺寸是否导致自交')
    return result

def dxf(p,g):
    lines=[]
    def add(*args):lines.extend(str(round(a,7) if isinstance(a,float) else a) for a in args)
    def line(layer,x,y,X,Y):add(0,'LINE',8,layer,10,x,20,y,30,0,11,X,21,Y,31,0)
    add(0,'SECTION',2,'HEADER',9,'$ACADVER',1,'AC1015',9,'$INSUNITS',70,4,0,'ENDSEC')
    add(0,'SECTION',2,'TABLES',0,'TABLE',2,'LAYER',70,3)
    for layer,color in [('CUT',7),('BEND_UP',5),('BEND_DOWN',1)]:
        add(0,'LAYER',2,layer,70,0,62,color,6,'CONTINUOUS')
    add(0,'ENDTAB',0,'ENDSEC',0,'SECTION',2,'ENTITIES')
    w=g['flat_width'];h=p['length']
    line('CUT',0,0,w,0);line('CUT',w,0,w,h);line('CUT',w,h,0,h);line('CUT',0,h,0,0)
    for x,y,_,_ in g['holes']:add(0,'CIRCLE',8,'CUT',10,x,20,y,30,0,40,p['hole']/2)
    for i,x in enumerate(g['bend_centers']):
        line('BEND_DOWN' if p['profile']=='Z' and i==1 else 'BEND_UP',x,0,x,h)
    add(0,'ENDSEC',0,'EOF')
    return '\r\n'.join(lines)+'\r\n'

def number(value):
    return f'{value:.4f}'.rstrip('0').rstrip('.') or '0'
def documents(kind,p,g):
    # All rendered strings contain only validated numbers or enumerated identifiers.
    if kind=='sheet':
        rows=[['折线','方向','距左缘 mm','弯角 °','内半径 mm','弯曲余量 mm']]
        for i,x in enumerate(g['bend_centers']):
            rows.append([i+1,'向下' if p['profile']=='Z' and i==1 else '向上',number(x),p['angle'],p['radius'],number(g['allowance'])])
        w=g['flat_width'];h=p['length'];x0=0;y0=0
        attrs=f'viewBox="{-w*.05} {-h*.05} {w*1.1} {h*1.1}"'
        contours=[f'<rect width="{w}" height="{h}" fill="#e5edf9" vector-effect="non-scaling-stroke"/>']
        for x,y,_,_ in g['holes']:contours.append(f'<circle cx="{x}" cy="{y}" r="{p["hole"]/2}" fill="white" vector-effect="non-scaling-stroke"/>')
        for i,x in enumerate(g['bend_centers']):
            c='#c26717' if p['profile']=='Z' and i==1 else '#215ddc'
            contours.append(f'<path d="M{x} 0V{h}" stroke="{c}" stroke-dasharray="6 4" vector-effect="non-scaling-stroke"/>')
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{w*1.1}mm" height="{h*1.1}mm" {attrs} stroke="#304159" stroke-width="1.5">'+''.join(contours)+'</svg>'
        docs=dict(dxf=dxf(p,g),svg=svg)
    elif kind=='weldment':
        rows=[['件号','方向','方管截面 mm','净长 mm','原料编号','锯缝 mm']]
        for i,(_,_,_,axis,length) in enumerate(g['cuts']):
            rows.append([i+1,'XYZ'[int(axis)],f"{p['side']}×{p['side']}×{p['wall']}",number(length),g['bars'][i],p['kerf']])
        docs={}
    elif kind=='surface':
        rows=[['截面','宽 mm','深 mm','Z mm','X mm','Y mm','转角 °','类型','净面积 mm²']]
        for i,row in enumerate(p['profiles']):rows.append([i+1,*row,number(g['areas'][i])])
        docs={}
    else:
        ty=p['type']
        rows=[['类别','规格','厚度 / 头高 mm','外径或对边 mm','螺距 mm','杆长 mm']]
        rows.append([ty,p['size'],g['head_height'],g['span'],g['pitch'] if ty!='washer' else '—',p['length'] if ty in ('socket','bolt') else '—'])
        docs={}
    buf=io.StringIO(newline='')
    csv.writer(buf).writerows(rows)
    return dict(**docs,csv=buf.getvalue(),rows=rows)

def dispatch(cmd,args):
    try:
        if cmd=='fab_describe':return DESC
        need(cmd=='fab_plan' and isinstance(args,dict) and set(args)<=set(['kind','params','actor']),'参数或命令无效')
        op=plan(dict(shape='fabrication',op='add',kind=args['kind'],params=args.get('params',{})))
        p=op['params'];kind=op['kind'];g=op['geometry']
        feature=dict(shape='fabrication',op='add',kind=kind,name=NAMES[kind],params=p)
        return dict(ok=True,name=NAMES[kind],saved=False,features=[feature],geometry=g,documents=documents(kind,p,g),engine='rustc-compat')
    except (KeyError,TypeError,ValueError) as exc:return dict(ok=False,code='INVALID_INPUT',message=str(exc)[:240])
    except Exception as exc:return dict(ok=False,code='EXECUTION_FAILED',message=str(exc)[:240])


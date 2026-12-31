"""NURBS JSON/wire validation and OCCT bridge. Engineering math is in surface.rt."""
import itertools
import math

EXAMPLE=dict(degree=[2,2],knots=[[0,0,0,1,1,1],[0,0,0,1,1,1]],trim=[0,1,0,1],thickness=5,
    poles=[[[x,y,40 if x==y==0 else 0,1.5 if x==y==0 else 1] for y in (-40,0,40)] for x in (-60,0,60)])
SCHEMA=dict(example=EXAMPLE,
    patches='Optional patches:[up to five more complete surface definitions], join:G0|G1|G2. U=1 meets next U=0; shared V degree, knots and trim, matching homogeneous seam poles. Thickness common. Every patch is swept and fused by OCCT. Evaluate seams before projected clipping.',
    cuts='Optional outline:[[x,y],...] is an implicit closed polygon; holes:[{center:[x,y],diameter} or {points:[[x,y],...]}]. XY projection in mm, 3..64 vertices per loop and 12 holes. Closed loops must lie strictly inside the plate with no overlaps.',
    patch_actions='For studio_surface, refine:["split",u] splits the first patch while preserving shape. ["match",1] overwrites the first two control rows of each following patch to enforce homogeneous C1. ["v",t] refines all shared V bases.',
    domain='First feature only. {op:"add",shape:"nurbs",surface:example,name?}. Vary U across pole rows and V within a row. Sweep by [0,0,-thickness] mm, not a normal offset. Single-valued XY projection required.',
    limits='3..12 poles in U and V. Each pole is [x,y,z,weight] in +/-5000 mm with weight 0.05..20. Nonperiodic degrees 2..5, each < corresponding pole count. thickness 0.01..5000 mm.',
    knots='Two nondecreasing full normalized knot vectors. Length=n+degree+1, endpoint multiplicities degree+1 at 0 and 1, internal multiplicities below degree. Distinct knots separated by >=0.001. trim=[u0,u1,v0,v1] in [0,1].',
    analysis='studio_surface takes surface and optional probe:[u,v], refine:["u" or "v",t]. Returns surface and differential analysis. Insertion preserves geometry. Internal knots take right derivatives. Preflight only. Recheck via studio_preview and STEP readback.')

def check(ok,msg):
    if not ok:raise ValueError(msg)

def array(v,n):
    check(isinstance(v,list) and len(v)==n,f'需要含 {n} 项的数组')
    return v
def real(v):
    check(type(v) in (int,float) and -5000<=v<=5000,'曲面参数需为 ±5000 内有限数值')
    return v

def append_patch(row,s):
    check(isinstance(s,dict) and set(s)=={'degree','knots','poles','trim','thickness'},'需要 degree、knots、poles、trim 和 thickness 五项')
    p=array(s['degree'],2)
    check(all(type(v) is int and 2<=v<=5 for v in p),'次数应为 2–5 的整数')
    poles=s['poles']
    check(isinstance(poles,list) and 3<=len(poles)<=12 and isinstance(poles[0],list) and 3<=len(poles[0])<=12,'控制网每个方向需 3–12 个点')
    nu,nv=len(poles),len(poles[0])
    row.extend([nu,nv,*p])
    for n,d,vector in zip([nu,nv],p,array(s['knots'],2)):
        check(d<n,'每个方向的次数必须小于控制点数')
        row.extend(map(real,array(vector,n+d+1)))
    for group in poles:
        for pt in array(group,nv):
            row.extend(map(real,array(pt,4)))
    a,b,c,d=map(real,array(s['trim'],4))
    row.extend([a,b,c,d,real(s['thickness'])])
def line(s,extra=None):
    check(isinstance(s,dict),'缺少曲面定义')
    s=dict(s)
    patches=s.pop('patches',[])
    join=s.pop('join','G0')
    check(isinstance(patches,list) and len(patches)<=5 and join in ('G0','G1','G2'),'最多六片曲面，接缝要求为 G0、G1 或 G2')
    row=['add','nurbs',len(patches)+1,join]
    def polygon(points):
        check(isinstance(points,list) and 3<=len(points)<=64,'裁剪轮廓需 3 至 64 个 XY 顶点')
        row.extend(['polygon',len(points)])
        for pt in points:row.extend(map(real,array(pt,2)))
    if 'outline' in s:polygon(s.pop('outline'))
    else:row.append('none')
    holes=s.pop('holes',[])
    check(isinstance(holes,list) and len(holes)<=12,'孔洞不能超过 12 个')
    row.append(len(holes))
    for h in holes:
        check(isinstance(h,dict),'请提供孔洞形状')
        if set(h)=={'points'}:polygon(h['points'])
        else:
            check(set(h)=={'center','diameter'},'仅支持圆形和多边形孔洞')
            row.extend(['circle',*map(real,array(h['center'],2)),real(h['diameter'])])
    for patch in [s]+patches:append_patch(row,patch)
    a,b,c,d=s['trim']
    args=extra or {}
    check(set(args)<={'actor','surface','refine','probe'},'曲面分析只接受 surface、probe、refine')
    row.extend(map(real,array(args.get('probe',[(a+b)*.5,(c+d)*.5]),2)))
    if 'refine' in args:
        axis,t=array(args['refine'],2)
        check(axis in ('u','v','split','match'),'仅支持 u、v、split 或 match')
        row.extend((axis,real(t)))
    else:row.append('none')
    return ' '.join(map(str,row))

def patch(k,spec,a):
    from OCP.Geom import Geom_BSplineSurface
    from OCP.collections import Array2_gp_Pnt,Array2_double,Array1_double,Array1_int
    def pack(kind,data):
        result=kind(1,len(data))
        for index,value in enumerate(data,1):result.SetValue(index,value)
        return result
    def unique(vector):
        pairs=[(v,len(list(group))) for v,group in itertools.groupby(vector)]
        return pack(Array1_double,[v[0] for v in pairs]),pack(Array1_int,[v[1] for v in pairs])
    poles=spec['poles']
    ku,mu=unique(spec['knots'][0])
    kv,mv=unique(spec['knots'][1])
    nu,nv=len(poles),len(poles[0])
    xyz=Array2_gp_Pnt(1,nu,1,nv)
    w=Array2_double(1,nu,1,nv)
    for i,row in enumerate(poles,1):
        for j,(x,y,z,h) in enumerate(row,1):
            xyz.SetValue(i,j,k.gp_Pnt(x,y,z))
            w.SetValue(i,j,h)
    spline=Geom_BSplineSurface(xyz,w,ku,kv,mu,mv,*spec['degree'])
    distance=math.dist(spline.Value(*a['probe']).Coord(),a['point'])
    check(distance<1e-7,'曲面求值与 OCCT 不一致')
    a['occt_probe_error_mm']=distance
    face=k.BRepBuilderAPI_MakeFace(spline,*spec['trim'],1e-7).Face()
    return k.BRepPrimAPI_MakePrism(face,k.gp_Vec(0,0,-spec['thickness'])).Shape()

def build(k,op):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon
    spec=op['surface']
    a=op['analysis']
    body=patch(k,spec,a)
    volume=k.volume(body)
    for q,v in zip(spec.get('patches',[]),a['patches']):
        add=patch(k,q,v)
        volume+=k.volume(add)
        body=k.boolean(k.BRepAlgoAPI_Fuse,body,add)
        check(math.isclose(k.inspect(body)['volume_mm3'],volume,rel_tol=1e-5,abs_tol=1e-5),'相邻片交叠或拼合体积不一致')
    if not ('outline' in spec or spec.get('holes')):return body
    zlo,zhi=k.inspect(body)['bbox'][2::3]
    z=zlo-1
    dz=zhi-z+1
    def prism(points):
        wire=BRepBuilderAPI_MakePolygon()
        for x,y in points:wire.Add(k.gp_Pnt(x,y,z))
        wire.Close()
        face=k.BRepBuilderAPI_MakeFace(wire.Wire(),True).Face()
        return k.BRepPrimAPI_MakePrism(face,k.gp_Vec(0,0,dz)).Shape()
    def agrees(actual,tool):
        expected=k.volume(tool)*spec['thickness']/dz
        return math.isclose(expected,actual,abs_tol=1e-5,rel_tol=2e-5)
    if 'outline' in spec:
        tool=prism(spec['outline'])
        body=k.boolean(k.BRepAlgoAPI_Common,body,tool)
        volume=k.inspect(body)['volume_mm3']
        check(agrees(volume,tool),'外轮廓超出曲面投影或裁剪结果体积不符')
    else:volume=k.volume(body)
    for i,h in enumerate(spec.get('holes',[]),1):
        tool=prism(h['points']) if 'points' in h else k.cylinder(h['diameter'],z,dz,*h['center'])
        body=k.boolean(k.BRepAlgoAPI_Cut,body,tool)
        actual=k.inspect(body)['volume_mm3']
        check(agrees(volume-actual,tool),f'孔洞 {i} 与其他边界重叠或超出曲面')
        volume=actual
    return body


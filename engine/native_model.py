"""Rebuild a restricted cadmpeg design timeline as a single OCCT solid.
No source tessellation, feature-name special cases, expression execution or
proprietary CAD dependencies. Units: mm and radians. Run in a fresh project dir.
"""
import json, math, os, subprocess, sys, tempfile
from collections import defaultdict
from pathlib import Path
from native_equations import Parameters, number

LIMIT=64*1024*1024

def need(test,msg):
    if not test:raise ValueError(msg)

def scalar(v,params):
    return (params if isinstance(params,Parameters) else Parameters(params)).scalar(v)

def truth(v):
    if isinstance(v,dict) and v.get('kind')=='literal':v=v['value']
    need(type(v) is bool,'不支持依赖配置的抑制状态')
    return v

def v3(v):return tuple(number(v[a]) for a in 'xyz')
def v2(v):return tuple(number(v[a]) for a in 'uv')
def dot(a,b):return sum(i*j for i,j in zip(a,b))
def cross(a,b):return tuple(a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3))
def plus(o,v,f=1):return tuple(x+f*y for x,y in zip(o,v))
def close(p,q):return math.dist(p,q)<=1e-7
def unique(rows):
    d={r['id']:r for r in rows}
    need(len(d)==len(rows),'存在重复特征或参数编号')
    return d

def frame(sk,offset):
    plane=sk['plane']['resolved']
    o,x,y,z=[v3(plane[k]) for k in ('origin','x_axis','y_axis','z_axis')]
    need(all(abs(dot(a,a)-1)<1e-7 for a in (x,y,z)) and close(cross(x,y),z) and abs(dot(x,y))<1e-7,'草图解析坐标系非右手正交单位基')
    return plus(o,z,offset),x,y,z

def contours(entities):
    unused=[];loops=[]
    for obj in entities:
        if truth(obj.get('construction',False)):continue
        definition=obj['definition']
        need(definition['kind']=='free','不支持投影或外部关联的草图元素')
        item=definition['value']
        kind,v=item['kind'],item['value']
        if kind=='point':v2(v);continue
        if kind=='native_spline':
            edge=dict(kind=kind,p=v['poles'][0][:2],q=v['poles'][-1][:2],points=v['poles'],knots=v['knots'])
        elif kind=='ellipse':
            a,b=map(number,v['radii'])
            need(1e-5<b<=a<=10000,'椭圆半径无效')
            loops.append([dict(kind=kind,c=v2(v['center']),major=tuple(map(number,v['major'])),a=a,b=b)])
            continue
        elif kind=='line':
            edge=dict(kind=kind,id=obj.get('id'),p=v2(v['start']),q=v2(v['end']))
        elif kind in ('arc','circle'):
            c=v2(v['center']);r=number(v['radius'])
            need(1e-5<r<=10000,'无效圆弧半径')
            edge=dict(kind=kind,c=c,r=r)
            if kind=='circle':loops.append([edge]);continue
            a,b=number(v['start']),number(v['end'])
            need(abs(b-a)<=math.tau+1e-8,'不支持多圈圆弧')
            dt=(b-a)%math.tau
            need(1e-8<dt<math.tau-1e-8,'圆弧角度退化')
            def xy(t):return plus(c,(math.cos(t),math.sin(t)),r)
            edge.update(p=xy(a),q=xy(b),a=a,b=a+dt)
        else:raise ValueError(f'不支持的草图元素 {kind}')
        need(not close(edge['p'],edge['q']),'草图边退化')
        unused.append(edge)
    need(len(unused)<=512,'单个草图最多支持 512 条轮廓边')
    while unused:
        loop=[unused.pop()]
        origin=loop[0]['p'];end=loop[0]['q']
        while not close(end,origin):
            adjacent=[(i,a=='q') for i,e in enumerate(unused) for a in ('p','q') if close(e[a],end)]
            need(len(adjacent)==1,'草图不封闭或端点存在分支')
            i,reverse=adjacent[0]
            edge=unused.pop(i)
            if reverse:
                edge['p'],edge['q']=edge['q'],edge['p']
                edge['reverse']=True
            loop.append(edge);end=edge['q']
        loops.append(loop)
    need(1<=len(loops)<=24,'每次拉伸需 1–24 个封闭区域')
    return loops

def place(f,p):return plus(plus(f[0],f[1],p[0]),f[2],p[1])
def prism(k,loop,f,depth,axis=None,start=0):
    from OCP.gp import gp_Ax2,gp_Circ
    def pt(p):return k.gp_Pnt(*place(f,p))
    w=k.BRepBuilderAPI_MakeWire()
    for e in loop:
        if e['kind']=='native_spline':
            from OCP.Geom import Geom_BSplineCurve
            from OCP.collections import Array1_gp_Pnt as TColgp_Array1OfPnt,Array1_double as TColStd_Array1OfReal,Array1_int as TColStd_Array1OfInteger
            from collections import Counter
            knots=Counter(e['knots'])
            pts=TColgp_Array1OfPnt(1,len(e['points']))
            for i,p in enumerate(e['points'],1):pts.SetValue(i,pt(p[:2]))
            kv=TColStd_Array1OfReal(1,len(knots))
            mult=TColStd_Array1OfInteger(1,len(knots))
            for i,(u,n) in enumerate(knots.items(),1):
                kv.SetValue(i,u);mult.SetValue(i,n)
            curve=Geom_BSplineCurve(pts,kv,mult,3,False)
            edge=k.BRepBuilderAPI_MakeEdge(curve).Edge()
            if e.get('reverse'):edge.Reverse()
        elif e['kind']=='ellipse':
            from OCP.gp import gp_Elips
            vec=tuple(x*e['major'][0]+y*e['major'][1] for x,y in zip(f[1],f[2]))
            edge=k.BRepBuilderAPI_MakeEdge(gp_Elips(gp_Ax2(pt(e['c']),k.gp_Dir(*f[3]),k.gp_Dir(*vec)),e['a'],e['b'])).Edge()
        elif e['kind']=='line':
            edge=k.BRepBuilderAPI_MakeEdge(pt(e['p']),pt(e['q'])).Edge()
        else:
            circle=gp_Circ(gp_Ax2(pt(e['c']),k.gp_Dir(*f[3]),k.gp_Dir(*f[1])),e['r'])
            if e['kind']=='circle':edge=k.BRepBuilderAPI_MakeEdge(circle).Edge()
            else:
                edge=k.BRepBuilderAPI_MakeEdge(circle,e['a'],e['b']).Edge()
                if e.get('reverse'):edge.Reverse()
        w.Add(edge);need(w.IsDone(),'无法连接草图边')
    maker=k.BRepBuilderAPI_MakeFace(w.Wire(),True)
    need(maker.IsDone(),'无法生成平面区域')
    face=maker.Face()
    need(k.BRepCheck_Analyzer(face).IsValid(),'草图自交或轮廓无效')
    if axis:
        from OCP.gp import gp_Trsf
        if start:
            t=gp_Trsf()
            t.SetRotation(rot_axis(k,axis),start)
            face=transform(face,t)
        # Open CASCADE uses a positive angle and a directed axis.
        travel=axis if depth>0 else (axis[0],tuple(-x for x in axis[1]))
        if abs(abs(depth)-math.tau)<1e-9:
            shape=k.BRepPrimAPI_MakeRevol(face,rot_axis(k,travel)).Shape()
        else:
            shape=k.BRepPrimAPI_MakeRevol(face,rot_axis(k,travel),abs(depth)).Shape()
    else:
        vec=k.gp_Vec(*(x*depth for x in f[3]))
        shape=k.BRepPrimAPI_MakePrism(face,vec).Shape()
    k.inspect(shape)
    return shape

def regions(k,loops,fr,depth,axis=None,start=0):
    shapes=[prism(k,c,fr,depth,axis,start) for c in loops]
    vols=[k.volume(a) for a in shapes]
    inside=[[] for _ in shapes]
    for i,a in enumerate(shapes):
        for j in range(i):
            v=k.volume(k.boolean(k.BRepAlgoAPI_Common,a,shapes[j]))
            if v<1e-8:continue
            need(math.isclose(v,min(vols[i],vols[j]),abs_tol=1e-7,rel_tol=1e-8) and not math.isclose(vols[i],vols[j],abs_tol=1e-7),'同一草图的边界相交或重复')
            small,big=(i,j) if vols[i]<vols[j] else (j,i)
            inside[small].append(big)
    result=[]
    for i,a in enumerate(shapes):
        need(len(inside[i])<=1,'暂不支持三层嵌套的草图')
        if inside[i]:continue
        children=[j for j,v in enumerate(inside) if i in v]
        for j in children:a=k.boolean(k.BRepAlgoAPI_Cut,a,shapes[j])
        k.inspect(a);result.append((a,i,children))
    return result

def axis_recipe(loop,f,h,op,first,name):
    # Emit exact editable recipes for XY profiles supported by the part studio.
    if abs(f[3][2])<1-1e-9:return None
    z=min(f[0][2],f[0][2]+h*f[3][2])
    base=dict(name=name,op=op,z=z,h=abs(h))
    if any(e['kind'] in ('native_spline','ellipse') for e in loop):return None
    if loop[0]['kind']=='circle':
        e=loop[0];x,y,_=place(f,e['c'])
        return [dict(base,shape='cylinder',x=x,y=y,diameter=2*e['r'])]
    pts=[list(place(f,e['p'])[:2]) for e in loop]
    l,r=min(x for x,y in pts),max(x for x,y in pts)
    b,t=min(y for x,y in pts),max(y for x,y in pts)
    def aligned(e):
        p,q=place(f,e['p']),place(f,e['q'])
        return min(abs(p[0]-q[0]),abs(p[1]-q[1]))<1e-7
    lines=[e for e in loop if e['kind']=='line']
    arcs=[e for e in loop if e['kind']=='arc']
    if len(lines)==4 and all(aligned(e) for e in lines):
        box=dict(base,shape='box',w=r-l,d=t-b,x=(l+r)*.5,y=(b+t)*.5)
        if not arcs:return [box]
        radius=arcs[0]['r']
        if first and len(arcs)==4 and all(abs(e['b']-e['a']-math.pi*.5)<1e-7 and abs(radius-e['r'])<1e-7 for e in arcs):
            expected=[(x,y)for x in (l+radius,r-radius)for y in(b+radius,t-radius)]
            if all(any(close(center,place(f,e['c'])[:2]) for e in arcs)for center in expected):
                return [box,dict(name='竖边圆角',op='fillet',edges='vertical',radius=radius)]
    if not arcs:return [dict(base,shape='polygon',points=pts)]
    return None

def timeline(design):
    fs=unique(design['features'])
    need(0<len(fs)<=768 and len(design['sketch_entities'])<=20000,'设计特征总量超限')
    ordered=[];seen=set();disabled=set()
    for container in design['containers']:
        need(container['kind'] in ('ordered','unordered'),'不支持的特征容器')
        for member in container['value']['members']:
            need(member['kind']=='feature','不支持的嵌套特征容器')
            item=fs[member['value']]
            op=item['definition']['operation']
            key=item['id']
            need(key not in seen,'特征树顺序不完整')
            seen.add(key)
            if truth(item.get('suppressed',False)):
                disabled.add(key)
                continue
            if op['kind'] in ('sketch','datum'):continue
            need(container['kind']=='ordered','特征树顺序不完整')
            need(op['kind'] in ('extrude','revolve','fillet','chamfer','pattern'),'不支持的原生特征 '+str(op['kind']))
            need(not op['value'].get('native_options') and not op['value'].get('source_settings'),'不支持的原生附加选项')
            ordered.append(item)
    need(all(p['id'] in seen or p['definition']['operation']['kind'] in ('sketch','datum') for p in fs.values()),'存在未排序的实体特征')
    need(1<=len(ordered)<=96,'支持 1 至 96 个有效实体特征')
    return ordered,disabled

def named(selection):
    need(selection.get('at',{'kind':'input'})=={'kind':'input'} and selection['picks']['kind']=='named','需要可定位的输入态选择')
    result=selection['picks']['value']
    need(1<=len(result)<=64 and all(not t.get('context') and not t.get('domain') for t in result),'无效选择或跨组件引用')
    return result

def profile(d,sketches,by_sketch,disabled):
    picks=named(d['profile'])
    need(len(picks)==1 and picks[0]['target']['kind']=='sketch','需要引用一个完整草图')
    sk=sketches[picks[0]['target']['value']]
    need(sk.get('owner') not in disabled,'引用已抑制的草图')
    need(sk['solve']['status']=='current' and not sk.get('loops'),'草图未解算或依赖部分轮廓')
    return sk,contours(by_sketch[sk['id']])

def output(d,first):
    need(d['output']['body']=={'kind':'solid'},'仅支持实体输出')
    boolean=d['output']['boolean']
    if first:
        need(boolean['kind']=='new_body','第一个特征应生成实体')
        return 'add'
    need(boolean['kind']=='apply','暂不支持多实体模型')
    op={'join':'add','cut':'cut','intersect':'intersect'}.get(boolean['op']['kind'])
    need(op,'不支持的布尔操作')
    return op

def unit(v):
    u=v3(v)
    need(abs(dot(u,u)-1)<1e-7,'轴线方向不是单位向量')
    return u

def axis_of(construction):
    resolved=construction['resolved']
    return v3(resolved['origin']),unit(resolved['direction'])

def rot_axis(k,axis):
    return k.gp_Ax1(k.gp_Pnt(*axis[0]),k.gp_Dir(*axis[1]))

def transform(shape,tr):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    return BRepBuilderAPI_Transform(shape,tr,True).Shape()

def extent(span,params,kind,through=None):
    if span['kind']=='symmetric':
        need(span.get('measure') in ('per_side','total') and not span.get('limit'),'对称范围不明确')
        half=params.scalar(span['amount'],kind)/(2 if span['measure']=='total' else 1)
        return -half,half
    need(span['kind']=='between','不支持的特征范围')
    def limit(s,sign):
        if s['kind']=='at_origin':return 0.
        if s['kind']=='amount':return sign*params.scalar(s['value'],kind)
        if s['kind']=='through_all' and through:return sign*through(sign)
        raise ValueError('无法计算特征终止面 '+str(s['kind']))
    return limit(span['start'],-1),limit(span['end'],1)

def sweep_parameters(kind,d,op,sk,params,bbox):
    common={'profile','span','output','native_options','source_settings'}
    if kind=='revolve':
        need(set(d)<=common|{'axis'},'不支持的旋转附加选项')
        axis=axis_of(d['axis'])
        fr=frame(sk,0.)
        need(abs(dot(axis[1],fr[3]))<1e-8 and abs(dot(plus(axis[0],fr[0],-1),fr[3]))<1e-6,'旋转轴未落在草图平面内')
        start,end=extent(d['span'],params,'angle',lambda sign:math.tau)
        need(1e-7<abs(end-start)<=math.tau+1e-9,'旋转角越界')
        return fr,start,end-start,axis
    need(set(d)<=common|{'direction','origin'},'不支持的拉伸附加选项')
    direction=d['direction']
    need(direction['kind']=='profile_normal','仅支持草图法向拉伸')
    sign=-1 if truth(direction.get('reversed',False)) else 1
    origin=d['origin']
    need(origin['kind'] in ('profile_plane','offset'),'不支持的拉伸起点')
    offset=sign*params.scalar(origin['value']) if origin['kind']=='offset' else 0.
    fr=frame(sk,offset)
    def through(side):
        need(op=='cut' and bbox,'贯穿拉伸只适用于已有实体的切除')
        # Project the actual pre-feature bounding box on the travel vector.
        vec=[sign*side*v for v in fr[3]]
        far=sum(x*bbox[i+(3 if x>0 else 0)] for i,x in enumerate(vec))-dot(fr[0],vec)
        need(far>0,'贯穿方向没有实体')
        return far+1.
    start,end=extent(d['span'],params,'length',through)
    depth=sign*(end-start)
    offset+=sign*start
    need(.0001<=abs(depth)<=10000,'拉伸长度超限')
    return frame(sk,offset),offset,depth,None

def read_ir(design):
    """Retain the original iterator for explicit, non-through extrusions."""
    sketches=unique(design['sketches'])
    params=Parameters(unique(design['parameters']))
    by_sketch=defaultdict(list)
    for entity in design['sketch_entities']:by_sketch[entity['sketch']].append(entity)
    ordered,disabled=timeline(design)
    for i,item in enumerate(ordered):
        operation=item['definition']['operation']
        need(operation['kind']=='extrude','该迭代器仅输出拉伸特征')
        d=operation['value']
        op=output(d,i==0)
        sk,loops=profile(d,sketches,by_sketch,disabled)
        fr,z,h,_=sweep_parameters('extrude',d,op,sk,params,None)
        yield str(item.get('name',''))[:64],op,fr,z,h,loops

def turned_recipe(loop,fr,depth,axis,op,name):
    # Rattle studio supports full turns about its local Z axis.
    if abs(abs(depth)-math.tau)>1e-9 or any(e['kind']!='line' for e in loop):return None
    o,u=axis
    pts=[]
    for e in loop:
        delta=plus(place(fr,e['p']),o,-1)
        pts.append([math.hypot(*cross(delta,u)),dot(delta,u)])
    rot=[0,math.degrees(math.atan2(math.hypot(u[0],u[1]),u[2])),math.degrees(math.atan2(u[1],u[0]))]
    return [dict(shape='revolve',op=op,name=name,x=o[0],y=o[1],z=o[2],points=pts,rotation=rot)]

def combine(k,body,tool,op,volume):
    if body is None:need(op=='add','模型缺少首个实体');body=tool
    else:
        alg={'add':k.BRepAlgoAPI_Fuse,'cut':k.BRepAlgoAPI_Cut,'intersect':k.BRepAlgoAPI_Common}[op]
        body=k.boolean(alg,body,tool)
    stats=k.inspect(body)
    new=stats['volume_mm3']
    need((new-volume if op=='add' else volume-new)>1e-8,'特征未改变实体')
    return body,stats

def generated_edge(pick,history):
    """Resolve a straight extrusion edge from face generators, even after a depth change."""
    target=pick['target']
    need(target['kind']=='entity' and target['value']['kind']=='bounded','修饰边缺少生成面引用')
    faces=target['value']['value']['faces']
    need(len(faces)==2 and all(f['kind']=='generated' and f['value']['kind']=='face' for f in faces),'修饰边缺少相邻生成面')
    key=faces[0]['value']['feature']
    need(key in history and faces[1]['value']['feature']==key,'无法关联修饰边与原始特征')
    parent=history[key]
    need(parent['kind']=='extrude','仅支持从拉伸特征定位修饰边')
    fr=parent['frame']
    depth=parent['depth']
    lines=[]
    cap=None
    for face in faces:
        face=face['value']
        role=face['role']['kind']
        if role=='side':
            g=face['generator']
            need(g['kind']=='sketch_entity' and g['value'] in parent['lines'],'修饰边的拉伸母线不可解析')
            lines.append(parent['lines'][g['value']])
        elif role in ('start','end'):
            cap=0. if role=='start' else depth
        else:raise ValueError('不支持的生成面角色')
    if len(lines)==2:
        shared=[p for p in lines[0] if any(close(p,q) for q in lines[1])]
        need(len(shared)==1,'无法唯一确定拉伸竖边')
        p=place(fr,shared[0])
        q=plus(p,fr[3],depth)
        orthogonal=abs(dot(*(plus(a,b,-1) for a,b in lines)))<1e-7
    else:
        need(len(lines)==1 and cap is not None,'无法定位拉伸端面边')
        p,q=(plus(place(fr,v),fr[3],cap) for v in lines[0])
        orthogonal=True
    return key,p,q,orthogonal

def dress(k,kind,d,params,history,body):
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer
    from OCP.GeomAbs import GeomAbs_Line
    need(body is not None and not any(d['controls'].values()) and 1<=len(d['sets'])<=32,'不支持修饰的附加控制项')
    maker=k.BRepFilletAPI_MakeFillet(body) if kind=='fillet' else BRepFilletAPI_MakeChamfer(body)
    candidates=[]
    for raw in k.elements(body,k.TopAbs_EDGE):
        edge=k.TopoDS.Edge(raw)
        curve=k.BRepAdaptor_Curve(edge)
        if curve.GetType()!=GeomAbs_Line:continue
        ends=[curve.Value(t).Coord() for t in (curve.FirstParameter(),curve.LastParameter())]
        candidates.append((edge,ends))
    used=[];proof=[]
    for group in d['sets']:
        right_angle=False
        if kind=='fillet':
            need(group['kind']=='edges' and not group.get('spine') and not any(group.get('hold',[])),'仅支持边圆角')
            sec=group['section']
            need(not sec.get('weight') and sec.get('profile',{'kind':'circular'})=={'kind':'circular'} and sec['size']['kind']=='radius','仅支持恒定半径圆角')
            size=params.scalar(sec['size']['value'])
        else:
            need(not group.get('reference') and not group.get('measure'),'不支持有向倒角')
            info=group['size']
            if info['kind']=='distance':size=params.scalar(info['value'])
            elif info['kind']=='distances':
                size=params.scalar(info['value']['first'])
                need(abs(size-params.scalar(info['value']['second']))<1e-8,'仅支持等距倒角')
            elif info['kind']=='distance_angle':
                size=params.scalar(info['value']['distance'])
                need(abs(params.scalar(info['value']['angle'],'angle')-math.pi/4)<1e-9,'仅支持 45 度等距倒角')
                right_angle=True
            else:raise ValueError('不支持该倒角方式')
        need(1e-5<size<10000,'无效的边修饰尺寸')
        for pick in named(group['edges']):
            source,p,q,orthogonal=generated_edge(pick,history)
            need(orthogonal or not right_angle,'该倒角需要垂直面')
            matches=[]
            for edge,ends in candidates:
                a,b=ends
                if (close(a,p) and close(b,q)) or (close(a,q) and close(b,p)):
                    if not any(edge.IsSame(e) for e in matches):matches.append(edge)
            need(len(matches)==1,'重建后的边无法唯一定位')
            edge=matches[0]
            need(not any(edge.IsSame(e) for e in used),'同一修饰边被重复选择')
            used.append(edge)
            maker.Add(size,edge)
            proof.append(dict(parent=source,endpoints_mm=[p,q],size_mm=size))
    maker.Build()
    need(maker.IsDone(),'OCCT 边修饰失败')
    body=maker.Shape()
    return body,k.inspect(body),proof

def run_spacing(run,params,kind):
    need(not run.get('seed') and not run.get('increments') and run.get('sides',{'kind':'one'})=={'kind':'one'},'不支持变间距或双侧阵列')
    mode=run['spacing']['kind']
    need(mode in ('pitch','span'),'阵列间距不明确')
    spec=run['spacing']['value']
    n=params.scalar(spec['count'],'integer')
    need(2<=n<=128,'每个方向支持 2 至 128 个阵列实例')
    value=params.scalar(spec[mode],kind)
    if mode=='span':
        full=kind=='angle' and abs(abs(value)-math.tau)<1e-9
        value/=n if full else n-1
    need(abs(value)>1e-7,'阵列间距为零')
    if kind=='angle':need(abs(value)*(n-1)<math.tau-1e-8,'阵列实例越过整圈')
    return n,value

def pattern_steps(k,d,params):
    from OCP.gp import gp_Trsf
    need(d['instances']=={'kind':'implicit','value':[]},'不支持有跳过、变化或显式成员的阵列')
    layout=d['layout']
    value=layout['value']
    steps=[]
    studio=None
    if layout['kind']=='linear':
        def vectors(direction):
            vec=unit(direction['direction']['resolved'])
            count,pitch=run_spacing(direction['run'],params,'length')
            return [tuple(v*i*pitch for v in vec) for i in range(count)]
        first=vectors(value['first'])
        second=vectors(value['second']) if value.get('second') else [(0.,0.,0.)]
        need(len(first)*len(second)<=128 and not truth(value.get('seed_only',False)),'二维阵列超限或仅对种子生效')
        for j,b in enumerate(second):
            for i,a in enumerate(first):
                if i==j==0:continue
                offset=plus(a,b)
                t=gp_Trsf()
                t.SetTranslation(k.gp_Vec(*offset))
                steps.append(t)
        if len(second)==1 and abs(first[1][2])<1e-9:
            studio=dict(type='linear',dx=first[1][0],dy=first[1][1],count=len(first))
        evidence=dict(type='linear',step_mm=first[1],second_mm=second[-1] if len(second)>1 else None)
    elif layout['kind']=='circular':
        need(not value.get('radial') and not value.get('orientation'),'不支持径向扩展或自定义阵列朝向')
        axis=axis_of(value['axis'])
        n,angle=run_spacing(value['angular'],params,'angle')
        for i in range(1,n):
            t=gp_Trsf()
            t.SetRotation(rot_axis(k,axis),angle*i)
            steps.append(t)
        if abs(abs(angle)*n-math.tau)<1e-8 and abs(abs(axis[1][2])-1)<1e-9:
            studio=dict(type='polar',cx=axis[0][0],cy=axis[0][1],count=n)
        evidence=dict(type='circular',axis=axis,step_rad=angle)
    else:raise ValueError('仅支持线性和圆周阵列')
    evidence['count']=len(steps)+1
    return steps,evidence,studio

def pattern(k,d,params,history,body,stats,recipe):
    seeds=d['seeds']
    need(seeds['kind']=='features' and seeds.get('method',{'kind':'identical'})=={'kind':'identical'},'仅支持相同种子特征的阵列')
    ids=[]
    tools=[]
    for pick in named(seeds['features']):
        ref=pick['target']
        key=ref['value']
        need(ref['kind']=='feature_result' and key in history and key not in ids,'找不到唯一阵列种子')
        source=history[key]
        need(source.get('tools') and source['op'] in ('add','cut'),'阵列需使用已重建的拉伸或旋转种子')
        ids.append(key)
        tools.extend((source['op'],shape) for shape in source['tools'])
    steps,proof,studio=pattern_steps(k,d,params)
    need(len(steps)*len(tools)<=256,'阵列展开特征过多')
    for tr in steps:
        for op,tool in tools:
            body,stats=combine(k,body,transform(tool,tr),op,stats['volume_mm3'])
    proof['seeds']=ids
    if (recipe and len(ids)==1 and ids[0]==next(reversed(history)) and studio and
        history[ids[0]]['recipe_size']==1 and 'pattern' not in recipe[-1]):
        recipe[-1]['pattern']=studio
    else:recipe=None
    return body,stats,proof,recipe

def integrated(k,body,moments=False):
    p=k.GProp_GProps()
    # Symmetric shapes have vanishing mixed moments. Do not ask the
    # adaptive integrator for relative precision on them in every volume call.
    eps=5e-7 if moments else 1e-10
    err=k.BRepGProp.VolumePropertiesGK_s(body,p,eps,True,True,moments,moments)
    need(0<=err<1e-7 and p.Mass()>0,'曲面体积自适应积分未收敛')
    return p

def solid_geometry(k,body):
    """Unmeshed shape. Global axes, inertia at centroid, Ixy = -∫(x-cx)(y-cy) dV."""
    from OCP.TopAbs import TopAbs_VERTEX
    from collections import Counter
    surfaces={'Plane':'plane','Cylinder':'cylinder','Cone':'cone','Sphere':'sphere',
              'Torus':'torus','BezierSurface':'bezier','BSplineSurface':'bspline',
              'SurfaceOfRevolution':'revolution','SurfaceOfExtrusion':'extrusion','OffsetSurface':'offset'}
    vertices=sorted({k.BRep_Tool.Pnt_s(k.TopoDS.Vertex(v)).Coord() for v in k.elements(body,TopAbs_VERTEX)})
    counts=Counter()
    horizontal=[]
    for raw in k.elements(body,k.TopAbs_FACE):
        face=k.TopoDS.Face(raw)
        surface=k.BRepAdaptor_Surface(face)
        kind=surfaces.get(surface.GetType().name.removeprefix('GeomAbs_'),'other')
        counts[kind]+=1
        if kind!='plane':continue
        plane=surface.Plane()
        x,y,z=plane.Axis().Direction().Coord()
        if math.hypot(x,y)>1e-10:continue
        box=k.Bnd_Box()
        k.BRepBndLib.AddOptimal_s(face,box,False,False)
        bounds=k.limits(box)
        area=k.GProp_GProps()
        k.BRepGProp.SurfaceProperties_s(face,area,1e-9)
        horizontal.append(dict(z=plane.Location().Z(),xy=[bounds[i] for i in (0,1,3,4)],area=area.Mass()))
    props=integrated(k,body,True) if counts.get('extrusion') or counts.get('bspline') else k.GProp_GProps()
    if not props.Mass():k.BRepGProp.VolumeProperties_s(body,props,1e-9,True)
    tensor=props.MatrixOfInertia()
    return dict(vertices_mm=vertices,surface_counts=dict(counts),centroid_mm=props.CentreOfMass().Coord(),horizontal_mm=horizontal,
                inertia_mm5=[tensor.Value(i,j) for i,j in ((1,1),(2,2),(3,3),(1,2),(1,3),(2,3))])

def build(design,native_splines=()):
    import kernel as k
    curved=bool(native_splines) or any(e['definition'].get('value',{}).get('kind')=='ellipse' for e in design['sketch_entities'])
    if curved:
        # The process runs exactly one model. Ensure every intermediate
        # feature and the STEP replay use the same span-aware quadrature.
        k.volume=lambda body: integrated(k,body).Mass()
    body=None;trace=[];recipe=[];stats={'volume_mm3':0.}
    sketches=unique(design['sketches'])
    params=Parameters(unique(design['parameters']))
    by_sketch=defaultdict(list)
    for entity in design['sketch_entities']:by_sketch[entity['sketch']].append(entity)
    ordered,disabled=timeline(design)
    # The file codec sometimes exposes only spline fit points. Recover
    # only complete base-plane splines joining existing open sketch ends.
    for curve in native_splines:
        matches=[]
        for key,sk in sketches.items():
            if not all(close(p,q) for p,q in zip(frame(sk,0),((0,0,0),(1,0,0),(0,1,0),(0,0,1)))):continue
            ends=[v2(e['definition']['value']['value'][side]) for e in by_sketch[key] if
                  e['definition']['value']['kind']=='line' and not truth(e.get('construction',False)) for side in ('start','end')]
            if all(sum(close(p[:2],q) for q in ends)==1 for p in (curve['poles'][0],curve['poles'][-1])):matches.append(key)
        need(len(matches)==1,'无法将原生样条唯一关联至草图的开口端点')
        by_sketch[matches[0]].append(dict(definition=dict(kind='free',value=dict(kind='native_spline',value=curve))))
    history={}
    for item in ordered:
        operation=item['definition']['operation']
        key=item['id']
        name=str(item.get('name',''))[:64]
        kind=operation['kind']
        d=operation['value']
        before=stats['volume_mm3']
        rec=dict(id=key,name=name,kind=kind)
        source=dict(kind=kind)
        params.used.clear()
        if kind in ('extrude','revolve'):
            op=output(d,body is None)
            sk,loops=profile(d,sketches,by_sketch,disabled)
            fr,offset,depth,axis=sweep_parameters(kind,d,op,sk,params,stats.get('bbox'))
            tools=regions(k,loops,fr,depth,axis,offset)
            if body is None or op=='intersect':need(len(tools)==1,'新建实体与求交仅接受一个外部闭环')
            rec.update(op=op,sketch=sk['id'],loops=len(loops),span=d['span']['kind'])
            if axis:
                rec.update(axis=axis,start_rad=offset,angle_rad=depth)
            else:
                rec.update(depth=depth,offset=offset)
                if any(d['span'].get(s,{}).get('kind')=='through_all' for s in ('start','end')):
                    rec['through_all']=True
                    recipe=None
            old_count=len(recipe or [])
            for tool,i,children in tools:
                if recipe is not None:
                    parts=(turned_recipe(loops[i],fr,depth,axis,op,name) if axis else
                           axis_recipe(loops[i],fr,depth,op,body is None,name))
                    if parts is None or op=='intersect' or (children and (body is not None or axis)):
                        recipe=None
                    else:
                        recipe.extend(parts)
                        for child in children:
                            sub=axis_recipe(loops[child],fr,depth,'cut',False,name+'孔')
                            if sub is None:recipe=None;break
                            recipe.extend(sub)
                body,stats=combine(k,body,tool,op,stats['volume_mm3'])
            lines={e['id']:(e['p'],e['q']) for loop in loops for e in loop if e['kind']=='line' and e.get('id')}
            source.update(frame=fr,depth=depth,tools=[t[0] for t in tools],op=op,lines=lines,
                          recipe_size=len(recipe)-old_count if recipe else 0)
        elif kind=='pattern':
            body,stats,proof,recipe=pattern(k,d,params,history,body,stats,recipe)
            rec.update(op=kind,pattern=proof)
        else:
            body,stats,proof=dress(k,kind,d,params,history,body)
            rec.update(op=kind,edges=proof)
            recipe=None
        history[key]=source
        volume=stats['volume_mm3']
        need(abs(volume-before)>1e-8,'特征未改变实体 · '+name)
        rec.update(volume=volume,delta=volume-before,parameters=sorted(params.used))
        trace.append(rec)
    if recipe is not None:
        # Verify that the recipe replays through the actual studio and produces
        # the same solid. Otherwise only provide the OCCT exchange model.
        try:
            import studio
            replay,report=studio.build(k,studio.planner(recipe))
            need(math.isclose(volume,report['volume_mm3'],rel_tol=1e-7),'特征重放体积不一致')
            need(math.dist(stats['bbox'],report['bbox'])<1e-5,'特征重放包围盒不一致')
            need(math.isclose(stats['area_mm2'],report['area_mm2'],rel_tol=1e-7),'特征重放面积不一致')
        except Exception:recipe=None
    geometry=solid_geometry(k,body)
    k.export(body,'WAO.step')
    back=k.inspect(k.read('WAO.step'))
    need(math.isclose(volume,back['volume_mm3'],rel_tol=5e-6,abs_tol=1e-5) and math.dist(stats['bbox'],back['bbox'])<1e-4 and math.isclose(stats['area_mm2'],back['area_mm2'],rel_tol=5e-6),'STEP 回读与重建结果不一致')
    points=k.mesh(body)['positions']
    need(9<=len(points)<=270000 and len(points)%9==0,'网格超出 30000 片上限')
    tris=[points[i:i+9] for i in range(0,len(points),9)]
    Path('preview.json').write_text(json.dumps(dict(triangles=tris),allow_nan=False,separators=(',',':')),encoding='utf8')
    bbox=stats['bbox']
    return dict(ok=True,solids=1,volume=volume,area=stats['area_mm2'],faces=stats['faces'],bbox=bbox,
                size=[round(bbox[i+3]-bbox[i],6) for i in range(3)],step_error_mm3=abs(volume-back['volume_mm3']),
                span_integration=curved,triangles=len(tris),operations=trace,features=recipe,equations=params.equations,**geometry)

def rebuild(folder):
    folder=Path(folder).resolve()
    source=folder/'design.json'
    need(source.is_file() and not source.is_symlink() and 0<source.stat().st_size<=LIMIT,'未找到有效的 design.json，或文件超过 64 MiB')
    with tempfile.TemporaryDirectory(dir=folder,prefix='rebuild-') as tmp:
        path=Path(tmp)
        (path/'design.json').write_bytes(source.read_bytes())
        p=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),'worker'],cwd=tmp,stdin=subprocess.DEVNULL,
            capture_output=True,timeout=360,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        need(not p.returncode and (path/'summary.json').is_file(),'OCCT 原生历史重建失败')
        result=json.loads((path/'summary.json').read_bytes())
        need(result['ok'],result.get('message','重建失败'))
        for file in ('WAO.step','preview.json'):os.replace(path/file,folder/file)
        return result

if __name__=='__main__' and sys.argv[1:]==['worker']:
    try:
        data=json.loads(Path('design.json').read_bytes())
        result=build(data['design'],data.get('native_splines',()))
    except Exception as exc:
        result=dict(ok=False,message='无法按特征历史重建 · '+str(exc)[:280])
    Path('summary.json').write_text(json.dumps(result,allow_nan=False,ensure_ascii=False),encoding='utf8')


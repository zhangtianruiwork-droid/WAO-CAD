"""Typed JSON boundary for the planar constraint solver compiled from sketch.rt."""
import json, math, os, subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
TYPES={
 'fixed':(1,2),'x':(1,1),'y':(1,1),
 'coincident':(2,0),'horizontal':(2,0),'vertical':(2,0),
 'dx':(2,1),'dy':(2,1),'distance':(2,1),'direction':(2,1),
 'midpoint':(3,0),'on_line':(3,0),
 'parallel':(4,0),'perpendicular':(4,0),'equal':(4,0),'symmetric':(4,0),'angle':(4,1)
}
DESCRIPTION={
 'usage':'studio_solve({sketch}) solves local 2D geometry without saving. In the feature tree use {op:"add"|"cut",shape:"sketch",sketch,mode:"extrude",h:10} or mode:"revolve" (polygon only, no h).',
 'sketch':'{profile:"polygon"|"circle",points:[[x,y],...],constraints:[{type,refs:[zero-based point indices],value?},...]}. 3-64 ordered polygon points, implicit close, or 2 for circle (center, rim). Max 160 constraints.',
 'constraints':{k:dict(references=n,values=m) for k,(n,m) in TYPES.items()},
 'dimensions':'fixed(point) value [x,y]. x, y, dx, dy and distance use scalar mm. direction AB and angle AB to CD are signed degrees. midpoint means C is midpoint of AB, on_line means C lies on AB. symmetric means points A and B reflected about CD. Omit value for non-dimensional constraints.',
 'diagnostics':'dof is local 2D point-coordinate nullity, including rim angle for a circle. Redundant consistent equations are allowed. Residuals are per constraint in mm or degrees. Unsolved systems block modeling.',
 'example':dict(profile='polygon',points=[[0,0],[50,0],[50,30],[0,30]],constraints=[
   dict(type='fixed',refs=[0],value=[0,0]),
   dict(type='horizontal',refs=[0,1]),dict(type='vertical',refs=[1,2]),
   dict(type='horizontal',refs=[2,3]),dict(type='vertical',refs=[3,0]),
   dict(type='dx',refs=[0,1],value=50),dict(type='dy',refs=[1,2],value=30)])
}
def ensure(v,msg):
    if not v: raise ValueError(msg)
def numeric(v,limit=20000):
    ensure(type(v) in (int,float) and abs(v)<=limit,'约束值无效或超出范围')
    return v

def solve(s):
    ensure(isinstance(s,dict) and not set(s)-{'profile','points','constraints'},'草图字段无效')
    profile=s.get('profile','polygon')
    p=s['points']
    ensure(isinstance(p,list) and (profile=='polygon' and 3<=len(p)<=64 or profile=='circle' and len(p)==2),'多边形需要 3–64 点，圆需要中心和圆周两点')
    q=s.get('constraints',[])
    ensure(isinstance(q,list) and len(q)<=160,'每张草图最多 160 个约束')
    tokens=[len(p)]
    for a in p:
        ensure(isinstance(a,list) and len(a)==2,'每个草图点需要两个坐标')
        tokens.extend(numeric(v,5000) for v in a)
    tokens.append(len(q))
    for i,item in enumerate(q,1):
        ensure(isinstance(item,dict) and not set(item)-{'type','refs','value'},f'约束 {i} 字段无效')
        k=item['type']
        ensure(k in TYPES,f'约束 {i} 类型无效')
        refs,values=TYPES[k]
        ids=item['refs']
        ensure(isinstance(ids,list) and len(ids)==refs and all(type(j) is int and 0<=j<len(p) for j in ids),
               f'约束 {i} 需 {refs} 个有效点编号')
        tokens.extend([k,*ids])
        if values==0: ensure('value' not in item,f'约束 {i} 不需要尺寸')
        if values==1: tokens.append(numeric(item['value']))
        if values==2:
            pos=item['value']
            ensure(isinstance(pos,list) and len(pos)==2,f'约束 {i} 固定坐标无效')
            tokens.extend(numeric(v,5000) for v in pos)
    exe=HERE/('sketch.exe' if os.name=='nt' else 'sketch')
    res=subprocess.run([str(exe)],input=' '.join(map(str,tokens)).encode('utf8'),
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),capture_output=True,timeout=5)
    ensure(not res.returncode,res.stderr.decode('utf8','replace')[:220].strip() or '草图求解失败')
    result=json.loads(res.stdout)
    result['engine']='rustc-compat'
    if not result['ok']:
        result.update(code='SKETCH_UNSOLVED',message='约束冲突、退化或未收敛。请检查约束 '+', '.join(str(i+1) for i in result['bad'][:15]))
    return result

def resolve(f):
    mode=f.get('mode','extrude')
    ensure(mode in ('extrude','revolve'),'草图操作应为 extrude 或 revolve')
    d=dict(f)
    s=d.pop('sketch')
    d.pop('mode',None)
    result=solve(s)
    if not result['ok']:raise ValueError(result['message'])
    points=result['points']
    if s.get('profile')=='circle':
        ensure(mode=='extrude','旋转请使用半径与轴向坐标定义的多边形')
        d.update(shape='cylinder',diameter=2*math.dist(*points),x=numeric(d.get('x',0))+points[0][0],y=numeric(d.get('y',0))+points[0][1])
    else:
        if mode=='revolve':
            points=[[max(0,r) if r>=-1e-8 else r,z] for r,z in points]
        d.update(shape='revolve' if mode=='revolve' else 'polygon',points=points)
    return d,result

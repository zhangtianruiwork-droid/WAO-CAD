"""OCCT-only adapter. Return analytic HLR projections + cylindrical faces to Rust."""
import sys, os, math, json, subprocess
from pathlib import Path

def evaluate(args):
    folder=Path(os.environ['WAO_DATA'])/'studio'/args['id']/args['revision']
    p=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),args['view']],
        cwd=folder,timeout=105,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode: raise ValueError('OCCT 投影失败 · '+p.stderr.decode('utf8','replace')[-220:])
    return json.loads(p.stdout.split(b'WAO_HLR|')[-1])

def worker():
    import kernel as k
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.gp import gp_Ax2
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_REVERSED
    from OCP.BRepLib import BRepLib
    def precision(x):
        return round(x,6)
    solid=k.read('part.step')
    stats=k.inspect(solid)
    def view(z,x):
        projector=HLRAlgo_Projector(gp_Ax2(k.gp_Pnt(0,0,0),k.gp_Dir(*z),k.gp_Dir(*x)))
        h=HLRBRep_Algo()
        h.Add(solid)
        h.Projector(projector)
        h.Update()
        h.Hide()
        converter=HLRBRep_HLRToShape(h)
        out=dict(visible=[],hidden=[])
        for prefix,which in [('V','visible'),('H','hidden')]:
            for name in ['','OutLine','Rg1Line']:
                lines=getattr(converter,name+prefix+'Compound')()
                if lines.IsNull(): continue
                BRepLib.BuildCurves3d_s(lines)
                for el in k.elements(lines,k.TopAbs_EDGE):
                    edge=k.TopoDS.Edge(el)
                    if k.BRep_Tool.Degenerated_s(edge):continue
                    c=k.BRepAdaptor_Curve(edge)
                    sampler=k.GCPnts_QuasiUniformDeflection(c,0.023)
                    if not sampler.IsDone():raise RuntimeError('无法离散视图轮廓线')
                    points=[[precision(v.X()),precision(v.Y())] for i in range(1,sampler.NbPoints()+1) for v in [sampler.Value(i)]]
                    if len(points)>1:out[which].append(points)
        if not out['visible']:raise RuntimeError('空投影视图')
        return out
    cyl=[]
    for obj in k.elements(solid,k.TopAbs_FACE):
        face=k.TopoDS.Face(obj)
        adaptor=k.BRepAdaptor_Surface(face)
        if adaptor.GetType()!=GeomAbs_Cylinder:continue
        if adaptor.LastUParameter()-adaptor.FirstUParameter()<2*math.pi-1e-5:continue
        cylinder=adaptor.Cylinder()
        axis=cylinder.Axis().Direction().Coord()
        loc=cylinder.Location().Coord()
        ends=[list(map(precision,[a+b*z for a,b in zip(loc,axis)])) for z in (adaptor.FirstVParameter(),adaptor.LastVParameter())]
        cyl.append(dict(internal=face.Orientation()==TopAbs_REVERSED,axis=[precision(v) for v in axis],
            ends=ends,diameter=precision(2*cylinder.Radius()),length=precision(math.dist(*ends))))
    views=[]
    if sys.argv[1]=='drawing':
        if stats['faces']>2500:raise ValueError('投影上限为 2500 个面')
        for z,x in [((0,-1,0),(1,0,0)),((0,0,1),(1,0,0)),((1,0,0),(0,1,0)),((1,-1,1),(1,1,0))]:
            views.append(view(z,x))
    print('WAO_HLR|'+json.dumps(dict(ok=True,cylinders=cyl,stats=stats,views=views),allow_nan=False,separators=(',',':')))
if __name__=='__main__':worker()

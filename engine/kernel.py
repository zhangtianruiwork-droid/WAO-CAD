"""WAO • OCCT geometry worker. Millimetres, in-process file names fixed.

Usage in an empty revision directory: python kernel.py < spec.json
Read back an existing revision: python kernel.py verify < spec.json
OCCT native logs may go to stdout. Consume report.json or verify.json.
"""
import itertools
import json
import math
from pathlib import Path
import sys

from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool, BRep_Builder
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon,
                               BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepGProp import BRepGProp
from OCP.BRepLib import BRepLib_ToolTriangulatedShape
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol
from OCP.GCPnts import GCPnts_QuasiUniformDeflection
from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_Torus
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Ax1, gp_Ax2, gp_Circ, gp_Dir, gp_Pnt, gp_Vec
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS, TopoDS_Compound


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def write(name, obj):
    Path(name).write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':'),
                                     allow_nan=False), encoding="utf-8")


def elements(shape, kind):
    it = TopExp_Explorer(shape, kind)
    while it.More():
        yield it.Current()
        it.Next()


def compound(items):
    result = TopoDS_Compound()
    b = BRep_Builder()
    b.MakeCompound(result)
    for shape in items:
        b.Add(result, shape)
    return result


def cylinder(d, start, length, x=0.0, y=0.0):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,y,start), gp_Dir(0,0,1)), d/2, length).Shape()


def prism(d, z, depth):
    ring = gp_Circ(gp_Ax2(gp_Pnt(0,0,z),gp_Dir(0,0,1)),d/2)
    edge = BRepBuilderAPI_MakeEdge(ring).Edge()
    wire = BRepBuilderAPI_MakeWire(edge).Wire()
    disk = BRepBuilderAPI_MakeFace(wire, True).Face()
    return BRepPrimAPI_MakePrism(disk,gp_Vec(0,0,depth)).Shape()


def boolean(op,a,b):
    alg = op(a,b)
    require(alg.IsDone(), f"{op.__name__} failed")
    result = alg.Shape()
    require(not result.IsNull(), "Empty boolean output")
    return result


def holes(p):
    for i in range(p['count']):
        a = math.tau*i/p['count']
        yield (p['pcd']/2*math.cos(a), p['pcd']/2*math.sin(a))


def reference_plan(p):
    """Standalone fallback for the worker. The GUI passes a generated plan.json."""
    t, rise = p['thickness'],p['rise']
    h=t+rise
    r=p['journal']/2
    lo,hi=-16+p['offset'],h+28+p['offset']
    return dict(disc=[p['outer'],0,t],fillet=p['fillet'],
                boss=[p['boss'],t,rise],bore=[p['bore'],-1,h+2],
                holes=[[x,y,p['hole'],-1,t+2] for x,y in holes(p)],
                body=[p['bore'],0,h],collar=[p['bore']+8,h,3],inner=[p['bush'],-1,h+5],
                shaft=[[0,lo],[r-1,lo],[r,lo+1],[r,hi-1],[r-1,hi],[0,hi]],
                cross=[7,-r-1,hi-9,2*r+2])


def build(plan):
    """Execute the supplied feature order using the plan's dimensions throughout."""
    # Extrude the concentric disc sketch. Round both outer rims by radius.
    flange = prism(*plan['disc'])
    if plan['fillet']>0:
        fil = BRepFilletAPI_MakeFillet(flange)
        rims = []
        for obj in elements(flange,TopAbs_EDGE):
            edge = TopoDS.Edge(obj)
            c = BRepAdaptor_Curve(edge)
            if c.GetType()==GeomAbs_Circle and not any(edge.IsSame(e) for e in rims):
                rims.append(edge)
                fil.Add(plan['fillet'],edge)
        require(len(rims)==2, "Expected two circular rims")
        fil.Build()
        require(fil.IsDone(), "Outer fillet failed")
        flange = fil.Shape()
    flange = boolean(BRepAlgoAPI_Fuse,flange,prism(*plan['boss']))
    drills = [cylinder(*plan['bore'])]
    drills += [cylinder(d,z,depth,x,y) for x,y,d,z,depth in plan['holes']]
    flange = boolean(BRepAlgoAPI_Cut,flange,compound(drills))

    # Collar seats on the upper boss face. ID and OD share the same axis.
    sleeve = boolean(BRepAlgoAPI_Fuse,cylinder(*plan['body']),cylinder(*plan['collar']))
    sleeve = boolean(BRepAlgoAPI_Cut,sleeve,cylinder(*plan['inner']))

    # Revolve an axial section with chamfered tips, then drill along Y.
    sketch = BRepBuilderAPI_MakePolygon()
    for x,z in plan['shaft']:
        sketch.Add(gp_Pnt(x,0,z))
    sketch.Close()
    profile = BRepBuilderAPI_MakeFace(sketch.Wire(),True).Face()
    shaft = BRepPrimAPI_MakeRevol(profile,gp_Ax1(gp_Pnt(0,0,0),gp_Dir(0,0,1))).Shape()
    pin_d,pin_y,pin_z,pin_depth=plan['cross']
    pin_axis = gp_Ax2(gp_Pnt(0,pin_y,pin_z),gp_Dir(0,1,0))
    pin = BRepPrimAPI_MakeCylinder(pin_axis,pin_d/2,pin_depth).Shape()
    shaft = boolean(BRepAlgoAPI_Cut,shaft,pin)
    return dict(flange=flange,sleeve=sleeve,shaft=shaft)


def volume(shape):
    pr = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape,pr,1e-8,True)
    return pr.Mass()


def limits(box):
    return [*box.CornerMin().Coord(),*box.CornerMax().Coord()]


def inspect(shape):
    require(not shape.IsNull() and BRepCheck_Analyzer(shape).IsValid(), "BRepCheck failed")
    require(len(list(elements(shape,TopAbs_SOLID)))==1, "Expected one solid per part")
    vol = volume(shape)
    require(vol>0, "Volume is not positive")
    pr = GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape,pr,1e-8)
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape,box,False,False)
    return dict(valid=True,volume_mm3=vol,area_mm2=pr.Mass(),bbox=limits(box),
                faces=len(list(elements(shape,TopAbs_FACE))))


def pairs(parts):
    result=[]
    for (a,s1),(b,s2) in itertools.combinations(parts.items(),2):
        common = boolean(BRepAlgoAPI_Common,s1,s2)
        vol = sum(volume(s) for s in elements(common,TopAbs_SOLID))
        d = BRepExtrema_DistShapeShape(s1,s2)
        require(d.IsDone(), f"Distance failed for {a} / {b}")
        result.append(dict(a=a,b=b,volume_mm3=vol,distance_mm=d.Value()))
    return result


def reference_volumes(p):
    """Independent of CAD and the emitted plan. Includes both fillets and the pin bore."""
    pi=math.pi
    t,h=p['thickness'],p['thickness']+p['rise']
    R,f=p['outer']/2,p['fillet']
    # Integrate the removed annuli along the quarter-circle rims.
    removed=2*pi*((2-pi/2)*R*f*f+(pi/2-5/3)*f**3)
    flange=pi/4*((p['outer']**2-p['count']*p['hole']**2)*t+
                 p['boss']**2*p['rise']-p['bore']**2*h)-removed
    sleeve=pi/4*((p['bore']**2-p['bush']**2)*h+((p['bore']+8)**2-p['bush']**2)*3)
    # At x the two perpendicular cylinders intersect in a rectangle. Integrate
    # its area with x=a sin(theta) using 128 midpoint samples on [0, pi/2].
    r,a=p['journal']/2,3.5
    require(r>a, "Shaft diameter must exceed cross-hole diameter")
    dx=pi/256
    pin=8*a*a*dx*sum(math.cos(u)**2*math.sqrt(r*r-(a*math.sin(u))**2)
                     for u in ((i+.5)*dx for i in range(128)))
    shaft=pi*(r*r*(h+44)-2*(r-1/3))-pin
    return dict(flange=flange,sleeve=sleeve,shaft=shaft)


def compare_volumes(stats,p):
    for name,ref in reference_volumes(p).items():
        actual=stats[name]['volume_mm3']
        require(math.isclose(ref,actual,rel_tol=5e-6,abs_tol=1e-5),
                f"{name} volume inconsistent with parameters")
        stats[name].update(reference_volume_mm3=ref, volume_error_mm3=abs(ref-actual))


def surfaces(shape):
    return [BRepAdaptor_Surface(TopoDS.Face(f)) for f in elements(shape,TopAbs_FACE)]


def axial_cylinders(faces):
    for s in faces:
        if s.GetType()==GeomAbs_Cylinder:
            cyl = s.Cylinder()
            if abs(cyl.Axis().Direction().Z())>1-1e-8:
                yield cyl.Location().X(),cyl.Location().Y(),2*cyl.Radius()


def check_measurements(parts,p):
    """Measure actual analytic faces, independent of generated mesh or face ordering."""
    faces = surfaces(parts['flange'])
    eps = 1e-5
    centers = []
    holes_found = []
    for x,y,d in axial_cylinders(faces):
        if math.hypot(x,y)<eps:
            centers.append(d)
        else:
            holes_found.append((x,y,d))
    require(len(holes_found)==p['count'], "Hole count mismatch")
    require(len(centers)==3,"Flange cylindrical surfaces mismatch")
    bore,boss,outer = sorted(centers)
    zs = sorted(f.Plane().Location().Z() for f in faces if f.GetType()==GeomAbs_Plane)
    require(len(zs)==3 and abs(zs[0])<eps,"Flange end planes mismatch")
    rounds = [f.Torus().MinorRadius() for f in faces if f.GetType()==GeomAbs_Torus]
    require(len(rounds)==(2 if p['fillet'] else 0) and
            all(abs(v-p['fillet'])<eps for v in rounds),"Rim radii mismatch")
    xy,errors = [],[]
    for target in holes(p):
        best=min(holes_found,key=lambda v:math.dist(target,v[:2]))
        holes_found.remove(best)
        errors.append(math.dist(target,best[:2]))
        require(errors[-1]<eps and abs(best[2]-p['hole'])<eps, "Hole pattern mismatch")
        xy.append(best[:2])
    sleeve_faces = surfaces(parts['sleeve'])
    sleeve = sorted(d for x,y,d in axial_cylinders(sleeve_faces) if math.hypot(x,y)<eps)
    require(len(sleeve)==3 and abs(sleeve[1]-bore)<eps and abs(sleeve[2]-bore-8)<eps,
            "Sleeve mating diameters mismatch")
    seat = sorted(s.Plane().Location().Z() for s in sleeve_faces if s.GetType()==GeomAbs_Plane)
    require(len(seat)==3 and math.dist(seat,[0,zs[2],zs[2]+3])<eps, "Sleeve axial seat mismatch")
    spindle = surfaces(parts['shaft'])
    shaft = [d for x,y,d in axial_cylinders(spindle) if math.hypot(x,y)<eps]
    require(len(shaft)==1,"Shaft axis mismatch")
    ends = sorted(s.Plane().Location().Z() for s in spindle if s.GetType()==GeomAbs_Plane)
    require(len(ends)==2 and math.dist(ends,[-16+p['offset'],zs[2]+28+p['offset']])<eps,
            "Shaft ends mismatch")
    pin = [s.Cylinder() for s in spindle if s.GetType()==GeomAbs_Cylinder and
           abs(s.Cylinder().Axis().Direction().Y())>1-1e-8]
    require(len(pin)==1 and abs(pin[0].Radius()-3.5)<eps and abs(pin[0].Location().X())<eps
            and abs(pin[0].Location().Z()-zs[2]-19-p['offset'])<eps,"Cross hole mismatch")
    dims = dict(outer=outer,bore=bore,boss=boss,thickness=zs[1],rise=zs[2]-zs[1],
                pcd=2*math.hypot(*xy[0]),hole=best[2],fillet=rounds[0] if rounds else 0,
                bush=sleeve[0],journal=shaft[0])
    for k,v in dims.items():
        require(abs(v-p[k])<eps, f"{k} mismatch")
    return {**{k+'_mm':v for k,v in dims.items()}, "count":len(xy),
            "diametral_clearance_mm":sleeve[0]-shaft[0],"max_hole_error_mm":max(errors),
            "holes_xy_mm":xy,"cross_hole_z_mm":pin[0].Location().Z(),
            "shaft_ends_z_mm":ends,"sleeve_seat_z_mm":seat[1]}


def export(shape,filename):
    w = STEPControl_Writer()
    require(w.Transfer(shape,STEPControl_AsIs)==IFSelect_RetDone,"STEP transfer failed")
    require(w.Write(filename)==IFSelect_RetDone,"STEP write failed")


def read(filename):
    r = STEPControl_Reader()
    require(r.ReadFile(filename)==IFSelect_RetDone,f"Could not read {filename}")
    require(r.TransferRoots()==1,f"Unexpected roots in {filename}")
    return r.OneShape()


def verify(p,stats):
    """Check each STEP and the assembled compound against saved shape metrics."""
    compare_volumes(stats,p)
    def match(shape,key):
        old = stats[key]
        info = inspect(shape)
        for field in ('volume_mm3','area_mm2'):
            require(math.isclose(info[field],old[field],rel_tol=5e-6,abs_tol=1e-5),
                    f"{key} {field} changed")
        require(math.dist(info['bbox'],old['bbox'])<1e-4, f"{key} bounding box changed")
        return info['volume_mm3']

    singles={k:read(k+'.step') for k in ('flange','sleeve','shaft')}
    for name,shape in singles.items():
        match(shape,name)
    check_measurements(singles,p)
    overall=read('assembly.step')
    require(BRepCheck_Analyzer(overall).IsValid(),"Invalid assembly STEP")
    contents=list(elements(overall,TopAbs_SOLID))
    require(len(contents)==3,"Assembly must contain three solids")
    parts={}
    total=0.0
    for shape in contents:
        bb=Bnd_Box()
        BRepBndLib.AddOptimal_s(shape,bb,False,False)
        name=min(stats,key=lambda k:math.dist(limits(bb),stats[k]['bbox']))
        require(name not in parts,"Duplicate part in assembly")
        total+=match(shape,name)
        parts[name]=shape
    measurements=check_measurements(parts,p)
    expected=sum(v['volume_mm3'] for v in stats.values())
    return dict(valid=True,solids=3,volume_mm3=total,volume_error_mm3=abs(total-expected),
                measurements=measurements,checked_files=4)


def mesh(shape):
    """Tessellation is for viewing only. Keep analytic face normals, skip seam edges."""
    gen=BRepMesh_IncrementalMesh(shape,0.045,False,0.16,False)
    require(gen.IsDone(),"Could not tessellate")
    coords,normals,edges=[],[],[]
    seen=[]
    for obj in elements(shape,TopAbs_FACE):
        face=TopoDS.Face(obj)
        loc=TopLoc_Location()
        tri=BRep_Tool.Triangulation_s(face,loc)
        require(tri is not None,"Missing face mesh")
        BRepLib_ToolTriangulatedShape.ComputeNormals_s(face,tri)
        tr=loc.Transformation()
        reverse=face.Orientation()==TopAbs_REVERSED
        vs=[None]; ns=[None]
        for i in range(1,tri.NbNodes()+1):
            v=tri.Node(i).Transformed(tr)
            n=tri.Normal(i).Transformed(tr)
            vs.append([round(q,5) for q in v.Coord()])
            ns.append([round(-q if reverse else q,5) for q in n.Coord()])
        for i in range(1,tri.NbTriangles()+1):
            a,b,c=tri.Triangle(i).Get()
            for idx in ((a,c,b) if reverse else (a,b,c)):
                coords.extend(vs[idx])
                normals.extend(ns[idx])
        for item in elements(face,TopAbs_EDGE):
            edge=TopoDS.Edge(item)
            if BRep_Tool.Degenerated_s(edge) or BRep_Tool.IsClosed_s(edge,face):
                continue
            if any(edge.IsSame(previous) for previous in seen):
                continue
            seen.append(edge)
            curve=BRepAdaptor_Curve(edge)
            sample=GCPnts_QuasiUniformDeflection(curve,0.02)
            require(sample.IsDone(),"Edge sampling failed")
            edges.append([round(q,5) for j in range(1,sample.NbPoints()+1)
                          for q in sample.Value(j).Coord()])
    return dict(positions=coords,normals=normals,edges=edges)


def main():
    checking = len(sys.argv)>1 and sys.argv[1]=='verify'
    payload=sys.stdin.buffer.read() if not sys.stdin.isatty() else b''
    p=json.loads(payload or Path('spec.json').read_bytes())
    if checking:
        stats=json.loads(Path('report.json').read_bytes())['parts']
        write('verify.json',verify(p,stats))
        return
    has_plan=Path('plan.json').is_file()
    plan=json.loads(Path('plan.json').read_bytes()) if has_plan else reference_plan(p)
    parts=build(plan)
    stats={k:inspect(shape) for k,shape in parts.items()}
    compare_volumes(stats,p)
    dims=check_measurements(parts,p)
    collisions=pairs(parts)
    for name,shape in parts.items():
        export(shape,name+'.step')
    export(compound(parts.values()),'assembly.step')
    step=verify(p,stats)
    write('mesh.json',{name:mesh(shape) for name,shape in parts.items()})
    write('report.json',dict(parts=stats,interferences=collisions,step=step,measurements=dims,
                             plan_source='plan.json' if has_plan else 'standalone'))


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        write('error.json',{'message':str(exc)[:500]})
        raise

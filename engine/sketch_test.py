"""Acceptance tests of constraint solution, changing dimensions and general work planes."""
from pathlib import Path
from copy import deepcopy
import json,math,tempfile
import sketch,studio

def solve(s,ok=True):
    d=studio.dispatch('studio_solve',dict(sketch=s))
    assert d['ok']==ok,d
    return d
def close(x,y):
    assert math.isclose(x,y,abs_tol=1e-6,rel_tol=1e-7),(x,y)
def feature(s,h=8,**kw):
    return dict(op='add',shape='sketch',sketch=s,mode='extrude',h=h,**kw)
def tests():
    demo=deepcopy(sketch.DESCRIPTION['example'])
    demo['points']=[[.1,0],[49.1,0],[49,19.5],[-.2,19.1]]
    ans=solve(demo)
    assert ans['status']=='fully' and ans['dof']==0,ans
    for p,expected in zip(ans['points'],[[0,0],[50,0],[50,30],[0,30]]):
        close(math.dist(p,expected),0)
    s=deepcopy(demo)
    s['constraints'].append(dict(type='dx',refs=[0,1],value=50))
    assert solve(s)['status']=='redundant'
    s['constraints'][-1]['value']=60
    assert solve(s,False)['status']=='unsolved'
    assert solve(dict(profile='polygon',points=demo['points']))['dof']==8
    assert not solve(dict(points=[[0,0],[1,1],[1,0]],constraints=[{'type':'q'}]),False)['ok']
    # Horizontal segment AB, vertical segment BC, D is halfway between B and C.
    s=dict(points=[[0,0],[10,0],[10,10],[10,3]],constraints=[
        dict(type='fixed',refs=[0],value=[0,0]),dict(type='direction',refs=[0,1],value=0),
        dict(type='distance',refs=[0,1],value=12),dict(type='angle',refs=[0,1,1,2],value=90),
        dict(type='equal',refs=[0,1,1,2]),dict(type='midpoint',refs=[1,2,3])])
    a=solve(s)
    assert a['dof']==0
    close(math.dist(a['points'][3],[12,6]),0)
    s['constraints'].extend([dict(type='perpendicular',refs=[0,1,1,2]),dict(type='parallel',refs=[1,2,1,3]),dict(type='on_line',refs=[1,2,3])])
    assert solve(s)['redundant']==3
    cir=dict(profile='circle',points=[[5,5],[8,5]],constraints=[
        dict(type='fixed',refs=[0],value=[5,5]),dict(type='horizontal',refs=[0,1]),dict(type='distance',refs=[0,1],value=4)])
    assert solve(cir)['dof']==0
    print('solver: fixed, angle, distance, coincidence of dimensions, redundancy and conflict accepted')
    with tempfile.TemporaryDirectory() as tmp:
        studio.ROOT=Path(tmp)/'studio'
        def request(op,**kw):
            a=studio.dispatch('studio_'+op,dict(id='sketch01',**kw))
            assert a['ok'],a
            return a
        d=feature(demo)
        m=request('commit',features=[d])
        close(m['report']['volume_mm3'],50*30*8)
        d['sketch']['constraints'][-2]['value']=60
        c=feature(cir);c['op']='cut'
        m=request('commit',features=[d,c],base=m['revision'])
        close(m['report']['volume_mm3'],(60*30-16*math.pi)*8)
        assert m['report']['sketches'][1]['dof']==0
        assert request('verify')['step']['valid']
        m=request('restore',base=m['revision'],revision='P0001')
        close(m['report']['volume_mm3'],50*30*8)
        rotated=request('preview',features=[feature(cir,15,rotation=[0,90,0])])
        for x,y in zip(rotated['report']['bbox'],[0,1,-9,15,9,-1]):close(x,y)
        turned=request('preview',features=[dict(shape='sketch',op='add',mode='revolve',sketch=demo)])
        close(turned['report']['volume_mm3'],math.pi*60*60*30)
        # Exact transverse hole through a box.
        m=request('preview',features=[dict(op='add',shape='box',w=50,d=20,h=18),
            dict(op='cut',shape='cylinder',x=-26,z=9,diameter=8,h=52,rotation=[0,90,0])])
        close(m['report']['volume_mm3'],50*(20*18-16*math.pi))
        print('geometry: extrusion, constrained edit, cylinder cut, CAS restore, STEP, work plane, revolution accepted')
if __name__=='__main__':tests()

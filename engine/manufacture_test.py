"""Run with runtime/python.exe -B -X utf8 engine/manufacture_test.py. No external files."""
import math,tempfile,json,zipfile
from pathlib import Path
import studio,manufacture3 as fab

def plan(kind,valid=True,**params):
    v=fab.dispatch('fab_plan',dict(kind=kind,params=params))
    assert v['ok']==valid,v
    return v

def run():
    plan('sheet',False,k=1.2)
    plan('sheet',False,hole=30,inset=15)
    plan('sheet',False,angle=120,right=400)
    plan('weldment',False,wall=17)
    plan('weldment',False,stock=700)
    plan('weldment',False,ribs=2.5)
    plan('fastener',False,size='M129')
    plan('surface',False,wall=68)
    plan('surface',False,profiles=[[2,3,0,0,0,0,'rectangle']]*2)
    plan('surface',False,profiles=[[2,3,0,0,0,0,'ellipse'],[8,8,6,0,0,136,'ellipse']],wall=0)
    plan('fastener',False,length=float('nan'))
    assert not fab.dispatch('fab_plan',{'kind':'fastener','params':{'path':'BAD'}})['ok']
    for s in fab.FORM['fastener']['size'][2]:
        for ty in fab.FORM['fastener']['type'][2]:
            assert plan('fastener',type=ty,size=s)['geometry']['diameter']==float(s[1:])
    for shape in ['U','L','Z']:
        v=plan('sheet',profile=shape);g=v['geometry']
        n=1 if shape=='L' else 2
        allowance=math.pi/2*(3+2*.42)
        assert math.isclose(g['flat_width'],100+42+32*(n-1)+allowance*n)
        assert v['documents']['dxf'].count('CIRCLE')==4
        assert v['documents']['dxf'].count('LINE')==4+n
        assert len(g['holes'])==4
    geom=plan('weldment')['geometry']
    assert len(geom['cuts'])==14
    assert math.isclose(geom['length']+14*2.5+sum(geom['scrap']),6000*len(geom['scrap']))
    assert all(x>=0 for x in geom['scrap'])
    print('Rattle plan and invalid parameters checked',flush=True)
    def body(kind,**p):
        spec=plan(kind,**p)
        reply=studio.dispatch('studio_preview',dict(id='testpiece',features=spec['features'],mesh=True))
        assert reply['ok'],(kind,p,reply.get('message'))
        assert reply['mesh']['flange']['positions']
        r=reply['report']
        assert r['valid'] and r['step']['valid']
        if kind in ('sheet','weldment'):assert math.isclose(spec['geometry']['expected_mm3'],r['volume_mm3'],rel_tol=1e-7)
        print(kind,p.get('type',p.get('profile','')),r['volume_mm3'],r['step']['volume_error_mm3'],flush=True)
        return r['volume_mm3']
    a=body('sheet',state='flat')
    b=body('sheet')
    assert b>a
    body('sheet',profile='L',angle=32)
    body('sheet',profile='Z',angle=112)
    body('sheet',hole=0)
    body('weldment')
    body('weldment',type='frame')
    body('weldment',type='stand')
    body('surface')
    body('surface',mode='ruled',profiles=[[120,90,0,0,0,0,'rectangle'],[90,75,120,20,0,10,'ellipse']])
    vol=body('surface',mode='ruled',profiles=[[80,80,0,0,0,0,'ellipse'],[80,80,100,0,0,0,'ellipse']],wall=0)
    assert math.isclose(vol,math.pi*40*40*100,rel_tol=1e-6)
    for ty in ['bolt','socket','nut','washer']:body('fastener',type=ty)
    draft=plan('sheet')['features']
    draft.append(dict(op='cut',shape='cylinder',diameter=20,z=-1,h=6))
    made=studio.dispatch('studio_commit',dict(id='formed',features=draft))
    assert made['ok'],made
    assert math.isclose(b-made['report']['volume_mm3'],math.pi*100*2,rel_tol=1e-6)
    assert studio.dispatch('studio_verify',dict(id='formed'))['ok']
    draft[0]['params']['width']=125
    updated=studio.dispatch('studio_commit',dict(id='formed',base=made['revision'],features=draft))
    assert updated['ok'] and updated['revision']=='P0002',updated
    restored=studio.dispatch('studio_restore',dict(id='formed',base='P0002',revision='P0001'))
    assert restored['ok'] and restored['features'][0]['params']['width']==100
    print('PASS fabrication versioned edit, STEP readback, restore',flush=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        studio.ROOT=Path(tmp)/'studio'
        run()

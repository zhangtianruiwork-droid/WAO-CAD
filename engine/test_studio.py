"""Offline acceptance checks for studio.py. Run with an OCP-capable Python."""
from pathlib import Path
import math
import os
import tempfile
import zipfile
import studio

SAMPLE = [
    dict(op='add',shape='box',w=150,d=90,z=0,h=12),
    dict(op='fillet',radius=10,edges='vertical'),
    dict(op='add',shape='cylinder',diameter=66,z=12,h=18),
    dict(op='cut',shape='cylinder',diameter=36,z=-1,h=32),
    dict(op='cut',shape='cylinder',diameter=48,z=23,h=8),
    *[dict(op='cut',shape='cylinder',diameter=10,x=-59,y=y,z=-1,h=14,
        pattern=dict(type='linear',count=2,dx=118,dy=0)) for y in (-30,30)],
    dict(op='cut',shape='cylinder',diameter=4,x=28.5,y=0,z=15,h=16,
         pattern=dict(type='polar',count=6,cx=0,cy=0)),
]
REVOLVE = [dict(op='add',shape='revolve',points=[[0,0],[8,0],[8,3],[6,5],[0,5]])]
POLYGON = [dict(op='add',shape='polygon',h=20,points=[[0,0],[8,0],[8,3],[6,5],[0,5]])]

def call(cmd,valid=True,**args):
    result=studio.dispatch('studio_'+cmd,args)
    assert result['ok']==valid, (cmd, result.get('message'), list(result))
    return result

def run():
    assert call('list')['projects']==[]
    for value in ['../abc','com1','con','a b','x/y','my.project','xx\\w','A'*320]:
        call('commit',False,id=value,features=SAMPLE)
    for features in [
        [],[dict(op='cut',shape='box',w=10,d=10,h=10)],
        [dict(op='add',shape='box',w=-1,d=2,h=4)],
        [dict(op='add',shape='box',w=True,d=2,h=4)],
        [dict(op='add',shape='polygon',h=1,points=[[0,0],[5,5],[0,5],[5,0]])],
        [dict(op='add',shape='cylinder',h=1,diameter=5,pattern=dict(type='linear',count=33,dx=2,dy=1))],
        [*POLYGON,dict(op='add',shape='cylinder',diameter=2,h=6,x=45)],
        [*POLYGON,dict(op='cut',shape='cylinder',diameter=2,h=6,x=45)],
    ]:
        call('commit',False,id='base',features=features)
    assert call('list')['projects']==[]
    view=call('preview',id='plate',name='预览',features=SAMPLE,mesh=True)
    assert view['revision'] is None and view['mesh']['flange']['positions']
    assert call('list')['projects']==[]
    first=call('commit',id='plate',name='安装座',features=SAMPLE)
    assert first['revision']=='P0001'
    expected=12*(150*90-(4-math.pi)*100)+math.pi*(33**2*18-18**2*23-24**2*7-5**2*4*12-2**2*6*15)
    assert math.isclose(first['report']['volume_mm3'],expected,rel_tol=1e-6)
    assert first['report']['step']['valid'] and len(first['report']['trace'])==15
    assert call('commit',False,id='plate',features=SAMPLE)['code']=='REVISION_CONFLICT'
    second=call('commit',id='plate',base='P0001',features=POLYGON)
    assert second['revision']=='P0002' and math.isclose(second['report']['volume_mm3'],760)
    call('restore',False,id='plate',base='P0001',revision='P0002')
    third=call('restore',id='plate',base='P0002',revision='P0001')
    assert third['features']==SAMPLE and third['revision']=='P0003' and third['source']=='P0001'
    assert len(call('inspect',id='plate')['history'])==3
    assert call('inspect',id='plate',revision='P0002')['features']==POLYGON
    assert call('verify',id='plate')['step']['valid']
    for f,path in call('exports',id='plate')['files'].items():
        assert Path(path).stat().st_size>0
        if f=='project.zip':
            with zipfile.ZipFile(path) as z: assert sorted(z.namelist())==sorted(studio.FILES[:-1])
    rev=call('commit',id='other',features=REVOLVE)
    assert math.isclose(rev['report']['volume_mm3'],math.pi*(8**2*3+2*(8**2+8*6+6**2)/3),rel_tol=1e-6)
    assert [item['id'] for item in call('list')['projects']]==['other','plate']
    print('Studio tests passed.', first['report']['volume_mm3'], first['report']['step']['volume_error_mm3'])

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        studio.ROOT=Path(tmp)/'studio'
        run()


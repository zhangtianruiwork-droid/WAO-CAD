"""Run with runtime/python.exe -B -X utf8 engine/test_assembly3.py."""
import math, os, tempfile, zipfile, hashlib, json
from pathlib import Path
from copy import deepcopy

def run():
    import assembly3 as a, studio
    def call(op,good=True,**kw):
        v=a.dispatch('asm_'+op,dict(actor='test',**kw))
        assert v['ok']==good,(op,v.get('message'))
        return v
    for pid,feat in [('block',dict(op='add',shape='box',w=40,d=24,h=8)),('pin',dict(op='add',shape='cylinder',diameter=6,h=14))]:
        r=studio.dispatch('studio_commit',dict(id=pid,name='测试件',features=[feat]))
        assert r['ok'],r
    b=dict(key='ground',part='block',revision='P0001',rpy=[0,0,90],xyz=[50,0,0])
    p=dict(key='pin',part='pin',revision='P0001',mate=dict(parent='ground',type='slider',target=[6,2,8]),
           pattern=dict(type='linear',count=3,delta=[11,0,0]),drive=dict(field='z',start=-2,end=2,steps=3))
    parts=[p,b]
    first=call('solve',instances=parts)['plan']
    assert first['dof']==[1,0]
    assert math.dist(first['pose']['matrices'][1][3::4],[48,17,8])<1e-8
    for mode,dof in [('rigid',0),('hinge',1),('planar',3),('coaxial',2),('ball',3),('slider',1)]:
        item=deepcopy(p)
        del item['drive']
        item['mate'].update(type=mode,local=[0,0,90],pivot=[1,2,3],axis=[0,-90,0])
        plan=call('solve',instances=[b,item])['plan']
        assert plan['total_dof']==dof
        m=plan['pose']['matrices'][1]
        moved=[sum(m[4*i+j]*v for j,v in enumerate([1,2,3,1])) for i in range(3)]
        assert math.dist(moved,[48,6,8])<1e-8
    call('solve',False,instances=[dict(p,xyz=[1,0,0]),b])
    call('solve',False,instances=[p,dict(b,mate=dict(type='rigid',parent='pin'),xyz=[0,0,0],rpy=[0,0,0])])
    call('solve',False,instances=[dict(p,part='../unsafe'),b])
    call('solve',False,instances=[dict(b,revision='../unsafe')])
    many=call('solve',instances=[dict(b,pattern=dict(type='linear',count=512,delta=[60,0,0]))])['plan']
    assert len(many['order'])==512 and not many['pose']['pairs']
    call('solve',False,instances=[dict(b,pattern=dict(type='linear',count=513,delta=[60,0,0]))])
    ring=call('solve',instances=[dict(b,pattern=dict(type='polar',count=4,center=[0,0,0]))])['plan']
    assert math.dist(ring['pose']['matrices'][1][3::4],[0,50,0])<1e-8
    print('mates, tilted datum, reverse reference, locked DOF and 512 instances validated',flush=True)
    preview=call('preview',instances=parts)
    assert not preview['saved'] and not call('list')['projects']
    expected=math.pi*9*2
    report=preview['report']
    assert not report['collisions']
    assert len(report['frames'][0]['collisions'])==2
    assert math.isclose(report['frames'][0]['collisions'][0]['volume_mm3'],expected,abs_tol=1e-6)
    assert not report['frames'][1]['collisions'] and not report['frames'][2]['collisions']
    print('analytic swept penetration',expected,'mm3',flush=True)
    x=call('commit',id='rig',name='轴配合测试',instances=parts)
    assert x['report']['status']=='interference' and x['report']['step']['solids']==4
    assert x['revision']=='A0001' and x['plan']['bom'][0]['count']==3
    assert call('commit',False,id='rig',instances=parts)['code']=='REVISION_CONFLICT'
    files=call('exports',id='rig')['files']
    for name,path in files.items():assert Path(path).exists(),name
    with zipfile.ZipFile(files['project.zip']) as f:
        assert len(f.namelist())==8 and f.testzip() is None
    assert call('verify',id='rig')['step']['valid']
    y=call('commit',id='rig',base='A0001',instances=[b])
    assert y['revision']=='A0002' and y['report']['status']=='clear_at_samples'
    restored=call('restore',id='rig',revision='A0001',base='A0002')
    assert restored['instances']==parts and restored['revision']=='A0003'
    assert len(call('inspect',id='rig')['history'])==3
    Path(files['assembly.step']).write_bytes(b'corrupt')
    call('verify',False,id='rig',revision='A0001')
    assert call('verify',id='rig')['step']['valid']
    print('PASS XDE export, STEP readback, source files, BOM, archive, revisions and tamper rejection',flush=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        os.environ['WAO_DATA']=temp
        run()

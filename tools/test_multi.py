"""EXE acceptance test. Uses a disposable project store and the public HTTP routes."""
import io
import json
import math
import sys
import tempfile
import zipfile
from pathlib import Path
from test_studies import api, server, mount, study, ARTIFACTS, rows, close, vec

ARTIFACTS['multi']={'nodes.csv','history.csv','field.json','elements.csv'}

def run(home,part,**options):
    v,blobs=study(home,part,'multi',options)
    s=v['summary']
    grid=json.loads(blobs['field.json'])
    thermal=s['thermal']
    electric=s['electrical']
    history=rows(blobs['history.csv'])
    nodes=rows(blobs['nodes.csv'])
    cells=rows(blobs['elements.csv'])
    assert len(history)==thermal['steps']+1
    assert len(nodes)==s['nodes']+1
    assert len(cells)==s['cells']+1
    for name in ['temperature','voltage','coords','displacement']:
        assert len(grid[name])==s['nodes']
    for name in ['cells','stress','flux','current','joule']:
        assert len(grid[name])==s['cells']
    for j,row in enumerate(nodes[1:]):
        assert int(row[0])==j+1
        vec(list(map(float,row[1:])),grid['coords'][j]+[grid['voltage'][j],grid['temperature'][j]]+grid['displacement'][j])
    for j,row in enumerate(cells[1:]):
        assert int(row[0])==j+1
        vals=list(map(float,row[1:]))
        vec([math.hypot(*vals[3:6]),vals[6],math.hypot(*vals[7:10]),vals[-1]],
            [grid['current'][j],grid['joule'][j],grid['flux'][j],grid['stress'][j]])
    for row in history[1:]:
        time,low,high,mean,p_in,cold,hot,conv,storage,residual,rad,joule,amps,it,delta,qte=map(float,row)
        close(p_in-cold-hot-conv-rad-storage,residual)
        assert abs(residual)<1e-5 and low-1e-9<=mean<=high+1e-9
    vec([time,low,mean,high],thermal['history'][-1])
    close(max(grid['temperature']),thermal['max_C'])
    close(min(grid['temperature']),thermal['min_C'])
    close(max(grid['stress']),s['max_von_mises_MPa'])
    close(sum(grid['joule'])*math.prod(s['step_mm']),electric['joule_W'])
    close(electric['volts']*electric['amps'],electric['joule_W'])
    assert electric['current_balance_A']<1e-5
    assert max(thermal['relative_residual'],electric['relative_residual'],s['relative_residual'])<=1e-7
    assert thermal['max_balance_error_W']<1e-5
    vec(s['reaction_N'],[-f for f in s['force_N']],0.003)
    return s,grid,v

def checks(home):
    assert 'eng_multi' in api('eng_describe')
    rod=api('studio_commit',id='rod',features=[dict(op='add',shape='box',w=40,d=10,h=10)])
    part=dict(id=rod['id'],revision=rod['revision'])
    x0=rod['report']['bbox'][0]
    mat=dict(resolution=16,material='steel',poisson=0,young=200000,k=50,alpha=12,
             density=7800,cp=500,h=0,sigma=1e7)
    s,g,_=run(home,part,**mat,watts=1.25,compare=True)
    for p,t in zip(g['coords'],g['temperature']):
        close(t,20+(p[0]-x0)*.25)
    vec(s['tip_mm'][:1],[.0024],1e-8)
    close(s['thermal']['root_out_W'],1.25)
    assert s['mesh_check']['temperature_change_pct']<1e-4
    print('Rod conduction and expansion:',s['thermal']['max_C'],'C,',s['tip_mm'][0],'mm')
    s,g,_=run(home,part,**mat,tip=20,amps=1000,fixed='+X')
    close(s['electrical']['ohm'],4e-5,1e-10)
    close(s['electrical']['joule_W'],40)
    close(s['thermal']['root_out_W'],20)
    close(s['thermal']['tip_out_W'],20)
    for p,t,v in zip(g['coords'],g['temperature'],g['voltage']):
        x=p[0]-x0
        close(t,20+.1*x*(40-x))
        close(v,.04-.001*x)
    for j in g['current']:
        close(j,10)
    print('DC reversal, Joule heating and two thermostats:',s['electrical']['joule_W'],'W,',s['thermal']['max_C'],'C')
    s,g,_=run(home,part,**mat,tip=100,duration=40,steps=60)
    xmid=min(range(len(g['coords'])),key=lambda i:abs(g['coords'][i][0]-x0-20))
    exact=60-160/math.pi*math.exp(-math.pi**2*50*40/(7800*500*.04**2))
    close(g['temperature'][xmid],exact,.3,0)
    assert s['thermal']['storage_W']>0
    print('Transient midplane:',g['temperature'][xmid],'vs Fourier',exact)
    s,g,_=run(home,part,**mat,watts=0,force=[1000,0,0])
    close(s['max_von_mises_MPa'],10,1e-5)
    close(s['tip_mm'][0],.002,1e-8)
    close(s['strain_energy_Nmm'],1,1e-6)
    s,g,_=run(home,part,**mat,watts=0)
    close(s['max_von_mises_MPa'],0)
    close(s['max_displacement_mm'],0)
    # Kirchhoff transform for k(T) in a 1D flux-driven bar.
    s,g,_=run(home,part,**mat,watts=1.25,k_tc=.01)
    rise=s['thermal']['max_C']-20
    close(rise+.005*rise**2,10)
    # Temperature-dependent resistance with a current source.
    s,g,_=run(home,part,**mat,tip=20,amps=1000,rho_tc=.004)
    exact=20+(1/math.cos(math.sqrt(.0008)*20)-1)/.004
    close(s['thermal']['max_C'],exact,.1,0)
    assert s['electrical']['joule_W']>40
    print('DC feedback: center',s['thermal']['max_C'],'C vs',exact,'C')
    # Same reference drop, now voltage-controlled, so dissipated power decreases.
    s,g,_=run(home,part,**mat,tip=20,volts=.04,rho_tc=.004)
    assert s['coupling']['voltage_controlled'] and 0<s['electrical']['joule_W']<40
    s,g,_=run(home,part,**mat,root=60,tip=60,young_tc=-.001,restrained=True)
    assert s['coupling']['restrained'];vec(s['tip_mm'],[0,0,0])
    s,g,_=run(home,part,**mat,watts=0,duration=.01,steps=1,thermoelastic=True,force=[1000,0,0])
    te=293.15*12e-6*1e7/(7800*500+3*293.15*200e9*(12e-6)**2)
    close(20-g['temperature'][g['loaded'][0]],te,1e-5)
    assert s['coupling']['thermoelastic_W']<0 and s['coupling']['iterations']>1
    print('Reversible cooling',20-g['temperature'][g['loaded'][0]],'K vs',te,'K')
    s,g,_=run(home,part,**mat,watts=5,amps=700,rho_tc=.004,k_tc=.002,young_tc=-.0003,
              emissivity=.7,thermoelastic=True,duration=50,steps=4,refine_time=True)
    assert s['coupling']['refinement']['fine_steps']==8 and len(g['thermal_frames'])==4
    assert s['coupling']['radiation_W']>0 and s['coupling']['max_update_K']<=1e-7
    vec(g['thermal_frames'][-1][1],g['temperature'],1e-5)
    before=api('eng_runs',**part)
    bad=[dict(resolution=0),dict(poisson=.5),dict(force=[1,2]),dict(fixed='Y'),
         dict(duration=0,steps=2),dict(duration=10,steps=61),dict(duration=.0001),
         dict(compare='yes'),dict(sigma=0,amps=1),dict(root=-274),dict(ambient='20'),
         dict(watts=1,tip=10),dict(k=-1),dict(power=3),dict(material='unknown'),
         dict(amps=10000,sigma=.01),dict(resolution=15.2)]
    bad.extend([dict(amps=1,volts=.004),dict(thermoelastic=True),dict(restrained=True,force=[0,0,1]),
                dict(duration=30,steps=31,refine_time=True),dict(rho_tc=.21),dict(emissivity=1.01),
                dict(young_tc=-.02,root=100,tip=100),dict(k_tc=-.02,root=100,tip=100)])
    for opts in bad:
        api('eng_multi',False,**part,options=opts)
    assert api('eng_runs',**part)==before
    real=api('studio_commit',id='mount',features=mount())
    mount_id=dict(id=real['id'],revision=real['revision'])
    s,g,v=run(home,mount_id,resolution=24,material='steel',fixed='-X',force=[0,0,-60],
              compare=True,amps=125,watts=5,h=10,duration=60,steps=16)
    assert s['thermal']['convection_W']>0 and s['electrical']['joule_W']>0
    assert s['mesh_check'] and s['thermal']['steps']==16 and s['max_displacement_mm']>0
    print('Mount:',s['cells'],'cells,',s['thermal']['max_C'],'C,',s['thermal']['max_balance_error_W'],'W error',
          s['electrical']['joule_W'],'W Joule,',s['max_von_mises_MPa'],'MPa,',s['reaction_N'],'N')
    print('Mesh sensitivity:',s['mesh_check'])
    key=dict(**mount_id,job=v['job'])
    # Deliberate edit confined to the disposable test tree.
    path=Path(v['folder'])/'history.csv'
    data=path.read_bytes()
    path.write_bytes(data+b'\n')
    assert 'history.csv' in api('eng_verify',False,**key)['changed']
    path.write_bytes(data)
    assert api('eng_verify',**key)['source_match']
    return key

if __name__=='__main__':
    exe=Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix='axis-multi-') as t:
        home=Path(t).resolve()
        with server(exe,home):
            key=checks(home)
        with server(exe,home):
            assert api('eng_inspect',**key)['mode']=='multi'
            assert api('eng_verify',**key)['source_match']
        print('PASS multi. Analytic fields, errors, exports, mount, history and reopen.')


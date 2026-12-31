"""Independent, packaged EXE or worker tests against actual saved SLDPRT files.

  python -B -X utf8 tools/test_native_parts6.py target/parts6-... --exe path/to/WAO.exe --report target/check.json
  runtime/python.exe -B -X utf8 tools/test_native_parts6.py target/parts6-...
  To require all thickness edits and export each new primary to a fresh
  directory, add --extended-edits --edited target/changed-parts

Use fixture_parts6.py --run only on the reference machine to obtain test data.
The tests themselves use the Rust decoder and OCCT, never the reference SDK.
"""
import argparse,hashlib,io,json,math,subprocess,sys,tempfile,zipfile
from pathlib import Path
from urllib.parse import quote
ROOT=Path(__file__).resolve().parents[1]

def near(a,b,abs_tol=1e-5,rel_tol=1e-9):
    assert math.isfinite(a) and math.isclose(a,b,rel_tol=rel_tol,abs_tol=abs_tol),(a,b)

def source_info(folder):
    ref=json.loads((folder/'reference.json').read_bytes())
    names=['Turn','Tube','Round','Bevel','Row','Ring','Link2','Linked','Through','Mid']
    if 'Independent' in ref:names=['Independent','Constant']
    assert ref['ok'] and all(isinstance(ref[key],dict) for key in names)
    return [(key,folder/key/(key+'.SLDPRT'),ref[key]) for key in names]

def inspect_result(key,model,ref):
    assert model['ok'] and model['solids']==1 and model['step_error_mm3']<1e-4
    near(model['volume'],ref['volume'])
    near(model['area'],ref['area'])
    assert model['triangles']>0 and sum(model['surface_counts'].values())==model['faces']
    ops=model['operations']
    assert len({r['id'] for r in ops})==len(ops)
    near(sum(r['delta'] for r in ops),model['volume'])
    last=ops[-1]
    if key in ('Turn','Tube'):
        assert last['kind']=='revolve'
        near(last['angle_rad'],math.pi/2 if key=='Turn' else math.tau)
        if key=='Tube':assert model['features'][0]['shape']=='revolve'
        else:assert model['centroid_mm'][2]<0
    elif key in ('Round','Bevel'):
        assert last['kind']==('fillet' if key=='Round' else 'chamfer')
        assert last['edges'][0]['parent']==ops[0]['id']
        near(last['edges'][0]['size_mm'],3.)
        assert model['centroid_mm'][0]<0 and model['centroid_mm'][1]<0
    elif key in ('Row','Ring'):
        array=last['pattern']
        assert array['seeds']==[ops[1]['id']] and model['features'][-1]['pattern']
        assert array['count']==(3 if key=='Row' else 6)
        if key=='Ring':
            # The independently saved native SW-MassProp has a slight
            # eccentricity. A forced concentric pattern has the same volume.
            near(model['centroid_mm'][0],-0.0047420687031,1e-7)
            for a,b in zip(model['inertia_mm5'],[24229296.5637,24229257.7305,47059766.4484,0.,0.,0.]):
                near(a,b,1.,5e-8)
        else:near(array['step_mm'][0],24)
    elif key in ('Link2','Linked','Independent'):
        eq=model['equations']
        assert len(eq)==1 and len(eq[0]['refs'])==1 and not eq[0]['changed']
        assert eq[0]['id'] in last['parameters']
        near(eq[0]['value'],14 if key=='Linked' else 6)
    elif key=='Through':assert last['through_all']
    elif key=='Mid':
        assert last['span']=='symmetric'
        near(model['bbox'][2],-6)
        near(model['bbox'][5],6)
    return dict(volume=model['volume'],area=model['area'],
                volume_error=abs(model['volume']-ref['volume']),area_error=abs(model['area']-ref['area']),
                step_error_mm3=model['step_error_mm3'],operations=[r['kind'] for r in ops],
                equations=model['equations'],triangles=model['triangles'])


def digest(data):
    return hashlib.sha256(data).hexdigest()

def check_formula_text(key,r):
    # Independent transcription of Unicode equation records in Config-0 of
    # these reference documents. Spaces, quotes and units are significant.
    originals={
        'Link2':['"D1@Seed" = "D1@AxisBase" / 2'],
        'Linked':['"WallA"=7mm','"D1@AxisBase"="WallA" * 2'],
        'Constant':['"D1@Seed"=3mm + 3mm'],
        'Independent':['"PocketA"=3mm','"D1@Seed"="PocketA" * 2'],
    }
    if key not in originals:return []
    eq=r['nativeEquations']
    assert sorted(row['text'] for row in eq)==sorted(originals[key]),(key,eq)
    dims={d['name']:d for d in r['dimensions']}
    for row in eq:
        lhs=row['text'].split('"')[1]
        assert row['target']==lhs and row['configuration']==0
        if '@' in lhs:
            assert not dims[lhs]['editable']
            assert dims[lhs]['sourceEquation']==row['text']
    return eq

def test_writeback(t,request,key,path,ident,report,edited):
    # Independent matching of cached Parasolid integral, rebuilt OCCT shape,
    # read-after-commit and a brand new project containing only the SLDPRT.
    source=path.read_bytes()
    height=13 if key in ('Row','Ring') else 16
    edit=dict(type='dimension',name='D1@AxisBase',value=height)
    changed=t.api('native_commit',id=ident,base='N0001',edit=edit)
    assert changed['verified'] and changed['revision']=='N0002' and changed['engine']=='rust'
    assert not changed['stale'] and changed['cache']['status']=='refreshed'
    volume={'Round':16*(3200-9*(1-math.pi/4)),'Bevel':16*(3200-4.5),
            'Mid':16*3200,'Independent':16*3200-9*math.pi*6,'Constant':16*3200-9*math.pi*6,
            'Through':16*(3200-9*math.pi),'Row':13*(3200-27*math.pi),
            'Ring':13*math.pi*(1600-54)}[key]
    assert t.http('/native/'+ident+'/N0001/primary')[2]==source
    saved=t.http('/native/'+ident+'/N0002/primary')[2]
    assert saved!=source and digest(saved)==changed['hashes'][path.name]
    new_id=ident+'again'
    request('/native-upload',saved,**{'X-Project':new_id,'X-File':quote(path.name)})
    again=request('/native-open',dict(id=new_id,file=path.name,files=[path.name]))
    assert again['hashes'][path.name]==digest(saved)
    for r in (changed,again):
        assert check_formula_text(key,r)==report['nativeEquations']
        assert not r['stale']
        near(r['nativeVolume'],volume)
        near(r['rebuild']['volume'],volume)
        assert r['rebuild']['step_error_mm3']<1e-4
        near(next(v['value'] for v in r['dimensions'] if v['name']=='D1@AxisBase'),height)
        if key=='Mid':
            near(r['rebuild']['bbox'][2],-8)
            near(r['rebuild']['bbox'][5],8)
        if key=='Independent':
            eq=r['rebuild']['equations']
            assert len(eq)==1 and not eq[0]['changed']
            assert eq[0]['text']==report['equations'][0]['text']
            assert len(eq[0]['refs'])==1 and eq[0]['value']==6.
    t.api('native_commit',False,id=ident,base='N0001',edit=edit)
    assert t.api('native_verify',id=ident)['hashes']
    report.update(edited_volume=volume,edited_height=height,reopened_volume=again['nativeVolume'],edited_sha256=digest(saved))
    if edited:
        with (edited/path.name).open('xb') as fp:fp.write(saved)
    print('PASS SLDPRT WRITE',key,volume,flush=True)

def packaged(exe,cases,extended,edited):
    sys.path.insert(0,str(ROOT/'tools'))
    import test_studies as t
    from test_native import request
    results=dict(exe_sha256=digest(exe.read_bytes()),tests={})
    if edited:
        edited.mkdir(exist_ok=True,parents=True)
        if any(edited.iterdir()):raise RuntimeError('--edited requires an empty output directory')
    with tempfile.TemporaryDirectory(prefix='axis6-parts-',ignore_cleanup_errors=True) as td,t.server(exe,Path(td)):
        home=Path(td)
        for p in home.glob('app-*/engine/SwBridge.exe'):p.rename(p.with_suffix('.disabled'))
        assert not list(home.rglob('SwBridge.exe')) and list(home.rglob('wao-io.exe'))
        for key,path,ref in cases:
            source=path.read_bytes()
            ident='test'+key.lower()
            headers={'X-Project':ident,'X-File':quote(path.name)}
            request('/native-upload',source,**headers)
            r=request('/native-open',dict(id=ident,file=path.name,files=[path.name]))
            assert r['engine']=='rust' and r['revision']=='N0001'
            assert r.get('rebuild',{}).get('ok'),(key,r.get('rebuildWarning'))
            report=inspect_result(key,r['rebuild'],ref)
            report['nativeEquations']=check_formula_text(key,r)
            base='/native/'+ident+'/N0001/'
            assert t.http(base+'primary?download')[2]==source
            zdata=t.http(base+'package.zip?download')[2]
            with zipfile.ZipFile(io.BytesIO(zdata)) as z:
                assert z.testzip() is None and z.read(path.name)==source
                for file,sha in r['hashes'].items():assert digest(z.read(file))==sha
                assert z.read('WAO.step').startswith(b'ISO-10303-21;')
                assert len(json.loads(z.read('preview.json'))['triangles'])==report['triangles']
                assert z.read('design.json')==t.http(base+'design.json')[2]
                assert check_formula_text(key,json.loads(z.read('summary.json')))==report['nativeEquations']
                ir=json.loads(z.read('design.json'))['design']
                params={p['id']:p for p in ir['parameters']}
                for eq in report['equations']:
                    definition=params[eq['id']]['definition']
                    assert definition['kind']=='expression'
                    assert all(k in params for k in eq['refs'])
                    assert all(k in json.dumps(definition) for k in eq['refs'])
            assert t.api('native_verify',id=ident)['hashes']
            failure=t.api('native_commit',False,id=ident,base='N0001',edit=dict(type='dimension',name='D1@AxisBase',value=0))
            if key in ('Linked','Link2','Independent','Constant'):
                dim='D1@AxisBase' if key=='Linked' else 'D1@Seed'
                t.api('native_commit',False,id=ident,base='N0001',edit=dict(type='dimension',name=dim,value=4))
                report['refused_driven_edit']=True
            if key=='Link2':
                # Updating the independent driver would change the dependent
                # depth. Refuse the commit until both values can be persisted.
                t.api('native_commit',False,id=ident,base='N0001',edit=dict(type='dimension',name='D1@AxisBase',value=16))
                report['refused_partial_equation_update']=True
            assert t.api('native_inspect',id=ident)['revision']=='N0001'
            assert t.http(base+'package.zip?download')[2]==zdata
            assert source==path.read_bytes()
            report.update(sha256=digest(source),cache=r.get('cache'),refused_invalid_edit=not failure['ok'])
            if key in ('Round','Bevel') or extended and key in ('Mid','Independent','Constant','Through','Row','Ring'):
                test_writeback(t,request,key,path,ident,report,edited)
            results['tests'][key]=report
            print('PASS EXE',key,report['volume_error'],report['area_error'],flush=True)
    return results

def change(d,key):
    def tagged(kind):
        return next(v['definition']['operation']['value'] for v in d['features'] if v['definition']['operation']['kind']==kind)
    def set_param(p,val):
        # Mutate the copied IR only. Raw-file writeback uses a separate gate.
        p['value']['value']=float(val)
        if p['definition']['value']['kind']=='neutral':
            unit='deg' if p['kind']['value']['angle'] else 'mm'
            p['definition']['value']['value']['text']=str(math.degrees(val) if unit=='deg' else val)+'['+unit+']'
    def param(ref):
        return next(p for p in d['parameters'] if p['id']==ref['value'])
    def base():
        return param(tagged('extrude')['span']['end']['value'])
    if key in ('Turn','Tube'):
        set_param(param(tagged('revolve')['span']['end']['value']),math.pi)
        return math.pi*(18**2-5**2)*15
    if key in ('Round','Bevel'):
        set_param(base(),16)
        if key=='Round':
            set_param(param(tagged('fillet')['sets'][0]['section']['size']['value']),4)
            return 16*(3200-(1-math.pi/4)*16)
        set_param(param(tagged('chamfer')['sets'][0]['size']['value']['distance']),4)
        return 16*(3200-8)
    if key in ('Linked','Independent'):
        set_param(next(p for p in d['parameters'] if 'owner' not in p),4.)
        return 3200*8 if key=='Linked' else 38400-9*math.pi*8
    if key=='Link2':
        set_param(base(),16)
        return 3200*16-9*math.pi*8
    if key in ('Ring','Row'):
        layout=tagged('pattern')['layout']['value']
        run=layout['angular'] if key=='Ring' else layout['first']['run']
        n=5 if key=='Ring' else 2
        count=param(run['spacing']['value']['count'])
        count['value']['value']=n
        count['definition']['value']['value']['tokens'][0]['value']=str(n)
        return ((math.pi*40**2 if key=='Ring' else 3200)-n*math.pi*3**2)*12
    if key=='Through':
        set_param(base(),40)
        return 40*(3200-9*math.pi)
    if key=='Constant':
        set_param(base(),16)
        return 16*3200-6*9*math.pi
    assert key=='Mid'
    set_param(param(tagged('extrude')['span']['amount']),16)
    return 16*3200

def worker(cases):
    sys.path.insert(0,str(ROOT/'engine'))
    import native_model
    results=dict(tests={})
    for key,path,ref in cases:
        source=path.read_bytes()
        with tempfile.TemporaryDirectory(prefix='axis6-rebuild-') as td:
            work=Path(td)
            target=work/path.name
            target.write_bytes(source)
            req=dict(folder=td,file=path.name)
            res=json.loads(subprocess.check_output([ROOT/'engine/wao-io.exe'],input=json.dumps(req).encode(),timeout=45))
            assert res['ok'] and source==target.read_bytes()
            unedited=(work/'design.json').read_bytes()
            model=native_model.rebuild(work)
            report=inspect_result(key,model,ref)
            report['nativeEquations']=check_formula_text(key,res)
            assert (work/'design.json').read_bytes()==unedited
            changed=json.loads(unedited)
            expected=change(changed['design'],key)
            (work/'design.json').write_bytes(json.dumps(changed).encode())
            after=native_model.rebuild(work)
            near(after['volume'],expected)
            assert after['step_error_mm3']<1e-4 and abs(after['volume']-model['volume'])>10
            assert target.read_bytes()==source and path.read_bytes()==source
            if key in ('Linked','Link2','Independent'):
                assert after['equations'][0]['changed']
                near(after['equations'][0]['value'],8.)
            report.update(sha256=digest(source),edited_ir_volume=after['volume'],edited_ir_error=abs(after['volume']-expected))
            results['tests'][key]=report
            print('PASS OCCT',key,report['volume_error'],report['area_error'],report['edited_ir_error'],flush=True)
    return results

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('fixtures',type=Path,nargs='+')
    ap.add_argument('--exe',type=Path)
    ap.add_argument('--report',type=Path)
    ap.add_argument('--extended-edits',action='store_true',help='Require all eight native thickness edits')
    ap.add_argument('--edited',type=Path,help='New or empty directory for verified edited SLDPRT files')
    args=ap.parse_args()
    cases=[case for f in args.fixtures for case in source_info(f.resolve())]
    if args.edited and not args.exe:ap.error('--edited requires --exe')
    result=packaged(args.exe.resolve(),cases,args.extended_edits,args.edited) if args.exe else worker(cases)
    if args.report:args.report.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')


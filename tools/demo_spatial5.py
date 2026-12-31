"""python -B -X utf8 tools/demo_spatial5.py <5.0 EXE> <empty output directory>"""
import csv,hashlib,io,json,math,re,sys,tempfile,zipfile
from copy import deepcopy
from pathlib import Path
from test_studies import api,server

def sha(b):return hashlib.sha256(b).hexdigest()

def collect(call,home,exe_sha):
    """Only return verified in-memory artifacts. No environment-specific paths."""
    data={}
    def put(name,blob):
        assert name not in data and '..' not in name and '\\' not in name
        assert re.fullmatch(r'[\w-]+(?:/[\w-]+)*\.(?:csv|json|step|txt|zip)',name)
        if isinstance(blob,str):blob=blob.encode('utf8')
        low=blob.lower()
        if not name.endswith('.zip'):
            assert not re.search(rb'[a-z]:[\\/]|/users/|/home/|administrator|appdata\\|axis-space-release-|\.codex[\\/]',low),name
        assert blob,name
        data[name]=blob
    def doc(k,obj):put(k,json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    examples=call('asm_describe')['spatial']['examples']
    p=deepcopy(examples['compound'])
    doc('kinematics.json',p)
    first=call('asm_linkage',params=p)
    assert first['summary']['missing']==0 and first['summary']['singular']==0 and len(first['members'])==5
    p['bindings']={}
    parts={}
    for m in first['members']:
        pid='space-'+m['key']
        args=dict(id=pid,name='空间机构 · '+m['key'],features=m['features'])
        rev=call('studio_commit',**args)['revision']
        check=call('studio_verify',id=pid,revision=rev)
        assert check['step']['valid']
        root=home/'projects'/'studio'/pid/rev
        payload=(root/'part.step').read_bytes()
        prefix='parts/'+m['key']+'/'
        doc(prefix+'design.json',args)
        doc(prefix+'readback.json',check)
        put(prefix+'part.step',payload)
        parts[pid+'-'+rev+'.step']=sha(payload)
        p['bindings'][m['key']]=dict(part=pid,revision=rev,span=m['span'])
    args=dict(id='space-demo',name='双闭环 · 偏轴摇杆与斜导轨',params=p,note='初始设计 · 双球铰空间机构')
    saved=call('asm_linkage_commit',**args)
    ref=dict(id=saved['id'],revision=saved['revision'])
    readback=call('asm_verify',**ref)
    assert readback['step']['valid'] and readback['step']['solids']==5
    assert saved['report']['status']=='clear_at_samples'
    assert call('asm_inspect',**ref)['params']==p
    root=home/'projects'/'assemblies'/ref['id']/ref['revision']
    packed=(root/'project.zip').read_bytes()
    with zipfile.ZipFile(io.BytesIO(packed)) as arc:
        expected={'assembly.step','bom.csv','spec.json','plan.json','report.json','motion.csv','trace.csv'}
        assert arc.testzip() is None and len(arc.namelist())==len(expected)+len(parts)
        assert set(arc.namelist())==expected|{'components/'+k for k in parts}
        for name in expected:
            payload=arc.read(name)
            assert payload==(root/name).read_bytes()
            put(name,payload)
        report=json.loads(data['report.json'])
        assert report['step']['sha256']==sha(data['assembly.step'])
        plan=json.loads(data['plan.json'])
        assert len(plan['frames'])==p['checks']==len(report['frames'])
        for item in plan['bom']:
            k=item['part']+'-'+item['revision']+'.step'
            assert parts[k]==item['sha256']==sha(arc.read('components/'+k))
        sol=plan['mechanism']
        assert sol['spatial'] and len(sol['frames'])==p['drive']['steps']
        trace=list(csv.DictReader(io.StringIO(data['trace.csv'].decode('utf-8-sig'))))
        assert len(trace)==len(sol['frames'])*len(sol['labels'])
        for row in trace:
            assert row['status']=='ok' and row['point_dof']=='1' and row['locked_dof']=='0'
            f=sol['frames'][int(row['frame'])]
            assert math.isclose(float(row['torque_Nm'])*f['omega'],float(row['power_W']),abs_tol=1e-10)
    put('project.zip',packed)
    doc('design.json',args)
    doc('readback.json',readback)
    doc('release.json',dict(exe_sha256=exe_sha,archive_sha256=sha(packed),summary=sol['summary'],
        pose=p['pose'],pose_results=sol['frames'][p['pose']],components=parts))
    put('README.txt',"""WAO CAD 7.0　空间闭环机构示例

在「空间机构 → 设计 JSON」粘贴 kinematics.json 的全部内容，可重算并拖动时间轴。此文件没有零件库依赖。保存时会在本机建立简化杆件和滑块。
若希望复现同一编号的装配，请在空工作目录按任意顺序用 studio_commit 提交 parts 各子目录里的 design.json，再用 asm_linkage_commit 提交根目录的 design.json。工程 ZIP 中的 spec.json 与 plan.json 用于核查拓扑、参数、版本和求解结果。

曲柄在倾斜转轴上以 30 rpm 驱动第一级摇杆，第二级滑块沿三维斜导轨移动。输入为 0 至 360°，共 181 帧，静态 STEP 采用第 19 帧。trace.csv 含节点位置、速度、加速度及系统力矩，同一帧的系统数据在六个点上重复，请勿求和。motion.csv 对应静态姿态和另外 10 个干涉采样位置。
驱动力矩采用指定运动的逆动力学模型，均匀理想细杆、集中滑块和附加点质量。每根双球铰连杆另有一个无约束自旋自由度，不计自旋惯量。质量和力来自设计参数，不根据简化杆的体积推定。STEP 与干涉检查省略销轴、球铰、轴承和机架。采样间干涉与连续死点未经排除。请勿直接用于制造、驱动器选型或安全判定。
SHA256SUMS.txt 覆盖除自身之外的全部文件。release.json 记录本次生成用 EXE 和原始工程归档摘要。""")
    put('SHA256SUMS.txt',''.join(sha(data[k])+'  '+k+'\n' for k in sorted(data)))
    return data

def main(exe,out):
    if not __debug__:raise ValueError('Run without -O')
    if not exe.is_file():raise ValueError('AXIS 5 executable not found')
    out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()):raise ValueError('Choose an empty output directory')
    with tempfile.TemporaryDirectory(prefix='axis-space-release-') as t:
        home=Path(t)
        with server(exe,home):data=collect(api,home,sha(exe.read_bytes()))
    for name,blob in data.items():
        path=out/name
        path.parent.mkdir(exist_ok=True,parents=True)
        with path.open('xb') as f:f.write(blob)
        assert sha(path.read_bytes())==sha(blob),name
    print('PASS spatial compound, STEP, trace, OCCT poses, components, archive and checksums',len(data),'files')

if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit(__doc__)
    main(*[Path(x).resolve() for x in sys.argv[1:]])


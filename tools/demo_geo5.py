"""Build a portable NURBS and GD&T dossier with the released EXE.
Usage: python -B -X utf8 tools/demo_geo5.py WAO-CAD-7.0-x64.exe empty-folder
Only deterministic synthetic geometry and measurement fixtures are used.
"""
import hashlib, json, math, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from test_studies import api, server

def generate(exe,target):
    if not exe.is_file():raise FileNotFoundError(exe)
    target.mkdir(parents=True,exist_ok=True)
    if any(target.iterdir()):raise ValueError('目标目录必须为空')
    files={}
    def record(name,value):
        files[name]=(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
    def area(loop):
        return abs(sum(x*b-y*a for (x,y),(a,b) in zip(loop,loop[1:]+loop[:1])))*.5
    def verify(x,msg):
        if not x:raise RuntimeError(msg)
    with TemporaryDirectory(prefix='axis-geo5-') as tmp,server(exe,Path(tmp)):
        # A degree-2 rational cap split on U=0.5. The two halves have the same
        # V basis, share the edge and are swept along Z, then unioned by OCCT.
        origin=api('studio_describe')['nurbs']['example']
        joined=api('studio_surface',surface=origin,refine=['split',.5])['surface']
        joined['join']='G2'
        outline=[[-49,-34],[42,-34],[53,-22],[53,8],[42,29],[15,29],[4,21],[-45,21],[-52,15]]
        holes=[dict(center=[-24,0],diameter=9),dict(points=[[20,-8],[31,-8],[34,5],[19,5]]),
               dict(center=[-36,10],diameter=5),dict(center=[34,17],diameter=5)]
        clipped={**joined,'outline':outline,'holes':holes}
        expected=(area(outline)-area(holes[1]['points'])-math.pi*(4.5**2+2*2.5**2))*5
        prev=None
        name='双片检修罩'
        for i,(surface,note) in enumerate([(origin,'有理曲面毛坯'),(joined,'保形拆分并拼合'),(clipped,'外缘裁剪及四处开孔')],1):
            req=dict(id='access-cover',name=name,features=[dict(op='add',shape='nurbs',name=note,surface=surface)],note=note)
            if prev:req['base']=prev
            r=api('studio_commit',**req)
            part=dict(id=r['id'],revision=r['revision'])
            prev=r['revision']
            prefix='versions/'+prev+'/'
            verify(prev==f'P{i:04d}','版本序列不一致')
            check=api('studio_verify',**part)
            verify(check['step']['valid'],'STEP 回读失败')
            a=r['report']['surface']
            if i>1:
                verify(a['patch_count']==2 and a['seams'][0]['sampled']=='G2','接缝未通过采样')
            if i==3:
                verify(a['clipped'] and a['holes']==4 and math.isclose(r['report']['volume_mm3'],expected,rel_tol=1e-6),'投影面积或开孔体积不符')
            record(prefix+'design.json',req)
            record(prefix+'readback.json',check)
            paths=api('studio_exports',**part)['files']
            for f in ['part.step','part.stl','report.json','plan.json','spec.json']:
                files[prefix+f]=Path(paths[f]).read_bytes()
            print(prev,note,round(r['report']['volume_mm3'],6),'mm^3',flush=True)
        def study(mode,options,outputs):
            result=api('eng_'+mode,**part,options=options)
            verify(api('eng_verify',**part,job=result['job'])['ok'],'归档核验失败')
            folder=Path(result['folder'])
            for file in [*outputs,'input.json','result.json']:
                files[mode+'/'+file]=(folder/file).read_bytes()
            return result
        drawing=study('drawing',dict(title='双片检修罩 · 仿真演示',hidden=True,material='aluminum',note='合成案例，不作生产依据。'),['drawing.svg','drawing.dxf','elements.csv'])
        verify(drawing['summary']['scale']=='1:1','请重新标定索引锚点')
        # Synthetic readings in a fixture frame. Origin at the nominal centre
        # of the diameter-9 locating hole. A/B/C targets below are not real.
        datums=[
            dict(id='A',feature='夹具支承 · 模拟',targets=[[5,7,11],[5,8,11],[4,7,11]]),
            dict(id='B',feature='定位孔 · 模拟',anchor=[74.5,82.5],size=dict(type='hole',min=9,max=9.2,actual=9.1)),
            dict(id='D',feature='夹具侧向 · 模拟',targets=[[5,7,13],[5,9,13]]),
            dict(id='E',feature='夹具端向 · 模拟',targets=[[2,7,18]])]
        pattern=dict(kind='position',nominals=[[-12,10],[58,17]],points=[[-11.93,10,0],[58.06,17,0]],uncertainty=.002)
        frames=[
            dict(pattern,feature='模拟孔组 · 材料边界',tol=.05,refs=['A','B:M'],shift=True,anchor=[62.5,72.5]),
            dict(pattern,feature='模拟孔组 · 复合带',tol=.18,refs=['A','B'],anchor=[132.5,65.5],lower={'translate':True,'tol':.04,'refs':['A']}),
            dict(kind='position',feature='模拟左孔 · 目标找正',tol=.05,refs=['A','D','E'],setup='321',basic=[-12,10],points=[[-5,-4.977,11]],uncertainty=.006)]
        opts=dict(drawing=drawing['job'],standard='ISO',datums=datums,frames=frames,note='实测字段为合成测试值。三个算例独立演示，不是产品规范。')
        study_result=study('gdt',opts,['tolerance.svg','inspection.csv','controls.json'])
        rows=study_result['summary']['rows']
        verify([v['status'] for v in rows]==['PASS','PASS','PASS','REVIEW'],'示例检验状态不符')
        for a,b in zip(rows,[.04,.14,.01,.046]):
            verify(math.isclose(a['measured'],b,abs_tol=1e-7),'示例计算结果不符')
        verify(rows[-1]['alignment']['method']=='321','基准未找正')
        print('PASS synthetic GD&T · F1 0.04 · F2 0.14/0.01 · F3 0.046 REVIEW',flush=True)
    files['使用说明.txt']='''WAO 7.0  |  双片检修罩  |  单位 mm

本案例完全由本机 EXE 生成。所有测量值及基准目标均为合成数据，用于验证软件。三个公差示例分别演示不同算法，不组成一份产品规范，不可用于制造、实物验收或放行。

versions 内的 P0001 是加权二次罩壳，P0002 以 U=0.5 拆为两片并融合实体，P0003 经凹多边形边界裁剪后开一个定位孔、一个多边形窗口和两个安装孔。投影面积乘 5 mm 的理论体积约 27875.56420 mm³。每版含 STEP、STL、参数、计划和回读报告。接缝指标基于裁剪前的有限采样。采样达到 G2 不构成整条边界的连续性证明。

如需单独编辑最后一版，在自由曲面页使用设计 JSON，粘贴 P0003/design.json 中 features[0].surface 的完整对象，确认后另存版本。若需要重建三版历史，在空项目库按顺序把三个 design.json 交给 studio_commit，确认 access-cover 编号未占用。STEP 用于几何交换，单独导入无法恢复控制网。页面自带双片样例仅有两处开孔，本工程另增两个安装孔。

drawing/drawing.svg 为第三角投影视图。gdt/tolerance.svg 含图上索引和下方公差附表，向下滚动查看。gdt/controls.json 保留输入、平移与不确定度。基准 B 定位孔理论中心取为孔组坐标原点，三个算例均采用虚拟夹具。
F1 两个孔的理论 XY 分别为 [-12,10]、[58,17]。共用 0.05 的基准平移量后，最大直径误差从 0.14 降至 0.04。
F2 不使用基准漂移。上段误差 0.14，下段公差带在上段内共同平移 0.065，误差 0.01。方向锁定。
F3 用 3-2-1 目标找正。单孔误差 0.046，扩展不确定度 ±0.006，区间跨过 0.05 限值，因此需要人工复核。

drawing 和 gdt 中的任务号对应本次临时生成记录。自行重建时请先运行 eng_drawing，再把新返回的 job 写入 eng_gdt 的 options.drawing。
'''.encode('utf-8-sig')
    for n,b in files.items():
        verify(not any(tag in b for tag in (b'\\Users\\',b'Users/',b'Administrator',b'.codex',b'WAO_HOME',b'axis-geo5-')),f'检测到本机路径 {n}')
    record('release.json',dict(exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),synthetic_measurements=True,expected_volume_mm3=expected,
        files={k:hashlib.sha256(b).hexdigest() for k,b in files.items()}))
    for rel,content in files.items():
        f=target/rel;f.parent.mkdir(exist_ok=True,parents=True)
        with f.open('xb') as dst:dst.write(content)

if __name__=='__main__':
    generate(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())


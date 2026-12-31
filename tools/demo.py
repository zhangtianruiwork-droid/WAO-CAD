"""Rebuild the AXIS 5 sample dossier against an isolated local EXE.
Usage: python -B -X utf8 tools/demo.py path-to-exe dossier.zip
Requires the sibling acceptance-test helpers; no external Python packages.
"""
import csv
import hashlib
import io
import json
import os
import re
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from test_studies import ARTIFACTS, api, http, server, study
from test_post import replay

ARTIFACTS.update(gdt={'controls.json','inspection.csv','tolerance.svg'},
                 multi={'field.json','elements.csv','history.csv','nodes.csv'},
                 post={'post.json','program.nc','replay.json','trajectory.csv'})

README="""WAO CAD 7.0　离线工程示例　/　单位 mm

本包来自独立的本机测试项目。设计、测量方法和工艺均为演示，不能据此批准生产。
后处理目录仅供审阅。不得把文本改为控制器文件或在设备上运行。

01　七个零件与一套装配
在零件工作台点「新建 → 导入 7 个示例零件和装配 → 创建示例项目」。程序使用与本包相同的内置设计，自动分配空闲编号，不覆盖旧项目。其他示例可按下方说明单独重建。
parts 里的七个目录都有 design.json、特征计划、实体 STEP、STL 和回读数据。普通零件请在特征树中修改。折弯件、放样件、框架、紧固件请在制造设计中编辑基体。
assembly 内的安装座、衬套、轴引用三个指定零件版本，含静态装配 STEP、BOM 和九个运动采样位置。采样点之间未校核。
在空白数据库复现时，可分别将七个 design.json 交给 studio_commit，再把 assembly/design.json 交给 asm_commit。若存在同名项目，可在新目录操作或重命名并同步修改引用。

02　可编辑自由曲面
nurbs/P0001 是带非均匀权重的 5 × 5 双三次曲面，沿 Z 方向生成实体。P0002 插入 U、V 节点，裁剪参数域并增加贯通孔。每版的 surface.json 可粘贴至曲面工作台的曲面参数 JSON。它只描述基体，孔属于后续特征。若需精确重建历史，按 P0001 到 P0002 顺序用 studio_commit 提交各版 design.json。
每版有曲面探测、STEP 回读、参数和几何结果。STEP 交换几何，设计意图保存在 JSON。

03　双闭环六杆
linkage/kinematics.json 可粘贴到闭环机构工作台的「设计 JSON」重新求解。在「新建」中可选相同的六杆模板，保存时自动建立标准杆件。文件中的曲柄和两组双圆约束以固定分支计算，示踪点为随动虚拟点。
按接口复现时先对 linkage/parts 各目录的 design.json 使用 studio_commit，再对 linkage/design.json 使用 asm_linkage_commit。trace.csv 含全部节点的轨迹、速度和加速度。motion.csv 是静态构型及独立干涉采样。构件沿 Z 分层，未自动添加实际销轴或完整机架。离散检查不保证连续无碰撞。

04　以法兰安装座为源的工程验证
engineering/drawing 含 A3 SVG、三视图 DXF 和圆柱面表。process 是示意工艺与毛坯估计。gdt 按内置演示基准创建两个公差框格，不提供实测值，两项都应保持 PENDING。禁止以示例数据作为检验结论。
fea 是铝合金、固定 −X 端与对端 −100 N 的线弹性算例。multi 使用同一几何和不同的材料假设，钢、125 A、外热源 5 W、对流系数 10、60 秒内 16 步，末态计算 −60 N 载荷与热变形。两种材料只用于分别验证计算流程。请检查 result.json 中的全部网格、时间步与适用性警告，峰值不作为强度结论。
cam 为三轴粗加工刀位模拟。post 的两个子目录使用同一 CAM 来源，按 LinuxCNC 和 Grbl 模板生成离线校对数据。每个子目录只包含 post.json 和加警示标记的 program.nc.txt。已逐个回放比对刀位与进给，未连接控制器、未实机试切、未验证真实装夹。真实工艺必须另行设计和校核。
工程结果中的 job 和上游关联均来自本次临时项目。input.json 记录示例输入。重建 gdt 和 post 时需替换为本机生成的 drawing 或 cam 作业号。result.json 的 files 保留原归档文件名，分发时已省略嵌套 ZIP，所有 .nc 均改为带警示的 .nc.txt 文本。
05　完整性
release.json 记录 EXE、示例定义及生成时各归档的原始 SHA-256。SHA256SUMS.txt 按本包实际内容计算，覆盖自身以外的每个文件。post.json 中 program_sha256 属于归档时的原始字节，故与带警示文本不同。摘要用于核对内容，不代表签名或产品认证。
"""
WARNING="""WAO CAD 7.0 · 仅限工程审阅 · 禁止在机床上执行
OFFLINE REVIEW ONLY. THIS IS NOT A CONTROLLER FILE. DO NOT RUN.
本示例未核实机器、工装、起点、刀具或现场设置。每行均加了审阅标记。
"""

def sha(blob):
    return hashlib.sha256(blob).hexdigest()

def main(exe,out):
    if not __debug__:
        raise RuntimeError('Run without -O to keep validation checks enabled')
    if out.suffix.lower()!='.zip' or not exe.is_file():
        raise ValueError('Expected an EXE path and a .zip destination')
    out.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(prefix='axis-dossier-') as tmp,TemporaryDirectory(prefix='axis-zip-',dir=out.parent) as stage:
        home=Path(tmp).resolve()
        archive=Path(stage)/'examples.zip'
        data={}
        records={}
        exe_sha=sha(exe.read_bytes())
        def put(name,blob):
            if isinstance(blob,str):blob=blob.encode('utf-8')
            assert name not in data and blob and not name.lower().endswith(('.exe','.nc','.tap','.gcode','.zip'))
            assert not name.startswith('/') and '..' not in name and '\\' not in name
            # Detect private absolute paths, including JSON-escaped Windows paths.
            lower=blob.lower()
            assert not re.search(rb'[a-z]:[\\/]+(?:users|windows|program files|programdata|temp|work)[\\/]',lower),name
            assert not any(v in lower for v in (b'axis-dossier-',b'\\users\\',b'/users/',b'/home/',b'administrator',b'\\.codex\\',b'appdata\\',str(home).lower().encode())),name
            data[name]=blob
        def doc(name,obj):
            put(name,json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
        def package(prefix,folder,kind):
            packed=folder/'project.zip'
            raw=packed.read_bytes()
            records[prefix]=dict(archive_sha256=sha(raw))
            with zipfile.ZipFile(io.BytesIO(raw)) as src:
                assert src.testzip() is None
                assert len(src.namelist())==len(set(src.namelist()))
                for file in src.namelist():
                    if file.startswith('components/'):continue
                    payload=src.read(file)
                    assert sha(payload)==sha((folder/file).read_bytes()),file
                    put(prefix+file,payload)
                report=json.loads(src.read('report.json'))
                if kind=='assembly':
                    assert report['step']['sha256']==sha(src.read('assembly.step'))
                    bom=json.loads(src.read('plan.json'))['bom']
                    for row in bom:
                        tag=row['part']+'-'+row['revision']+'.step'
                        check=sha(src.read('components/'+tag))
                        assert check==row['sha256']==sha((home/'projects'/'studio'/row['part']/row['revision']/'part.step').read_bytes())
        def part(prefix,args):
            pid=args['id']
            built=api('studio_commit',**args)
            rev=built['revision']
            readback=api('studio_verify',id=pid,revision=rev)
            assert built['report']['valid'] and readback['step']['valid']
            doc(prefix+'design.json',args)
            doc(prefix+'readback.json',readback)
            package(prefix,home/'projects'/'studio'/pid/rev,'part')
            print('part',pid,rev,built['report']['volume_mm3'],flush=True)
            return built
        def assembly(prefix,args,linked=False):
            built=api('asm_linkage_commit' if linked else 'asm_commit',**args)
            ref={'id':args['id'],'revision':built['revision']}
            readback=api('asm_verify',**ref)
            assert readback['step']['valid'] and built['report']['status']=='clear_at_samples'
            doc(prefix+'design.json',args)
            doc(prefix+'readback.json',readback)
            package(prefix,home/'projects'/'assemblies'/ref['id']/ref['revision'],'assembly')
            print('assembly',ref,readback['step']['solids'],built['report']['status'],flush=True)
            return built
        def engineering(mode,options,controller=None):
            pid=dict(id='mount',revision='P0001')
            # study checks all individual file digests, source digests, HTTP downloads, the
            # archived ZIP and its members, then rereads options and metadata via eng_inspect.
            res,blobs=study(home,pid,mode,options)
            check=api('eng_verify',**pid,job=res['job'])
            assert check['source_match'] and not check['changed']
            if mode in ('gdt','post'):assert check['parent_match']
            prefix='engineering/'+mode+'/'+(controller+'/' if controller else '')
            records[prefix]=dict(job=res['job'],archive_sha256=sha(blobs['study.zip']))
            for name,blob in blobs.items():
                if name=='study.zip':continue
                if controller and name not in ('post.json','program.nc'):continue
                if name.endswith('.nc'):
                    records[prefix]['original_text_sha256']=sha(blob)
                    lines=blob.decode('ascii').splitlines()
                    content=WARNING+'\n'+''.join(f'[审阅 {i:05}]  {x}\n' for i,x in enumerate(lines,1))
                    put(prefix+name+'.txt',content)
                else:put(prefix+name,blob)
            print('study',mode,controller or '',res['job'],flush=True)
            return res,blobs
        with server(exe,home):
            code,_,script=http('/showcase.js')
            assert code==200
            library=json.loads(script.decode('utf8').split('export const showcase=',1)[1].strip().rstrip(';'))
            assert [p['id'] for p in library['parts']]==['mount','sleeve','shaft','sheet','surface','weldment','fastener']
            assert api('studio_solve',sketch=library['parts'][0]['features'][0]['sketch'])['dof']==0
            for args in library['parts']:
                prefix='parts/'+args['id']+'/'
                f=args['features'][0]
                if f['shape']=='fabrication':
                    fab=api('fab_plan',kind=f['kind'],params=f['params'])
                    for ext in ('svg','dxf','csv'):
                        if ext in fab['documents']:put(prefix+'fabrication.'+ext,fab['documents'][ext])
                part(prefix,args)
                assert json.loads(data[prefix+'design.json'])==args
            core=assembly('assembly/',library['assembly'])
            assert len(core['report']['frames'])==9 and json.loads(data['assembly/design.json'])==library['assembly']
            # Rational cubic control net. The second revision inserts knots without
            # changing the original shape, then trims the domain and drills a through-hole.
            K=[0,0,0,0,.5,1,1,1,1]
            height=[[0,0,0,0,0],[0,13,26,18,0],[0,28,43,23,0],[0,14,20,10,0],[0,0,0,0,0]]
            poles=[[[36*(i-2),24*(j-2),height[i][j],1.7 if i==j==2 else 1] for j in range(5)] for i in range(5)]
            surface=dict(degree=[3,3],knots=[K,K],poles=poles,trim=[0,1,0,1],thickness=6)
            for idx in [1,2]:
                prefix=f'nurbs/P{idx:04}/'
                if idx==2:
                    for refine in [['u',.32],['v',.73],['u',.5]]:
                        surface=api('studio_surface',surface=surface,refine=refine)['surface']
                    surface['trim']=[.06,.94,.08,.94]
                args=dict(id='crown',name='有理双三次曲面板',features=[dict(op='add',shape='nurbs',surface=surface)])
                if idx==2:
                    args['base']='P0001'
                    args['features'].append(dict(op='cut',shape='cylinder',diameter=8,h=80,z=-20))
                doc(prefix+'surface.json',surface)
                doc(prefix+'probe.json',api('studio_surface',surface=surface,probe=[.5,.5])['analysis'])
                built=part(prefix,args)
                assert built['report']['surface']['occt_probe_error_mm']<1e-7
                assert b'B_SPLINE_SURFACE' in data[prefix+'part.step']
                if idx==2:assert built['report']['trace'][1]['delta_mm3']<0
            config=api('asm_describe')['linkage']['examples']['six']
            doc('linkage/kinematics.json',config)
            solved=api('asm_linkage',params=config)
            assert solved['summary']['loops']==2 and solved['summary']['missing']==0 and solved['summary']['max_error']<1e-8
            config['bindings']={}
            for m in solved['members']:
                pid='six-'+m['key']
                built=part('linkage/parts/'+pid+'/',dict(id=pid,name='闭环机构 · '+m['key'],features=m['features']))
                config['bindings'][m['key']]=dict(part=pid,revision=built['revision'],z=m['z'],span=m['span'])
            links=assembly('linkage/',dict(id='sixbar',name='双闭环六杆',params=config),True)
            assert links['report']['step']['solids']==6
            trace=list(csv.reader(io.StringIO(data['linkage/trace.csv'].decode('utf-8-sig'))))
            assert len(trace)==1+len(solved['labels'])*len(solved['frames'])
            drawing,_=engineering('drawing',dict(material='aluminum',title='法兰安装座 · 设计审阅',note='示例尺寸，待工程审核。',hidden=True))
            engineering('process',dict(material='aluminum',allowance=2))
            engineering('fea',dict(material='aluminum',resolution=44,fixed='-X',force=[0,0,-100],compare=True))
            example=api('quality_describe')['example']
            gdt,_=engineering('gdt',dict(**example,drawing=drawing['job']))
            rows=gdt['summary']['rows']
            assert len(rows)==2 and all(x['status']=='PENDING' and x.get('measured') is None for x in rows)
            engineering('multi',dict(material='steel',resolution=24,fixed='-X',force=[0,0,-60],compare=True,
                                     amps=125,watts=5,h=10,duration=60,steps=16))
            cam_opts=dict(resolution=160,diameter=6,pitch=2.5,stepdown=3,margin=9,clearance=8,leave=.4,feed=500,plunge=120,rapid=2400)
            cam,cam_files=engineering('cam',cam_opts)
            cfg=dict(cam=cam['job'],rpm=6000,tool=dict(number=1,diameter=6,stickout=50,holder=25),
                     limits=[-300,-250,-120,300,250,120],offset=[35,-15,-60],maxfeed=1900,maxrpm=12000,
                     clamp=1,boxes=[[150,140,0,160,150,50]])
            for controller in ('linuxcnc','grbl'):
                opts=dict(**cfg,controller=controller)
                version,files=engineering('post',opts,controller)
                replay(files,version['summary'],opts,json.loads(cam_files['field.json']),cam_opts)
            # A final pass after all jobs guards links against replaced upstream inputs.
            for meta in records.values():
                if 'job' in meta:
                    verified=api('eng_verify',id='mount',revision='P0001',job=meta['job'])
                    assert verified['source_match'] and verified['parent_match'] and not verified['changed']
        assert sha(exe.read_bytes())==exe_sha
        doc('release.json',dict(exe_sha256=exe_sha,showcase_sha256=sha(script),archives=records,
                                scope='Offline review only. Not approved for production. No machine connection.'))
        put('使用说明.txt',README)
        manifest={p:sha(blob) for p,blob in sorted(data.items())}
        put('SHA256SUMS.txt',''.join(f'{v}  {p}\n' for p,v in manifest.items()))
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=8) as z:
            for p,blob in sorted(data.items()):z.writestr(p,blob)
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None and set(z.namelist())==set(data)
            assert all(sha(z.read(p))==digest for p,digest in manifest.items())
            assert z.read('SHA256SUMS.txt')==data['SHA256SUMS.txt']
        os.replace(archive,out)
        print('PASS',len(records),'verified archives,',len(data),'portable files,',out.stat().st_size,'bytes',sha(out.read_bytes()),flush=True)

if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())


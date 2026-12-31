"""Generate an isolated WAO 7.0 electrothermal and three-axis review dossier.

python -B -X utf8 tools/demo_multi5.py dist/WAO-CAD-7.0-x64.exe examples/multi5
No production projects are opened. Every exported program line is marked as text.
"""
from pathlib import Path
import hashlib
import json
import sys
import tempfile
from test_studies import api, server, mount, study
from test_multi import run as coupled
from test_post import replay

def dump(value):
    return json.dumps(value,ensure_ascii=False,indent=2).encode('utf-8')

def export_files(out,label,blobs):
    target=out/label
    target.mkdir()
    for name,raw in blobs.items():
        if name in ('study.zip','simulation.nc'):
            continue
        if name=='program.nc':
            raw=('WAO 7.0 · 只供离线核对。以下各行带编号，禁止直接用于机床。\n'
                 +'\n'.join(f'审阅 {i:05d} │ {s}' for i,s in enumerate(raw.decode('ascii').splitlines(),1))+'\n').encode('utf8')
            name='program.nc.txt'
        if b'\\Users\\' in raw or b'/Users/' in raw or b'Administrator' in raw:
            raise RuntimeError('unexpected local path in '+name)
        (target/name).write_bytes(raw)

def generate(exe,out):
    out.mkdir(exist_ok=True,parents=True)
    if any(out.iterdir()):
        raise ValueError('请选择空的示例目录')
    with tempfile.TemporaryDirectory(prefix='axis-multi5-sample-') as t:
        home=Path(t).resolve()
        with server(exe,home):
            spec=dict(id='mount',name='法兰安装座',features=mount())
            part=api('studio_commit',**spec)
            ref=dict(id=part['id'],revision=part['revision'])
            verified=api('studio_verify',**ref)
            assert verified['step']['valid']
            shape=home/'projects'/'studio'/ref['id']/ref['revision']
            export_files(out,'part',{'design.json':dump(spec),'part.step':(shape/'part.step').read_bytes(),'readback.json':dump(verified)})
            physics=dict(material='steel',amps=800,reference=20,h=10,watts=8,rho_tc=.004,k_tc=.001,young_tc=-.0003,
                         emissivity=.7,thermoelastic=True,duration=120,steps=12,refine_time=True,compare=True,force=[0,0,-60],resolution=24)
            s,g,record=coupled(home,ref,**physics)
            export_files(out,'electrothermal',{n:(Path(record['folder'])/n).read_bytes() for n in record['files'] if n!='study.zip'})
            assert s['coupling']['iterations']>12 and len(g['thermal_frames'])>=2
            cam_opt=dict(resolution=160,diameter=6,pitch=2.5,stepdown=3,margin=9,clearance=8,leave=.4,feed=500,plunge=120,rapid=2400)
            cam,art=study(home,ref,'cam',cam_opt)
            export_files(out,'cam',art)
            cfg=dict(cam=cam['job'],rpm=6000,tool=dict(number=1,diameter=6,stickout=50,holder=25),limits=[-300,-250,-120,300,250,120],
                     offset=[35,-15,-60],maxfeed=1900,maxrpm=12000,clamp=1,boxes=[[95,-25,0,110,25,25]],
                     machine=dict(speed=[3000,3000,2000],acceleration=[260,230,140],flute=40,shank=8))
            for family in ['linuxcnc','grbl']:
                opts={**cfg,'controller':family}
                result,blobs=study(home,ref,'post',opts)
                replay(blobs,result['summary'],opts,json.loads(art['field.json']),cam_opt)
                export_files(out,family,blobs)
            r=result['summary']['replay']
            text=f"""WAO 7.0 · 电热结构与机床回放审阅案例

part 包含示例安装座设计及 STEP。所有文件均由独立测试目录生成。工程数据仅供方法验证。
electrothermal 示例采用钢材演示系数，电流 800 A、附加热功率 8 W、载荷 −60 N，历时 120 秒。
计算得到峰值温度 {s["thermal"]["max_C"]:.4f} °C，焦耳热功率 {s["electrical"]["joule_W"]:.5f} W，辐射散热 {s["coupling"]["radiation_W"]:.5f} W。
启用逐步热弹性反馈，可逆热源末值 {s["coupling"]["thermoelastic_W"]:.5f} W。
12 与 24 步对照的末态最大节点温差 {s["coupling"]["refinement"]["temperature_change_K"]:.4f} K。
两档空间网格位移相对差 {s["mesh_check"]["displacement_change_pct"]:.2f}%，请复核网格独立性，不能据此决定定型。
cam 为上游模拟，linuxcnc 与 grbl 分别给出两种模板的复读结果。每份共 {r["blocks"]} 个刀位，逐段停稳时间估计 {r["seconds"]/60:.2f} 分钟。
trajectory.csv 为刀尖与轴向轨迹，replay.json 为回放数据。使用的是演示夹具、刀具和机床参数。
本目录无机床可执行 NC。program.nc.txt 逐行加了中文审阅编号。post.json 中的程序摘要对应加注前的原始字节。
程序只经软件测试，未连接、控制机床或试切。实际工作须独立审核热边界、材料、加工参数、现场夹具与机床控制器。
重建时先用 studio_commit 写入 part/design.json，再按各 input.json 新建任务。后处理须把 cam 替换为新生成的 CAM 任务号。
"""
            (out/'审阅说明.txt').write_text(text,encoding='utf8')
            print(text)
    manifest={p.relative_to(out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob('*')) if p.is_file()}
    assert not any(n.endswith(('.zip','.nc')) for n in manifest)
    (out/'manifest.json').write_bytes(dump(dict(exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),files=manifest)))

if __name__=='__main__':
    generate(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())

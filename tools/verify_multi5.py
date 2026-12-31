"""Read-only numerical recheck of the demo_multi5.py example. Python 3.10+.

python -B -X utf8 tools/verify_multi5.py EXAMPLE_FOLDER

No WAO installation or third-party modules required. Never opens a machine,
executes code supplied in the example, or writes an NC program. The manifest is
a consistency check only. Obtain the archive through a trusted channel.
"""
import csv
import hashlib
import itertools
import json
import math
import sys
from pathlib import Path

def check(ok, message):
    if not ok:
        raise ValueError(message)

def equal(x, y, what, tol=1e-7):
    check(math.isfinite(x) and math.isclose(x, y, abs_tol=tol, rel_tol=1e-7),
          f'{what} 计算值 {x!r} 与记录 {y!r} 不符')

def read(p):
    return json.loads(p.read_text(encoding='utf-8'))

def overview(folder):
    manifest = read(folder/'manifest.json')
    hashes = {}
    for p in folder.rglob('*'):
        if p.is_file() and p != folder/'manifest.json':
            check(p.suffix.lower() not in ('.zip','.nc'), '审阅示例含未标记的程序或嵌套压缩包')
            hashes[p.relative_to(folder).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    check(hashes == manifest['files'], '文件清单不一致')
    check(read(folder/'part/readback.json')['step']['valid'], '缺少 STEP 回读记录')
    for name in ['electrothermal','cam','grbl','linuxcnc']:
        source = read(folder/name/'result.json')['source']
        check(source['part.step'] == hashes['part/part.step'], '上游 STEP 与归档不匹配')
    print('清单及 STEP 来源通过，共',len(hashes),'份文件')

def shape(x,h):
    # Local natural coordinates in [0,1]³. Derivatives are w.r.t. millimetres.
    N,G = [],[]
    for z,y,w in itertools.product((0,1),repeat=3):
        corner = (w,y,z)
        f = [(u if b else 1-u) for b,u in zip(corner,x)]
        N.append(math.prod(f))
        G.append([(2*b-1)*f[(i+1)%3]*f[(i+2)%3]/h[i] for i,b in enumerate(corner)])
    return N,G

def heat(folder):
    report = read(folder/'result.json')['summary']
    data = read(folder/'field.json')
    h = report['step_mm']
    volume = math.prod(h)
    te = report['coupling']
    thermal = report['thermal']
    electrical = report['electrical']
    ref = thermal['initial_C']
    T,V,u = data['temperature'],data['voltage'],data['displacement']
    nu,E = report['poisson'],report['young_MPa']
    alpha = report['alpha_um_mK']*1e-6
    fixed = set(data['fixed'])
    for i in fixed:
        equal(math.hypot(*u[i]),0.,'支座位移')
        equal(V[i],0.,'零电势')
        equal(T[i],thermal['root_C'],'固定端温度')
    check(len(data['cells']) == report['cells'] == len(data['stress']), '单元总数不符')
    knots = [.5+s/math.sqrt(12.) for s in (-1,1)]
    samples = [shape(p,h) for p in itertools.product(knots,repeat=3)]
    samples.append(shape([.5]*3,h))
    norm = lambda M:sum(x*x for row in M for x in row)
    energy = watts = 0.
    reaction = [0.,0.,0.]
    for ci,cell in enumerate(data['cells']):
        check(len(cell)==8,'单元拓扑错误')
        rise = sum(T[i]-ref for i in cell)/8.
        modulus = E*(1+te['young_tc']*rise)
        sigma = report['conductivity_S_m']*1e-3/(1+te['rho_tc']*rise)
        mu = modulus/(2*(1+nu))
        bulk = modulus/(3*(1-2*nu))
        q = 0.
        for index,(basis,grad) in enumerate(samples):
            dT = sum(w*(T[i]-ref) for i,w in zip(cell,basis))
            du = [[sum(u[i][j]*g[k] for i,g in zip(cell,grad)) for k in range(3)] for j in range(3)]
            eps = [[(du[j][k]+du[k][j])/2 - (alpha*dT if j==k else 0.) for k in range(3)] for j in range(3)]
            tr = sum(eps[j][j] for j in range(3))
            dev = [[eps[j][k]-(tr/3 if j==k else 0.) for k in range(3)] for j in range(3)]
            if index==8:
                vm = 2*mu*math.sqrt(1.5*norm(dev))
                equal(vm,data['stress'][ci],'单元等效应力')
                continue
            energy += volume/8*(bulk*.5*tr*tr+mu*norm(dev))
            q += sigma/8*sum(sum(V[i]*g[j] for i,g in zip(cell,grad))**2 for j in range(3))
            for i,g in zip(cell,grad):
                if i in fixed:
                    for j in range(3):
                        reaction[j] += volume/8*(g[j]*bulk*tr+2*mu*sum(g[k]*dev[j][k] for k in range(3)))
        equal(q,data['joule'][ci],'单元发热密度',1e-10)
        watts += q*volume
    equal(watts,electrical['joule_W'],'总焦耳热')
    equal(watts,electrical['amps']*electrical['volts'],'电功率')
    equal(energy,report['strain_energy_Nmm'],'应变能')
    for f,r,s in zip(report['force_N'],reaction,report['reaction_N']):
        equal(r,s,'支反力',1e-5)
        equal(f+r,0.,'整体力平衡',.003)
    with (folder/'history.csv').open(encoding='utf8',newline='') as handle:
        rows = list(csv.DictReader(handle))
    check(len(rows)==thermal['steps'],'时间步数不符')
    balance = 0.
    for row in rows:
        d = {k:float(v) for k,v in row.items()}
        p = d['joule_W']+thermal['heater_W']+d['thermoelastic_W']
        equal(p,d['input_W'],'输入热功率')
        err = p-sum(d[k] for k in ['root_out_W','tip_out_W','convective_out_W','radiation_W','storage_W'])
        balance = max(balance,abs(err))
    equal(balance,thermal['max_balance_error_W'],'热平衡记录',1e-9)
    check(balance<1e-5,'热平衡超差')
    print(f'复算 {report["cells"]} 单元 · 焦耳热 {watts:.6f} W · 应变能 {energy:.6f} N·mm · 热平衡最大误差 {balance:.3g} W')

def machine(root,controller):
    folder = root/controller
    lines = (folder/'program.nc.txt').read_text(encoding='utf8').splitlines()[1:]
    digest = hashlib.sha256()
    for n,s in enumerate(lines,1):
        prefix = f'审阅 {n:05d} │ '
        check(s.startswith(prefix),'审阅编号缺失')
        digest.update((s[len(prefix):]+chr(10)).encode('ascii'))
    data = read(folder/'replay.json')
    summary = data['summary']
    record = read(folder/'post.json')
    check(digest.hexdigest()==record['summary']['program_sha256'],'带编号文本与原始摘要不符')
    config = record['options']
    cam = read(root/'cam/result.json')
    check(cam['job']==record['cam'] and controller==summary['controller'],'CAM 来源或控制器不符')
    upstream = read(root/'cam/field.json')['moves']
    nx,ny = summary['grid']
    dx,dy = summary['sample_mm']
    b = data['stock']
    heights = [b[5]]*(nx*ny)
    r = data['tool']['diameter']/2.
    prev = data['trace'][0][2:5]
    elapsed = 3.
    limits = config['limits']
    check(len(upstream)==summary['blocks']==len(data['trace']),'刀位数不符')
    for (kind,xyz),block in zip(upstream,data['trace']):
        line = lines[int(block[0])-1].split('│ ')[1]
        terms = line.split()
        check(len(terms)==5 and [s[0] for s in terms]==list('GXYZF') and terms[0]=='G1','非模板轨迹')
        x,y,z,feed = [float(s[1:]) for s in terms[1:]]
        pos = [x,y,z]
        check(0<feed<=config['maxfeed'] and block[1]==kind,'进给或运动类型错误')
        for j in range(3):
            check(abs(pos[j]-xyz[j])<=.0000501,'加工坐标偏差')
            equal(pos[j],block[2+j],'刀尖坐标')
            tip = pos[j]+config['offset'][j]
            equal(tip,block[5+j],'机床坐标')
            check(limits[j]<tip<limits[3+j],'刀尖超程')
        length = math.dist(prev,pos)
        if length:
            accel = min(a*length/abs(p-q) for p,q,a in zip(pos,prev,config['machine']['acceleration']) if p!=q)
            speed = min(feed/60,math.sqrt(accel*length))
            elapsed += length/speed+speed/accel
        equal(elapsed,block[11],'运动时间')
        if kind in (1,2):
            check(prev[1]==y and (prev[0]==x or prev[2]==z),'当前路径超出平底刀沿 X 切削范围')
            # Recompute scanline intervals by intersecting the disc with each row.
            for j in range(ny):
                d = r*r-(b[1]+(j+.5)*dy-y)**2
                if d<0:continue
                w = math.sqrt(d)
                i0 = max(0,math.ceil((min(x,prev[0])-w-b[0])/dx-.5))
                i1 = min(nx-1,math.floor((max(x,prev[0])+w-b[0])/dx-.5))
                for i in range(i0,i1+1):
                    idx = i+j*nx
                    heights[idx] = min(heights[idx],z)
        prev = pos
    for top,goal,actual in zip(heights,data['target_heights'],data['final_heights'],strict=True):
        equal(top,actual,'毛坯剩余高度')
        check(goal is None or top>=goal-1e-4,'采样点过切')
    volume = sum(b[5]-z for z in heights)*dx*dy
    equal(volume,summary['estimated_removed_mm3'],'去除体积')
    equal(elapsed,summary['seconds'],'总时间')
    print(f'{controller} · {len(upstream)} 刀位 · 去除 {volume:.2f} mm³ · 逐段停稳估时 {elapsed/60:.2f} 分钟')
    return heights

def verify(folder):
    overview(folder)
    heat(folder/'electrothermal')
    check(machine(folder,'linuxcnc')==machine(folder,'grbl'),'两套模板剩余毛坯不符')
    print('复算通过。仅核对示例内部一致性，未验证实物、控制器或实际加工安全。')

if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve(strict=True))

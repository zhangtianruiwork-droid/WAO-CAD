"""Offline Validation OS guest builder. Run from target/win7qa only, see WINQA.md."""
from pathlib import Path
import os, sys, shutil, subprocess, ctypes, winreg, struct, time, hashlib, json
import re
HERE = Path.cwd()
if HERE.name != 'win7qa' or HERE.parent.name != 'target':
    raise SystemExit('Run in target/win7qa')
sys.path.insert(0, str(HERE / 'deps'))
import pycdlib, zipfile
from pyfatfs.PyFat import PyFat
from pyfatfs.PyFatFS import PyFatFS

QEMU = Path('ucrt64/bin/qemu-system-x86_64.exe').resolve()
if 'WAO_QEMU' in os.environ:
    QEMU = Path(os.environ['WAO_QEMU']).resolve()
QEMU_BIOS = Path(os.environ.get('WAO_QEMU_BIOS',QEMU.parent.parent/'share/qemu')).resolve()
WIM = Path(os.environ.get('WAO_WIMLIB','wimlib/wimlib-imagex.exe')).resolve()
WBOOT = Path(os.environ['SystemRoot']) / 'Boot'
OFFSET, SIZE = 1 << 20, 1 << 30

ISO_SHA='d3561c37d37f79c9e298040633f3eb9a7a2a17bea87f9849539a190848621b75'
EXPECTED={
    'ValidationOS.wim':'ca09e4537cd5c3f63ff868dc55acb32f0363f9a5a2367b57e6568685ef0d7d89',
    'gl/opengl32.dll':'3172b9b5afeb7e6a9fb589815a43757e295c00fa9b9a93cc850f91de42df23bf',
    'gl/glu32.dll':'d28a2c17e3f249742cea992ad4772cf25e888f1fb8012152dba77aeebccc4a48',
    'cabs/Common/neutral/Microsoft-Windows-OpenGL-Package.cab':'ef2fcde6f50dbb6efcbb9b87dd44f788b8a3f5cbf5131da4e78469fb68d51f9f',
}
def digest(path):
    with open(path,'rb') as fp:
        return hashlib.file_digest(fp,'sha256').hexdigest()

def check_media():
    for file,expected in EXPECTED.items():
        if digest(file)!=expected:
            raise RuntimeError('Microsoft Validation OS file does not match recorded version: '+file)
    print('Media verified')

def extract(archiver='ucrt64/bin/7z.exe'):
    if digest('ValidationOS.iso')!=ISO_SHA:
        raise RuntimeError('Different release. Inspect image, update expected hashes, and re-validate.')
    reserve(360<<20)
    tool=str(Path(archiver).resolve())
    env=dict(os.environ,PATH=os.environ['PATH']+os.pathsep+str(QEMU.parent))
    cab='cabs/Common/neutral/Microsoft-Windows-OpenGL-Package.cab'
    subprocess.run([tool,'x','-y','ValidationOS.iso','ValidationOS.wim',cab],env=env,check=True)
    subprocess.run([tool,'e',cab,'-r','opengl32.dll','glu32.dll','-y','-ogl'],env=env,check=True)
    check_media()

def reserve(nbytes):
    if shutil.disk_usage(HERE).free < (5 << 30) + nbytes:
        raise RuntimeError('Need 5GiB free space after test')

def private_hive(path, key, name, val):
    # Windows Offline Registry API. Read an extracted image file, save to a new file.
    path = path.resolve(strict=True)
    assert path.parent == HERE and path.name.lower() in ['software','system']
    api = ctypes.WinDLL('offreg.dll', winmode=0x800)
    root, reg = ctypes.c_void_p(),ctypes.c_void_p()
    def check(status):
        if status:
            raise ctypes.WinError(status)
    check(api.OROpenHive(str(path),ctypes.byref(root)))
    try:
        check(api.ORCreateKey(root,key,None,0,None,ctypes.byref(reg),None))
        try:
            data = ctypes.create_unicode_buffer(val) if isinstance(val,str) else ctypes.c_uint32(val)
            typ = winreg.REG_SZ if isinstance(val,str) else winreg.REG_DWORD
            check(api.ORSetValue(reg,name,typ,ctypes.byref(data),ctypes.sizeof(data)))
        finally:
            check(api.ORCloseKey(reg))
        out=HERE/(path.name+'.new')
        check(api.ORSaveHive(root,str(out),10,0))
        os.replace(out,path)
    finally:
        check(api.ORCloseHive(root))

def cmdfile(s):
    return s.strip().replace('\n','\r\n').encode('ascii')+b'\r\n'

def prepare():
    check_media()
    image, index='ValidationOS.wim','2'
    def w(*args):
        subprocess.run([WIM,*args],check=True,stdout=subprocess.DEVNULL)
    reserve((Path(image).stat().st_size * 2) + (100<<20))
    w('extract',image,index,'Windows/System32/config/SOFTWARE','Windows/System32/config/SYSTEM',
      '--no-acls')
    private_hive(Path('SOFTWARE'),r'Microsoft\Windows NT\CurrentVersion\Winlogon',
                 'Shell',r'cmd.exe /d /k \Windows\System32\startnet.valos.cmd')
    private_hive(Path('SYSTEM'),r'ControlSet001\Services\XtaCache','Start',4)
    Path('bootqa.cmd').write_bytes(cmdfile(r'''
@echo off
echo VOS_BOOT
ver
echo OS=%SystemDrive%
set n=0
:search
for %%D in (C D E F G H I J K L M N O P Q R S T U V W X Y Z) do if exist %%D:\WAOQA.CMD (
  cd /d %%D:\
  goto run
)
set /a n=n+1
if %n% LSS 5000 goto search
echo NO_TEST_DISK
goto :EOF
:run
echo STARTING_QA
call WAOQA.CMD
echo FINISHED_QA
if exist %SystemRoot%\System32\shutdown.exe shutdown.exe /s /t 0
'''))
    shutil.copyfile(image, 'boot.wim')
    for source, target in [('SOFTWARE','config/SOFTWARE'),('SYSTEM','config/SYSTEM'),('bootqa.cmd','startnet.valos.cmd'),
                           ('gl/glu32.dll','glu32.dll'),('gl/opengl32.dll','opengl32.dll')]:
        w('update','boot.wim',index,'--command',f'add {source} /Windows/System32/{target} --no-acls')
    w('info','boot.wim',index,'--boot')
    iso()

def iso():
    reserve(Path('boot.wim').stat().st_size + (100<<20))
    cd=pycdlib.PyCdlib()
    cd.new(interchange_level=3,vol_ident='WAOVOS',joliet=3)
    for sub in ['boot','boot/fonts','boot/en-us','sources']:
        cd.add_directory('/'+sub.upper().replace('-','_'),joliet_path='/'+sub)
    def add(p, target):
        path='/'+target.upper().replace('-','_')
        cd.add_file(str(p),iso_path=path+';1',joliet_path='/'+target)
    add(WBOOT/'PCAT/bootmgr','bootmgr')
    for f in ['etfsboot.com','boot.sdi','BCD']:
        add(WBOOT/'DVD/PCAT'/f,'boot/'+f)
    for f in (WBOOT/'Fonts').glob('*.ttf'):
        add(f,'boot/fonts/'+f.name)
    add('boot.wim','sources/boot.wim')
    cd.add_eltorito('/BOOT/ETFSBOOT.COM;1',boot_load_size=8)
    cd.write('boot.iso')
    cd.close()


BASE = {
    'plate': ('Plate.SLDPRT', {'type':'dimension','name':'D1@AxisBase','value':18}, []),
    'mount': ('Mount.SLDPRT', {'type':'dimension','name':'D19@AXIS_04_Cut','value':24}, []),
    'pair': ('Pair.SLDASM', {'type':'translate','name':'Plate-2','value':[10,0,0]}, ['Plate.SLDPRT']),
    'sheet': ('Plate.SLDDRW', {'type':'rename','name':'QA-sheet','value':'QA-draft'}, ['Plate.SLDPRT']),
}
EXTRA = {
    'spline': ('Spline.SLDPRT', {'type':'dimension','name':'D1@AxisBase','value':17.5}, []),
    'row': ('Row.SLDPRT', {'type':'dimension','name':'D1@AxisBase','value':16,'variant':'RowDeep.SLDPRT'}, ['RowDeep.SLDPRT']),
    'slide': ('Slide.SLDASM', {'type':'translate','name':'Plate-2','value':[24,0,0]}, ['Plate.SLDPRT']),
    'nest': ('Nest.SLDASM', {'type':'translate','name':'Block-2','value':[32,-4,11]}, ['Block.SLDASM','Unit.SLDASM','Plate.SLDPRT']),
    'tol': ('Plate.SLDDRW', {'type':'drawingTolerance','name':'RD1@TopAxis','lower_mm':-0.29,'upper_mm':0.31}, ['Plate.SLDPRT']),
    'thick': ('Plate.SLDPRT', {'type':'dimension','name':'D1@AxisBase','value':17}, []),
    'joint': ('Plate.SLDDRW', {'type':'drawingRefresh','model':'Plate.SLDPRT','partEdit':{'type':'dimension','name':'D1@AxisBase','value':17}}, ['Plate.SLDPRT']),
    'views': ('Plate.SLDDRW', {'type':'drawingRefresh'}, ['Plate.SLDPRT']),
}

def plan(cases):
    commands=['version|--version']
    def obj(values):
        return json.dumps(values,separators=(',',':'))
    order=['pair','sheet','tol','slide','nest','plate','row','joint','thick','views','mount','spline']
    assert set(cases)<=set(order)
    for key in order:
        if key not in cases:
            continue
        f,edit,refs=cases[key]
        src = [str(Path('cases')/key/n) for n in [f,*refs]]
        if key=='views':
            src[1]=str(Path('fresh')/'thick'/'Plate.SLDPRT')
        commands.append('|'.join([key+'-open','--open-native',key,*src]))
        if key=='nest':
            lock=dict(edit,name='Block-1')
            commands.append('negative-lock|--call|native_commit|'+obj(dict(id=key,base='N0001',edit=lock)))
        if key=='slide':
            for name,direction in [('y',[0,1,0]),('z',[0,0,1])]:
                lock=dict(edit,value=direction)
                commands.append('negative-'+name+'|--call|native_commit|'+obj(dict(id=key,base='N0001',edit=lock)))
        keep=[f] if key=='row' else [f,*refs]
        commands+= [key+'-edit|--call|native_commit|'+obj(dict(id=key,base='N0001',edit=edit)),
                    key+'-verify|--call|native_verify|'+obj(dict(id=key,revision='N0002')),
                    '|'.join(['fresh',key,*keep]),
                    '|'.join([key+'-reopen','--open-native',key+'-copy',*[str(Path('fresh')/key/n) for n in keep]])]
    return '\n'.join(commands)+'\n'


def samples(fixtures='../fixtures'):
    # This helper gathers the development fixtures; other users only need inputs.zip.
    with zipfile.ZipFile('inputs.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
        for key,(part,_,refs) in {**BASE,**EXTRA}.items():
            for file in [part,*refs]:
                if key in BASE:
                    path=Path(fixtures)/file
                elif key in ('spline','row'):
                    path=Path('../parts7-n4max8q7')/Path(file).stem/file
                elif key=='slide':
                    path=Path('../nest7/planes2')/file
                elif key=='nest':
                    path=Path('../nest7/input')/file
                else:
                    path=Path('../draw7/views-74duef0n')/file
                data=path.read_bytes()
                assert len(data)>4096 and data[4:8]==bytes([0,0,0,4]),path
                archive.writestr('cases/'+key+'/'+file,data)
    print('inputs.zip',digest('inputs.zip'))

def fixtures_to_disk(fs,fixtures,mode):
    assert mode in ('full','base','probe')
    cases={'plate':BASE['plate']} if mode=='probe' else dict(BASE)
    if mode=='full':
        cases.update(EXTRA)
    fs.makedir('cases')
    fs.writebytes('PLAN.TXT',plan(cases).encode())
    with zipfile.ZipFile(fixtures) as archive, open('inputs.json','w',encoding='utf8') as fp:
        manifest={}
        for key, (part,edit,refs) in cases.items():
            fs.makedir('cases/'+key)
            for file in [part,*refs]:
                target='cases/'+key+'/'+file
                if archive.getinfo(target).file_size > 16<<20:
                    raise RuntimeError('Unexpected fixture size')
                data=archive.read(target)
                fs.writebytes(target,data)
                manifest[target]=hashlib.sha256(data).hexdigest()
        json.dump({'mode':mode,'zip_sha256':digest(fixtures),'inputs':manifest},fp,indent=2)
def fat(seed, exe, fixtures, mode='full'):
    if not Path('qa.img').is_file():
        reserve(SIZE + OFFSET)
    with open('qa.img','wb') as fp:
        sector=bytearray(512)
        sector[510:]=b'\x55\xaa'
        struct.pack_into('<I',sector,440,0xA715CADE)
        struct.pack_into('<BBBBBBBBII',sector,446,0,32,33,0,12,254,255,255,OFFSET//512,SIZE//512)
        fp.write(sector)
    p=PyFat(offset=OFFSET)
    p.mkfs('qa.img',PyFat.FAT_TYPE_FAT32,size=SIZE,label='WAOQA')
    p.close()
    with open('qa.img','rb+') as fp:
        for pos in [OFFSET+28, OFFSET+6*512+28]:
            fp.seek(pos)
            fp.write(struct.pack('<I',OFFSET//512))
    with PyFatFS('qa.img',offset=OFFSET) as fs:
        fs.writebytes('WAOQA.CMD',cmdfile(r'''
@echo off
ver >OS.TXT
echo %SystemRoot% >>OS.TXT
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v ProductName >>OS.TXT 2>&1
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v EditionID >>OS.TXT 2>&1
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v CurrentBuild >>OS.TXT 2>&1
reg query "HKLM\SOFTWARE\SOLIDWORKS" >>OS.TXT 2>&1
echo SW_REG_EXIT=%errorlevel% >>OS.TXT
reg query "HKLM\SOFTWARE\WOW6432Node\SOLIDWORKS" >>OS.TXT 2>&1
echo SW_REG32_EXIT=%errorlevel% >>OS.TXT
dir %SystemDrive%\sldworks.exe /s /b >>OS.TXT 2>&1
echo SW_FILE_EXIT=%errorlevel% >>OS.TXT
dir %CD%sldworks.exe /s /b >>OS.TXT 2>&1
echo SW_DISK_EXIT=%errorlevel% >>OS.TXT
type OS.TXT
set WAO_HOME=%CD%axisdata
set TEMP=%CD%tmp
set TMP=%TEMP%
mkdir tmp
echo LAUNCHING
if exist TEST.EXE (
  test.exe 2>ERR.TXT
) else (
  wao.exe --version >RUN.TXT 2>&1
)
echo CODE=%errorlevel% >>RUN.TXT
type ERR.TXT
'''))
        fs.writebytes('WAO.EXE',Path(exe).read_bytes())
        if seed != '-':
            fs.writebytes('TEST.EXE',Path(seed).read_bytes())
        fixtures_to_disk(fs,fixtures,mode)

def run(tag='run',machine='q35',limit='7200'):
    from PIL import Image
    assert re.fullmatch(r'[a-zA-Z0-9_-]+',tag)
    assert machine in ['q35','pc']
    reserve(256<<20)
    args=[str(QEMU),'-L',str(QEMU_BIOS),
          '-machine',machine,'-accel','tcg,thread=multi','-cpu','max','-smp','2','-m','1536',
          '-display','none','-nic','none','-no-reboot','-boot','order=d',
          '-drive','file=boot.iso,media=cdrom,if=ide,index=2,format=raw,readonly=on',
          '-drive','file=qa.img,media=disk,if=ide,index=0,format=raw',
          '-serial',f'file:{tag}.serial','-monitor','stdio']
    check_media()
    contents=subprocess.check_output([WIM,'dir','boot.wim','2'])
    files=[x.lower() for x in contents.splitlines()]
    assert len(files)>10000
    assert not any(b'sldworks' in x or b'solidworks' in x for x in files)
    assert not Path(tag+'.json').exists() and not Path(tag+'.stop').exists()
    with PyFatFS('qa.img',offset=OFFSET,read_only=True) as disk:
        root=sorted(name.upper() for name in disk.listdir('.'))
        assert root==['WAO.EXE','WAOQA.CMD','CASES','PLAN.TXT','TEST.EXE'],root
        assert not disk.exists('WAODATA')
        inputs=json.loads(Path('inputs.json').read_bytes())
        assert len(inputs['inputs'])==sum(len(disk.listdir('cases/'+d)) for d in disk.listdir('cases'))
        assert all(hashlib.sha256(disk.readbytes(p)).hexdigest()==h for p,h in inputs['inputs'].items())
        seeds={n:hashlib.sha256(disk.readbytes(n)).hexdigest() for n in root if n!='CASES'}
    start=time.monotonic()
    launch={'args':[Path(args[0]).name,'-L','ucrt64/share/qemu',*args[3:]],
            'started':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
            'hashes':{'source.iso':ISO_SHA,**EXPECTED},
            'boot_wim_inventory':{'paths':len(files),'solidworks_matches':0},
            'test_disk_root':root,'seed_sha256':seeds,'fixture_sha256':inputs['inputs']}
    for f in ['qa.img','boot.iso','boot.wim',str(QEMU)]:
        if Path(f).exists():
            with open(f,'rb') as fp:
                launch['hashes'][Path(f).name]=hashlib.file_digest(fp,'sha256').hexdigest()
    print(tag,'starting',launch,flush=True)
    path=Path(tag+'.json')
    path.write_text(json.dumps(launch,indent=2))
    with open(tag+'.log','wb') as log:
        p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        while p.poll() is None:
            time.sleep(8)
            if p.poll() is not None: break
            try:
                p.stdin.write(f'screendump {tag}.ppm\n'.encode('ascii'));p.stdin.flush()
                time.sleep(.7)
                with Image.open(tag+'.ppm') as pic:
                    pic.save(tag+'.png')
            except OSError:
                pass
            if Path(tag+'.stop').exists() or time.monotonic()-start>float(limit):
                print('Stop requested',flush=True)
                if p.poll() is None:
                    p.stdin.write(b'quit\n');p.stdin.flush()
                break
        rc=p.wait(20)
    launch['duration']=round(time.monotonic()-start,1)
    launch['status']=rc
    path.write_text(json.dumps(launch,indent=2))
    print(tag,'done',rc,flush=True)

def scan(*paths):
    with PyFatFS('qa.img',offset=OFFSET,read_only=True) as fs:
        for a in paths or ['.','OS.TXT','RUN.TXT']:
            if a in (".","/") or fs.isdir(a):
                print(a,fs.listdir(a))
            elif fs.isfile(a):
                print(a,fs.readbytes(a)[:3500].decode('utf-8','replace'))
            else:
                print('Missing',a)

if __name__=='__main__':
    {'extract':extract,'check':check_media,'prepare':prepare,'fat':fat,'samples':samples,'iso':iso,'run':run,'scan':scan}[sys.argv[1]](*sys.argv[2:])

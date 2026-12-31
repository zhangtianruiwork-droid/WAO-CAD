"""Release acceptance with isolated local data, loopback HTTP and the official MCP SDK.

Usage (Python 3.11+, mcp SDK): python tools/test_release.py [path-to-exe]
External AI services, browser windows and existing user project data are not used.
"""
import asyncio
import http.client as client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError

BASE = Path(__file__).resolve().parents[1]
EXE = BASE/'dist' / 'WAO-CAD-7.0-x64.exe'
HOST, PORT = '127.0.0.1', 18843
ORIGIN = f'http://{HOST}:{PORT}'
TOOLS = set('''describe inspect preview intent commit history restore verify measure audit exports
    studio_describe studio_list studio_inspect studio_recipe studio_preview studio_commit
    studio_restore studio_verify studio_exports
    asm_describe asm_list asm_inspect asm_preview asm_solve asm_commit asm_restore asm_verify asm_exports
    asm_linkage asm_linkage_preview asm_linkage_commit studio_surface eng_multi quality_describe eng_gdt eng_post native_build native_list native_inspect native_verify native_commit
    fab_describe fab_plan studio_solve eng_describe eng_drawing eng_process eng_fea eng_cam eng_runs eng_inspect eng_verify'''.split())
WRITES = {'native_build','native_commit','eng_gdt','eng_post','eng_multi','asm_linkage_commit','commit','restore','measure','asm_commit','asm_restore','eng_fea','eng_drawing','eng_process','eng_cam','studio_commit','studio_restore'}


def http(path, data=None, *, origin=None, timeout=120):
    """No proxy, redirects or retries of writes."""
    conn = client.HTTPConnection(HOST, PORT, timeout=timeout)
    headers = {'Origin': origin} if origin else {}
    body = None
    if isinstance(data,bytes):
        headers.update({'Content-Type':'application/octet-stream','X-WAO':'workbench'})
        body=data
    elif data is not None:
        headers.update({'Content-Type':'application/json', 'X-WAO':'workbench'})
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
    try:
        conn.request('POST' if data is not None else 'GET', path, body, headers)
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def api(op, error=None, **body):
    status, raw = http('/api/'+op, body, origin=ORIGIN)
    result = json.loads(raw)
    if error:
        assert not result['ok'] and result.get('code') == error, (op,status,raw[:320])
    else:
        assert status == 200 and result['ok'], (op,status,raw[:320])
    return result


def startup(process):
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f'--serve ended early ({process.returncode})')
        try:
            response, raw = http('/ping', timeout=3)
        except (OSError, client.HTTPException):
            time.sleep(0.3)
            continue
        assert response == 200 and json.loads(raw)['app'] == 'wao-7', (response,raw[:320])
        return
    raise TimeoutError('No /ping from local release in 150 s')


def check_web(home):
    status, raw = http('/openapi.json')
    spec = json.loads(raw)
    assert status == 200 and spec['openapi'].startswith('3.')
    assert spec['servers'][0]['url'] == ORIGIN
    for op in TOOLS:
        assert spec['paths']['/api/'+op]['post']['operationId'] == 'cad_'+op
    status, raw = http('/local.json')
    local = json.loads(raw)
    assert status == 200 and Path(local['data']).resolve() == home / 'projects'
    assert local['tools'] == len(TOOLS)
    for path in ('/', '/app.js', '/viewer.js', '/vendor.js', '/studio.html', '/studio.js', '/studio.css'):
        status, raw = http(path)
        assert status == 200 and len(raw) > 64, (path, status)
    status, raw = http('/samples.json')
    assert status == 200 and len(json.loads(raw)) >= 3
    assert 400 <= http('/api/commit')[0] < 500
    assert 400 <= http('/api/inspect', {}, origin='https://example.invalid')[0] < 500
    assert 400 <= http('/studio-file/sample/P0001/history.sqlite')[0] < 500
    print('HTTP + OpenAPI validated, foreign origin and invalid routes denied.', flush=True)

    assembly = api('inspect')
    rev = assembly['revision']
    assert rev == 'R0001'
    paths = api('exports', revision=rev)['files']
    assert all(Path(f).resolve().is_relative_to(home) and Path(f).is_file() for f in paths.values())
    report = api('verify',revision=rev)['step']
    assert report['valid'] and report['solids'] == 3 and report['checked_files'] == 4
    print('Assembly', rev, '3 solids + 4 STEP readbacks.', flush=True)

    parts = {}
    for kind in ('gear','hub','tray'):
        recipe = api('studio_recipe',kind=kind)
        assert not recipe['saved'] and recipe['features']
        design = dict(id=kind,name=recipe['name'],features=recipe['features'])
        preview = api('studio_preview',**design)
        assert not preview['saved'] and preview['report']['valid']
        assert preview['report']['step']['valid'] and preview['report']['volume_mm3'] > 0
        parts[kind] = design
        print(kind, 'preview volume mm3', preview['report']['volume_mm3'], flush=True)
    assert not api('studio_list')['projects']
    saved = api('studio_commit',**parts['hub'],note='轮毂 · release test')
    assert saved['revision'] == 'P0001' and saved['saved']
    api('studio_commit',error='REVISION_CONFLICT',**parts['hub'])
    assert len(api('studio_inspect',id='hub')['history']) == 1
    assert api('studio_verify',id='hub',revision='P0001')['step']['valid']
    paths = api('studio_exports',id='hub')['files']
    for file in ('part.step','part.stl','project.zip'):
        status, raw = http('/studio-file/hub/P0001/'+file)
        local = Path(paths[file]).resolve()
        assert status == 200 and local.is_relative_to(home) and raw == local.read_bytes()
        if file == 'part.step':
            assert raw.startswith(b'ISO-10303-21')
    print('Studio commit, stale write rejection, STEP verify and STEP/STL/ZIP downloads passed.', flush=True)
    import hashlib
    original=Path(paths['part.step']).read_bytes()
    assert http('/import-step',original,origin='https://example.net')[0]==403
    assert not json.loads(http('/import-step',b'bad data'*15,origin=ORIGIN)[1])['ok']
    asset=json.loads(http('/import-step',original,origin=ORIGIN)[1])['asset']
    assert asset==hashlib.sha256(original).hexdigest()
    features=[dict(op='add',shape='step',asset=asset),dict(op='cut',shape='cylinder',diameter=32,h=26)]
    edited=api('studio_commit',id='machined',name='STEP 二次加工',features=features)
    assert edited['report']['volume_mm3']<saved['report']['volume_mm3']
    assert api('studio_verify',id='machined')['step']['valid']
    assert http('/studio-file/machined/P0001/source.step')[1]==original
    print('STEP upload, reuse, bore enlargement, export verification and source preservation passed.',flush=True)


async def check_mcp(exe,home,readonly):
    mode = '--mcp-readonly' if readonly else '--mcp'
    config = StdioServerParameters(command=str(exe),args=[mode],cwd=home,
                                   env={'WAO_HOME':str(home)})
    async with stdio_client(config) as (reader,writer):
        async with ClientSession(reader,writer) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            names = {t.name for t in tools}
            expected = TOOLS - WRITES if readonly else TOOLS
            assert names == {'cad_'+op for op in expected}, (mode,names)
            async def call(op,error=None,**kwargs):
                result = await client.call_tool('cad_'+op,kwargs)
                data = result.structuredContent
                assert data and result.isError == (error is not None), (op,result.content[:1])
                assert data.get('code') == error if error else data['ok'], (op,data.get('message'))
                return data

            assert (await call('describe'))['unit'] == 'mm'
            assert (await call('studio_inspect',id='hub'))['revision'] == 'P0001'
            old = (await call('inspect'))['revision']
            edit = dict(base=old,changes=dict(count=10 if not readonly else 12))
            assert not (await call('preview',**edit))['saved']
            if readonly:
                assert old == 'R0002'
                try:
                    result = await client.call_tool('cad_commit',edit)
                except McpError as exc:
                    assert 'read-only' in str(exc).lower(), str(exc)
                else:
                    assert result.isError, 'Read-only MCP must refuse a direct call to cad_commit'
                assert (await call('inspect'))['revision'] == old
            else:
                assert old == 'R0001'
                saved = await call('commit',note='MCP 修改安装孔数',**edit)
                assert saved['revision'] == 'R0002' and saved['spec']['count'] == 10
                await call('commit',error='REVISION_CONFLICT',**edit)
                assert (await call('verify',revision='R0002'))['step']['valid']
            print(mode,len(names),'tools and shared project state passed.',flush=True)


def main(exe):
    if not __debug__:
        raise RuntimeError('Run without -O to enable assertions')
    if not exe.is_file():
        raise FileNotFoundError(exe)
    with socket.socket() as reservation:
        reservation.bind((HOST,PORT))
    with tempfile.TemporaryDirectory(prefix='axis_release_') as scratch:
        home = Path(scratch).resolve()
        env = {k:v for k,v in os.environ.items() if not k.upper().startswith('WAO_')}
        env['WAO_HOME'] = str(home)
        print('Testing',exe,exe.stat().st_size,'bytes',flush=True)
        proc = subprocess.Popen([str(exe),'--serve','--port',str(PORT)],cwd=home,env=env,
                                stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            startup(proc)
            check_web(home)
            for readonly in (False,True):
                asyncio.run(asyncio.wait_for(check_mcp(exe,home,readonly),timeout=180))
            assert api('inspect')['revision'] == 'R0002'
            assert len(api('history')['versions']) == 2
            print('PASS release',flush=True)
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=15)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else EXE)


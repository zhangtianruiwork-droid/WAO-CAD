"""Live WAO release → local protocol fixtures. No browser, provider, SDK or user project.

Run with Python 3.11+ using python tools/test_assist.py [path-to-exe].
"""
from contextlib import contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

BASE = Path(__file__).resolve().parents[1]
EXE = BASE/'dist' / 'WAO-CAD-7.0-x64.exe'
HOST = '127.0.0.1'
TOKEN = 'axis-mock-' + secrets.token_hex(20)
MODEL = 'fixture-v1'
PROMPT = '将孔数改为 10，或给毛坯加一个中心通孔'
ENGINEERING_PROMPT = '按选择的材料生成 A3 图纸与工艺草案，外形公差 ±0.02 mm。'
PRIVATE = 'local-record-' + secrets.token_hex(18)
DRAWING = {'title':'定位板 · 供复核', 'tolerance':.02, 'hidden':True,
           'finish':'去毛刺', 'note':'以底面为工艺基准。'}
PROCESS = {'suggestions':['检查板材和毛坯尺寸。','复核中心通孔与外形尺寸。'],
           'note':'供工艺人员审阅。'}
PROPOSAL = {'drawing': DRAWING, 'process':PROCESS, 'material':'aluminum'}
PART = {'name': '定位板', 'features': [
    {'op': 'add', 'shape': 'box', 'w': 100, 'd': 60, 'h': 10},
    {'op': 'cut', 'shape': 'cylinder', 'diameter': 12, 'h': 12, 'z': -1},
]}
BLANK = {'name': '毛坯', 'features': PART['features'][:1]}
PATHS = {'chat': '/v1/chat/completions', 'anthropic': '/v1/messages',
         'gemini': '/v1beta/models/fixture-v1:generateContent'}


def encode(obj):
    return json.dumps(obj, ensure_ascii=False).encode('utf-8')


def no_key(raw):
    assert TOKEN.encode() not in raw and TOKEN.encode('utf-16le') not in raw, 'fixture token leaked'


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        try:
            self.server.calls.append(self.path)
            assert self.path == PATHS[self.server.protocol]
            assert self.headers.get_content_type() == 'application/json'
            raw = self.rfile.read(int(self.headers['Content-Length']))
            no_key(raw)
            assert PRIVATE.encode() not in raw and PRIVATE not in str(self.headers)
            assert not self.headers.get('Cookie')
            req = json.loads(raw)
            protocol = self.server.protocol
            auth = {'chat': 'Authorization', 'anthropic': 'x-api-key', 'gemini': 'x-goog-api-key'}
            for wire, header in auth.items():
                expect = ('Bearer ' if wire == 'chat' else '') + TOKEN
                assert self.headers.get(header) == (expect if wire == protocol else None)
            if protocol == 'chat':
                assert set(req)=={'model','messages','stream'}
                system, user = req['messages']
                assert set(system)==set(user)=={'role','content'}
                assert system['role'] == 'system' and user['role'] == 'user'
                assert req['model'] == MODEL and req['stream'] is False
                instructions, text = system['content'], user['content']
            elif protocol == 'anthropic':
                assert set(req)=={'model','max_tokens','system','messages'}
                assert self.headers['anthropic-version'] == '2023-06-01'
                assert req['model'] == MODEL and req['max_tokens'] > 0
                assert len(req['messages'])==1 and set(req['messages'][0])=={'role','content'}
                assert req['messages'][0]['role'] == 'user'
                instructions, text = req['system'], req['messages'][0]['content']
            else:
                assert set(req)=={'system_instruction','contents','generationConfig'}
                assert len(req['contents'])==1 and req['contents'][0]['role']=='user'
                assert len(req['contents'][0]['parts'])==len(req['system_instruction']['parts'])==1
                assert req['generationConfig']['responseMimeType'] == 'application/json'
                instructions = req['system_instruction']['parts'][0]['text']
                text = req['contents'][0]['parts'][0]['text']
            assert 'mm' in instructions
            assert ('Write new text in English' if getattr(self.server, 'en', False) else 'Write new text in Chinese') in instructions
            assert all(token not in instructions for token in ('ISO-10303-21;', 'index.sqlite',PRIVATE,TOKEN))
            if self.server.engineering:
                assert 'part.step' not in instructions and 'mesh.json' not in instructions
                assert all(s in instructions for s in ('drawing', 'process','suggestions'))
                assert json.loads(text)=={'instruction':ENGINEERING_PROMPT,'design':self.server.design}
                proposal=self.server.proposal
            else:
                assert ('features' if self.server.part else 'changes') in instructions
                assert json.loads(text) == {'instruction': PROMPT, 'design': self.server.design}
                proposal=PART if self.server.part else {'changes': {'count': 10}}
            raw = json.dumps(proposal,ensure_ascii=False)
            if self.server.mode == 'bad_text':
                raw = 'not JSON'
            elif self.server.mode == 'bad_shape':
                raw = '{"name":"missing feature array"}'
            elif self.server.mode == 'bad_count':
                raw = '{"changes":{"count":2000}}'
            elif protocol == 'anthropic':
                raw = '```json\n' + raw + '\n```'
            reply = {
                'chat': {'choices': [{'message': {'content': raw}}]},
                'anthropic': {'content': [{'type':'text','text':raw}]},
                'gemini': {'candidates': [{'content': {'parts': [{'text':raw}]}}]},
            }[protocol]
            status, body = 200, encode(reply)
            if self.server.mode == 'http_error':
                status, body = 503, encode({'error':TOKEN})
            if self.server.mode == 'bad_envelope':
                body = b'not json'
            if self.server.mode == 'redirect':
                status, body = 307, b'{}'
        except Exception as exc:
            self.server.failure = exc
            status, body = 500, b'{}'
        self.send_response(status)
        if status==307:
            self.send_header('Location',f'http://{HOST}:{self.server.server_port}/unapproved')
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def provider():
    with ThreadingHTTPServer((HOST, 0), Provider) as fixture:
        fixture.calls, fixture.failure = [], None
        thread = threading.Thread(target=fixture.serve_forever, daemon=True)
        thread.start()
        try:
            yield fixture
        finally:
            fixture.shutdown()
            thread.join(5)


def run(exe, home, mock):
    with socket.socket() as reservation:
        reservation.bind((HOST, 0))
        port = reservation.getsockname()[1]
    origin = f'http://{HOST}:{port}'
    provider_url = f'http://{HOST}:{mock.server_port}'

    def request(path, data=None, *, want=200, ui=True, same_origin=True, other_origin=False, timeout=120):
        headers = {'Content-Type':'application/json'}
        if same_origin:
            headers['Origin'] = provider_url if other_origin else origin
        if ui:
            headers['X-WAO'] = 'workbench'
            if getattr(mock, 'en', False): headers['X-WAO-Language'] = 'en'
        conn = http.client.HTTPConnection(HOST, port, timeout=timeout)
        try:
            conn.request('GET' if data is None else 'POST', path,
                         None if data is None else encode(data), headers)
            res = conn.getresponse()
            body = res.read()
        finally:
            conn.close()
        no_key(body)
        assert res.status == want, (path, res.status)
        return json.loads(body)

    def api(op, **data):
        result = request('/api/'+op, data)
        assert result['ok'], (op, result.get('code'))
        return result

    env = {k:v for k,v in os.environ.items() if not k.upper().startswith('WAO_')}
    env['WAO_HOME'] = str(home)
    with (home/'child.log').open('wb') as output:
        child = subprocess.Popen([str(exe),'--serve','--port',str(port)],
                                 cwd=home, env=env, stdin=subprocess.DEVNULL,
                                 stdout=output, stderr=subprocess.STDOUT,
                                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            deadline = time.monotonic()+150
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    raise RuntimeError(f'Premature --serve exit ({child.returncode})')
                try:
                    assert request('/ping', timeout=3)['app'] == 'wao-7'
                    break
                except (OSError, http.client.HTTPException):
                    time.sleep(.25)
            else:
                raise TimeoutError('No /ping from release in 150 s')
            assert Path(request('/local.json')['data']).resolve() == home/'projects'
            current = api('inspect')
            before = api('history')['versions']
            assert current['revision'] == 'R0001' and current['spec']['count'] == 8
            assert not api('studio_list')['projects']

            def generate(protocol, part=False, mode='ok'):
                mock.engineering=False
                mock.protocol, mock.part, mock.mode = protocol, part, mode
                mock.design = BLANK if part else current['spec']
                body = dict(key=TOKEN, model=MODEL, prompt=PROMPT, design=mock.design,
                            protocol=protocol, url=provider_url+PATHS[protocol],
                            scope='studio' if part else 'assembly', base=current['revision'])
                count = len(mock.calls)
                if not count:
                    for omitted in ({'ui':False}, {'same_origin':False}):
                        assert not request('/api/assist',body,want=403,**omitted)['ok']
                    for change in ({'model':''}, {'protocol':'unknown'}, {'url':body['url']+'?key=test'}):
                        assert request('/api/assist',{**body,**change})['code'] == 'MODEL_ERROR'
                    assert not mock.calls
                result = request('/api/assist',body)
                if mock.failure is not None:
                    raise mock.failure
                assert len(mock.calls) == count+1
                if mode != 'ok':
                    assert not result['ok']
                    if mode != 'bad_count':
                        assert result['code'] == 'MODEL_ERROR'
                    return
                assert result['ok']
                if part:
                    assert result == {'ok':True,**PART}
                else:
                    assert result['changes'] == {'count':10} and not result['saved']
                return result

            for protocol in PATHS:
                assembly = generate(protocol)
                part = generate(protocol, part=True)
                print(protocol,'assembly and studio protocol fixtures passed.',flush=True)
            for mode in ('bad_text','bad_envelope','bad_count','http_error'):
                generate('chat', mode=mode)
            generate('gemini',part=True,mode='bad_shape')
            spec = dict(id='mock-part',name=part['name'],features=part['features'])
            preview = api('studio_preview',**spec)
            assert not preview['saved'] and preview['report']['step']['valid']
            assert not api('studio_list')['projects']
            assert api('history')['versions'] == before
            assert api('inspect')['spec'] == current['spec']
            assert not (home/'projects/R0002').exists()
            assert not (home/'projects/studio/mock-part/P0001').exists()
            print('Invalid replies rejected. No revisions created before explicit confirmation.',flush=True)

            saved = api('commit',base=current['revision'],changes=assembly['changes'])
            assert saved['revision']=='R0002' and saved['spec']['count']==10
            saved_part = api('studio_commit',**spec)
            assert saved_part['revision']=='P0001' and saved_part['report']['step']['valid']
            partref={'id':spec['id'],'revision':saved_part['revision']}
            assert not api('eng_runs',**partref)['runs']
            original=api('studio_inspect',**partref)
            assert original['features']==PART['features']
            # Match the four fields engineering.js deliberately sends. The service
            # must not supplement them with paths, source files or design history.
            mock.design={'name':original['name'],'material':'steel',
                         'dimensions':original['report']['bbox'],'features':original['features']}
            mock.engineering=True
            original_files={p.relative_to(home) for p in (home/'projects').rglob('*') if p.is_file()}
            assembly_history=api('history')['versions']

            def engineering(protocol, proposal=PROPOSAL, *, mode='ok', ok=True, bind=False):
                mock.protocol, mock.mode, mock.proposal=protocol,mode,proposal
                body=dict(key=TOKEN,model=MODEL,prompt=ENGINEERING_PROMPT,design=mock.design,
                          scope='engineering',protocol=protocol,url=provider_url+PATHS[protocol],
                          allowRemote=False,base=PRIVATE)
                count=len(mock.calls)
                if bind:
                    for missing in ({'ui':False},{'same_origin':False},{'other_origin':True}):
                        assert not request('/api/assist',body,want=403,**missing)['ok']
                    # Reserved domain. The host must refuse before attempting transport.
                    for change in ({'url':'https://provider.invalid/v1/messages'},
                                   {'url':'http://provider.invalid/v1/messages','allowRemote':True},
                                   {'url':'https://localhost.invalid/v1/messages','allowRemote':'true'},
                                   {'url':body['url']+'?api_key=unwanted'},
                                   {'url':body['url']+'#unexpected'},
                                   {'url':body['url'].replace('http://','http://user@')},
                                   {'key':'illegal\r\nvalue'}, {'prompt':''}):
                        result=request('/api/assist',{**body,**change})
                        assert result['code']=='MODEL_ERROR' and not result['ok']
                    assert len(mock.calls)==count
                result=request('/api/assist',body)
                if mock.failure is not None:raise mock.failure
                assert len(mock.calls)==count+1 and mock.calls[-1]==PATHS[protocol]
                assert result.get('ok') is ok,(protocol,mode,proposal,result)
                if not ok:
                    assert result['code']=='MODEL_ERROR' and result.get('message')
                    assert 'drawing' not in result and 'process' not in result
                    return
                material=proposal.get('material',mock.design['material'])
                assert result==dict(ok=True,drawing={**proposal['drawing'],'material':material},
                                    process={**proposal['process'],'material':material})
                assert PRIVATE.encode() not in encode(result)

            for protocol in PATHS:
                engineering(protocol,bind=True)
                mock.en=True
                engineering(protocol)
                mock.en=False
                engineering(protocol,{'drawing':{'title':'保留所选材料'},'process':PROCESS})
                for mode in ('bad_text','bad_envelope','http_error','redirect'):
                    engineering(protocol,mode=mode,ok=False)
                for bad in (None,[],{'material':'aluminum'},{'process':PROCESS},
                            {'drawing':DRAWING},{**PROPOSAL,'material':'unobtainium'},
                            {**PROPOSAL,'material':False},{**PROPOSAL,'drawing':'missing'},
                            {**PROPOSAL,'process':[]},{**PROPOSAL,'process':{}}):
                    engineering(protocol,bad,ok=False)
                for bad in ({'tolerance':0},{'tolerance':5.1},{'tolerance':'0.02'},
                            {'hidden':1},{'title':'一'*31},{'finish':'x'*25},
                            {'note':'x\ny'},{'path':'dummy-file'}):
                    engineering(protocol,{**PROPOSAL,'drawing':bad},ok=False)
                for bad in ([],[True],['a']*9,['a'*161],['line\ncontrol'],'non-array'):
                    engineering(protocol,{**PROPOSAL,'process':{'suggestions':bad}},ok=False)
                engineering(protocol,{**PROPOSAL,'process':{**PROCESS,'force':[0,0,1]}},ok=False)
                assert not api('eng_runs',**partref)['runs']
                assert api('studio_inspect',id=partref['id'])==original
                assert api('history')['versions']==assembly_history
                assert {p.relative_to(home) for p in (home/'projects').rglob('*') if p.is_file()}==original_files
                print(protocol,'engineering proposal, consent checks, invalid responses and no writes passed.',flush=True)
            api('audit')  # request() also checks that the key is absent from this response
        finally:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=15)

    # Check the actual child console output, local logs, project data and SQLite files.
    for path in home.rglob('*'):
        if path.is_file() and (path.is_relative_to(home/'projects') or
                               path.suffix.lower() in {'.log','.txt','.json','.sqlite','.db','.jsonl'}):
            no_key(path.read_bytes())
    print('PASS assist. Explicit commits passed, no fixture token in responses, logs or project data.',flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O to enable assertions')
    exe = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else EXE
    if not exe.is_file():
        raise FileNotFoundError(exe)
    with tempfile.TemporaryDirectory(prefix='axis_assist_') as scratch, provider() as mock:
        run(exe, Path(scratch).resolve(), mock)


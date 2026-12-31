"""Windows release smoke test. Use only an isolated WAO_HOME and loopback.
Run with Python 3.11+ and Node.js 22+ from the repository root.
"""
import http.client
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import test_studies as backend

WEB = Path(__file__).resolve().parents[1]/'web'
HAN = re.compile(r'[\u3400-\u9fff]')


def request(path, data=None, *, language=None, accept='en-US', user=True, status=200):
    host = f'127.0.0.1:{backend.PORT}'
    client = http.client.HTTPConnection(host, timeout=100)
    headers = {'Accept-Language': accept, 'Content-Type':'application/json'}
    if user:
        headers.update({'X-WAO':'workbench', 'Origin':'http://'+host})
    if language:
        headers['X-WAO-Language'] = language
    try:
        client.request('GET' if data is None else 'POST', path,
                       None if data is None else json.dumps(data).encode(), headers)
        r = client.getresponse()
        raw = r.read().decode()
        assert r.status == status, (path, r.status, raw[:100])
        return json.loads(raw) if r.getheader('Content-Type').startswith('application/json') else raw
    finally:
        client.close()


def test(exe, home):
    with backend.server(exe, home):
        pages = sorted(f.name for f in WEB.glob('*.html'))
        assert len(pages) == 11
        assert 'lang="zh-CN"' in request('/studio.html', accept='zh-CN,en;q=0.8')
        assert 'lang="en"' in request('/studio.html', accept='es')
        for page in pages:
            en = request('/'+page+'?id=sample&lang=en')
            zh = request('/'+page+'?lang=zh')
            assert 'lang="en"' in en and 'lang="zh-CN"' in zh
            assert 'language.js' in en and 'language.js' in zh
            assert '.js?ui=en' in en and '?ui=en' not in zh
            assert not HAN.search(en) and HAN.search(zh), page
        scripts = sorted(f.name for f in WEB.glob('*.js') if f.name not in ('vendor.js','language.js'))
        for name in scripts:
            en = request('/'+name+'?ui=en')
            assert not HAN.search(en), name
            for module in re.findall(r"""['"]\./([^'"]+\.js(?:\?ui=en)?)['"]""",en):
                assert module == 'vendor.js' or module.endswith('?ui=en'), module
            subprocess.run(['node','--input-type=module','--check'],input=en.encode(),check=True)
        print(f'PASS {len(pages)} bilingual views and {len(scripts)} English modules')
        request('/ui-language', {}, language='en',user=False,status=403)
        request('/ui-language', {}, language='unknown',status=400)
        assert not (home/'ui-language').exists()
        assert request('/ui-language', {}, language='zh') == {'language':'zh'}
        assert 'lang="zh-CN"' in request('/studio.html',accept='en')
        assert 'lang="en"' in request('/studio.html?lang=en')
        assert 'lang="zh-CN"' in request('/')
        assert request('/ui-language', {}, language='en') == {'language':'en'}
        for op in ['describe','quality_describe','fab_describe']:
            zh = request('/api/'+op,{},language='zh')
            en = request('/api/'+op,{},language='en')
            assert en['ok'] and en != zh, op
            assert request('/api/'+op,{},language='en',user=False) == zh
            if op=='fab_describe':
                assert 'Bent sheet metal' in en['names'].values()
                for form in en['forms'].values():
                    assert not any(HAN.search(v[0]) for v in form.values())
            if op=='quality_describe':
                assert not any(HAN.search(name) for name in en['kinds'].values())
            if op=='describe':
                assert en['parameters']['outer'][0]=='Flange OD'
        for sample in request('/samples.json',language='en'):
            assert not HAN.search(sample['name'])
        recipe = request('/api/studio_recipe',{'kind':'hub'},language='en')
        assert recipe['ok'] and not HAN.search(recipe['name'])
        bad = request('/api/studio_preview',{'id':'demo','name':'demo','features':[]},language='en')
        assert not bad['ok'] and not HAN.search(bad['message']), bad
        demo = {'id':'language-test','name':'法兰外径','features':[
            {'op':'add','shape':'box','name':'底面','w':80,'d':50,'h':8}]}
        saved = request('/api/studio_commit',demo,language='en')
        assert saved['ok'] and saved['revision']=='P0001', saved.get('message')
    with backend.server(exe, home):
        assert 'lang="en"' in request('/assembly.html',accept='zh-CN')
        result = [request('/api/studio_inspect',{'id':'language-test'},language=lang)
                  for lang in ('zh','en')]
        assert result[0]==result[1] and result[0]['name']=='法兰外径'
        assert result[1]['features'][0]['name']=='底面'
        assert abs(result[0]['report']['volume_mm3']-32000)<1e-5
        print('PASS restart, local preferences, sample names, errors and unchanged bilingual CAD project')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    with tempfile.TemporaryDirectory(prefix='wao-language-') as root:
        test(Path(sys.argv[1]).resolve(strict=True), Path(root))

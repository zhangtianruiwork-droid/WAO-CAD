"""Check bundled offline examples through the same local API, no GUI or existing projects."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys, json
from test_studies import server, api, http

def check(exe, query):
    with TemporaryDirectory(prefix='axis-library-') as t, server(exe,Path(t)):
        code,headers,blob=http('/showcase.js'+query)
        assert code==200 and 'javascript' in headers['Content-Type']
        data=json.loads(blob.decode('utf8').split('export const showcase=',1)[1])
        assert len(data['parts'])==7
        assert api('studio_list')['projects']==[] and api('asm_list')['projects']==[]
        prefix='demo01-'
        ids={}
        for p in data['parts']:
            r=api('studio_commit',**{**p,'id':prefix+p['id']})
            assert r['id']==prefix+p['id'] and r['revision']=='P0001'
            ids[p['id']]=r
            assert api('studio_verify',id=r['id'])['step']['valid']
        a=data['assembly']
        items=[{**x,'part':ids[x['part']]['id'],'revision':ids[x['part']]['revision']} for x in a['instances']]
        kit=api('asm_commit',id=prefix+a['id'],name=a['name'],instances=items)
        assert kit['id']==prefix+a['id'] and kit['report']['status']=='clear_at_samples'
        assert api('asm_verify',id=kit['id'])['ok']
        assert len(api('studio_list')['projects'])==7 and len(api('asm_list')['projects'])==1
        api('studio_commit',False,**{**data['parts'][0],'id':prefix+'mount'})
        assert api('studio_inspect',id=prefix+'mount')['revision']=='P0001'
        print('PASS offline showcase, assembly links, STEP readbacks and conflict check.')

if __name__=='__main__':
    for query in ('', '?ui=en'):
        check(Path(sys.argv[1]).resolve(), query)

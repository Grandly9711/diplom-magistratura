"""Exercise personal access on the running loopback stand with disposable identities."""
import json, os, re, secrets, ssl, sys, subprocess
from pathlib import Path
from http.client import HTTPSConnection
sys.path.insert(0,str(Path(__file__).resolve().parent))
import operators

def req(path,expect=200,session=('', ''),data=None,origin='https://localhost:18768'):
    context=ssl.create_default_context(cafile=str(operators.PRIVATE/'panel.crt'))
    conn=HTTPSConnection('localhost',18768,context=context,timeout=50)
    try:
        conn.request('GET' if data is None else 'POST',path,None if data is None else json.dumps(data),
                     {'Origin':origin,'Cookie':session[0],'X-Session':session[1],'Content-Type':'application/json'})
        response=conn.getresponse()
        body=response.read()
        assert response.status==expect,(path,response.status,expect)
        return body,response.getheader('Set-Cookie','')
    finally:
        conn.close()
def login(cred):
    _,c=req('/login',data=cred)
    assert c.startswith('__Host-shue=') and all(flag in c for flag in ['HttpOnly','Secure','SameSite=Strict'])
    cookie=c.split(';')[0]
    page,_=req('/',session=(cookie,''))
    return cookie,re.search(rb'name="session" content="([a-f0-9]+)"',page)[1].decode()
def main():
    os.umask(0o077)
    os.chdir(Path(__file__).resolve().parent)
    req('/state',401)
    req('/audit.jsonl',401)
    req('/run/sample',401,data={})
    req('/login',401,data={'name':'test-invalid','password':secrets.token_hex(16)})
    req('/login',403,data={},origin='https://example.org')
    print('Anonymous 401, wrong password 401, bad origin 403')
    cred={}
    try:
        for role in ['admin','operator','auditor']:
            name='test-'+role+'-'+secrets.token_hex(3)
            password=secrets.token_urlsafe(24)
            operators.change('add',name,role,password)
            cred[role]=dict(name=name,password=password)
        admin=login(cred['admin'])
        auditor=login(cred['auditor'])
        op=login(cred['operator'])
        req('/run/sample',403,(admin[0],''),{})
        req('/run/sample',403,auditor,{})
        req('/run/policy',403,op,{})
        req('/audit-search',403,op,{})
        req('/audit.jsonl',403,op)
        req('/receipt.json',403,op)
        info=json.loads(req('/run/sample',200,op,{})[0])
        assert info['result']['phase']=='Verified' and not info['error'] and info['detail']['code']==0
        assert info['audit']['valid'] and 'report' not in info['events'][0]
        print('Operator sample Verified, policy/search/export 403. Auditor sample 403. Missing CSRF 403')
        receipt=req('/receipt.json',session=auditor)[0]
        subprocess.run(['tools/vault','verify','private/vault.pub'],input=receipt,check=True,stdout=subprocess.DEVNULL)
        exported=req('/audit.jsonl',session=auditor)[0]
        assert all(value.encode() not in exported for value in [op[0].split('=')[1],op[1],cred['operator']['password']])
        events=json.loads(req('/audit-search',200,admin,{'search':cred['operator']['name'],'severity':'high'})[0])['events']
        assert any(e['body']['payload'].get('capability')=='policy' for e in events)
        print('Verified external signature, filtered denials, no operator secrets in export')
        req('/logout',200,auditor,{})
        req('/state',401,auditor)
        operators.change('role',cred['operator']['name'],'auditor')
        req('/state',401,op)
        operators.change('passwd',cred['admin']['name'],password=secrets.token_urlsafe(24))
        req('/state',401,admin)
        op=login(cred['operator'])
        operators.change('disable',cred['operator']['name'])
        req('/state',401,op)
        print('Logout, role change, password rotation and disable revoked sessions')
    finally:
        for c in cred.values():
            operators.change('disable',c['name'])
if __name__=='__main__':
    main()

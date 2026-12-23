"""Demonstrate detection of rewritten or shortened history in disposable PostgreSQL."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time

def run(*args, data=None):
    return subprocess.run(args, input=data, capture_output=True, check=True, text=True, timeout=35).stdout

def exercise(directory):
    engine=['docker','--host','unix:///var/run/docker.sock']
    image='sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c'
    password=secrets.token_hex(32)
    (directory/'env').write_text('POSTGRES_PASSWORD='+password+'\n')
    container=run(*engine,'run','--rm','-d','--pull=never','--tmpfs','/var/lib/postgresql',
                  '--env-file',directory/'env','-p','127.0.0.1::5432',image).strip()
    try:
        port=run(*engine,'port',container,'5432/tcp').strip().split(':')[-1]
        profile=directory/'db.url'
        profile.write_text('postgresql://postgres:'+password+'@127.0.0.1:'+port+'/postgres?sslmode=disable\n')
        for _ in range(35):
            try:
                run(*engine,'exec',container,'pg_isready','-h','127.0.0.1','-U','postgres')
                break
            except subprocess.CalledProcessError:
                time.sleep(1)
        def sql(data):
            run(*engine,'exec','-i',container,'psql','-X','-U','postgres','-v','ON_ERROR_STOP=1',data=data)
        def check(*args,valid=True):
            proc=subprocess.run(['tools/negnu','audit-check',profile,*args],capture_output=True,text=True,timeout=20)
            obj=json.loads(proc.stdout)
            assert (proc.returncode==0)==valid and obj['valid']==valid
            return obj
        sql("""CREATE SCHEMA negnu_audit;
           CREATE TABLE negnu_audit.events(seq bigint,body jsonb,hash text);
           CREATE TABLE negnu_audit.head(singleton boolean,seq bigint,hash text);
           CREATE FUNCTION negnu_audit.check_chain() RETURNS boolean LANGUAGE SQL AS 'SELECT true';
           INSERT INTO negnu_audit.events VALUES (1,jsonb_build_object('seq',1,'previous',repeat('0',64),'status','rejected'),'');
           UPDATE negnu_audit.events SET hash=encode(sha256(convert_to(body::text,'UTF8')),'hex');
           INSERT INTO negnu_audit.head SELECT true,seq,hash FROM negnu_audit.events;""")
        saved=check()
        store=directory/'isolated'
        store.mkdir()
        key=directory/'public'
        key.write_bytes(subprocess.check_output(['tools/vault','init',store]))
        proposal=dict(entries=1,head=saved['head'],previous=dict(entries=0,head='0'*64))
        raw=run('tools/vault','put',store,data=json.dumps(proposal))
        receipt=json.loads(run('tools/vault','verify',key,data=raw))
        checkpoint=directory/'checkpoint'
        checkpoint.write_text(json.dumps(dict(receipt,valid=True)))
        check(checkpoint)
        print('Original signed checkpoint confirmed')
        sql("""UPDATE negnu_audit.events SET body=body||'{"status":"accepted"}'::jsonb;""")
        check(valid=False)
        print('Changed body rejected by local recomputation')
        sql("""UPDATE negnu_audit.events SET hash=encode(sha256(convert_to(body::text,'UTF8')),'hex');
               UPDATE negnu_audit.head SET hash=(SELECT hash FROM negnu_audit.events);""")
        check()
        assert not check(checkpoint,valid=False)['checkpoint_valid']
        print('Rewritten chain internally consistent, external checkpoint mismatch detected')
        sql("DELETE FROM negnu_audit.events; UPDATE negnu_audit.head SET seq=0,hash=repeat('0',64);")
        check()
        assert not check(checkpoint,valid=False)['checkpoint_valid']
        print('Truncation detected')
    finally:
        run(*engine,'stop','--timeout','5',container)

if __name__=='__main__':
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as temp:
        exercise(Path(temp))

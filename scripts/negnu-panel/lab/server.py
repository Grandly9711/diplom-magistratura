"""Drive one local Git repository. Only Argo CD applies application manifests."""
import base64, datetime, hashlib, json, os, secrets
import signal, subprocess, sys, tarfile, tempfile, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import deploy, operators, anchor, ssl
from http.cookies import SimpleCookie,CookieError
TOOLS=ROOT/'tools'
PRIVATE=ROOT/'private'
IMAGES=json.loads((ROOT/'images/images.json').read_text())
REVISION=(ROOT/'REVISION').read_text().strip()
ENV=dict(os.environ, SYFT_CHECK_FOR_APP_UPDATE='false', SYFT_LOG_QUIET='true',
         DOCKER_HOST='unix:///var/run/docker.sock')
ENV.pop('DOCKER_CONTEXT',None)
LOCK=threading.RLock()
PORT=18768
AUTHORITY=f'localhost:{PORT}'
URL='https://'+AUTHORITY
CASES={'policy':'Автооткат','pause':'Режим замеров','a':'Git · образ A','b':'Git · образ B','down':'Потеря готовности',
       'sample':'Новое наблюдение','sign':'Подпись другого ключа','edit':'Изменённый отчёт',
       'replay':'Повторная проверка','restore':'Git · возврат к A','scan':'Инвентаризация Syft'}

def run(*args,check=True,timeout=35,cwd=ROOT,env=ENV):
    result=subprocess.run(args,cwd=cwd,env=env,capture_output=True,text=True,timeout=timeout)
    if check and result.returncode:
        raise RuntimeError(f'{Path(args[0]).name} · код {result.returncode} · {result.stderr.strip()[:350]}')
    return result

def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')

def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')

def require(condition,detail):
    if not condition:
        raise RuntimeError(detail)


def k(*args,check=True):
    return run(ROOT/'k','--request-timeout=12s',*args,check=check,timeout=18)

def get(ns,kind,*args):
    return json.loads(k('-n',ns,'get',kind,*args,'-o','json').stdout)

def argo():
    return get('argocd','application','negnu-app').get('status',{})

def refresh():
    k('-n','argocd','annotate','application','negnu-app','argocd.argoproj.io/refresh=normal','--overwrite')

def pods():
    return [p for p in get('negnu-demo','pods','-l','app=app')['items'] if not p['metadata'].get('deletionTimestamp')]

def proxy(path):
    return k('get','--raw','/api/v1/namespaces/negnu-demo/services/http:app:http/proxy/'+path,check=False)

class Stand:
    """Show only sampled cluster state. The test actions change Git or local copies of reports."""
    def __init__(self,path):
        self.temp=path
        self.session=secrets.token_hex(4)
        self.out=ROOT/'records'/(time.strftime('%Y%m%d-%H%M%S')+'-'+self.session)
        self.out.mkdir(parents=True)
        self.events=[]
        self.scans={}
        self.saved=None
        self.result={}
        self.detail={}
        self.info={}
        self.failure=None
        self.actor=None
        self.auto=True
        self.enabled=True
        self.good=None
        self.pending=None
        self.recovery=None
        self.attempted=set()
        self.audit_cache=None
        self.incident=None
        self.trace=secrets.token_hex(16)
        self.active_trace=None
        self.origin='startup'
        self.outbox=PRIVATE/'pending-audit'
        self.outbox.mkdir(mode=0o700, exist_ok=True)
        self.last=time.monotonic()

    def audit(self,kind,payload):
        """Commit an event under the panel DB role. A failure aborts the calling action."""
        if kind in ('action_requested','rollback_intent'):
            self.audit_cache=None
            require(self.audit_history()['valid'],'Автоматическое действие остановлено: аудит не подтверждён')
        event_id=secrets.token_hex(16)
        data=dict(payload,session=self.session,trace=self.trace,event_id=event_id,
                  initiator=self.origin,recorded_at=stamp())
        if self.actor:
            data.update(operator=self.actor['name'],role=self.actor['role'],login_session=self.actor['sid'])
        event=dict(Kind=kind,Subject='lab/negnu-demo/app',Payload=data)
        # Only event data is retried. Git and Kubernetes actions are never replayed.
        path=self.outbox/f'{time.time_ns()}-{event_id}.json'
        with tempfile.NamedTemporaryFile(mode='w',dir=self.outbox,delete=False) as staging:
            json.dump(event,staging)
            staging.flush()
            os.fsync(staging.fileno())
        os.replace(staging.name,path)
        self.audit_cache=None
        seq=self.flush_audit()
        if kind in ('action_requested','rollback_intent'):
            proof=self.audit_history()
            require(proof['valid'] and proof['entries']>=seq,'Не подтверждена запись намерения')
        return seq

    def flush_audit(self):
        seq=None
        for path in sorted(self.outbox.glob('*.json')):
            proc=run(TOOLS/'negnu','audit-append',PRIVATE/'audit-panel.url',path,timeout=15)
            seq=int(proc.stdout)
            path.unlink()
        return seq

    def audit_failure(self,action,error):
        try:
            self.audit('action_error',dict(case=action,incident=self.incident,
                      error_type=type(error).__name__,reason='action_failed'))
        except Exception:
            print('Событие ожидает записи в PostgreSQL')

    def audit_history(self):
        """Query persisted incident events using the independent read-only DB account."""
        if self.audit_cache and time.monotonic()-self.audit_cache[0]<4:
            return self.audit_cache[1]
        try:
            status=anchor.checkpoint()
            result=dict(**status,error=None,queued=len(list(self.outbox.glob('*.json'))))
        except Exception:
            result=dict(valid=False,entries=None,head=None,events=[],error='Аудит недоступен или нарушена целостность')
        self.audit_cache=(time.monotonic(),result)
        return result

    def setup(self):
        self.scan()
        self.execute('sample')

    def scan(self):
        reports={}
        for name in ('A','B'):
            archive=ROOT/'images'/(name+'.tar')
            require('sha256:'+hashlib.sha256(archive.read_bytes()).hexdigest()==IMAGES[name]['archive'],'OCI-архив изменился')
            with tempfile.TemporaryDirectory(dir=self.temp) as tmp:
                with tarfile.open(archive) as tar:
                    tar.extractall(tmp,filter='data')
                scan=run(TOOLS/'syft','scan','oci-dir:'+tmp,'-o','syft-json',timeout=75,env=dict(ENV,XDG_CACHE_HOME=str(self.temp)))
            data=json.loads(scan.stdout)
            require(data['descriptor']['name']=='syft','Syft не подтвердил формат отчёта')
            items=sorted({a['name'] for a in data['artifacts']})
            require(items,'Пустой результат Syft')
            dump(self.out/('syft-'+name+'.json'),data)
            reports[name]=dict(items=items,version=data['descriptor']['version'],time=stamp())
        self.scans=reports
        self.audit('inventory',dict(case='scan',scanner='Syft',scans=reports,
            changed=reports['A']['items']!=reports['B']['items'],
            added=sorted(set(reports['B']['items'])-set(reports['A']['items'])),
            images=IMAGES))


    def switch(self,name,revert=None):
        previous={p['metadata']['uid'] for p in pods()}
        revision=deploy.recover(*revert) if revert else deploy.publish(name)
        if revert:
            self.recovery['commit']=revision
        self.audit('git_published',dict(revision=revision,release=name,incident=self.incident))
        print('Git',revision,'→',name,flush=True)
        refresh()
        expected=IMAGES['B' if name=='B' else 'A']['digest']
        for attempt in range(95):
            status=argo()
            sync=status.get('sync',{})
            if sync.get('status')=='Synced' and sync.get('revision')==revision:
                current=pods()
                if len(current)==1 and current[0]['metadata']['uid'] not in previous:
                    p=current[0]
                    c=next((c for c in p['status'].get('containerStatuses',[]) if c['name']=='app'),{})
                    probe=p['spec']['containers'][0]['readinessProbe']['httpGet']['path']
                    if (c.get('imageID','').endswith(expected) and c.get('ready')==(name!='WAIT')
                        and probe==('/hold' if name=='WAIT' else '/health')
                        and 'running' in c.get('state',{})):
                        if self.probe()['ok']==(name!='WAIT'):
                            return
            if attempt in (15,40,70):refresh()
            time.sleep(1)
        raise RuntimeError('Argo CD или kubelet не подтвердили ревизию '+revision[:8]+' за время ожидания. Проверьте ./status.sh')

    def probe(self):
        start=time.monotonic()
        res=proxy('health')
        body=res.stdout.strip()
        ok=res.returncode==0 and body=='{"service":"status","ok":true}'
        return dict(http=200 if ok else None,ok=ok,body=body[:100] if ok else '',
                    ms=round((time.monotonic()-start)*1000,1) if ok else None)

    def health(self,expected):
        refresh()
        for _ in range(18):
            summary=argo()
            if summary.get('health',{}).get('status')==expected:
                break
            time.sleep(.6)
        return summary
    def verify(self,path):
        p=run(TOOLS/'negnu','verify',self.info['trust'],path,self.info['uid'],str(self.info['generation']),'--audit',PRIVATE/'audit-cli.url',self.trace,check=False)
        require(p.returncode==0 or (p.returncode==1 and 'verification refused' in p.stderr),'Проверка или запись аудита недоступна')
        return dict(code=p.returncode,stderr=p.stderr.strip(),report=json.loads(p.stdout) if p.returncode==0 else None)


    def observe(self):
        self.last=time.monotonic()
        self.saved=None
        self.detail={}
        self.result={}
        before=get('negnu-demo','deploymentverification','app')
        profile=json.loads((PRIVATE/'observer.json').read_text())
        profile['AuditTrace']=self.trace
        with tempfile.NamedTemporaryFile(mode='w',dir=self.temp) as scoped:
            json.dump(profile,scoped)
            scoped.flush()
            p=run(TOOLS/'negnu','once',scoped.name,check=False)
        cr=get('negnu-demo','deploymentverification','app')
        status=cr.get('status',{})
        phase=status.get('phase')
        require(before['metadata']['uid']==cr['metadata']['uid'] and
                before['metadata']['generation']==cr['metadata']['generation'],'Запрос изменился')
        require(phase in ('Verified','Degraded','Progressing') and p.returncode in (0,1),'Нет результата наблюдения')
        require((phase=='Verified')==(p.returncode==0) and p.stdout.strip()==status.get('envelope',''),'Ошибка записи результата в Kubernetes')
        require(not (p.returncode and 'observation unavailable' in p.stderr),'API недоступен')
        self.info=dict(uid=cr['metadata']['uid'],generation=cr['metadata']['generation'],trust=PRIVATE/'trust.json')
        current=pods()
        pod=current[0] if len(current)==1 else {}
        c=next((entry for entry in pod.get('status',{}).get('containerStatuses',[]) if entry['name']=='app'),{})
        raw=c.get('imageID','')
        actual=raw.split('@')[-1]
        name=next((n for n,m in IMAGES.items() if m['digest']==actual),'?')
        moment=stamp()
        if phase=='Verified':
            self.saved=self.temp/'valid.dsse'
            self.saved.write_text(p.stdout)
            self.detail=self.verify(self.saved)
            require(self.detail['code']==0,'Оригинал не прошёл verify')
            require(self.detail['report']['Pods'][0]['UID']==pod['metadata']['uid'] and self.detail['report']['Pods'][0]['ImageID']==raw,
                    'После наблюдения сменился Pod. Повторите замер.')
        summary=self.health('Healthy' if phase=='Verified' else phase)
        sync=summary.get('sync',{})
        self.result=dict(phase=phase,health=summary.get('health',{}).get('status','Unknown'),once=p.returncode,
                         observed=actual,until=status.get('validUntil'),name=name,observation=moment,reason=p.stderr.strip(),
                         sync=sync.get('status'),revision=sync.get('revision',''),node=pod.get('spec',{}).get('nodeName'),
                         pod=pod.get('metadata',{}).get('name'),podUID=pod.get('metadata',{}).get('uid'),
                         ready=c.get('ready'),imageID=raw,container=c.get('containerID'))
        dump(self.out/f'{len(self.events)+1:03d}-status.json',cr)
        return self.probe()

    def negative(self):
        # Use only the lab's current observation and a dedicated disposable test key.
        obj=json.loads(self.saved.read_bytes())
        raw=base64.b64decode(obj['payload'])
        kind=obj['payloadType'].encode()
        message=self.temp/'test-input'
        message.write_bytes(b'DSSEv1 %d %s %d '%(len(kind),kind,len(raw))+raw)
        sig=subprocess.check_output(['openssl','pkeyutl','-sign','-inkey',PRIVATE/'negative.pem','-rawin','-in',message],timeout=6)
        obj['signatures'][0]['sig']=base64.b64encode(sig).decode()
        dest=self.temp/'other.dsse'
        dump(dest,obj)
        return dest

    def plan(self,http):
        """Pin a verified Git snapshot or schedule a single response to a known image mismatch."""
        r=self.result
        self.pending=None
        if r['sync']!='Synced' or not r['podUID']:
            return
        sha=r['revision']
        if (r['phase']=='Verified' and r['health']=='Healthy' and r['name']=='A'
                and self.detail.get('code')==0 and http['ok'] and r['ready']):
            require(deploy.head()==sha,'Не удалось связать проверку с текущей веткой main')
            deploy.check_tree(sha,'A')
            dep=get('negnu-demo','deployment','app')
            report=self.detail['report']
            require(dep['metadata']['uid']==report['DeploymentUID'] and
                    dep['metadata']['generation']==report['DeploymentGeneration'] and
                    dep['spec']['template']['metadata']['annotations']['demo.negnu.io/run']==
                    json.loads(deploy.git('show',sha+':k8s/argocd/negnu/application/deployment.json'))
                    ['spec']['template']['metadata']['annotations']['demo.negnu.io/run'],
                    'Deployment изменился во время проверки')
            self.good=dict(revision=sha,podUID=r['podUID'],until=r['until'],deployment=report['DeploymentUID'])
            (self.temp/'approved.dsse').write_bytes(self.saved.read_bytes())
        elif self.enabled and self.mismatch() and sha not in self.attempted:
            if not self.good or self.good['until']<=time.time()+12:
                self.failure='Нет свежей точки возврата. Восстановите A вручную и получите новый замер.'
                return
            self.pending=dict(bad=sha,good=self.good['revision'],podUID=r['podUID'],at=time.time()+12)

    def mismatch(self):
        """Only the known B digest plus an actual rejection qualifies. Readiness failures never qualify."""
        r=self.result
        return (r['phase']=='Degraded' and r['once']==1 and r['sync']=='Synced'
                and r['imageID']=='localhost/negnu-teaching@'+IMAGES['B']['digest']
                and r['observed']!=IMAGES['A']['digest'])

    def recover(self):
        """Recheck both sides under LOCK, publish once and verify the new Pod before declaring recovery."""
        plan=self.pending
        self.origin='auto-rollback'
        self.trace=self.active_trace or plan['bad']
        self.pending=None
        self.attempted.add(plan['bad'])
        self.recovery=dict(**plan,status='checking')
        start=time.monotonic()
        try:
            self.observe()
            r=self.result
            require(self.enabled and self.mismatch() and r['revision']==plan['bad']
                    and r['podUID']==plan['podUID'],'Состояние изменилось. Автооткат отменён.')
            dep=get('negnu-demo','deployment','app')
            require(dep['metadata']['uid']==self.good['deployment'] and
                    dep['spec']['template']['spec']['containers'][0]['image']==r['imageID'],
                    'Нет подтверждения подмены в Deployment')
            verified=self.verify(self.temp/'approved.dsse')
            require(verified['code']==0 and verified['report']['Pods'][0]['UID']==self.good['podUID']
                    and self.good['revision']==plan['good'],'Точка возврата больше не подтверждена.')
            self.audit('rollback_intent',dict(incident=plan['bad'],case='rollback',**plan))
            self.switch('A',(plan['good'],plan['bad']))
            http=self.observe()
            require(self.result['revision']==self.recovery['commit'] and self.result['phase']=='Verified'
                    and self.result['health']=='Healthy' and self.result['sync']=='Synced'
                    and self.detail.get('code')==0 and http['ok'],'Нет подтверждения восстановления')
            self.plan(http)
            require(self.good['revision']==self.recovery['commit'],'Не удалось закрепить новый выпуск')
            self.recovery['status']='verified'
        except Exception as exc:
            self.recovery.update(status='stopped',error=str(exc))
            http=dict(http=None,ok=False)
            self.failure='Автооткат остановлен. '+str(exc)
        self.record('rollback',start,http)

    def execute(self,action,origin='scheduler'):
        require(action in CASES,'Неизвестная операция')
        self.origin=origin
        follow=self.active_trace and action in ('sample','restore','a','policy','pause')
        self.trace=self.active_trace if follow else secrets.token_hex(16)
        if action=='policy':
            self.audit('action_requested',dict(case=action,enabled=not self.enabled,incident=self.incident))
            self.failure=None
            self.enabled=not self.enabled
            self.audit('policy_changed',dict(case='policy',enabled=self.enabled))
            self.pending=None
            if self.enabled:self.execute('sample')
            return
        require(not self.pending or action in ('restore','a'),'Дождитесь автоотката или отключите его')
        self.failure=None
        if action!='sample' or origin=='panel':
            self.audit('action_requested',dict(case=action,incident=self.incident))
        if action=='pause':
            self.auto=not self.auto
            self.audit('policy_changed',dict(case='pause',enabled=self.auto))
            if self.auto:self.execute('sample')
            return
        start=time.monotonic()
        if action in ('a','restore','b','sample','down'):
            self.pending=None
            self.result={}
            self.saved=None
            self.detail={}
            if action in ('a','b','restore'):
                self.switch('B' if action=='b' else 'A')
            if action=='down':
                self.switch('WAIT')
            http=self.observe()
        elif action=='scan':
            self.scan()
            http=self.probe()
        else:
            require(self.saved is not None,'Сначала получите свидетельство для A')
            if action!='replay':
                # Refresh before each negative sample so an expired envelope cannot mask a refusal.
                self.observe()
                require(self.saved is not None,'Нет свежего положительного контроля')
            path=self.saved
            if action=='sign':
                path=self.negative()
                require(json.loads(path.read_bytes())['payload']==json.loads(self.saved.read_bytes())['payload'],'Различается содержимое отчётов')
            if action=='edit':
                data=json.loads(self.saved.read_text())
                raw=base64.b64decode(data['payload'])
                doc=json.loads(raw)
                old=doc['Observation']['Pods'][0]['ContainerID'].encode()
                require(raw.count(old)==1,'Не удалось подготовить тестовый пример')
                data['payload']=base64.b64encode(raw.replace(old,b'containerd://lab-sample')).decode()
                path=self.temp/'modified.dsse'
                dump(path,data)
            self.detail=self.verify(path)
            if action in ('sign','edit'):
                require(self.detail['code']==1 and self.verify(self.saved)['code']==0,'Ошибка парного контроля отчётов')
                self.detail['control']=0
                self.detail['test_envelope']=path.read_text()
                original=json.loads(self.saved.read_bytes())
                sample=json.loads(path.read_bytes())
                self.detail['same_payload']=original['payload']==sample['payload']
                self.detail['same_signature']=original['signatures'][0]['sig']==sample['signatures'][0]['sig']
                require(self.detail['same_payload']==(action=='sign') and self.detail['same_signature']==(action=='edit'),'Ошибка изоляции тестовой переменной')
                for label, envelope in (('original',original),('sample',sample)):
                    self.detail[label+'_payload_sha256']=hashlib.sha256(base64.b64decode(envelope['payload'])).hexdigest()
                    self.detail[label+'_signature_sha256']=hashlib.sha256(base64.b64decode(envelope['signatures'][0]['sig'])).hexdigest()
            if action=='replay':
                self.result['health']=self.health('Healthy' if self.detail['code']==0 else 'Progressing')['health']['status']
            http=self.probe()
        self.record(action,start,http)
        if action in ('a','b','sample','restore','down'):
            try:
                self.plan(http)
            except Exception as error:
                self.good=None
                self.pending=None
                self.failure='Нет точки возврата. '+str(error)

    def record(self,action,start,http):
        if action=='rollback':
            title='Автооткат · '+('подтверждён' if self.recovery['status']=='verified' else 'остановлен')
        else:
            title=CASES[action]
        entry=dict(n=len(self.events)+1,time=stamp(),case=action,title=title,
                   http=http,elapsed=round((time.monotonic()-start)*1000),**self.result)
        if action!='scan':
            entry.update(self.detail)
        else:
            entry['scans']=self.scans
        if action=='rollback':
            entry['recovery']=self.recovery.copy()
        if self.result.get('phase')=='Degraded' and self.result.get('name')=='B':
            self.incident=self.result['revision']
        if self.result.get('phase') in ('Degraded','Progressing') and action!='scan':
            self.active_trace=self.trace
        entry['trace']=self.trace
        entry['requestUID']=self.info.get('uid')
        entry['requestGeneration']=self.info.get('generation')
        entry['incident']=self.incident
        entry['audit_seq']=self.audit('panel_event',entry)
        if self.result.get('phase')=='Verified' and action in ('rollback','restore','a','sample'):
            self.incident=None
            self.active_trace=None
        self.events.append(entry)
        with (self.out/'events.jsonl').open('a') as f:
            print(json.dumps(entry,ensure_ascii=False),file=f)
        print(f"{entry['time']}  {entry['title']}  HTTP={http['http']}  {entry['phase']}  Argo={entry['health']}  verify={entry.get('code','—')}")

    def state(self):
        return dict(audit=self.audit_history(),enabled=self.enabled,good=self.good,pending=self.pending,recovery=self.recovery,
                    now=time.time(),result=self.result,detail=self.detail,scans=self.scans,live=self.probe(),
                    events=self.events[-80:][::-1],uid=self.info.get('uid','—'),auto=self.auto,rev=REVISION[:8],images=IMAGES,
                    session=self.session,hasReport=self.saved is not None,error=self.failure)

COOKIE='__Host-shue'
SESSIONS={}
AUTH_LOCK=threading.RLock()
LOGIN_LIMIT=threading.BoundedSemaphore(1)
ATTEMPTS=[]
ROLE_TITLES={'admin':'Администратор','operator':'Оператор','auditor':'Аудитор','probe':'Служба проверок'}


def record_access(action,identity,allowed=True,**extra):
    """Keep a separate access trace outside the current rollout's correlation id."""
    with LOCK:
        saved=stand.trace,stand.origin,stand.actor
        try:
            stand.trace=secrets.token_hex(16)
            stand.origin='authentication'
            stand.actor=identity
            stand.audit('panel_event' if allowed else 'action_error',
                        dict(case=action,title=action,passed=allowed,**extra))
        finally:
            stand.trace,stand.origin,stand.actor=saved


class WebServer(ThreadingHTTPServer):
    """Complete TLS inside the worker so a stalled client cannot block accept."""
    def finish_request(self,request,client_address):
        request.settimeout(8)
        try:
            with self.context.wrap_socket(request,server_side=True) as peer:
                self.RequestHandlerClass(peer,client_address,self)
        except (ssl.SSLError,TimeoutError,ConnectionError):
            return


class Redirect(BaseHTTPRequestHandler):
    """Keep the old local address for bookmarks and the public sample service."""
    def log_message(self,*args):
        pass

    def do_GET(self):
        if self.headers.get('Host')!='127.0.0.1:18767':
            return self.send_error(403)
        if self.path not in ('/service','/health'):
            self.send_response(303)
            self.send_header('Location',URL+'/')
            self.end_headers()
            return
        reply=proxy('health' if self.path=='/health' else '')
        self.send_response(503 if reply.returncode else 200)
        self.send_header('Content-Type','application/json' if self.path=='/health' else 'text/html; charset=utf-8')
        self.send_header('Content-Security-Policy',"sandbox; default-src 'none'; style-src 'unsafe-inline'")
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(reply.stdout.encode() if not reply.returncode else b'unavailable')


class Dashboard(BaseHTTPRequestHandler):
    """Every protected route checks a revocable server session and a fixed capability."""
    def log_message(self,*args):
        pass

    def send(self,data,mime="application/json; charset=utf-8",code=200,cookie=None):
        if isinstance(data,dict):
            data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code)
        if cookie is not None:
            age=28800 if cookie else 0
            self.send_header('Set-Cookie',f'{COOKIE}={cookie}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age={age}')
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def identity(self):
        bearer=self.headers.get('Authorization','')
        if bearer and secrets.compare_digest(bearer.encode(),b'Bearer '+PROBE):
            return dict(name='probe',role='probe',sid='automated',csrf='')
        cookies=SimpleCookie()
        try:
            cookies.load(self.headers.get('Cookie',''))
        except CookieError:
            return None
        if COOKIE not in cookies:
            return None
        self.session_key=cookies[COOKIE].value
        with AUTH_LOCK:
            identity=SESSIONS.get(self.session_key)
            if not identity:
                return None
            now=time.monotonic()
            if now-identity['created']>=28800 or now-identity['last']>=1800 or not operators.current(identity):
                SESSIONS.pop(self.session_key,None)
                return None
            if self.path not in ('/state','/audit-search'):
                identity['last']=now
            return identity

    def permitted(self,user,capability):
        if capability in operators.ACTIONS[user['role']]:
            return True
        try:
            record_access('Доступ запрещён',user,False,capability=capability)
        except Exception:
            pass
        self.send({},code=403)
        return False

    def login(self):
        if not LOGIN_LIMIT.acquire(blocking=False):
            return self.send({},code=429)
        try:
            now=time.monotonic()
            ATTEMPTS[:]=[v for v in ATTEMPTS if now-v<60]
            if len(ATTEMPTS)>=25:
                return self.send({},code=429)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=2048 or self.headers.get_content_type()!='application/json':
                    return self.send({},code=400)
                data=json.loads(self.body)
                name,password=data['name'],data['password']
                if not isinstance(name,str) or not isinstance(password,str) or len(password)>128:
                    return self.send({},code=400)
                password.encode()
            except (KeyError,ValueError,TypeError):
                return self.send({},code=400)
            user=operators.authenticate(name,password) if operators.NAME.fullmatch(name) else None
            if not user:
                ATTEMPTS.append(now)
                record_access('Отказ во входе',None,False,claimed_name=name if operators.NAME.fullmatch(name) else 'invalid')
                return self.send({},code=401)
            token=secrets.token_urlsafe(32)
            user.update(sid=secrets.token_hex(12),created=now,last=now,csrf=secrets.token_hex(32))
            record_access('Вход',user)
            with AUTH_LOCK:
                for key,other in list(SESSIONS.items()):
                    if now-other['last']>=1800 or now-other['created']>=28800:
                        SESSIONS.pop(key,None)
                SESSIONS[token]=user
            return self.send({},cookie=token)
        except Exception:
            return self.send({},code=503)
        finally:
            LOGIN_LIMIT.release()

    def state(self,user):
        result=stand.state()
        role=user['role']
        result['user']=dict(name=user['name'],role=role,title=ROLE_TITLES[role],actions=sorted(operators.ACTIONS[role]))
        if role=='operator':
            fields=('n','time','case','title','http','revision','name','observed','phase','health','code','audit_seq')
            result['events']=[{k:e[k] for k in fields if k in e} for e in result['events']]
            result['detail']={k:v for k,v in result['detail'].items() if k in ('code','control')}
        if role=='probe':
            result={k:result[k] for k in ('result','detail','error','audit','pending','events')}
            result['events']=[{'audit_seq':e['audit_seq']} for e in result['events'][:1]]
            result['detail']={'code':result['detail'].get('code')}
        return self.send(result)

    def do_GET(self):
        if self.headers.get('Host')!=AUTHORITY:
            return self.send({},code=403)
        if self.path in ('/style.css','/login.js'):
            mime='text/css' if self.path.endswith('css') else 'text/javascript'
            return self.send((ROOT/'web'/self.path[1:]).read_bytes(),mime)
        user=self.identity()
        if self.path=='/' and not user:
            return self.send((ROOT/'web/login.html').read_bytes(),'text/html; charset=utf-8')
        if not user:
            return self.send({},code=401)
        if self.path=='/state':
            with LOCK:
                if user['role']!='probe' and self.identity() is not user:
                    return self.send({},code=401)
                return self.state(user)
        if user['role']=='probe':
            return self.send({},code=403)
        if self.path=='/':
            body=(ROOT/'web/index.html').read_bytes().replace(b'__TOKEN__',user['csrf'].encode())
            return self.send(body,'text/html; charset=utf-8')
        if self.path=='/app.js':
            return self.send((ROOT/'web/app.js').read_bytes(),'text/javascript')
        if self.path in ('/audit.jsonl','/events.jsonl','/syft-A.json','/syft-B.json','/receipt.json'):
            if not self.permitted(user,'export'):
                return
            try:
                record_access('Выгрузка',user,resource=self.path)
                if self.path=='/receipt.json':
                    return self.send(anchor.checkpoint()['external'])
                if self.path=='/audit.jsonl':
                    data=run(TOOLS/'negnu','audit-export',PRIVATE/'audit-reader.url',timeout=20).stdout
                    return self.send(data.encode(),'application/x-ndjson')
                return self.send((stand.out/self.path[1:]).read_bytes(),'text/plain; charset=utf-8')
            except Exception:
                return self.send({},code=503)
        self.send({},code=404)

    def do_POST(self):
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<=size<=4096 or self.headers.get('Transfer-Encoding'):
                return self.send({},code=413)
            self.body=self.rfile.read(size)
            if len(self.body)!=size:
                return self.send({},code=400)
        except ValueError:
            return self.send({},code=400)
        if self.headers.get('Host')!=AUTHORITY or self.headers.get('Origin')!=URL:
            return self.send({},code=403)
        if self.path=='/login':
            return self.login()
        user=self.identity()
        if not user:
            return self.send({},code=401)
        if user['role']!='probe' and not secrets.compare_digest(self.headers.get('X-Session','').encode(),user['csrf'].encode()):
            try:
                record_access('Неверный токен запроса',user,False)
            except Exception:
                pass
            return self.send({},code=403)
        if self.path=='/logout' and user['role']!='probe':
            with AUTH_LOCK:
                SESSIONS.pop(self.session_key,None)
            try:
                record_access('Выход',user)
            except Exception:
                print('Выход ожидает записи в журнал')
            self.send({},cookie='')
            return
        if self.path=='/audit-search':
            if not self.permitted(user,'audit'):
                return
            return self.search()
        case=self.path.removeprefix('/run/')
        if not self.path.startswith('/run/') or case not in CASES:
            return self.send({},code=404)
        if not self.permitted(user,case):
            return
        with LOCK:
            if self.identity() is not user and user['role']!='probe':
                return self.send({},code=401)
            stand.actor=user
            try:
                stand.audit_cache=None
                if not stand.audit_history()['valid']:
                    record_access('Нет внешнего подтверждения',user,False,capability=case)
                    return self.send({},code=503)
                stand.execute(case,'panel')
            except Exception as error:
                stand.failure=str(error)
                stand.audit_failure(case,error)
            finally:
                stand.actor=None
            self.state(user)

    def search(self):
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=4096:
                return self.send({},code=400)
            params=self.body
            with LOCK:
                if not stand.audit_history()['valid']:
                    return self.send({},code=503)
            result=subprocess.run([TOOLS/'negnu','audit-query',PRIVATE/'audit-reader.url'],
                                  input=params,capture_output=True,timeout=13,check=True)
            records=[json.loads(line) for line in result.stdout.splitlines()]
            self.send(dict(events=records[:25],more=len(records)>25))
        except (ValueError,subprocess.SubprocessError,TimeoutError):
            self.send({},code=400)


def period():
    while not stop.wait(2):
        with LOCK:
            if stand.pending and time.time()>=stand.pending['at']:
                try:
                    stand.recover()
                except Exception as error:
                    stand.failure=str(error)
                    stand.audit_failure('rollback',error)
                    print('Ошибка аудита автоотката:',error)
            elif not stand.pending and stand.auto and time.monotonic()-stand.last>35:
                try:
                    stand.execute('sample')
                except Exception as error:
                    stand.failure=str(error)
                    stand.audit_failure('sample',error)
                    print('Наблюдение:',error)

def check():
    for case,phase,health,code,http in [
        ('a','Verified','Healthy',0,200),('scan','Verified','Healthy',None,200),
        ('b','Degraded','Degraded',None,200),('restore','Verified','Healthy',0,200),
        ('edit','Verified','Healthy',1,200),('sign','Verified','Healthy',1,200),
        ('replay','Verified','Healthy',0,200),('down','Progressing','Progressing',None,None),
        ('restore','Verified','Healthy',0,200)]:
        stand.execute(case)
        e=stand.events[-1]
        require((e['sync'],e['phase'],e['health'],e.get('code'),e['http']['http'])==('Synced',phase,health,code,http),str(e)[:600])
        if case in ('a','b','restore','down'):
            require(e['revision']==run('git','-C',ROOT/'workdir','rev-parse','HEAD').stdout.strip(),'Git revision mismatch')
    print('Все проверки пройдены')

if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
    stop=threading.Event()
    PROBE=(PRIVATE/'probe.token').read_bytes().strip()
    require(len(PROBE)==64,'Missing probe token')
    with tempfile.TemporaryDirectory(prefix='shue-live-') as temp, WebServer(('127.0.0.1',PORT),Dashboard) as server, ThreadingHTTPServer(('127.0.0.1',18767),Redirect) as redirects:
        server.context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.context.minimum_version=ssl.TLSVersion.TLSv1_3
        server.context.load_cert_chain(PRIVATE/'panel.crt',PRIVATE/'panel.key')
        stand=Stand(Path(temp))
        stand.setup()
        if '--check' in sys.argv:
            check()
        else:
            print('Панель',URL)
            thread=threading.Thread(target=period,daemon=True)
            thread.start()
            threading.Thread(target=redirects.serve_forever,daemon=True).start()
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                stop.set()
                thread.join(timeout=20)

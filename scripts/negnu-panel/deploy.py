"""Commit the selected lab release into the local Git repository watched by Argo CD."""
import json,sys,subprocess,secrets,re
from pathlib import Path
root=Path(__file__).resolve().parent
repo=root/'workdir'
public=root/'public/release.git'
dest=repo/'k8s/argocd/negnu/application'
def git(*args):
    return subprocess.run(['git','-C',repo,*args],capture_output=True,check=True,text=True).stdout.strip()
def publish(name):
    if name not in ('A','B','WAIT'):raise ValueError(name)
    if not (repo/'.git').exists():
        git('init','-q','--template=','-b','main')
        git('config','user.name','NeGNU SHUE Lab')
        git('config','user.email','demo@localhost.invalid')
        git('config','commit.gpgsign','false')
        git('remote','add','origin',str(public))
    else:
        head()
    dest.mkdir(parents=True,exist_ok=True)
    for filename,data in manifests(name,secrets.token_hex(5)).items():
        (dest/filename).write_text(data)
    git('add','--','k8s')
    if git('diff','--cached','--name-only'):
        git('commit','-m','Lab deployment '+name)
    git('push',public,'main')
    return git('rev-parse','HEAD')

def manifests(name,nonce):
    """Render the lab's full manifest set, allowing an existing rollout nonce for comparison."""
    meta=json.loads((root/'images/images.json').read_text())
    dep=json.loads((root/'config/deployment.json').read_text())
    request=json.loads((root/'config/request.json').read_text())
    revision=(root/'REVISION').read_text().strip()
    prefix='localhost/negnu-teaching@'
    request['spec'].update(image=prefix+meta['A']['digest'],revision=revision)
    template=dep['spec']['template']
    template['metadata']['annotations']['verify.negnu.io/revision']=revision
    # Give every demonstration a new Pod template, including a repeat of A.
    template['metadata']['annotations']['demo.negnu.io/run']=nonce
    app=template['spec']['containers'][0]
    app.update(image=prefix+meta['B' if name=='B' else 'A']['digest'], imagePullPolicy='Never',
        ports=[dict(name='http',containerPort=8080)],readinessProbe=dict(
            httpGet=dict(path='/hold' if name=='WAIT' else '/health',port=8080),periodSeconds=2,failureThreshold=1))
    service=dict(apiVersion="v1",kind="Service",metadata=dict(name="app",namespace="negnu-demo"),spec=dict(selector=dict(app="app"),ports=[dict(name="http",port=80,targetPort=8080)]))
    return {key+'.json':json.dumps(value,indent=2)+'\n'
            for key,value in [('deployment',dep),('request',request),('service',service)]}

def head():
    """Require one clean, local main matching the lab's published revision before writing."""
    sha=git('rev-parse','HEAD')
    if (git('branch','--show-current')!='main' or git('status','--porcelain') or
        git('ls-remote',public,'refs/heads/main').split()[0]!=sha):
        raise ValueError('Ветка main изменилась или есть локальные правки. Автоматическая запись остановлена.')
    return sha

def check_tree(sha,name):
    """Only recognize the three regular files generated for the expected release."""
    if not re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}',sha):
        raise ValueError('Неверная ревизия Git')
    folder=dest.relative_to(repo).as_posix()+'/'
    obj=json.loads(git('show',sha+':'+folder+'deployment.json'))
    nonce=obj['spec']['template']['metadata']['annotations']['demo.negnu.io/run']
    files=manifests(name,nonce)
    paths=git('ls-tree','-r','--format=%(objectmode) %(path)',sha).splitlines()
    if (not re.fullmatch('[0-9a-f]{10}',nonce) or
        paths!=sorted('100644 '+folder+f for f in files) or
        any(subprocess.check_output(['git','-C',repo,'show',sha+':'+folder+f],timeout=5)!=data.encode()
            for f,data in files.items())):
        raise ValueError('Ревизия выходит за рамки учебного выпуска '+name)

def recover(good,bad):
    """Publish a direct child of the rejected tip with the verified tree. Stop on a concurrent push."""
    if head()!=bad:
        raise ValueError('Ветка main сменилась. Откат отменён.')
    check_tree(good,'A')
    check_tree(bad,'B')
    git('merge-base','--is-ancestor',good,bad)
    tree=git('rev-parse',good+'^{tree}')
    new=git('commit-tree',tree,'-p',bad,'-m',f'Auto-rollback {bad[:10]} to verified {good[:10]}')
    # The lease compares the published tip atomically. The new commit always retains bad as parent.
    git('push','--force-with-lease=refs/heads/main:'+bad,public,new+':refs/heads/main')
    git('merge','--ff-only',new)
    return new

if __name__=='__main__':
    print(publish(sys.argv[1]))

import json,pathlib,subprocess,sys,time
root=pathlib.Path('/src');out=pathlib.Path('/evidence');report={'passed':False,'commands':[]};start=time.monotonic()
commands=[('build',['go','build','./...']),('vet',['go','vet','./...']),('race',['go','test','-race','-json','./...'])]
files=[str(p) for d in ['cmd','internal','conformance'] for p in (root/d).rglob('*.go')]+[str(root/'main.go')]
commands.append(('gofmt',['gofmt','-l',*files]))
for name,cmd in commands:
 with (out/(name+'.stdout')).open('w') as stdout,(out/(name+'.stderr')).open('w') as stderr:
  run=subprocess.run(cmd,cwd=root,stdout=stdout,stderr=stderr)
 ok=run.returncode==0 and (name!='gofmt' or not (out/(name+'.stdout')).read_text())
 report['commands'].append({'name':name,'argv':cmd if name!='gofmt' else ['gofmt','-l','all cmd/internal/conformance/main Go files'],'exit':run.returncode,'passed':ok})
 print(name, 'PASS' if ok else 'FAIL',flush=True)
 if not ok:break
report['passed']=len(report['commands'])==len(commands) and all(x['passed'] for x in report['commands']);report['seconds']=time.monotonic()-start
(out/'report.json').write_text(json.dumps(report,indent=2)+'\n');sys.exit(0 if report['passed'] else 1)

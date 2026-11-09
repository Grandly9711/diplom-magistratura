#!/usr/bin/env python3
"""Re-run actual selection/finalization/freeze/KMS flows with installed 022/023.

This extends the unchanged owned outcome-sign suite after its 001-021 setup.
Only public module/cache mounts are remapped from lost /tmp into workspace cache;
budgets, TTLs, authority and existing positive/negative cases are unchanged.
Private PKI is temporary outside evidence. A missing prerequisite or cleanup
failure remains failure. This is author regression evidence, not a general audit.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('signature_scope_live_signing',ROOT/'conformance/outcomesign/check.py')
signing=importlib.util.module_from_spec(spec);spec.loader.exec_module(signing)
GO='sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'
PG='sha256:8bca9649e52d948114ccc8164b55b7ab26b64e729893e420114bb5c87bf7c7cc'
BAO='sha256:6a8ae589ca35518375d1ded9503c81f7888f0985162f2a6a28207055a0840b86'


class Suite(signing.Suite):
    """Install only new scope wrapper before fresh actual work, never mid-flight."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        original=self.run.container
        def container(mounts,args,**options):
            prepared=[]
            for source,target,readonly in mounts:
                if target=='/modules':source=ROOT/'tmp/security-tools/modcache'
                elif target=='/cache':source=ROOT/'tmp/security-tools/gocache'
                prepared.append((source,target,readonly))
            return original(prepared,args,**options)
        self.run.container=container

    def setup(self):
        actual=json.loads(self.run.require(['docker','image','inspect',signing.kms.IMAGE]))[0]['Id']
        if actual!=BAO:raise RuntimeError('prepared UBI KMS image differs')
        super().setup()
        for name in ('022_trust_state_publication.sql','023_scoped_signature_checks.sql'):
            self.stand.script('release_template',(ROOT/'sql/operationstore'/name).read_text())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True)
    args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    def pins():
        files=[p for name in ('cmd','internal','conformance','sql','scripts') for p in (ROOT/name).rglob('*')
               if p.is_file() and '__pycache__' not in p.parts]
        files+=list(ROOT.glob('*.go'))+[ROOT/'go.mod',ROOT/'go.sum']
        files+=list((ROOT/'handoff/witness-signature-check-2026-09-28').glob('*.sql'))
        return {str(p.relative_to(ROOT)):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(files))}
    report={'passed':False,'cleanup':False,'sourceDigests':pins()};suite=None;start=time.monotonic()
    try:
        private=ROOT/'tmp/security-runs';private.mkdir(mode=0o700,parents=True,exist_ok=True)
        if private.stat().st_mode&0o777!=0o700:raise RuntimeError('private runtime root must be0700')
        with tempfile.TemporaryDirectory(prefix='signature-scope-live-',dir=private) as tmp:
            suite=Suite(out,GO,PG,Path(tmp),'172.30.223.0/24',kind=str(args.kind.resolve()),kubectl=str(args.kubectl.resolve()),kind_subnet='172.30.226.0/24')
            try:
                suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,
                    binaryDigest=signing.common.digest((suite.binary/'aprime-outcome-sign').read_bytes()))
            finally:report['cleanup']=suite.close() is True
    except Exception as error:report.update(passed=False,errorType=type(error).__name__)
    if suite:
        report.update(checks=suite.checks,signProcesses=suite.sign_processes,signed=suite.signed,signFaults=suite.sign_faults,
            kmsCalls=suite.proxy.calls if suite.proxy else [],providerAudit=getattr(suite,'provider_audit',[]),captures=getattr(suite,'captures',[]),
            frozen=getattr(suite,'frozen',[]),commands=suite.run.commands,sqlCommands=suite.stand.commands,
            sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['seconds']=time.monotonic()-start
    report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS: actual finalization/freeze/KMS regression with023' if report['passed'] else 'FAIL: live regression or mandatory condition')
    return 0 if report['passed'] is True else 1


if __name__=='__main__':raise SystemExit(main())

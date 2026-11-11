#!/usr/bin/env python3
"""Check this new packet's hashes, Git-bound inputs and actual result oracles.

Run read-only from the repository. A manifest proves consistency, not independent
authorship or historical acceptance. Failed setup runs stay failures; only the
four explicitly accepted reports and complete green Go stream qualify this slice.
"""
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CODE = ('75672799d5658d743e70c232a4f3e2e17bb501ff',
        'cd53ff73f4b234844126a9134fbf6d41d3e176d4',
        '38803c68f47a73431eae36815a5526502df0f29d')


def require(ok, message):
    if not ok:raise SystemExit('FAIL: '+message)


def read(name):
    return json.loads((HERE/name).read_text())


def sha(data):
    return 'sha256:'+hashlib.sha256(data).hexdigest()


def main():
    manifest = read('manifest.json')
    actual = {str(p.relative_to(HERE)):sha(p.read_bytes()) for p in HERE.rglob('*')
              if p.is_file() and p.name != 'manifest.json' and '__pycache__' not in p.parts}
    require(manifest == actual, 'packet inventory/hash mismatch')
    info = read('packet.json');require(tuple(info['codeRevisions']) == CODE, 'code revision substitution')
    lock = json.loads(subprocess.check_output(['git','-C',str(ROOT),'show',CODE[-1]+':conformance/jenkinsisolation/preparation.json']))
    tools = info['toolDigests']
    def bound(path, digest):
        require(path.startswith(str(ROOT)+'/'), 'unregistered source root')
        relative = path[len(str(ROOT))+1:]
        if relative.startswith('tmp/security-tools/'):
            require(tools.get(Path(relative).name) == digest, 'prepared public tool/template hash differs')
            return
        require(not relative.startswith('/') and '..' not in Path(relative).parts, 'unsafe source path')
        for revision in CODE:
            result = subprocess.run(['git','-C',str(ROOT),'show',revision+':'+relative],capture_output=True)
            if result.returncode == 0 and sha(result.stdout) == digest:return
        require(False, 'input is not bound to accepted Git code: '+relative)
    for name in ('bootstrap-07','api-05','runtime-01','network-01'):
        report = read(name+'/report.json')
        require(all(report.get(k) is True for k in ('passed','cleanup','sourcesUnchanged')), name+' mandatory condition failed')
        for path, digest in report['sourceDigests'].items():bound(path,digest)
        require(report['stand']['cilium_ready'] is True and report['stand']['cleaned'] is True, name+' stand not qualified/cleaned')
        require(report['stand']['cilium_lock'] == lock, name+' prepared tuple drift')
    for name in ('api-05','runtime-01','network-01'):
        report = read(name+'/report.json');exposures = []
        for call in report['api']:
            case, status, expected = call['case'],call['status'],call['expected']
            if case in ('legacy-controller-secret-get','mutant-foreign-serviceaccount'):
                require(expected == 403 and status == (200 if case.startswith('legacy') else 201), 'missing actual authority control')
                exposures.append(case)
            elif case == 'admission-watch-barrier-dry-run':
                require(expected == [201,403] and status in expected, 'invalid watch observation')
            else:require(status == expected, 'hidden API oracle failure: '+case)
            if status == 403:require(call['response']['reason'] == 'Forbidden', 'wrong API denial reason')
        require(sorted(exposures) == ['legacy-controller-secret-get','mutant-foreign-serviceaccount'], 'capability controls missing')
        require(sum(c['expected'] == 403 and c['status'] == 403 for c in report['api']) == 32, 'API negative inventory changed')
        require(report['legacyControllerRED']['detected'] is True and report['admissionControl']['detected'] is True, 'named API controls missing')
        require(report['deployedAppPod']['spec']['automountServiceAccountToken'] is False, 'actual app token opt-out absent')
    for name in ('runtime-01','network-01'):
        report = read(name+'/report.json');state = report['controllerState'];build = report['build']
        require(state == {'executors':0,'signup':False,'users':['operator'],'anonymousRead':False,'version':'2.580.2','installedPlugins':[]}, 'controller authority profile differs')
        require(build['result'] == 'SUCCESS' and build['builtOn'].startswith('isolated-') and
                build['artifacts'] == [{'fileName':'pipeline-tool','relativePath':'pipeline-tool'}], 'real agent build/artifact missing')
        require('Finished: SUCCESS' in report['buildConsole'] and 'Finished: FAILURE' not in report['buildConsole'], 'build console contradicts result')
        pod = report['actualAgentPod']['spec'];runtime = report['actualAgentRuntime']
        require(pod['serviceAccountName'] == 'ci-build' and pod['automountServiceAccountToken'] is False and
                all('emptyDir' in v for v in pod['volumes']), 'actual agent has forbidden authority/mounts')
        require(runtime['uid'] == runtime['gid'] == 10001 and runtime['effective_capabilities'] == '0000000000000000' and
                all(v is False for k,v in runtime.items() if k.startswith(('env_present_','path_present_'))), 'runtime privilege/credential detected')
    report = read('network-01/report.json')
    require(report['networkPolicyEnforcement'].startswith('PASSED:') and len(report['network']) == 20, 'network inventory not qualified')
    for probe in report['network']:
        require(type(probe['expectedDenied']) is bool, 'ambiguous network condition')
        if probe['case'].startswith('mutant-'):
            require(probe['expectedDenied'] and probe['exit'] == 0 and probe['stdout'].startswith('fixture HTTP status='), 'removal control did not connect')
        elif probe['expectedDenied']:
            require(probe['exit'] == 1 and 'fixture connection failed' in probe['stderr'].splitlines(), 'hidden network/setup failure')
        else:require(probe['exit'] == 0 and probe['stdout'] == 'fixture HTTP status=200\n', 'healthy endpoint failed')
    require(len(report['networkRemovalRED']) == 4 and {p['policy'] for p in report['networkRemovalRED']} ==
            {'ci-build-boundary','ci-controller-boundary','ci-target-boundary'}, 'individual policy controls missing')
    require(len(report['networkBarriers']) == 7, 'policy realization barriers missing')
    go = read('go-01/report.json');require(go['passed'] is True and all(c['exit'] == 0 and c['passed'] is True for c in go['commands']), 'Go command failed')
    events = [json.loads(line) for line in (HERE/'go-01/race.stdout').read_text().splitlines()]
    require(not any(e['Action'] == 'fail' or '--- FAIL:' in e.get('Output','') for e in events), 'hidden Go FAIL')
    require(sum(e['Action'] == 'pass' and not e.get('Test') for e in events) == 43 and
            sum(e['Action'] == 'pass' and bool(e.get('Test')) for e in events) == 2119, 'Go result inventory differs')
    for command in ('build','vet','race','gofmt'):
        require(not (HERE/'go-01'/(command+'.stderr')).read_bytes(), 'Go stderr not empty')
    require(not (HERE/'go-01/gofmt.stdout').read_bytes(), 'unformatted Go source')
    print('PASS: packet consistency, Git-bound sources and explicit API/build/network/Go oracles')


if __name__ == '__main__':main()

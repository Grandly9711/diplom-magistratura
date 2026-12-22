#!/usr/bin/env python3
"""Trace a named CR into a proposed PostgreSQL Attempt; compare a separate, issued archival outcome."""
import argparse
import base64
import io
import json
from pathlib import Path
import runpy
import tarfile
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
intake = runpy.run_path(str(HERE / 'check-workload-intake.py'))
archive = runpy.run_path(str(HERE.parent / 'podoutcomeverify/check-cluster-reports.py'))
require, record, digest = (intake[key] for key in ('require', 'record', 'digest'))
READ = "SELECT pipeline_api.read_secureworkload_attempt(:'iid',:revision,:'aid')"
NO_ATTEMPT = ('23514', 'no SecureWorkload attempt in scope')


def new_id():
    return str(uuid.uuid4())


def seal_plan(query):
    """Prepare and seal the real Create plan before any Attempt exists."""
    operation = query("SELECT pipeline_api.prepare_admitted_plan(:'iid',:revision,:'pid')", 'fixture_planner')
    query("SELECT pipeline_api.issue_admitted_session(:'iid',:revision,'fixture_worker',1,:'sid',:'run',600000,'local-config','attempt-fixture')",
          'fixture_coordinator')
    query("SELECT pipeline_api.append_admitted_item(:'pid',0,NULL,'create','app',decode(:'template','hex'),'absent',NULL,NULL,NULL)",
          'fixture_planner')
    sealed = query("SELECT pipeline_api.seal_admitted_plan(:'pid',1)", 'fixture_planner')
    effect = query("SELECT pipeline_api.create_admitted_effect(:'pid',0)", 'fixture_worker')
    return operation, sealed, effect


def propose(stand, origin, spec, intent, revision, output, *, before_proposal=None, release=None):
    if release is None:
        release = stand.release(spec, intent, 'workload/release', revision)
    issued = stand.process('authorize', 'fixture_authorizer', release)
    admit = stand.process('admit-workload', 'fixture_intake', release, origin, head=revision-1)
    plan, attempt, session = new_id(), new_id(), new_id()
    params = dict(iid=intent, revision=str(revision), pid=plan, aid=attempt, sid=session, run=new_id(),
                  template=base64.b64decode(release['Template'], validate=True).hex())
    def query(sql, login, error=None):
        return stand.sql(sql, login, error, params.items())

    operation, sealed, params['eid'] = seal_plan(query)
    if before_proposal is not None:
        before_proposal(operation, params['eid'])
    proposal = query("SELECT pipeline_api.propose_admitted_attempt(:'eid',:'aid',:'sid')", 'fixture_worker')
    raw = query(READ, 'fixture_intake')
    projection = json.loads(raw)
    release_bytes = base64.b64decode(release['Material']['Envelope'], validate=True)
    target = dict(ClusterIdentity=origin['clusterIdentity'], Namespace=origin['namespace'], Name=origin['name'],
                  UID=origin['uid'], Generation=origin['generation'])
    expected_operation = dict(Target=target, IntentID=intent, Revision=revision, PlanID=plan, OperationID=operation,
                              ClientRequestID=spec['clientRequestID'], SpecDigest=origin['specDigest'],
                              ReleaseEnvelopeDigest=issued['EnvelopeDigest'], Principal='release-bot')
    require(admit['ID'] == intent and issued['EnvelopeDigest'] == digest(release_bytes), 'wrong accepted release')
    resource = query("SELECT resource_id FROM pipeline_core.effects WHERE effect_id=:'eid'", 'postgres')
    require(proposal == attempt and projection == dict(Operation=expected_operation, StoreID=stand.policy['store']['uuid'],
            AuthorizationID=release['Context']['Intent']['authorization'], PlanDigest=sealed, EffectID=params['eid'],
            AttemptID=attempt, ResourceID=resource), 'export differs from independently retained admission, plan or attempt')
    output.mkdir()
    (output / 'attempt.json').write_text(raw + '\n')
    (output / 'release-envelope.json').write_bytes(release_bytes)
    record('proposed_attempt', revision=revision, target=target, operation=operation, effect=params['eid'], attempt=attempt,
           plan=plan, plan_digest=sealed, projection_sha256=digest((output / 'attempt.json').read_bytes()))
    return projection, session


def state(stand, attempt):
    return json.loads(stand.sql("""SELECT json_build_object('operation',o.state,'attempt',a.state,'dispatch',a.dispatch_status,
        'attestations',(SELECT count(*) FROM pipeline_admission.pod_outcome_attestations WHERE attempt_id=a.attempt_id))
        FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        JOIN pipeline_core.operations o USING(operation_id) WHERE a.attempt_id=:'aid'""", variables=[('aid', attempt)]))


def assess_database(stand, observations, output):
    stand.sql((HERE / 'testdata/workload-attempt-roles.sql').read_text(), variables=[('scope', intake['SCOPE'])])
    intent = new_id()
    first = intake['observation'](observations, 'first', stand.cluster_identity)
    changed = intake['observation'](observations, 'next', stand.cluster_identity)
    require(first['uid'] == changed['uid'] and [first['generation'], changed['generation']] == [1, 2], 'expected two generations of one CR')
    one, session = propose(stand, first, dict(revision='one', clientRequestID='request-one'), intent, 1, output / 'first')
    params = dict(iid=intent, revision='1', aid=one['AttemptID'])
    initial = state(stand, one['AttemptID'])
    require(initial == dict(operation='active', attempt='proposed', dispatch='not_committed', attestations=0), 'unexpected initial state')
    missing = stand.sql("SELECT pipeline_api.read_pod_outcome_attestation(:'aid')", 'fixture_pod_reader',
                        ('23514', 'outcome attestation not found in scope'), params.items())
    foreign = stand.sql(READ, 'fixture_foreign', NO_ATTEMPT, params.items())
    denied = stand.sql(READ, 'fixture_status', ('42501', 'permission denied for function read_secureworkload_attempt'), params.items())
    record('proposed_without_attestation', before=initial, signer_read=missing, other_scope=foreign, status_reader=denied)
    proposal = "SELECT pipeline_api.propose_admitted_attempt(:'eid',:'aid',:'sid')"
    pins = [('eid', one['EffectID']), ('aid', one['AttemptID']), ('sid', session)]
    require(stand.sql(proposal, 'fixture_worker', variables=pins) == one['AttemptID'], 'current proposal replay failed')
    two, _ = propose(stand, changed, dict(revision='two', clientRequestID='request-two'), intent, 2, output / 'next')
    require(one['Operation']['OperationID'] != two['Operation']['OperationID'] and one['AttemptID'] != two['AttemptID'], 'work reused')
    for revision, candidate in [('1', two), ('2', one)]:
        wrong = dict(params, revision=revision, aid=candidate['AttemptID'])
        error = stand.sql(READ, 'fixture_intake', NO_ATTEMPT, wrong.items())
        record('other_revisions_attempt', revision=revision, candidate=wrong['aid'], refusal=error)
    require(json.loads(stand.sql(READ, 'fixture_intake', variables=params.items())) == one, 'historical lookup changed')
    declined = stand.sql(proposal, 'fixture_worker', ('23514', 'intent revision is not current'), pins)
    final = state(stand, one['AttemptID'])
    current = state(stand, two['AttemptID'])
    require(final == {**initial, 'operation':'superseded'}, 'old admission or dispatch state changed unexpectedly')
    require(current == initial, 'new admission did not retain its own active, uncommitted attempt')
    record('new_generation_closes_old_admission', before=initial, after=final, exact_worker_replay=declined,
           historical_lookup_preserved=True, current=current)


def stage_public_files(stand, folder):
    """Copy public inputs only. The verifier sees its own container paths to public roots."""
    destination = '/tmp/publication'
    config = json.loads((folder / 'config.json').read_bytes())
    files = {'config.json': b'', 'expected.json': (folder / 'expected.json').read_bytes(),
             'receipt.json': (folder / 'store-read.json').read_bytes(),
             'attempt.json': (folder / 'attempt.json').read_bytes(),
             'release-envelope.json': (folder / 'release-envelope.json').read_bytes()}
    for group, fields in [(config['Trust']['Outcome'], ('RootPublicKey', 'AuthorityFile', 'StateFile')),
                          (config['Trust']['Witness'], ('RootPublicKey', 'TrustFile', 'StateFile')),
                          (config['Qualification'], ('RootPublicKey',))]:
        for key in fields:
            source = Path(group[key])
            require(source.parent == folder, 'unexpected public path')
            files[source.name] = source.read_bytes()
            group[key] = destination + '/' + source.name
    files['config.json'] = intake['encode'](config)
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w') as tar:
        for name, data in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    stand.execute('mkdir', destination)
    stand.execute('tar', '-xf', '-', '-C', destination, data=raw.getvalue())
    return destination


def compare_issued_outcome(stand, folder, fresh):
    dest = stage_public_files(stand, folder)
    verifier = '/tmp/verify-pod'
    def put(name, data):
        stand.execute('sh', '-ec', 'cat > "$1"', 'write', dest + '/' + name, data=data)
    def prepare():
        return stand.execute(verifier, '--prepare-store-registration', dest, check=False)
    def refused(name, result):
        require(result.returncode == 1 and not result.stdout and result.stderr.strip() == b'Pod outcome publication rejected',
                f'{name}: unexpected {result.returncode}, {result.stderr!r}')
        record(name, exit=result.returncode, stdout_bytes=len(result.stdout), diagnostic=result.stderr.decode().strip())

    fresh_projection = json.loads((fresh / 'attempt.json').read_bytes())
    current_target = fresh_projection['Operation']['Target']
    archived_projection = json.loads((folder / 'attempt.json').read_bytes())
    target = archived_projection['Operation']['Target']
    require(all(current_target[key] == target[key] for key in ('ClusterIdentity', 'Namespace', 'Name')),
            'controls must share the administrative target')
    # The archived run has no CR UID. Assign only the display fixture's UID
    # and generation here, so all five target fields agree in both controls.
    target.update(UID=current_target['UID'], Generation=current_target['Generation'])
    put('attempt.json', intake['encode'](archived_projection))
    positive = prepare()
    require(positive.returncode == 0 and not positive.stderr, f'archival control failed: {positive.stderr!r}')
    put('registration.json', positive.stdout)
    verified = json.loads(stand.execute(verifier, '--registered', dest, '--pin', digest(positive.stdout)).stdout)
    require(verified['Outcome']['CISuccess'] and not verified['Outcome']['CurrentTrust'], 'wrong archival assessment')
    record('issued_archive_control', attempt=verified['Outcome']['Identity']['attemptID'], target=verified['Target'],
           receipt_time=verified['StoredAt'], as_of=verified['Outcome']['AsOf'], current_trust=False)
    require(current_target == verified['Target'], 'control has a different display target')
    put('attempt.json', (fresh / 'attempt.json').read_bytes())
    put('release-envelope.json', (fresh / 'release-envelope.json').read_bytes())
    refused('fresh_attempt_with_other_issued_receipt', prepare())
    stand.execute('sh', '-ec', 'mv "$1/receipt.json" "$1/archived-read.json"', 'move', dest)
    absent = prepare()
    require(absent.returncode == 1 and not absent.stdout and absent.stderr.strip(), 'missing signer read produced a registration')
    record('fresh_attempt_missing_receipt', exit=absent.returncode, stdout_bytes=len(absent.stdout), diagnostic=absent.stderr.decode().strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observations', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='new directory for the public SQL exports')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        # Choose the same administrative target as the independently enrolled
        # archived fixture, so a name/cluster check alone cannot pass the test.
        archive['export_profiles'](Path(temp))
        folder = Path(temp) / 'A'
        cluster = json.loads((folder / 'attempt.json').read_bytes())['Operation']['Target']['ClusterIdentity']
        stand = intake['Stand'](cluster)
        stand.start()
        try:
            stand.prepare()
            assess_database(stand, args.observations, output)
            stand.install_binary('./cmd/aprime-pod-outcome-verify', 'verify-pod')
            compare_issued_outcome(stand, folder, output / 'first')
        finally:
            intake['run'](['docker', 'stop', '--time=2', stand.name])


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Archive the working registry in Docker and retain the exact receipt in Dispatch Authority."""

import argparse
from contextlib import contextmanager
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import select
import subprocess
import tempfile
import uuid

PROFILE = Path(__file__).resolve().parent
ops = runpy.run_path(str(PROFILE / 'dispatch-local.py'))
ROOT, local, require, q = ops['ROOT'], ops['local'], ops['require'], ops['restore']['q']
common = ops['common']
SCHEMAS = ('dispatch_continuity_core', 'dispatch_continuity_api')
ARCHIVE = 'registry.dump'
SCHEDULED = ROOT / 'tmp/dispatch-continuity-backups/scheduled'


def pg(database, command, *arguments):
    """Use the exact local PostgreSQL container and peer operator."""
    container, name = database
    return ['docker', 'exec', '-i', '-u', 'postgres', container, command, '-U', 'postgres', '-d', name, *arguments]


def sql(database, statement):
    return local.sql(*database, statement)


@contextmanager
def exported_snapshot(database):
    """Keep one read-only snapshot alive across checkpoint computation and pg_dump."""
    process = subprocess.Popen(pg(database, 'psql', '-X', '-qAt', '-v', 'ON_ERROR_STOP=1'),
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        process.stdin.write("""BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT jsonb_build_object('snapshot',pg_export_snapshot(),'state',dispatch_continuity_core.backup_state());
""")
        process.stdin.flush()
        require(select.select([process.stdout], [], [], 10)[0], 'registry backup snapshot timed out')
        line = process.stdout.readline()
        if not line:
            _, error = process.communicate(timeout=5)
            raise RuntimeError('registry backup snapshot failed: ' + error.strip())
        record = json.loads(line)
        require(record['state'] and record['state']['Instance'] == record['state']['BoundInstance'],
                'only the current physical registry can issue a backup')
        yield record['snapshot'], record['state']
    finally:
        try:
            _, error = process.communicate('ROLLBACK;\n' if process.poll() is None else None, timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        require(process.returncode == 0, 'registry snapshot session failed: ' + error.strip())


def file_digest(path):
    with path.open('rb') as stream:
        return 'sha256:' + hashlib.file_digest(stream, 'sha256').hexdigest()


def authority_state(anchor, fence, anchor_id):
    """Read both surviving authority heads and require the entire scope roster to agree."""
    state = json.loads(sql(anchor, f"""
SELECT jsonb_build_object('AnchorID',h.anchor_id,'Incarnation',h.incarnation,
 'Instance',i.instance,'ActualInstance',dispatch_anchor_core.instance(),
 'Checkpoint',dispatch_anchor_core.checkpoint(h.anchor_id),
 'Journal',(SELECT jsonb_agg(jsonb_build_object('AuthorityID',s.authority_id,'LineageID',s.lineage_id,
   'ScopeID',s.scope_id,'Digest',e.digest) ORDER BY s.authority_id,s.lineage_id,s.scope_id COLLATE "C")
   FROM dispatch_anchor_core.scopes s JOIN dispatch_anchor_core.history e
   USING(anchor_id,authority_id,lineage_id,scope_id,revision) WHERE s.anchor_id=h.anchor_id),
 'ActiveScopes',(SELECT COALESCE(jsonb_agg(jsonb_build_object('anchor_id',s.anchor_id,'authority_id',s.authority_id,
   'lineage_id',s.lineage_id,'scope_id',s.scope_id) ORDER BY s.authority_id,s.lineage_id,s.scope_id COLLATE "C"),'[]'::JSONB)
   FROM dispatch_anchor_core.scopes s WHERE s.anchor_id=h.anchor_id AND s.halted_at IS NULL))
FROM dispatch_anchor_core.incarnation_heads h JOIN dispatch_anchor_core.incarnations i USING(anchor_id,incarnation)
WHERE h.anchor_id={q(anchor_id)};
"""))
    journal = json.loads(sql(fence, f'SELECT dispatch_fence_core.anchor_journal({q(anchor_id)});'))
    require(journal and state['Journal'] == journal and state['Instance'] == state['ActualInstance'],
            'surviving anchor and Dispatch Authority have divergent history or identity')
    state['JournalDigest'] = common.digest(common.encoded(journal, True))
    return state


def require_anchor(registry_state, authorities):
    """Check the one enrolled working anchor against both separate live primaries."""
    heads = registry_state['Heads']
    require(heads and len(heads) == 1, 'expected one enrolled anchor in the local registry')
    require(all(heads[0][field] == authorities[field] for field in ('AnchorID','Instance','Incarnation')),
            'registry and live anchor incarnation differ')


def record_receipt(fence, manifest):
    """Append a sequenced owner receipt after the archive has been published."""
    columns = ','.join(manifest)
    values = ','.join(q(json.dumps(value) if isinstance(value,list) else value) for value in manifest.values())
    return json.loads(sql(fence, f"""
BEGIN;
SELECT dispatch_fence_core.primary_write();
LOCK TABLE dispatch_fence_core.registry_backups IN SHARE ROW EXCLUSIVE MODE;
INSERT INTO dispatch_fence_core.registry_backups AS r ({columns}) VALUES ({values}) RETURNING to_jsonb(r);
COMMIT;
"""))


def backup(registry, anchor, fence, anchor_id, output):
    """Publish a private logical archive, then retain its exact receipt outside the archive."""
    source = ops['inspect']('container', registry[0])
    require(source['State']['Running'] and not output.exists(), 'registry backup source or destination changed')
    independent = authority_state(anchor, fence, anchor_id)
    with tempfile.TemporaryDirectory(prefix='.registry-backup-', dir=output.parent) as temporary:
        stage = Path(temporary)
        archive = stage / ARCHIVE
        with exported_snapshot(registry) as (snapshot, state), archive.open('xb') as handle:
            require_anchor(state, independent)
            dump = pg(registry, 'pg_dump', '--format=custom', '--snapshot='+snapshot, '--lock-wait-timeout=5s')
            for schema in SCHEMAS:
                dump.append('--schema='+schema)
            subprocess.run(dump, stdout=handle, stderr=subprocess.PIPE, check=True, timeout=60)
            handle.flush()
            os.fsync(handle.fileno())
        with archive.open('rb') as handle:
            listing = subprocess.check_output(['docker','exec','-i','-u','postgres',registry[0],'pg_restore','--list'],
                                              stdin=handle, timeout=15, text=True)
        require('TABLE DATA dispatch_continuity_core registry_identity' in listing, 'backup omitted registry identity')
        require(json.loads(sql(registry, 'SELECT dispatch_continuity_core.backup_state();')) == state
                and authority_state(anchor, fence, anchor_id) == independent, 'authority state changed during backup')
        manifest = dict(backup_id=str(uuid.uuid4()), registry_id=state['RegistryID'], instance=state['Instance'],
                        source_container=source['Id'], source_database=registry[1], eligible_scopes=state['EligibleScopes'],
                        archive_digest=file_digest(archive),
                        checkpoint_digest=state['Checkpoint'], anchor_id=anchor_id,
                        anchor_checkpoint=independent['Checkpoint'], journal_digest=independent['JournalDigest'])
        (stage/'manifest.json').write_bytes(common.encoded(manifest, True))
        for path in (archive, stage/'manifest.json'):
            path.chmod(0o600)
            with path.open('rb') as handle:
                os.fsync(handle.fileno())
        directory = os.open(stage, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        stage.rename(output)
        parent = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    return record_receipt(fence, manifest)


def retained_receipt(fence, registry_id, package, *, latest, allow_missing=False):
    """Select the exact receipt from the surviving authority. Allow absence for a pending archive."""
    manifest = local.read(package/'manifest.json')
    selected = '' if latest else f" AND backup_id={q(manifest['backup_id'])}"
    value = sql(fence, f"""
SELECT to_jsonb(r) FROM dispatch_fence_core.registry_backups r
WHERE registry_id={q(registry_id)}{selected} ORDER BY sequence DESC LIMIT 1;
""")
    receipt = json.loads(value) if value else None
    if receipt is None and allow_missing:
        return None
    require(receipt and manifest == {key: value for key, value in receipt.items()
                                     if key not in ('sequence', 'recorded_at')},
            'archive does not match the independently retained registry receipt')
    return receipt


def private_directory(directory):
    """Require a private, nonsymlink directory owned by the current operator."""
    require(directory.is_dir() and directory.resolve() == directory, 'unexpected backup directory')
    info = directory.stat()
    require(info.st_uid == os.getuid() and not info.st_mode & 0o077, 'backup directory is not operator-private')


def scheduled_backup(registry, anchor, fence, anchor_id, day):
    """Under the operator locks, reuse a verified archive for this slot and registry, or publish a new one."""
    private_directory(SCHEDULED)
    slot = SCHEDULED / day.isoformat()
    slot.mkdir(mode=0o700, exist_ok=True)
    private_directory(slot)
    state = json.loads(sql(registry, 'SELECT dispatch_continuity_core.backup_state();'))
    source_id = ops['inspect']('container', registry[0])['Id']
    require(state['Instance'] == state['BoundInstance'], 'only the current physical registry can issue a backup')

    candidates = []
    for package in slot.iterdir():
        if not re.fullmatch(r'backup-[0-9a-f]{32}', package.name):
            continue
        private_directory(package)
        held = retained_receipt(fence, state['RegistryID'], package, latest=False, allow_missing=True)
        if held and held['instance'] == state['Instance'] and held['source_container'] == source_id:
            candidates.append((held['sequence'], package, held))

    if candidates:
        _, package, held = max(candidates, key=lambda candidate: candidate[0])
        event = 'already-archived'
    else:
        package = slot / ('backup-' + uuid.uuid4().hex)
        written = backup(registry, anchor, fence, anchor_id, package)
        held = retained_receipt(fence, state['RegistryID'], package, latest=False)
        require(held == written, 'the new registry backup receipt was not retained')
        event = 'archived'

    require(held['archive_digest'] == file_digest(package/ARCHIVE), 'registry archive digest differs')
    return dict(Event=event, Slot=day.isoformat(), Package=str(package.relative_to(ROOT)), Receipt=held)


def restore_archive(candidate, fence, expected_registry_id, package):
    """Restore an independently checked archive into an empty isolated database."""
    held = retained_receipt(fence, expected_registry_id, package, latest=False)
    require(sql(candidate, "SELECT to_regnamespace('dispatch_continuity_core') IS NULL "
                           "AND to_regnamespace('dispatch_continuity_api') IS NULL;") == 't',
            'registry restore requires a fresh database')
    with (package/ARCHIVE).open('rb') as handle:
        digest = 'sha256:' + hashlib.file_digest(handle, 'sha256').hexdigest()
        require(digest == held['archive_digest'], 'registry archive digest differs')
        handle.seek(0)
        subprocess.run(pg(candidate, 'pg_restore', '--exit-on-error', '--single-transaction'), stdin=handle,
                       capture_output=True, check=True, timeout=60)
    sql(candidate, 'GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO aprime_dispatch_continuity_owner;')
    return json.loads(sql(candidate, 'SELECT dispatch_continuity_core.backup_state();'))


def fenced_source(container_id):
    """Observe fencing of the exact backed-up Docker instance before operator activation."""
    present = local.docker('ps','-aq','--no-trunc','--filter','id='+container_id).strip()
    running = False
    if present:
        require(present == container_id, 'old registry identity is ambiguous')
        old = ops['inspect']('container', container_id)
        require(old['Id'] == container_id and not old['NetworkSettings']['Networks'],
                'old registry still has a Docker route')
        running = old['State']['Running']
    return dict(ContainerID=container_id, NetworkEndpoints=0, Present=bool(present), Running=running)


def seal_source(fence, receipt):
    """Retain the final checkpoint of the exact fenced registry before losing local access."""
    proof = fenced_source(receipt['source_container'])
    backup_id = q(receipt['backup_id'])
    stable = dict(ContainerID=receipt['source_container'], NetworkEndpoints=0, BackupID=receipt['backup_id'],
                  Instance=receipt['instance'], Checkpoint=receipt['checkpoint_digest'])
    digest = common.digest(common.encoded(stable, True))
    if proof['Running']:
        source = receipt['source_container'], receipt['source_database']
        current = json.loads(sql(source, 'SELECT dispatch_continuity_core.backup_state();'))
        require(current['RegistryID'] == receipt['registry_id']
                and current['Instance'] == current['BoundInstance'] == receipt['instance']
                and current['Checkpoint'] == receipt['checkpoint_digest'] and current['EligibleScopes'] == receipt['eligible_scopes'],
                'fenced registry changed since the latest retained backup')
        sql(fence, f"""
BEGIN;
SELECT dispatch_fence_core.primary_write();
LOCK TABLE dispatch_fence_core.registry_backups IN SHARE ROW EXCLUSIVE MODE;
INSERT INTO dispatch_fence_core.registry_backup_fences(backup_id,fence_digest)
SELECT backup_id,{q(digest)} FROM dispatch_fence_core.registry_backups r
WHERE r.backup_id={backup_id} AND r.sequence=(SELECT max(x.sequence) FROM dispatch_fence_core.registry_backups x
                                              WHERE x.registry_id=r.registry_id)
ON CONFLICT DO NOTHING;
COMMIT;
""")
    held = sql(fence,f"SELECT to_jsonb(r) FROM dispatch_fence_core.registry_backup_fences r WHERE backup_id={backup_id};")
    require(held and json.loads(held)['fence_digest'] == digest, 'missing independent final registry fence receipt')
    return dict(source=proof, receipt=json.loads(held))


def confirm_restore(candidate, anchor, fence, expected_registry_id, package, recovery, readers):
    """Confirm the independently retained latest backup and fenced route. A refusal leaves Create closed."""
    held = retained_receipt(fence, expected_registry_id, package, latest=True)
    manifest = held
    require(manifest['archive_digest'] == file_digest(package/ARCHIVE), 'registry archive digest differs')
    state = json.loads(sql(candidate, 'SELECT dispatch_continuity_core.backup_state();'))
    require(state['RegistryID'] == expected_registry_id and state['BoundInstance'] == manifest['instance']
            and state['Instance'] != state['BoundInstance'] and state['Checkpoint'] == manifest['checkpoint_digest'],
            'restored registry does not match the independent checkpoint or instance')
    independent = authority_state(anchor, fence, manifest['anchor_id'])
    require_anchor(state, independent)
    require(independent['Checkpoint'] == manifest['anchor_checkpoint'] and independent['JournalDigest'] == manifest['journal_digest'],
            'surviving anchor and journal changed since the retained backup')
    fields = ('anchor_id','authority_id','lineage_id','scope_id')
    permitted = lambda rows: {tuple(row[field] for field in fields) for row in rows}
    allowed = permitted(independent['ActiveScopes']) & permitted(manifest['eligible_scopes'])
    require(readers and permitted(readers) <= allowed, 'registry recovery LOGIN scope was not eligible at the surviving authorities')
    seal = seal_source(fence, manifest)
    fence_digest = seal['receipt']['fence_digest']
    arguments = (recovery,manifest['backup_id'],manifest['instance'],state['Instance'],manifest['archive_digest'],
                 manifest['checkpoint_digest'],independent['Checkpoint'],independent['JournalDigest'],fence_digest,
                 json.dumps(readers))
    sql(candidate, f"SELECT dispatch_continuity_core.confirm_registry_restore({','.join(map(q, arguments))}::jsonb);")
    return dict(receipt=held, sourceFence=seal['source'], fenceReceipt=seal['receipt'], fenceDigest=fence_digest, recovery=recovery,
                restored=state, confirmed=json.loads(sql(candidate, 'SELECT dispatch_continuity_core.backup_state();')))


def install_schema(registry, fence):
    """Apply the explicit migrations to the enrolled primaries under the operator lock."""
    for database, table, path in (
        (registry, 'dispatch_continuity_core.registry_identity', 'sql/dispatchcontinuity/002_registry_recovery.sql'),
        (fence, 'dispatch_fence_core.registry_backups', 'sql/dispatchfence/005_registry_backups.sql'),
    ):
        if sql(database, f'SELECT to_regclass({q(table)}) IS NULL;') == 't':
            sql(database, (ROOT/path).read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument('--output', type=Path, help='new private directory under project tmp')
    target.add_argument('--slot', type=date.fromisoformat, help='local calendar date for the Docker backup scheduler')
    parser.add_argument('--install', action='store_true', help='install the backup and restore schema on the enrolled primaries')
    args = parser.parse_args()
    if args.slot is not None and args.install:
        parser.error('--install requires --output')
    require(__debug__ and os.getuid() != 0 and not any(os.getenv(k) for k in ('DOCKER_HOST','DOCKER_CONTEXT'))
            and local.docker('context','show').strip() == 'default', 'expected the local Docker operator')
    output = args.output.resolve() if args.output is not None else None
    if output is not None:
        require(output.is_relative_to(ROOT/'tmp') and not output.exists() and output.parent.is_dir(),
                'expected a new backup directory under project tmp')
    with ops['dispatch_lock'](), local.maintenance():
        require(not ops['REGISTRY_RECOVERY_PENDING'].exists(), 'registry recovery is pending')
        operator = local.read(ops['operator_file']())
        require(operator['Version'] == ops['V3'], 'expected the enrolled proxy v3 profile')
        ops['installed_image'](operator)
        require(not local.docker('ps','-q','--filter',f'label=com.docker.compose.project={local.PROJECT}',
                                 '--filter','label=com.docker.compose.service=dispatch-proxy').strip(),
                'a proxy job is still running')
        pin = operator['Anchor']
        registry = ops['CONTINUITY_CONTAINER'], pin['Continuity']['Name']
        anchor = ops['ANCHOR_CONTAINER'], pin['Database']['Name']
        fence = ops['CONTAINERS']['fence'], operator['Fence']['Name']
        before = ops['delivery_snapshot']()
        if args.install:
            install_schema(registry, fence)
        if args.slot is not None:
            proof = scheduled_backup(registry, anchor, fence, pin['ID'], args.slot)
        else:
            proof = backup(registry, anchor, fence, pin['ID'], output)
        require(ops['delivery_snapshot']() == before, 'working floor, checkpoint or delivery service changed')
        print(json.dumps(proof, indent=2), flush=True)


if __name__ == '__main__':
    main()

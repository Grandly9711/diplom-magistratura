"""SQL-only scoped Controller fixtures on the complete installed schema.

An operator installs the unchanged historical baseline and all current migrations
on a fresh networkless PostgreSQL. Separate registered LOGINs exercise real SQL
APIs. Authorizer/Witness inputs are explicit metadata fixtures, not cryptographic
verification or Kubernetes observations; scope denials must have their own reason.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import uuid

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('signature_scope_sessions', ROOT/'conformance/operationstore/postgresql/attempt_sessions.py')
m = importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
base, q, sql = m.base, m.q, m.sql
POSTGRES = 'postgres@sha256:bd5dfa494a5a259704365813dbfa5fa6b3e69be7348d43b547f540c730478583'
base.IMAGE = POSTGRES
MIGRATION = ROOT/'sql/operationstore/023_scoped_signature_checks.sql'


def seed_acl_probes(stand, name):
    """Hostile retained/direct/default grants are synthetic operator inputs."""
    stand.script(name,"""CREATE ROLE scope_acl_direct LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
      GRANT USAGE ON SCHEMA pipeline_api,pipeline_admission TO scope_acl_direct;
      GRANT EXECUTE ON FUNCTION pipeline_api.record_evidence_signature_check(uuid,text,text,text,text,text,text,text,text)
        TO scope_acl_direct,scope_controller_a;
      ALTER DEFAULT PRIVILEGES FOR ROLE postgres GRANT EXECUTE ON FUNCTIONS TO scope_acl_direct;
      ALTER DEFAULT PRIVILEGES FOR ROLE pipeline_owner GRANT EXECUTE ON FUNCTIONS TO scope_acl_direct;""")


def install(stand, name):
    """Use real migration order, including gate prerequisites before 015."""
    m.install(stand, name, m.MIGRATION.read_text())
    for number in (13,14):
        paths = list((ROOT/'sql/operationstore').glob(f'{number:03d}_*.sql'))
        base.require(len(paths) == 1, 'ambiguous installed migration')
        stand.script(name,paths[0].read_text())
    stand.script('postgres',(ROOT/'sql/dispatchgate/roles.sql').read_text())
    for path in ('sql/dispatchgate/001_gate.sql','sql/dispatchgate/003_executor_pep.sql'):
        stand.script(name,(ROOT/path).read_text())
    for number in range(15,23):
        paths = list((ROOT/'sql/operationstore').glob(f'{number:03d}_*.sql'))
        base.require(len(paths) == 1, 'ambiguous installed migration')
        stand.script(name,paths[0].read_text())
    stand.script(name,f"""INSERT INTO pipeline_admission.release_domains
      SELECT s.scope_id,sm.store_uuid,'sql-scope-'||s.namespace,'https://fixture.invalid/release/v1',
        'aprime/deployment-template-bytes/v1','["https://fixture.invalid/config"]'::jsonb
      FROM pipeline_admission.scopes s CROSS JOIN pipeline_core.store_metadata sm
      WHERE s.scope_id IN ('{m.ad.SCOPE_A}','{m.ad.SCOPE_B}') AND sm.singleton_id;""")
    for suffix,scope in [('a',m.ad.SCOPE_A),('b',m.ad.SCOPE_B)]:
        login = 'scope_controller_'+suffix
        stand.script(name,f"""CREATE ROLE {login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
          GRANT pipeline_controller TO {login};
          INSERT INTO pipeline_admission.observation_principals
          SELECT '{login}',oid,'controller','{scope}',NULL FROM pg_roles WHERE rolname='{login}';""")


class Flow(m.Flow):
    """Use contextual release/intake/Guard APIs; no owner-created admission rows."""
    def accept(self, head=0):
        authorizer = self.c.connect('admit_authorizer_'+self.suffix)
        self.pin = json.loads(authorizer.value(sql('release_admission_policy','authorizer')))
        doc = self.doc
        # The admitted-intent identity is unique per real target. Each new
        # positive/incident proof needs its own workload, not another active
        # intent illegally reusing the previous workload's immutable identity.
        doc['name'] = 'scope-'+self.iid.replace('-','')
        doc['authorization'] = self.fixture_authorization
        doc['principal'] = self.pin['authority']['principal']
        expected = dict(controlDomainID=self.pin['authority']['controlDomainID'],
            canonicalizationVersion=self.pin['canonicalizationVersion'],predicateType=self.pin['predicateType'],
            artifactDigest=doc['artifact_digest'],specDigest=doc['payload_digest'],clusterIdentity=self.pin['clusterIdentity'],
            namespace=self.pin['namespace'],resourceName='release',deploymentName=doc['name'],container=doc['container'],
            clientRequestID=doc['request_key'],sourceRevision='a'*40,authorizationLocator='fixture:'+doc['authorization'],
            transportProfile=doc['transport'],allowedConfigRepositories=self.pin['allowedConfigRepositories'],trustEpoch=self.pin['authority']['trustEpoch'])
        payload = json.dumps({'fixture':'SQL metadata, no crypto claim','intent':doc},separators=(',',':')).encode()
        envelope = json.dumps({'fixture':'SQL metadata envelope, no signature claim','authorization':doc['authorization']}).encode()
        expiry = self.c.admin.value("SELECT clock_timestamp()+interval '5 minutes';")
        args = [q(json.dumps(doc))+'::jsonb',q(json.dumps(expected))+'::jsonb',
            "decode("+q(envelope.hex())+",'hex')","decode("+q(payload.hex())+",'hex')",
            q('sha256:'+hashlib.sha256(payload).hexdigest()),q(json.dumps(self.pin))+'::jsonb',q(expiry)]
        authorizer.value('SELECT pipeline_api.record_contextual_release('+','.join(args)+');')
        return self.intake.value('SELECT pipeline_api.admit_released_intent('+','.join([
            q(doc['authorization']),str(head),q(json.dumps(self.pin))+'::jsonb'])+');')

    def allow(self, verdict='allow', reason='scope-positive', ttl=600000):
        base.require(verdict == 'allow', 'this fixture requires explicit Allow')
        self.observer.value(sql('observe_admitted_item',self.pid,0,self.osid,self.oid,'missing','trusted',600000))
        return self.guard.value('SELECT pipeline_api.record_released_guard('+','.join([
            q(self.aid),q(self.oid),q(self.gid),q(reason),str(ttl),q(json.dumps(self.pin))+'::jsonb'])+');')


def evidence(c, suffix):
    """Produce consistent scoped historical evidence through real runtime APIs.

    The result writer authenticates Controller scope independently of the evidence
    profile. This fixture deliberately retains historical metadata semantics; it
    is not acceptance of DSSE signatures or qualified absence finalization.
    """
    f = Flow(c,suffix=suffix,authorization=str(uuid.uuid4()))
    f.dispatch();f.step('verifying',2)
    actor = c.connect('scope_controller_'+suffix)
    resource = c.admin.value(f"SELECT resource_id FROM pipeline_core.effects WHERE effect_id='{f.eid}';")
    request,vid,eid = [str(uuid.uuid4()) for _ in range(3)]
    nonce = actor.value("SELECT nonce FROM pipeline_api.issue_observation_request("+','.join(
        q(x) for x in (request,f.aid,resource,'full','p-v1',60000))+');')
    content = 'content-'+uuid.uuid4().hex
    c.admin.ok(f"INSERT INTO pipeline_audit.evidence_objects(evidence_id,evidence_kind,schema_version,content_digest,storage_ref) VALUES('{eid}','target_snapshot','v1','{content}','test://{eid}');")
    args = [vid,request,base.KEY,nonce,f.op,f.aid,resource,f.doc['authorization'],'matches','verified','observed','present',
            'p-v1','desired-v1','desired-v1','uid-v1','rv-v1',eid,content,'sig-'+vid,'test://sig-'+vid]
    c.witness.ok('SELECT pipeline_api.submit_evidence('+','.join(q(x) for x in args)+',clock_timestamp());')
    base.require(c.admin.value(f"SELECT pipeline_audit.witness_evidence_bound('{f.aid}','{vid}');") == 't', 'evidence fixture not bound to admitted target')
    return {'flow':f,'actor':actor,'verification':vid,'content':content,'request':request}


def statement(e, result, bundle=base.BUNDLE):
    return sql('record_evidence_signature_check',e['verification'],'ed25519/dsse-v1','canon-v1',e['content'],
               base.KEY_MATERIAL,result,None if result=='valid' else 'scope-check fixture','scope-check-build',bundle)

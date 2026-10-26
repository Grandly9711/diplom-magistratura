#!/usr/bin/env python3
"""Exercise TI-01 admission with separate scoped runtime LOGINs on owned PG.

Only a fresh output directory is accepted, never a database endpoint. Historical
001-006 and their fixtures remain unchanged; 007 leaves them unqualified. New
positive paths use intake/planner/worker/observer/Guard APIs, without privileged
Guard fallback. Setup failures and wrong reasons never kill mutants.
"""
import argparse
import hashlib
import difflib
import importlib.util
import json
from pathlib import Path
import time
import threading
import uuid

HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("admission_base", HERE.with_name("effect_identity.py"))
ei = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ei)
base, finalize = ei.base, ei.finalize
MIGRATION = base.ROOT / "sql/operationstore/007_plan_admission.sql"
SCOPE_A = "aaaaaaaa-0000-0000-0000-000000000001"
SCOPE_B = "bbbbbbbb-0000-0000-0000-000000000001"
OWNER = "00000000-0000-0000-0000-00000000d201"
PURPOSES = {"intake": "pipeline_intake", "planner": "pipeline_planner", "worker": "pipeline_writer",
            "observer": "pipeline_observer", "guard": "pipeline_guard"}


def q(value):
    return base.literal(value)


def sql(name, *values):
    return "SELECT pipeline_api." + name + "(" + ",".join(q(v) for v in values) + ");"


def previous():
    return "\n".join(p.read_text() for p in [finalize.MIGRATION, ei.binding.MIGRATION,
                                           ei.selected.MIGRATION, ei.MIGRATION])


def bootstrap(stand, name):
    """Operator-only trust registration; runtime cannot create these mappings."""
    stand.script(name, f"""INSERT INTO pipeline_core.owner_instances VALUES('{OWNER}',1,clock_timestamp());
      INSERT INTO pipeline_admission.scopes VALUES
      ('{SCOPE_A}','{OWNER}','{ei.binding.CLUSTER}','test-ns'),
      ('{SCOPE_B}','{OWNER}','{ei.binding.CLUSTER}','other-ns');""")
    for suffix, scope in [("a", SCOPE_A), ("b", SCOPE_B)]:
        for purpose, group in PURPOSES.items():
            login = f"admit_{purpose}_{suffix}"
            stand.script(name, f"""DO $$ BEGIN
              IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='{login}') THEN
                CREATE ROLE {login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
              END IF;
              END $$;
              GRANT {group} TO {login};
              INSERT INTO pipeline_admission.principals VALUES('{login}','{purpose}','{scope}');""")


def install(stand, name, source):
    finalize.Stand.database(stand, name, previous())
    stand.script(name, source)
    bootstrap(stand, name)


class Flow:
    """One real capability-separated admission path, never an admin PDP."""
    def __init__(self, c, suffix="a", kind="create", sealed=True, effect=True, guard=True, item=True):
        self.c = c
        self.sessions = {purpose: c.connect(f"admit_{purpose}_{suffix}") for purpose in PURPOSES}
        self.intake, self.planner, self.worker, self.observer, self.guard = (self.sessions[p] for p in PURPOSES)
        self.iid, self.sid, self.osid, self.pid, self.aid, self.oid, self.gid = [str(uuid.uuid4()) for _ in range(7)]
        self.body = b'{"spec":{"template":{"spec":{"containers":[{"name":"app","image":"example@sha256:abc"}]}}}}'
        self.doc = {"intent_id": self.iid, "revision": 1, "stream": "stream-" + self.iid,
                    "request_key": "request-" + self.iid, "principal": "authenticated:test-user",
                    "transport": "direct_mtls", "name": "test-app", "container": "app",
                    "payload_digest": "template-ref-v1", "artifact_digest": "sha256:artifact-v1",
                    "authorization": base.AUTHORIZATION, "policy": "guard-policy-v1", "template_hex": self.body.hex()}
        self.accept()
        self.worker.value(sql("admit_session", self.iid, 1, self.sid, str(uuid.uuid4()), 600000, "worker-config", "label"))
        self.observer.value(sql("admit_session", self.iid, 1, self.osid, str(uuid.uuid4()), 600000, "observer-config", "label"))
        self.op = self.planner.value(sql("prepare_admitted_plan", self.iid, 1, self.sid, self.pid))
        self.kind = kind
        if not item:
            return
        self.append()
        if not sealed:
            return
        self.digest = self.planner.value(sql("seal_admitted_plan", self.pid, 1))
        if not effect:
            return
        self.eid = self.worker.value(sql("create_admitted_effect", self.pid, 0))
        self.worker.value(sql("propose_admitted_attempt", self.eid, self.aid))
        if not guard:
            return
        self.observer.value(sql("observe_admitted_item", self.pid, 0, self.osid, self.oid, "missing", "trusted", 600000))
        self.guard.value(sql("record_admitted_guard", self.aid, self.oid, self.gid, "allow", "test:allowed", 600000))

    def accept(self, head=0):
        return self.intake.value("SELECT pipeline_api.admit_intent(" + q(json.dumps(self.doc)) + "::jsonb," + str(head) + ");")

    def append(self, **overrides):
        values = {"pid": self.pid, "ordinal": 0, "resource": None, "kind": self.kind,
                  "container": "app", "preflight": "absent" if self.kind == "create" else "unknown",
                  "binding": None, "uid": None, "rv": None, "manager": None}
        values.update(overrides)
        args = [q(values[key]) for key in ["pid", "ordinal", "resource", "kind", "container"]]
        args += ["decode(" + q(self.body.hex()) + ",'hex')"]
        args += [q(values[key]) for key in ["preflight", "binding", "uid", "rv", "manager"]]
        self.planner.ok("SELECT pipeline_api.append_admitted_item(" + ",".join(args) + ");")

    def step(self, state, version):
        return self.worker.value(sql("step_admitted_attempt", self.aid, version, state))

    def supersede(self):
        self.doc = {**self.doc, "revision": 2, "request_key": "request-v2-" + self.iid,
                    "payload_digest": "template-ref-v2"}
        self.accept(1)


def happy(c):
    f = Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    f.step("verifying", 2)
    proof = witness_proof(f)
    finalize.result(c, {"effect": f.eid, "attempt": f.aid}, proof, f"applied|succeeded|4|{proof}")
    finalize.stored(c, {"effect": f.eid, "attempt": f.aid}, proof)


def witness_proof(f, verdict="matches"):
    """Use real Witness submit/check roles with this admitted Operation identity."""
    c, attempt = f.c, {"effect": f.eid, "attempt": f.aid}
    challenge = c.challenge(attempt)
    statement, proof, content = c.submit_sql(attempt, challenge, verdict)
    base.require(statement.count(q(base.OPERATION)) == 1, "historical Witness fixture operation anchor changed")
    c.witness.ok(statement.replace(q(base.OPERATION), q(f.op)))
    c.controller.ok(f"SELECT pipeline_api.record_evidence_signature_check('{proof}','ed25519/dsse-v1','canon-v1',"
                    f"'{content}','{base.KEY_MATERIAL}','valid',NULL,'admission-test','{base.BUNDLE}');")
    return proof


def codec(c):
    path = base.ROOT / "internal/adapters/postgresql/admissioncodec/testdata/vectors.json"
    for vector in json.loads(path.read_text()):
        fields = "ARRAY[" + ",".join(q(v) for v in vector["fields"]) + "]::text[]"
        row = c.admin.value("SELECT encode(pipeline_admission.frame(" + q(vector["domain"]) + "," + fields +
                            "),'hex')||'|'||pipeline_admission.digest(" + q(vector["domain"]) + "," + fields + ");")
        base.require(row == vector["hex"] + "|" + vector["digest"], "SQL/Go codec golden mismatch: " + vector["name"])


def stale(c, boundary):
    f = Flow(c, effect=boundary != "effect", guard=boundary not in ("effect", "guard"))
    if boundary == "guard":
        f.observer.value(sql("observe_admitted_item", f.pid, 0, f.osid, f.oid, "missing", "trusted", 600000))
    if boundary == "marker":
        f.step("reserved", 0)
    f.supersede()
    command = {"effect": sql("create_admitted_effect", f.pid, 0),
               "attempt": sql("propose_admitted_attempt", getattr(f, "eid", None), str(uuid.uuid4())),
               "guard": sql("record_admitted_guard", f.aid, f.oid, f.gid, "allow", "test", 600000),
               "reserve": sql("step_admitted_attempt", f.aid, 0, "reserved"),
               "marker": sql("step_admitted_attempt", f.aid, 1, "executing")}[boundary]
    session = f.guard if boundary == "guard" else f.worker
    session.expect(command, "23514", "intent revision is not current", "stale intent minted " + boundary)


def inactive(c):
    f = Flow(c, effect=False)
    f.intake.ok(sql("cancel_admitted_operation", f.pid))
    f.worker.expect(sql("create_admitted_effect", f.pid, 0), "23514", "operation is not active deploy",
                    "cancelled operation minted Effect")


def classification(c):
    f = Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    f.supersede()
    f.step("indeterminate", 2)
    f.step("reconciling", 3)
    proof = witness_proof(f)
    a = {"attempt": f.aid, "effect": f.eid}
    finalize.result(c, a, proof, f"applied|succeeded|5|{proof}", "reconciling", 4)
    f.worker.expect(sql("create_admitted_effect", f.pid, 0), "23514", "intent revision is not current",
                    "classification reauthorized stale work")


def same_item(c, state):
    f = Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    if state == "indeterminate":
        f.step("indeterminate", 2)
    elif state == "succeeded":
        f.step("verifying", 2)
        proof = witness_proof(f)
        finalize.result(c, {"attempt": f.aid, "effect": f.eid}, proof, f"applied|succeeded|4|{proof}")
    base.require(f.worker.value(sql("create_admitted_effect", f.pid, 0)) == f.eid, "same item created another Effect")
    f.worker.expect(sql("propose_admitted_attempt", f.eid, str(uuid.uuid4())), "23514", "same-effect retry requires",
                    "same item bypassed uncertain/success retry barrier")
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_admission.effects WHERE plan_id='{f.pid}' AND ordinal=0;") == "1",
                 "duplicate Effect admission")


def unique_item(c):
    f = Flow(c)
    c.admin.ok("BEGIN;")
    try:
        c.admin.expect("INSERT INTO pipeline_admission.effects SELECT gen_random_uuid(),plan_id,ordinal,container,"
                       f"action_digest,precondition_digest FROM pipeline_admission.effects WHERE effect_id='{f.eid}';",
                       "23505", "effects_plan_id_ordinal_key", "database item uniqueness absent")
    finally:
        c.admin.ok("ROLLBACK;")


def observe_only(c):
    f = Flow(c, kind="observe", effect=False)
    f.worker.expect(sql("create_admitted_effect", f.pid, 0), "23514", "item does not permit a mutation",
                    "observe item minted mutation")


def unsealed(c):
    f = Flow(c, sealed=False)
    f.worker.expect(sql("create_admitted_effect", f.pid, 0), "23514", "plan is not sealed", "draft plan minted Effect")


def late_item(c):
    f = Flow(c)
    f.planner.expect("SELECT pipeline_api.append_admitted_item(" + ",".join(q(v) for v in
                     [f.pid, 1, base.RESOURCE, "create", "app"]) + ",decode('61','hex'),'absent',NULL,NULL,NULL,NULL);",
                     "23514", "sealed inventory is immutable", "sealed inventory accepted another item")


def cross_scope(c):
    f, other = Flow(c), Flow(c, suffix="b")
    f.planner.expect(sql("seal_admitted_plan", other.pid, 1), "42501", "scope denied", "cross-scope planner accepted")
    f.worker.expect(sql("create_admitted_effect", other.pid, 0), "42501", "scope denied", "cross-scope worker accepted")
    f.observer.expect(sql("observe_admitted_item", other.pid, 0, f.osid, str(uuid.uuid4()), "missing", "trusted", 600000),
                      "42501", "scope denied", "cross-scope observer accepted")
    f.guard.expect(sql("record_admitted_guard", other.aid, other.oid, other.gid, "allow", "test:allowed", 600000),
                   "42501", "scope denied", "cross-scope Guard accepted")
    f.worker.expect(sql("admit_session", other.iid, 1, str(uuid.uuid4()), str(uuid.uuid4()), 600000, "config", "label"),
                    "42501", "session scope denied", "cross-scope session accepted")
    f.intake.expect("SELECT pipeline_api.admit_intent(" + q(json.dumps(other.doc)) + "::jsonb,1);",
                    "23514", "intent replay conflict", "cross-scope intake replay accepted")


def raw_grants(c):
    f = Flow(c)
    tables = ["pipeline_core.accepted_intents", "pipeline_core.deployment_plans", "pipeline_core.plan_resources",
              "pipeline_core.resource_identities", "pipeline_core.cluster_identities", "pipeline_core.kube_sessions",
              "pipeline_core.operations", "pipeline_core.effects", "pipeline_core.effect_attempts",
              "pipeline_core.resource_bindings",
              "pipeline_audit.observations", "pipeline_audit.guard_decisions"]
    for table in tables:
        f.worker.expect(f"INSERT INTO {table} DEFAULT VALUES;", "42501", "permission denied", "worker raw insertion accepted: " + table)
    f.worker.expect("INSERT INTO pipeline_admission.principals DEFAULT VALUES;", "42501", "permission denied",
                    "worker registered own principal")


def forged_capability(c):
    f = Flow(c, guard=False)
    f.observer.value(sql("observe_admitted_item", f.pid, 0, f.osid, f.oid, "missing", "trusted", 600000))
    c.admin.ok("GRANT EXECUTE ON FUNCTION pipeline_api.record_admitted_guard(uuid,uuid,uuid,text,text,integer) TO pipeline_writer;")
    f.worker.ok("SET admission.scope='" + SCOPE_B + "';")
    f.worker.expect(sql("record_admitted_guard", f.aid, f.oid, f.gid, "allow", "test:allowed", 600000),
                    "42501", "principal/purpose/scope denied", "worker forged Guard via group grant/GUC")


def bad_session(c, kind):
    f = Flow(c, effect=False)
    if kind == "owner":
        c.admin.ok(f"UPDATE pipeline_core.controller_runs SET owner_instance_id='00000000-0000-0000-0000-000000000201' "
                   f"WHERE run_id=(SELECT run_id FROM pipeline_core.kube_sessions WHERE kube_session_id='{f.sid}');")
    else:
        c.admin.ok("ALTER TABLE pipeline_core.kube_sessions DISABLE TRIGGER admission_provenance_immutable;")
        c.admin.ok(f"UPDATE pipeline_core.kube_sessions SET valid_until=captured_at+interval '1 microsecond' WHERE kube_session_id='{f.sid}';")
        c.admin.ok("ALTER TABLE pipeline_core.kube_sessions ENABLE TRIGGER admission_provenance_immutable;")
    f.worker.expect(sql("create_admitted_effect", f.pid, 0), "23514", "session capability, owner or lifetime mismatch",
                    "bad session minted Effect: " + kind)


def nondeploy(c):
    f = Flow(c, effect=False)
    c.admin.ok("ALTER TABLE pipeline_core.operations DISABLE TRIGGER admission_operation_identity;")
    c.admin.ok(f"UPDATE pipeline_core.operations SET action='observe' WHERE operation_id='{f.op}';")
    c.admin.ok("ALTER TABLE pipeline_core.operations ENABLE TRIGGER admission_operation_identity;")
    f.worker.expect(sql("create_admitted_effect", f.pid, 0), "23514", "operation is not active deploy",
                    "nondeploy operation minted mutation")


def target_container(c, column):
    f = Flow(c, sealed=False, item=False)
    # Failed second item must be rejected by target binding, before duplicate-key checks.
    wrong_resource = ei.binding.other_resource(c) if column == "resource" else base.RESOURCE
    container = "sidecar" if column == "container" else "app"
    command = "SELECT pipeline_api.append_admitted_item(" + ",".join(q(v) for v in
              [f.pid, 1, wrong_resource, "create", container]) + ",decode(" + q(f.body.hex()) + ",'hex'),'absent',NULL,NULL,NULL,NULL);"
    f.planner.expect(command, "23514", "plan target/container mismatch", "foreign plan target accepted: " + column)


def raw_guard(f, overrides):
    """Model a recorder bug with one wrong field; SQL must reject the exact binding.

    This privileged fault injection is never used to make the positive path
    succeed. All normal Guards in Flow come from the actual Guard LOGIN/API.
    """
    fields = {"guard_decision_id": q(str(uuid.uuid4())), "attempt_id": q(f.aid), "observation_id": q(f.oid),
              "plan_digest": q(f.digest), "action_digest": f"(SELECT action_digest FROM pipeline_admission.effects WHERE effect_id='{f.eid}')",
              "target_precondition_digest": f"(SELECT precondition_digest FROM pipeline_admission.effects WHERE effect_id='{f.eid}')",
              "session_digest": f"(SELECT session_digest FROM pipeline_core.kube_sessions WHERE kube_session_id='{f.sid}')",
              "observation_digest": f"(SELECT observation_digest FROM pipeline_audit.observations WHERE observation_id='{f.oid}')",
              "valid_until": "clock_timestamp()+interval '10 minutes'", "created_at": "clock_timestamp()",
              "decision_digest": q("test-decision-" + str(uuid.uuid4()))}
    fields.update(overrides)
    pairs = ",".join(q(k) + "," + value for k, value in fields.items())
    return "INSERT INTO pipeline_audit.guard_decisions SELECT (jsonb_populate_record(NULL::pipeline_audit.guard_decisions," + \
        "to_jsonb(g)||jsonb_build_object(" + pairs + "))).* FROM pipeline_audit.guard_decisions g " + \
        "WHERE g.guard_decision_id='00000000-0000-0000-0000-000000000a01';"


def guard_input(c, field):
    f = Flow(c, guard=False)
    f.observer.value(sql("observe_admitted_item", f.pid, 0, f.osid, f.oid, "missing", "trusted", 600000))
    if field == "artifact_authorization_id":
        values, message = {field: "NULL"}, "guard artifact authorization mismatch"
    elif field == "policy":
        pid = str(uuid.uuid4())
        c.admin.ok(f"INSERT INTO pipeline_security.guard_policy_artifacts VALUES('{pid}','other','other-policy','test://policy',clock_timestamp());")
        values, message = {"policy_id": q(pid), "policy_digest": q("other-policy")}, "guard pinned policy mismatch"
    else:
        values, message = {field: q("forged")}, "guard computed digest mismatch"
    c.admin.expect(raw_guard(f, values), "23514", message, "unbound Guard input accepted: " + field)


def stale_observation(c):
    f = Flow(c, guard=False)
    f.observer.value(sql("observe_admitted_item", f.pid, 0, f.osid, f.oid, "missing", "trusted", 1))
    c.admin.ok("SELECT pg_sleep(0.02);")
    f.guard.expect(sql("record_admitted_guard", f.aid, f.oid, f.gid, "allow", "test", 600000),
                   "23514", "guard observation target, origin or freshness mismatch", "stale observation accepted")


def wrong_observation(c, kind):
    f = Flow(c, guard=False)
    oid = str(uuid.uuid4())
    resource = ei.binding.other_resource(c) if kind == "target" else base.RESOURCE
    # Negative-only observer fault injection. Happy paths always use observer API.
    c.admin.ok(f"""INSERT INTO pipeline_audit.observations(observation_id,kube_session_id,resource_id,schema_version,
      observation_digest,freshness,target_health,clock_status,observed_at,stale_after)
      VALUES('{oid}','{f.osid}','{resource}','test','observation-{oid}','fresh','missing',
      '{'uncertain' if kind == 'clock' else 'trusted'}',clock_timestamp(),clock_timestamp()+interval '10 minutes');""")
    if kind != "origin":
        c.admin.ok(f"INSERT INTO pipeline_admission.observations VALUES('{oid}','{SCOPE_A}','admit_observer_a');")
    f.guard.expect(sql("record_admitted_guard", f.aid, oid, f.gid, "allow", "test", 600000),
                   "23514", "guard observation target, origin or freshness mismatch", "bad observation accepted: " + kind)


def atomic_seal(c):
    f = Flow(c, sealed=False)
    query = f"""SELECT jsonb_build_array(to_jsonb(h),to_jsonb(p),to_jsonb(o))::text FROM
      pipeline_admission.plans p JOIN pipeline_core.deployment_plans h USING(plan_id)
      JOIN pipeline_core.operations o ON o.operation_id=p.operation_id WHERE p.plan_id='{f.pid}';"""
    before = c.admin.value(query)
    c.admin.ok("ALTER TABLE pipeline_core.deployment_plans ADD CONSTRAINT seal_test_fault CHECK(plan_digest NOT LIKE 'sha256:%');")
    f.planner.expect(sql("seal_admitted_plan", f.pid, 1), "23514", "seal_test_fault", "partial seal committed")
    base.require(c.admin.value(query) == before, "failed seal changed immutable context")
    c.admin.ok("ALTER TABLE pipeline_core.deployment_plans DROP CONSTRAINT seal_test_fault;")
    f.planner.value(sql("seal_admitted_plan", f.pid, 1))
    f.worker.value(sql("create_admitted_effect", f.pid, 0))


def atomic_effect(c):
    f = Flow(c, effect=False)
    c.admin.ok("ALTER TABLE pipeline_core.effects ADD CONSTRAINT effect_test_fault CHECK(fingerprint_version<>'admission-v1');")
    f.worker.expect(sql("create_admitted_effect", f.pid, 0), "23514", "effect_test_fault", "partial Effect committed")
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_admission.effects WHERE plan_id='{f.pid}';") == "0",
                 "failed Effect retained UNIQUE item slot")
    c.admin.ok("ALTER TABLE pipeline_core.effects DROP CONSTRAINT effect_test_fault;")
    f.worker.value(sql("create_admitted_effect", f.pid, 0))


def plan_hash(c):
    f = Flow(c)
    raw = c.admin.value(f"""SELECT json_build_array(
      p.intent_id::text,p.revision::text,p.operation_id::text,p.scope_id::text,
      h.kube_session_id::text,s.session_digest,s.cluster_identity_id::text,h.strategy,h.inventory_digest,
      p.container,i.principal_ref,i.request_key,i.transport,ai.payload_digest,i.template_digest,ai.artifact_digest,
      ai.artifact_authorization_id::text,ai.guard_policy_digest)::text
      FROM pipeline_admission.plans p JOIN pipeline_core.deployment_plans h USING(plan_id)
      JOIN pipeline_admission.intents i ON i.intent_id=p.intent_id AND i.revision=p.revision
      JOIN pipeline_core.accepted_intents ai ON ai.intent_id=p.intent_id AND ai.revision=p.revision
      JOIN pipeline_core.kube_sessions s ON s.kube_session_id=h.kube_session_id WHERE p.plan_id='{f.pid}';""")
    def field(value):
        return b"-:" if value is None else str(len(value.encode())).encode() + b":" + value.encode()
    encoded = field("aprime/plan/v1") + b"".join(field(value) for value in json.loads(raw))
    base.require(f.digest == "sha256:" + hashlib.sha256(encoded).hexdigest(), "server plan digest differs from canonical header")
    c.admin.expect(f"UPDATE pipeline_core.deployment_plans SET plan_digest='caller-digest' WHERE plan_id='{f.pid}';",
                   "23514", "sealed plan is immutable", "sealed plan accepted caller digest")


def head_lock(c):
    f = Flow(c, effect=False)
    inspector = c.connect("postgres")
    f.worker.ok("BEGIN;")
    try:
        f.worker.value(sql("create_admitted_effect", f.pid, 0))
        inspector.expect(f"SELECT * FROM pipeline_admission.heads WHERE intent_id='{f.iid}' FOR UPDATE NOWAIT;",
                         "55P03", "could not obtain lock", "new work omitted head lock")
    finally:
        f.worker.ok("ROLLBACK;")


def parent_lock(c):
    f = Flow(c, sealed=False)
    inspector = c.connect("postgres")
    c.admin.ok("BEGIN;")
    try:
        c.admin.ok(f"UPDATE pipeline_core.plan_resources SET manifest_digest=manifest_digest WHERE plan_id='{f.pid}';")
        inspector.expect(f"SELECT * FROM pipeline_admission.plans WHERE plan_id='{f.pid}' FOR UPDATE NOWAIT;",
                         "55P03", "could not obtain lock", "child writer omitted parent lock")
    finally:
        c.admin.ok("ROLLBACK;")


def supersede_race(c, boundary, first):
    f = Flow(c, effect=boundary != "effect", guard=boundary != "guard")
    if boundary == "guard":
        f.observer.value(sql("observe_admitted_item", f.pid, 0, f.osid, f.oid, "missing", "trusted", 600000))
    if boundary == "marker":
        f.step("reserved", 0)
    target = f.guard if boundary == "guard" else f.worker
    command = {"effect": sql("create_admitted_effect", f.pid, 0),
               "guard": sql("record_admitted_guard", f.aid, f.oid, f.gid, "allow", "test", 600000),
               "marker": sql("step_admitted_attempt", f.aid, 1, "executing")}[boundary]
    newer = {**f.doc, "revision": 2, "request_key": "newer-" + f.iid, "payload_digest": "template-v2"}
    supersede = "SELECT pipeline_api.admit_intent(" + q(json.dumps(newer)) + "::jsonb,1);"
    holder, waiter = (f.intake, target) if first == "supersede" else (target, f.intake)
    holder_cmd, waiter_cmd = (supersede, command) if first == "supersede" else (command, supersede)
    holder_pid, waiter_pid = holder.value("SELECT pg_backend_pid();"), waiter.value("SELECT pg_backend_pid();")
    thread = None
    holder.ok("BEGIN;")
    try:
        holder.ok(holder_cmd)
        thread, outcome = finalize.start_call(waiter, waiter_cmd)
        finalize.barrier(c, thread, outcome, holder_pid, waiter_pid, "supersede/new-work serialization: " + boundary + "/" + first)
        holder.ok("COMMIT;")
        state, _ = finalize.completed(thread, outcome)
        if first == "supersede":
            base.require(state == "23514" and "intent revision is not current" in outcome.get("error", ""),
                         "new work crossed supersede: " + boundary)
        else:
            base.require(state == "00000", "supersede failed after earlier new work")
    finally:
        holder.ok("ROLLBACK;")
        if thread:
            thread.join(timeout=5)


def seal_child_race(c, first):
    f = Flow(c, sealed=False)
    child = c.connect("postgres")  # constrained definer fault injection, never PDP.
    seal = sql("seal_admitted_plan", f.pid, 1)
    update = f"UPDATE pipeline_core.plan_resources SET manifest_digest=manifest_digest WHERE plan_id='{f.pid}';"
    holder, waiter = (child, f.planner) if first == "child" else (f.planner, child)
    holder_cmd, waiter_cmd = (update, seal) if first == "child" else (seal, update)
    hp, wp = holder.value("SELECT pg_backend_pid();"), waiter.value("SELECT pg_backend_pid();")
    thread = None
    holder.ok("BEGIN;")
    try:
        holder.ok(holder_cmd)
        thread, outcome = finalize.start_call(waiter, waiter_cmd)
        finalize.barrier(c, thread, outcome, hp, wp, "seal/child serialization: " + first)
        holder.ok("COMMIT;")
        state, _ = finalize.completed(thread, outcome)
        if first == "child":
            base.require(state == "00000", "seal lost earlier complete child")
        else:
            base.require(state == "23514" and "sealed plan is immutable" in outcome.get("error", ""),
                         "child crossed committed seal")
    finally:
        holder.ok("ROLLBACK;")
        if thread:
            thread.join(timeout=5)


def inventory_unqualified(c):
    worker = c.connect("admit_worker_a")
    worker.expect(sql("create_admitted_effect", "00000000-0000-0000-0000-000000000403", 0),
                  "23514", "plan is not admitted", "historical plan auto-qualified")


def second_plan(c):
    f = Flow(c)
    before = c.admin.value("SELECT count(*) FROM pipeline_core.operations;")
    f.planner.expect(sql("prepare_admitted_plan", f.iid, 1, f.sid, str(uuid.uuid4())),
                     "23505", "plans_intent_id_revision_key", "same intent created another plan/Operation")
    base.require(c.admin.value("SELECT count(*) FROM pipeline_core.operations;") == before, "failed plan left Operation")


def isolated_head(c):
    f = Flow(c, effect=False)
    f.supersede()
    # Fault isolation: a stale active projection must not substitute for the
    # authoritative stream head (e.g. while an old dispatch is classified).
    c.admin.ok(f"UPDATE pipeline_core.operations SET state='active',terminal_at=NULL,state_version=state_version+1 "
               f"WHERE operation_id='{f.op}';")
    f.worker.expect(sql("create_admitted_effect", f.pid, 0), "23514", "intent revision is not current",
                    "stale head minted Effect despite active projection")


def template_binding(c):
    f = Flow(c, item=False)
    statement = "SELECT pipeline_api.append_admitted_item(" + ",".join(q(v) for v in
                [f.pid, 0, base.RESOURCE, "create", "app"]) + ",decode('61','hex'),'absent',NULL,NULL,NULL,NULL);"
    f.planner.expect(statement, "23514", "plan template differs from accepted intent", "unapproved template accepted")


def other_cluster(c):
    f = Flow(c, item=False)
    cluster, resource = str(uuid.uuid4()), str(uuid.uuid4())
    c.admin.ok(f"INSERT INTO pipeline_core.cluster_identities VALUES('{cluster}','endpoint+spki-v1','identity-{cluster}',"
               f"'other-endpoint','other-spki',NULL,clock_timestamp());")
    c.admin.ok(f"INSERT INTO pipeline_core.resource_identities VALUES('{resource}','{cluster}','apps','deployments','test-ns','test-app');")
    statement = "SELECT pipeline_api.append_admitted_item(" + ",".join(q(v) for v in
                [f.pid, 0, resource, "create", "app"]) + ",decode(" + q(f.body.hex()) + ",'hex'),'absent',NULL,NULL,NULL,NULL);"
    f.planner.expect(statement, "23514", "plan target/container mismatch", "same-name other-cluster resource accepted")


def seal_journal_fault(c):
    f = Flow(c, sealed=False)
    before = c.admin.value(f"SELECT jsonb_build_array(p.stage,p.version,h.plan_digest,h.inventory_digest)::text "
                           f"FROM pipeline_admission.plans p JOIN pipeline_core.deployment_plans h USING(plan_id) WHERE p.plan_id='{f.pid}';")
    c.admin.ok("ALTER TABLE pipeline_admission.events ADD CONSTRAINT seal_journal_test_fault CHECK(kind<>'sealed');")
    f.planner.expect(sql("seal_admitted_plan", f.pid, 1), "23514", "seal_journal_test_fault", "seal committed without its journal")
    after = c.admin.value(f"SELECT jsonb_build_array(p.stage,p.version,h.plan_digest,h.inventory_digest)::text "
                          f"FROM pipeline_admission.plans p JOIN pipeline_core.deployment_plans h USING(plan_id) WHERE p.plan_id='{f.pid}';")
    base.require(after == before, "seal journal fault left partial state")
    c.admin.ok("ALTER TABLE pipeline_admission.events DROP CONSTRAINT seal_journal_test_fault;")
    f.planner.value(sql("seal_admitted_plan", f.pid, 1))
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_admission.events WHERE object_id='{f.pid}' AND kind='sealed';") == "1",
                 "seal journal duplicated or lost")


CASES = {"happy": happy, "codec": codec, "inactive": inactive,
         **{"stale_" + point: (lambda c, point=point: stale(c, point)) for point in ["effect", "attempt", "guard", "reserve", "marker"]},
         **{"same_item_" + state: (lambda c, state=state: same_item(c, state)) for state in ["executing", "indeterminate", "succeeded"]},
         "unique_item": unique_item, "observe_only": observe_only, "unsealed": unsealed, "late_item": late_item,
         "cross_scope": cross_scope, "raw_grants": raw_grants, "forged_capability": forged_capability,
         "session_owner": lambda c: bad_session(c, "owner"), "session_expired": lambda c: bad_session(c, "expiry"),
         "nondeploy": nondeploy, "wrong_resource": lambda c: target_container(c, "resource"),
         "wrong_container": lambda c: target_container(c, "container"),
         **{"guard_" + field: (lambda c, field=field: guard_input(c, field)) for field in
            ["artifact_authorization_id", "policy", "plan_digest", "action_digest", "target_precondition_digest"]},
         "stale_observation": stale_observation, "classification": classification, "plan_hash": plan_hash,
         "head_lock": head_lock, "parent_lock": parent_lock, "historical_plan": inventory_unqualified,
         "second_plan": second_plan, "isolated_head": isolated_head,
         "template_binding": template_binding, "seal_journal_fault": seal_journal_fault,
         "other_cluster": other_cluster,
         **{"observation_" + kind: (lambda c, kind=kind: wrong_observation(c, kind)) for kind in ["target", "origin", "clock"]},
         "atomic_seal": atomic_seal, "atomic_effect": atomic_effect,
         **{"race_" + boundary + "_" + first: (lambda c, boundary=boundary, first=first: supersede_race(c, boundary, first))
            for boundary in ["effect", "guard", "marker"] for first in ["supersede", "new_work"]},
         "seal_child_first": lambda c: seal_child_race(c, "child"), "seal_first": lambda c: seal_child_race(c, "seal")}

MUTANTS = [
    ("no_current_head", "isolated_head", "stale head minted Effect despite active projection",
     "IF ROW(head.intent_id,head.revision) IS DISTINCT FROM ROW(id,rev) THEN", "IF FALSE THEN"),
    ("no_operation_gate", "inactive", "cancelled operation minted Effect",
     "IF operation.state<>'active' OR operation.action<>'deploy' THEN", "IF FALSE THEN"),
    ("no_head_lock", "head_lock", "new work omitted head lock",
     "WHERE h.scope_id=intent.scope_id AND h.stream=intent.stream FOR UPDATE;", "WHERE h.scope_id=intent.scope_id AND h.stream=intent.stream;"),
    ("no_parent_lock", "parent_lock", "child writer omitted parent lock",
     "SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=pid FOR UPDATE;", "SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=pid;"),
    ("observe_mutates", "observe_only", "observe item minted mutation",
     "IF r.intended_effect IS NULL OR r.intended_effect NOT IN ('create','ssa_update') THEN",
     "IF r.intended_effect='observe' THEN r.intended_effect:='create'; END IF;\n    IF r.intended_effect IS NULL OR r.intended_effect NOT IN ('create','ssa_update') THEN"),
    ("unsealed_accepted", "unsealed", "draft plan minted Effect",
     "IF sealed AND plan.stage<>'sealed' THEN", "IF FALSE THEN"),
    ("missing_item_unique", "unique_item", "database item uniqueness absent",
     "UNIQUE(plan_id,ordinal), FOREIGN KEY(plan_id,ordinal)", "FOREIGN KEY(plan_id,ordinal)"),
    ("session_owner_ignored", "session_owner", "bad session minted Effect: owner",
     "AND r.owner_instance_id=ai.owner_instance_id AND r.state='ready'", "AND r.state='ready'"),
    ("session_expiry_ignored", "session_expired", "bad session minted Effect: expiry",
     "AND ks.valid_until>clock_timestamp();", ";"),
    ("container_ignored", "wrong_container", "foreign plan target accepted: container",
     "container_name IS DISTINCT FROM ai.container_name OR NOT EXISTS(", "FALSE OR NOT EXISTS("),
    ("guard_authorization_unbound", "guard_artifact_authorization_id", "unbound Guard input accepted: artifact_authorization_id",
     "g.artifact_authorization_id IS DISTINCT FROM ai.artifact_authorization_id OR NOT EXISTS(", "FALSE OR NOT EXISTS("),
    ("guard_policy_unbound", "guard_policy", "unbound Guard input accepted: policy",
     "IF g.policy_digest IS DISTINCT FROM ai.guard_policy_digest OR NOT EXISTS(", "IF FALSE THEN -- ignored policy\n /*"),
    ("guard_digests_unbound", "guard_plan_digest", "unbound Guard input accepted: plan_digest",
     "IS DISTINCT FROM ROW(h.plan_digest,e.action_digest,e.precondition_digest,session.session_digest) THEN", "IS DISTINCT FROM ROW(g.plan_digest,g.action_digest,g.target_precondition_digest,g.session_digest) THEN"),
    ("stale_observation_allowed", "stale_observation", "stale observation accepted",
     "OR ob.stale_after<=clock_timestamp() OR", "OR FALSE OR"),
    ("observation_target_ignored", "observation_target", "bad observation accepted: target",
     "ob.resource_id IS DISTINCT FROM ef.resource_id OR", "FALSE OR"),
    ("observation_clock_ignored", "observation_clock", "bad observation accepted: clock",
     "ob.clock_status IS DISTINCT FROM 'trusted' OR", "FALSE OR"),
    ("header_revision_omitted", "plan_hash", "server plan digest differs from canonical header",
     "fields:=ARRAY[p.intent_id::TEXT,p.revision::TEXT,p.operation_id::TEXT,p.scope_id::TEXT,", "fields:=ARRAY[p.intent_id::TEXT,p.operation_id::TEXT,p.scope_id::TEXT,"),
    ("null_equals_empty", "codec", "SQL/Go codec golden mismatch: null",
     "THEN convert_to('-:','UTF8')", "THEN convert_to('0:','UTF8')"),
    ("template_unbound", "template_binding", "unapproved template accepted",
     "IF body IS DISTINCT FROM intent.template THEN", "IF FALSE THEN"),
    ("cluster_unbound", "other_cluster", "same-name other-cluster resource accepted",
     "AND r.cluster_identity_id=ai.cluster_identity_id AND r.api_group=ai.workload_api_group", "AND r.api_group=ai.workload_api_group"),
]


def sources():
    paths = [HERE, MIGRATION, *(base.ROOT / "internal/adapters/postgresql/admissioncodec").rglob("*")]
    return {**ei.sources(), **{str(p.relative_to(base.ROOT)): base.digest(p) for p in paths if p.is_file()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--mutants", action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    report = {"accepted": False, "profile": "smoke" if args.smoke else "full", "sources_before": sources(),
              "cases": [], "mutants": [], "image": base.IMAGE}
    for name in report["sources_before"]:
        target = out / "sources" / (name + ".snapshot")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((base.ROOT / name).read_bytes())
    wall, mono = time.time(), time.monotonic()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        install(stand, "tpl_admission", MIGRATION.read_text())
        for name, fn in ({"happy": happy} if args.smoke else CASES).items():
            record = base.run_case(stand, "tpl_admission", name, fn, out / name)
            report["cases"].append(record)
            print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
            base.require(record["accepted"], "admission case failed: " + name)
        if args.mutants:
            source = MIGRATION.read_text()
            for index, (name, case, diagnostic, old, new) in enumerate(MUTANTS):
                base.require(source.count(old) == 1, "ambiguous mutation: " + name)
                changed = source.replace(old, new)
                if name == "guard_policy_unbound":
                    # Drop the complete policy predicate, retaining the diagnostic branch.
                    end = "AND pa.policy_digest=ai.guard_policy_digest) THEN"
                    base.require(changed.count(end) == 1, "policy mutation end changed")
                    changed = changed.replace(end, "*/", 1)
                directory = out / ("mutant-" + name)
                directory.mkdir()
                (directory / "mutation.diff").write_text("".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True))))
                template = "tpl_mutant_" + str(index)
                install(stand, template, changed)
                record = base.run_case(stand, template, case, CASES[case], directory / "case")
                record["mutant"], record["killed"] = name, not record["accepted"] and diagnostic in record.get("oracle_failure", "")
                report["mutants"].append(record)
                print("mutant/" + name + ": " + ("KILLED" if record["killed"] else "SURVIVED/WRONG REASON"), flush=True)
                base.require(record["killed"], "mutant survived or failed for another reason: " + name)
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = sources()
        report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
        report["seconds"] = time.monotonic() - mono
        report["host_suspended"] = abs(time.time() - wall - report["seconds"]) > 60
        report["accepted"] = report["accepted"] and report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
    print(json.dumps({key: report.get(key) for key in ["accepted", "profile", "error", "cleanup", "sources_unchanged"]}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

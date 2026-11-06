#!/usr/bin/env python3
"""Claude review probe for TI-01 admission (007) on owned disposable PostgreSQL.

Usage: python3 -I -B probe.py <repository root> <new output directory>
Installs the same chain as Codex's admission runner (historical base package,
001-006, 007 and its operator bootstrap) and never edits the repository. Every
measurement runs in its own database cloned from that template, through the
real scoped LOGINs; the privileged session is used only where a trace models
an operator/platform event (epoch change) or a definer bug (raw Guard insert).

Exit 0 means the controls behaved as expected and every measurement completed.
Measurements record SQLSTATEs and states; they are review observations, not a
replacement for the owner's acceptance runner.
"""
import importlib.util
import json
from pathlib import Path
import sys
import time
import uuid

root, out = (Path(value).resolve() for value in sys.argv[1:])
spec = importlib.util.spec_from_file_location("admission_review",
                                              root / "conformance/operationstore/postgresql/admission.py")
adm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adm)
base, finalize, ei = adm.base, adm.finalize, adm.ei
assert base.ROOT == root, "fixture ROOT differs from the requested root"
sql, q = adm.sql, adm.q
BODY = b'{"spec":{"template":{"spec":{"containers":[{"name":"app","image":"example@sha256:abc"}]}}}}'
LOGINS = [f"admit_{p}_a" for p in adm.PURPOSES] + ["opstore_writer", "opstore_controller", "opstore_witness"]
report = {"accepted": False, "chain": "base 12.09/22.09/28.09 + 001-007 + admission bootstrap"}


def call(session, statement):
    state, rows = session.call(statement)
    return {"sqlstate": state, "error": session.error, "rows": rows}


def rows(c, statement):
    return [line.split("|") for line in c.admin.ok(statement)]


class Chain:
    """intake -> sessions -> plan -> item -> seal -> Effect -> Attempt -> observation -> Guard, as real LOGINs."""
    def __init__(self, c, upto="guard", worker_ttl=600000, guard_ttl=600000, verdict="allow", suffix="a", **doc):
        self.c = c
        self.s = {p: c.connect(f"admit_{p}_{suffix}") for p in adm.PURPOSES}
        self.iid, self.sid, self.osid, self.pid, self.aid, self.oid, self.gid = (str(uuid.uuid4()) for _ in range(7))
        self.doc = {"intent_id": self.iid, "revision": 1, "stream": "stream-" + self.iid,
                    "request_key": "request-" + self.iid, "principal": "authenticated:test-user",
                    "transport": "direct_mtls", "name": "test-app", "container": "app",
                    "payload_digest": "template-ref-v1", "artifact_digest": "sha256:artifact-v1",
                    "authorization": base.AUTHORIZATION, "policy": "guard-policy-v1", "template_hex": BODY.hex()}
        self.doc.update(doc)
        self.admit(self.doc, 0)
        self.s["worker"].value(sql("admit_session", self.iid, 1, self.sid, str(uuid.uuid4()), worker_ttl, "worker-config", "l"))
        self.s["observer"].value(sql("admit_session", self.iid, 1, self.osid, str(uuid.uuid4()), 600000, "observer-config", "l"))
        self.op = self.s["planner"].value(sql("prepare_admitted_plan", self.iid, 1, self.sid, self.pid))
        self.s["planner"].ok(self.append(self.pid))
        self.s["planner"].value(sql("seal_admitted_plan", self.pid, 1))
        if upto == "seal":
            return
        self.eid = self.s["worker"].value(sql("create_admitted_effect", self.pid, 0))
        self.s["worker"].value(sql("propose_admitted_attempt", self.eid, self.aid))
        self.s["observer"].value(sql("observe_admitted_item", self.pid, 0, self.osid, self.oid, "missing", "trusted", 600000))
        if upto == "observation":
            return
        self.s["guard"].value(sql("record_admitted_guard", self.aid, self.oid, self.gid, verdict, "review", guard_ttl))

    def admit(self, doc, head):
        return self.s["intake"].value("SELECT pipeline_api.admit_intent(" + q(json.dumps(doc)) + "::jsonb," + str(head) + ");")

    @staticmethod
    def append(pid):
        return ("SELECT pipeline_api.append_admitted_item(" + ",".join([q(pid), "0", "NULL", "'create'", "'app'"]) +
                ",decode(" + q(BODY.hex()) + ",'hex'),'absent',NULL,NULL,NULL,NULL);")

    def step(self, state, version):
        return call(self.s["worker"], sql("step_admitted_attempt", self.aid, version, state))

    def attempt(self):
        return self.c.admin.value(f"SELECT state||'|'||dispatch_status FROM pipeline_core.effect_attempts "
                                  f"WHERE attempt_id='{self.aid}';")

    def supersede(self):
        doc = {**self.doc, "revision": 2, "request_key": "request-v2-" + self.iid, "payload_digest": "template-ref-v2"}
        return call(self.s["intake"], "SELECT pipeline_api.admit_intent(" + q(json.dumps(doc)) + "::jsonb,1);")


def catalog(c):
    """Effective write privileges and definer EXECUTE of every runtime LOGIN (observation)."""
    result = {}
    for login in LOGINS:
        writes = rows(c, f"""SELECT c.oid::regclass::text, string_agg(p, ',' ORDER BY p)
            FROM pg_class c CROSS JOIN unnest(ARRAY['INSERT','UPDATE','DELETE','TRUNCATE']) p
            WHERE c.relkind IN ('r','p') AND c.relnamespace::regnamespace::text LIKE 'pipeline%'
              AND has_table_privilege('{login}', c.oid, p) GROUP BY 1 ORDER BY 1;""")
        definers = [r[0] for r in rows(c, f"""SELECT p.oid::regprocedure::text FROM pg_proc p
            WHERE p.pronamespace::regnamespace::text LIKE 'pipeline%' AND p.prosecdef
              AND has_function_privilege('{login}', p.oid, 'EXECUTE') ORDER BY 1;""")]
        result[login] = {"table_writes": {r[0]: r[1] for r in writes}, "definer_execute": definers}
    return result


def raw_guard(c):
    """A definer bug (modelled by the superuser) inserting one wrong Guard input; the trigger must refuse."""
    ch = Chain(c, upto="observation")
    other, stale, policy = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    c.admin.ok(f"""
INSERT INTO pipeline_core.resource_identities(resource_id, cluster_identity_id, api_resource, namespace, name)
VALUES ('{other}', '{ei.binding.CLUSTER}', 'deployments', 'test-ns', 'unrelated-app');
INSERT INTO pipeline_audit.observations(observation_id, kube_session_id, resource_id, schema_version,
  observation_digest, freshness, target_health, clock_status, observed_at, stale_after)
VALUES ('{stale}', '{ch.osid}', '{other}', 'v1', 'observation-stale-other', 'stale', 'unknown', 'uncertain',
  clock_timestamp() - interval '2 hours', clock_timestamp() - interval '1 hour');
INSERT INTO pipeline_security.guard_policy_artifacts(policy_id, policy_version, policy_digest, policy_ref, loaded_at)
VALUES ('{policy}', 'v0', 'guard-policy-other', 'test://other', clock_timestamp());""")
    good = {"artifact_authorization_id": f"'{base.AUTHORIZATION}'::uuid", "policy_id": "'00000000-0000-0000-0000-000000000105'::uuid",
            "policy_digest": "'guard-policy-v1'", "observation_id": f"'{ch.oid}'::uuid", "observation_digest": "o.observation_digest",
            "plan_digest": "h.plan_digest", "action_digest": "e.action_digest", "target_precondition_digest": "e.precondition_digest"}
    variants = {"control_all_bindings": {}, "artifact_authorization_null": {"artifact_authorization_id": "NULL::uuid"},
                "policy_not_pinned": {"policy_id": f"'{policy}'::uuid", "policy_digest": "'guard-policy-other'"},
                "observation_other_resource_stale": {"observation_id": f"'{stale}'::uuid",
                                                     "observation_digest": "'observation-stale-other'"},
                "forged_digests": {"plan_digest": "'forged-plan'", "action_digest": "'forged-action'",
                                   "target_precondition_digest": "'forged-pre'"}}
    result = {}
    for name, override in variants.items():
        f = {**good, **override}
        c.admin.ok("BEGIN;")
        result[name] = call(c.admin, f"""
INSERT INTO pipeline_audit.guard_decisions(guard_decision_id, attempt_id, observation_id, policy_id, trust_epoch,
  artifact_authorization_id, decision, reason_code, plan_digest, action_digest, session_digest,
  target_precondition_digest, policy_digest, observation_digest, canonicalization_version, executor_epoch,
  valid_until, decision_digest, created_at)
SELECT gen_random_uuid(), a.attempt_id, {f['observation_id']}, {f['policy_id']}, ts.current_epoch,
  {f['artifact_authorization_id']}, 'allow', 'raw', {f['plan_digest']}, {f['action_digest']}, ks.session_digest,
  {f['target_precondition_digest']}, {f['policy_digest']}, {f['observation_digest']}, 'admission-v1', a.executor_epoch,
  clock_timestamp() + interval '5 minutes', 'raw-' || gen_random_uuid(), clock_timestamp()
FROM pipeline_core.effect_attempts a JOIN pipeline_admission.effects e USING (effect_id)
JOIN pipeline_core.deployment_plans h ON h.plan_id = e.plan_id
JOIN pipeline_core.kube_sessions ks ON ks.kube_session_id = h.kube_session_id
JOIN pipeline_audit.observations o ON o.observation_id = '{ch.oid}'
CROSS JOIN pipeline_security.trust_state ts WHERE a.attempt_id = '{ch.aid}';""")
        c.admin.ok("ROLLBACK;")
    return result


def forged_authorization(c):
    """Does the worker group still mint the artifact authorization that Intake and Guard rely on?"""
    worker = c.connect("admit_worker_a")
    forged, evidence = str(uuid.uuid4()), str(uuid.uuid4())
    result = {"evidence_insert": call(worker, f"""INSERT INTO pipeline_audit.evidence_objects(evidence_id, evidence_kind,
  schema_version, content_digest, storage_ref) VALUES ('{evidence}', 'artifact_verification', 'v1',
  'forged-evidence-{evidence}', 'test://forged');"""),
              "authorization_insert": call(worker, f"""INSERT INTO pipeline_security.artifact_authorizations(
  artifact_authorization_id, artifact_digest, trust_policy_id, trust_policy_version, trust_epoch, signer_set_digest,
  signature_count, required_signature_count, verdict, reason_code, evidence_id, authorized_at, valid_until,
  authorization_digest) SELECT '{forged}', 'sha256:forged-artifact', '00000000-0000-0000-0000-000000000101', 1,
  current_epoch, 'forged-signers', 1, 1, 'allow', 'signature_valid', '{evidence}', clock_timestamp(),
  clock_timestamp() + interval '1 hour', 'forged-{forged}' FROM pipeline_security.trust_state;""")}
    if result["authorization_insert"]["sqlstate"] != "00000":
        return result
    ch = Chain(c, authorization=forged, artifact_digest="sha256:forged-artifact")
    result["guard_artifact_authorization"] = c.admin.value(
        f"SELECT artifact_authorization_id FROM pipeline_audit.guard_decisions WHERE attempt_id='{ch.aid}';")
    result["reserved"], result["executing"] = ch.step("reserved", 0), ch.step("executing", 1)
    result["reached"] = ch.attempt()
    return result


def session_expiry(c):
    """The plan header binds one per-run session (TTL <= 600 s) and one plan per accepted revision."""
    ch = Chain(c, upto="seal", worker_ttl=2000)
    time.sleep(3)
    result = {"create_effect_after_expiry": call(ch.s["worker"], sql("create_admitted_effect", ch.pid, 0))}
    sid2, pid2 = str(uuid.uuid4()), str(uuid.uuid4())
    result["fresh_session"] = call(ch.s["worker"], sql("admit_session", ch.iid, 1, sid2, str(uuid.uuid4()), 600000, "w2", "l"))
    result["replan_same_revision"] = call(ch.s["planner"], sql("prepare_admitted_plan", ch.iid, 1, sid2, pid2))
    result["control_new_revision"] = ch.supersede()
    return result


def epoch_change(c):
    """Platform failover of the historical global fence after seal, before the Effect."""
    ch = Chain(c, upto="seal")
    c.admin.ok("""WITH n AS (INSERT INTO pipeline_core.executor_epochs(holder_id, lease_expires_at, state)
  VALUES ('failover', clock_timestamp() + interval '1 hour', 'active') RETURNING epoch)
UPDATE pipeline_core.executor_fence SET current_epoch = (SELECT epoch FROM n), updated_at = clock_timestamp();""")
    result = {"create_effect_after_failover": call(ch.s["worker"], sql("create_admitted_effect", ch.pid, 0))}
    sid3, pid3 = str(uuid.uuid4()), str(uuid.uuid4())
    result["new_epoch_session"] = call(ch.s["worker"], sql("admit_session", ch.iid, 1, sid3, str(uuid.uuid4()), 600000, "w3", "l"))
    result["replan_same_revision"] = call(ch.s["planner"], sql("prepare_admitted_plan", ch.iid, 1, sid3, pid3))
    return result


def deny_dead_end(c):
    ch = Chain(c, verdict="deny")
    result = {"reserve": ch.step("reserved", 0), "denied_step": ch.step("denied", 0),
              "new_attempt": call(ch.s["worker"], sql("propose_admitted_attempt", ch.eid, str(uuid.uuid4())))}
    result["attempt"] = ch.attempt()
    return result


def reserved_dead_end(c):
    ch = Chain(c, guard_ttl=2000)
    result = {"reserve": ch.step("reserved", 0)}
    time.sleep(3)
    result.update({"marker_after_guard_expiry": ch.step("executing", 1), "cancel_step": ch.step("cancelled", 1),
                   "new_attempt": call(ch.s["worker"], sql("propose_admitted_attempt", ch.eid, str(uuid.uuid4()))),
                   "attempt": ch.attempt()})
    return result


def operation_status(c, how):
    """Operation state while its Attempt is may_have_been_sent and the outcome is unknown."""
    ch = Chain(c)
    result = {"reserve": ch.step("reserved", 0), "marker": ch.step("executing", 1)}
    result[how] = ch.supersede() if how == "supersede" else call(ch.s["intake"], sql("cancel_admitted_operation", ch.pid))
    result["operation"] = c.admin.value(f"SELECT state||'|'||(terminal_at IS NOT NULL) FROM pipeline_core.operations "
                                        f"WHERE operation_id='{ch.op}';")
    result["operation_status_view"] = c.admin.value(f"SELECT state FROM pipeline_api.operation_status "
                                                    f"WHERE operation_id='{ch.op}';")
    result["attempt"] = ch.attempt()
    return result


def fence_by_worker(c):
    """Can a scope-A worker move the historical global fence that 007 session checks depend on?"""
    other = Chain(c, upto="seal", suffix="b", name="other-app")
    worker_a = c.connect("admit_worker_a")
    result = {"lease_extension": call(worker_a, "UPDATE pipeline_core.executor_epochs SET lease_expires_at = "
                                                "lease_expires_at + interval '1 day' WHERE state = 'active';"),
              "fence_rotation": call(worker_a, """WITH n AS (INSERT INTO pipeline_core.executor_epochs(holder_id,
  lease_expires_at, state) VALUES ('scope-a-worker', clock_timestamp() + interval '1 hour', 'active') RETURNING epoch)
UPDATE pipeline_core.executor_fence SET current_epoch = (SELECT epoch FROM n), updated_at = clock_timestamp();""")}
    result["scope_b_create_effect"] = call(other.s["worker"], sql("create_admitted_effect", other.pid, 0))
    return result


def receipt_retry(c):
    """failed_no_effect after a marker, justified only by a receipt the worker inserts itself."""
    ch = Chain(c)
    result = {"reserve": ch.step("reserved", 0), "marker": ch.step("executing", 1),
              "receipt": call(ch.s["worker"], f"""INSERT INTO pipeline_audit.effect_receipts(receipt_id, attempt_id,
  ordinal, receipt_kind, outcome, observed_effect_status, schema_version, envelope_digest, observed_at)
VALUES ('{uuid.uuid4()}', '{ch.aid}', 0, 'api_response', 'rejected', 'absence_proven', 'v1',
  'self-{uuid.uuid4()}', clock_timestamp());""")}
    result["failed_no_effect"] = ch.step("failed_no_effect", 2)
    result["second_attempt"] = call(ch.s["worker"], sql("propose_admitted_attempt", ch.eid, str(uuid.uuid4())))
    return result


def second_stream(c):
    """Per-target single head: a second stream for the same Deployment/container in the same scope."""
    ch = Chain(c, upto="seal")
    other = str(uuid.uuid4())
    doc = {**ch.doc, "intent_id": other, "stream": "stream-" + other, "request_key": "request-" + other}
    return {"second_stream_same_target": call(ch.s["intake"], "SELECT pipeline_api.admit_intent(" + q(json.dumps(doc)) +
                                              "::jsonb,0);")}


MEASUREMENTS = {"catalog": catalog, "raw_guard": raw_guard, "forged_authorization": forged_authorization,
                "session_expiry": session_expiry, "epoch_change": epoch_change, "deny_dead_end": deny_dead_end,
                "reserved_dead_end": reserved_dead_end,
                "operation_after_supersede": lambda c: operation_status(c, "supersede"),
                "operation_after_cancel": lambda c: operation_status(c, "cancel"), "second_stream": second_stream,
                "fence_by_worker": fence_by_worker, "receipt_retry": receipt_retry}


def main():
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    wall, mono = time.time(), time.monotonic()
    report["sources_before"] = adm.sources()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        adm.install(stand, "tpl_review", adm.MIGRATION.read_text())
        for name, fn in MEASUREMENTS.items():
            c = base.Case(stand, "tpl_review", name)
            try:
                report[name] = fn(c)
            finally:
                (out / (name + ".sessions.json")).write_text(json.dumps(c.transcript, indent=2) + "\n")
                c.dispose()
            print(name + ": measured", flush=True)
        g = report["raw_guard"]
        base.require(g["control_all_bindings"]["sqlstate"] == "00000",
                     "raw Guard control with all bindings was refused: " + json.dumps(g["control_all_bindings"]))
        base.require(report["session_expiry"]["control_new_revision"]["sqlstate"] == "00000",
                     "new revision control was refused")
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = adm.sources()
        report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
        report["seconds"] = time.monotonic() - mono
        report["host_suspended"] = abs(time.time() - wall - report["seconds"]) > 60
        report["accepted"] = bool(report["accepted"] and report["cleanup"] and report["sources_unchanged"]
                                  and not report["host_suspended"])
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
    print(json.dumps({k: report.get(k) for k in ["accepted", "error", "cleanup", "sources_unchanged"]}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

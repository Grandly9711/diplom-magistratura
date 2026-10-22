#!/usr/bin/env python3
"""Claude review probe for the TI-01 plan-admission boundary (TARGET contract).

Usage: python3 -I -B probe.py <repository root> <new output directory>
Uses only the owned, networkless disposable PostgreSQL stand of check.py on the
current operationstore chain (historical base package + 001-006). Never edits
the repository.

Each trace writes a Guard decision through the privileged fixture, standing in
for an honest Guard recorder that was handed exactly one wrong input; the
target itself is the legitimate fixture Effect on plan ...403. The writer then
walks the Attempt to `executing` (dispatch marker). The question is which
bindings the existing guard/reserve/dispatch triggers enforce on their own.
`same_item` then asks whether a second Effect of the same plan item can reach
the marker while the first one is still `may_have_been_sent`.
Exit 0 means the three controls behaved as expected and the measurement completed;
an accepted trace is an AS-IS observation, not a failure of the probe.
"""
import importlib.util
import json
from pathlib import Path
import sys
import time
import uuid

root, out = (Path(value).resolve() for value in sys.argv[1:])
spec = importlib.util.spec_from_file_location("effect_identity_probe",
                                              root / "conformance/operationstore/postgresql/effect_identity.py")
ei = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ei)
base, finalize, binding, selected = ei.base, ei.finalize, ei.binding, ei.selected
assert base.ROOT == root, "fixture ROOT differs from the requested root"
PLAN = "00000000-0000-0000-0000-000000000403"
OBSERVATION = "00000000-0000-0000-0000-000000000601"
POLICY = "00000000-0000-0000-0000-000000000105"
report = {"accepted": False, "chain": "base 12.09/22.09/28.09 + 001-006"}


def effect(c, operation=base.OPERATION):
    """Privileged fixture: a legitimate kube_create Effect on the planned resource."""
    e = str(uuid.uuid4())
    c.admin.ok(f"""
INSERT INTO pipeline_core.effects(effect_id, operation_id, plan_id, effect_no, effect_type, resource_id,
  target_digest, request_digest, fingerprint_version, effect_fingerprint, operation_marker, state, created_at, updated_at)
VALUES ('{e}', '{operation}', '{PLAN}', {500 + int(e[:4], 16)}, 'kube_create', '{base.RESOURCE}',
  'target-v1', 'request-{e}', 'v1', 'fp-{e}', 'operation-marker-v1', 'planned', clock_timestamp(), clock_timestamp());""")
    return e


def decision(c, operation=base.OPERATION, **override):
    """Effect + proposed Attempt by the fixture, then a Guard allow with one field overridden."""
    e = effect(c, operation)
    a = str(uuid.uuid4())
    c.admin.ok(f"""
INSERT INTO pipeline_core.effect_attempts(attempt_id, effect_id, attempt_no, executor_epoch, state,
  dispatch_status, observed_effect_status, created_at, updated_at)
VALUES ('{a}', '{e}', 1, (SELECT current_epoch FROM pipeline_core.executor_fence), 'proposed',
  'not_committed', 'not_checked', clock_timestamp(), clock_timestamp());""")
    fields = {"observation_id": f"'{OBSERVATION}'", "policy_id": f"'{POLICY}'",
              "artifact_authorization_id": f"'{base.AUTHORIZATION}'", "plan_digest": "'plan-v1'",
              "action_digest": "'action-v1'", "session_digest": "'mutate-session-v1'",
              "target_precondition_digest": "'precondition-v1'", "policy_digest": "'guard-policy-v1'",
              "observation_digest": "'observation-v1'"}
    fields.update(override)
    state, _ = c.admin.call(f"""
INSERT INTO pipeline_audit.guard_decisions(guard_decision_id, attempt_id, trust_epoch, decision, reason_code,
  canonicalization_version, executor_epoch, valid_until, decision_digest, created_at, {", ".join(fields)})
VALUES (gen_random_uuid(), '{a}', (SELECT current_epoch FROM pipeline_security.trust_state), 'allow',
  'all_invariants_hold', 'canon-v1', (SELECT current_epoch FROM pipeline_core.executor_fence),
  clock_timestamp() + interval '10 minutes', 'decision-' || gen_random_uuid(), clock_timestamp(),
  {", ".join(fields.values())});""")
    trace = {"override": override, "effect": e, "attempt": a, "guard_insert": state, "guard_error": c.admin.error}
    if state != "00000":
        return trace
    attempt = {"attempt": a, "effect": e}
    for target, extra in [("reserved", ""),
                          ("executing", ", dispatch_status = 'may_have_been_sent', dispatched_at = clock_timestamp()")]:
        s, _ = c.writer.call(c.step(attempt, target, extra))
        trace[target] = s
        if s != "00000":
            trace[target + "_error"] = c.writer.error
            break
    trace["reached"] = c.state(attempt)
    return trace


def guard_inputs(c):
    traces = {"control_legitimate": decision(c),
              "control_wrong_session": decision(c, session_digest="'observe-session-v1'")}

    traces["artifact_authorization_null"] = decision(c, artifact_authorization_id="NULL")

    other, stale = str(uuid.uuid4()), str(uuid.uuid4())
    c.admin.ok(f"""
INSERT INTO pipeline_core.resource_identities(resource_id, cluster_identity_id, api_resource, namespace, name)
VALUES ('{other}', '{binding.CLUSTER}', 'deployments', 'test-ns', 'unrelated-app');
INSERT INTO pipeline_audit.observations(observation_id, kube_session_id, resource_id, schema_version,
  observation_digest, freshness, target_health, clock_status, observed_at, stale_after)
VALUES ('{stale}', '00000000-0000-0000-0000-000000000303', '{other}', 'v1', 'observation-stale-other',
  'stale', 'unknown', 'uncertain', clock_timestamp() - interval '2 hours', clock_timestamp() - interval '1 hour');""")
    traces["observation_other_resource_stale"] = decision(c, observation_id=f"'{stale}'",
                                                          observation_digest="'observation-stale-other'")

    policy = str(uuid.uuid4())
    c.admin.ok(f"""INSERT INTO pipeline_security.guard_policy_artifacts(policy_id, policy_version, policy_digest,
  policy_ref, loaded_at) VALUES ('{policy}', 'v0', 'guard-policy-other', 'test://other', clock_timestamp());""")
    traces["policy_not_pinned_by_intent"] = decision(c, policy_id=f"'{policy}'", policy_digest="'guard-policy-other'")

    traces["foreign_plan_action_precondition_digests"] = decision(
        c, plan_digest="'forged-plan'", action_digest="'forged-action'", target_precondition_digest="'forged-pre'")

    superseded = str(uuid.uuid4())
    c.admin.ok(f"""
INSERT INTO pipeline_core.operations(operation_id, idempotency_version, idempotency_key, intent_id, intent_revision,
  kube_session_id, action, request_digest, desired_effect_digest, state, created_epoch, created_at, updated_at,
  terminal_at)
VALUES ('{superseded}', 'v1', 'superseded-{superseded}', '00000000-0000-0000-0000-000000000401', 1,
  '00000000-0000-0000-0000-000000000304', 'deploy', 'request-sup', 'desired-sup', 'superseded',
  (SELECT current_epoch FROM pipeline_core.executor_fence), clock_timestamp(), clock_timestamp(), clock_timestamp());""")
    traces["operation_superseded"] = decision(c, operation=superseded)

    c.admin.ok("""
INSERT INTO pipeline_core.accepted_intents(intent_id, revision, intent_stream_key, owner_instance_id,
  cluster_identity_id, namespace, workload_resource, workload_name, container_name, payload_digest, artifact_digest,
  artifact_authorization_id, canonicalization_version, guard_policy_digest, accepted_at)
SELECT intent_id, 2, intent_stream_key, owner_instance_id, cluster_identity_id, namespace, workload_resource,
  workload_name, container_name, 'payload-v2', artifact_digest, artifact_authorization_id, canonicalization_version,
  guard_policy_digest, clock_timestamp()
FROM pipeline_core.accepted_intents WHERE intent_id = '00000000-0000-0000-0000-000000000401' AND revision = 1;""")
    traces["newer_intent_revision_accepted"] = decision(c)
    return traces


def same_item(c, first):
    """The only no-blind-retry check is per Effect; a second Effect of the same item is a fresh attempt_no 1."""
    s, _ = c.admin.call(f"""
INSERT INTO pipeline_core.effect_attempts(attempt_id, effect_id, attempt_no, executor_epoch, state,
  dispatch_status, observed_effect_status, created_at, updated_at)
VALUES (gen_random_uuid(), '{first["effect"]}', 2, (SELECT current_epoch FROM pipeline_core.executor_fence),
  'proposed', 'not_committed', 'not_checked', clock_timestamp(), clock_timestamp());""")
    result = {"control_same_effect_retry": {"sqlstate": s, "error": c.admin.error},
              "second_effect_same_item": decision(c)}
    result["effects_on_item_with_marker"] = int(c.admin.value(f"""
SELECT count(DISTINCT ef.effect_id) FROM pipeline_core.effects ef
JOIN pipeline_core.effect_attempts ea ON ea.effect_id = ef.effect_id
WHERE ef.plan_id = '{PLAN}' AND ef.resource_id = '{base.RESOURCE}' AND ea.dispatch_status = 'may_have_been_sent'
  AND ef.effect_id IN ('{first["effect"]}', '{result["second_effect_same_item"]["effect"]}');"""))
    return result


def main():
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    wall, mono = time.time(), time.monotonic()
    report["sources_before"] = ei.sources()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        chain = "\n".join(p.read_text() for p in [finalize.MIGRATION, binding.MIGRATION, selected.MIGRATION, ei.MIGRATION])
        stand.database("tpl_chain", chain)
        c = base.Case(stand, "tpl_chain", "probe")
        try:
            traces = guard_inputs(c)
            report["guard_inputs"] = traces
            report["same_item"] = same_item(c, traces["control_legitimate"])
            base.require(report["same_item"]["control_same_effect_retry"]["sqlstate"] in ("23514", "23505"),
                         "same-effect retry control was not refused: " + json.dumps(report["same_item"]))
            base.require(traces["control_legitimate"].get("reached") == "executing",
                         "legitimate control did not reach executing: " + json.dumps(traces["control_legitimate"]))
            base.require(traces["control_wrong_session"]["guard_insert"] == "23514",
                         "wrong-session control was not refused: " + json.dumps(traces["control_wrong_session"]))
            report["accepted"] = True
        finally:
            (out / "sessions.json").write_text(json.dumps(c.transcript, indent=2) + "\n")
            c.dispose()
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = ei.sources()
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

#!/usr/bin/env python3
"""Claude re-review probe for AU-01..AU-03 (009) on owned disposable PostgreSQL.

Usage: python3 -I -B probe-009.py <repository root> <new output directory>
Installs the chain of Codex's release_scope runner (base, 001-009, scoped
Authorizer records for scopes A/B and a registered platform coordinator).
Never edits the repository; each measurement uses its own cloned database.

Oracles (exit 1 if violated): the AD-01/AD-02 and AU-01..AU-03 review traces
are refused with the expected SQLSTATE and reason, and the legal paths of
scopes A/B still progress. `pin_aba` and `same_envelope` are observations.
"""
import importlib.util
import json
from pathlib import Path
import sys
import time
import uuid

root, out = (Path(value).resolve() for value in sys.argv[1:])
spec = importlib.util.spec_from_file_location("release_scope_review",
                                              root / "conformance/operationstore/postgresql/release_scope.py")
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
au, ad, base, finalize, sql = rs.authority, rs.ad, rs.base, rs.finalize, rs.sql
assert base.ROOT == root, "fixture ROOT differs from the requested root"
report = {"accepted": False, "chain": "base + 001-009 + release_scope bootstrap"}
ORACLES = []


def call(session, statement):
    state, rows = session.call(statement)
    return {"sqlstate": state, "error": session.error, "rows": rows}


def expect(name, result, state, fragment=""):
    ORACLES.append({"name": name, "expected": [state, fragment], "actual": [result["sqlstate"], result["error"]],
                    "held": result["sqlstate"] == state and fragment in result["error"]})
    return result


def intake(c, auth, artifact="sha256:artifact-v1"):
    iid = str(uuid.uuid4())
    doc = {"intent_id": iid, "revision": 1, "stream": "s-" + iid, "request_key": "r-" + iid,
           "principal": "authenticated:test-user", "transport": "direct_mtls", "name": "test-app", "container": "app",
           "payload_digest": "template-ref-v1", "artifact_digest": artifact, "authorization": auth,
           "policy": "guard-policy-v1", "template_hex": b"t".hex()}
    return call(c.connect("admit_intake_a"), "SELECT pipeline_api.admit_intent(" + rs.q(json.dumps(doc)) + "::jsonb,0);")


def forged_authorization(c):
    worker = c.connect("admit_worker_a")
    forged = str(uuid.uuid4())
    return {"evidence_insert": expect("AD-01 evidence", call(worker, f"""INSERT INTO pipeline_audit.evidence_objects(
  evidence_id, evidence_kind, schema_version, content_digest, storage_ref) VALUES ('{uuid.uuid4()}',
  'artifact_verification', 'v1', 'forged-{forged}', 'test://forged');"""), "42501", "permission denied"),
            "authorization_insert": expect("AD-01 authorization", call(worker, f"""INSERT INTO
  pipeline_security.artifact_authorizations(artifact_authorization_id, artifact_digest, trust_policy_id,
  trust_policy_version, trust_epoch, signer_set_digest, signature_count, required_signature_count, verdict, reason_code,
  evidence_id, authorized_at, valid_until, authorization_digest) SELECT '{forged}', 'sha256:forged', '{au.POLICY}', 1,
  current_epoch, 'forged', 1, 1, 'allow', 'forged', '00000000-0000-0000-0000-00000000e002', clock_timestamp(),
  clock_timestamp() + interval '1 hour', 'forged-{forged}' FROM pipeline_security.trust_state;"""), "42501", "permission denied")}


def fence_and_coordinator(c):
    other = rs.ScopedFlow(c, suffix="b", effect=False)
    worker = c.connect("admit_worker_a")
    current = c.admin.value("SELECT current_epoch FROM pipeline_core.executor_fence;")
    result = {
        "worker_lease": expect("AD-02 lease", call(worker, "UPDATE pipeline_core.executor_epochs SET lease_expires_at = "
                                                           "lease_expires_at + interval '1 day' WHERE state = 'active';"),
                               "42501", "permission denied"),
        "worker_fence": expect("AD-02 fence", call(worker, "UPDATE pipeline_core.executor_fence SET updated_at = "
                                                           "clock_timestamp();"), "42501", "permission denied"),
        "workload_coordinator_advance": expect("AU-03 workload coordinator", call(
            c.connect("admit_coordinator_a"), f"SELECT pipeline_api.manage_admission_epoch('{uuid.uuid4()}',{current},"
                                              f"'advance','coordinator-a',600000);"),
            "42501", "global platform coordinator required")}
    result["scope_b_create_effect"] = expect("scope B progresses", call(other.worker, sql("create_admitted_effect", other.pid, 0)),
                                             "00000")
    return result


def scope_and_origin(c):
    args = au.release_args(c, artifact="sha256:scope-b-only")
    recorded = call(c.connect("admit_authorizer_b"), au.release_command(args))
    return {"record_by_b": recorded,
            "intake_a_with_b_release": expect("AU-01 foreign scope", intake(c, args["id"], args["artifact"]), "23514",
                                              "release verification scope mismatch"),
            "intake_a_with_fixture_release": expect("AU-01 legacy", intake(c, base.AUTHORIZATION), "23514",
                                                    "release verification missing"),
            "intake_a_with_own_release": expect("AU-01 own scope", intake(c, rs.AUTH["a"]), "00000")}


def lifetime(c):
    started = time.monotonic()
    authorizer = c.connect("admit_authorizer_a")
    long_args = au.release_args(c, expiry=c.admin.value("SELECT clock_timestamp()+interval '11 minutes';"))
    result = {"record_11_minutes": expect("AU-02 signed 11 min", call(authorizer, au.release_command(long_args)), "00000")}
    short = au.release_args(c, artifact="sha256:artifact-v1", expiry=c.admin.value("SELECT clock_timestamp()+interval '8 seconds';"))
    result["record_8_seconds"] = call(authorizer, au.release_command(short))
    f = rs.ScopedFlow(c, authorization=short["id"])
    time.sleep(max(0.0, 9 - (time.monotonic() - started)))
    result["reserve_after_signed_expiry"] = expect("AU-02 expiry at use", call(
        f.worker, sql("step_admitted_attempt", f.aid, 0, "reserved")), "23514")
    return result


def pin_aba(c):
    """Observation: pin v1 -> v2 -> v1. Does a v1 record become usable again?"""
    f = rs.ScopedFlow(c)
    scope = ad.SCOPE_A
    c.admin.ok(f"UPDATE pipeline_admission.release_roots SET bundle_version=2,bundle_digest='bundle-v2' WHERE scope_id='{scope}';")
    result = {"reserve_under_v2": call(f.worker, sql("step_admitted_attempt", f.aid, 0, "reserved"))}
    c.admin.ok(f"UPDATE pipeline_admission.release_roots SET bundle_version=1,bundle_digest='bundle-v1' WHERE scope_id='{scope}';")
    result["reserve_after_revert_to_v1"] = call(f.worker, sql("step_admitted_attempt", f.aid, 0, "reserved"))
    return result


def same_envelope(c):
    """Observation: the same verified envelope recorded again under a new authorization id."""
    authorizer = c.connect("admit_authorizer_a")
    args = au.release_args(c, artifact="sha256:same-envelope")
    first = call(authorizer, au.release_command(args))
    again = call(authorizer, au.release_command({**args, "id": str(uuid.uuid4())}))
    return {"first": first, "same_envelope_new_id": again}


def ad01_trace_flow(c):
    """The full review path with a scoped record still reaches the marker (positive control)."""
    f = rs.ScopedFlow(c)
    result = {"reserve": call(f.worker, sql("step_admitted_attempt", f.aid, 0, "reserved")),
              "marker": call(f.worker, sql("step_admitted_attempt", f.aid, 1, "executing"))}
    expect("positive scoped vertical", result["marker"], "00000")
    return result


MEASUREMENTS = {"forged_authorization": forged_authorization, "fence_and_coordinator": fence_and_coordinator,
                "scope_and_origin": scope_and_origin, "lifetime": lifetime, "positive": ad01_trace_flow,
                "pin_aba": pin_aba, "same_envelope": same_envelope}


def main():
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    wall, mono = time.time(), time.monotonic()
    report["sources_before"] = rs.sources()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        rs.install(stand, "tpl_review", rs.MIGRATION.read_text())
        for name, fn in MEASUREMENTS.items():
            c = base.Case(stand, "tpl_review", name)
            try:
                report[name] = fn(c)
            finally:
                (out / (name + ".sessions.json")).write_text(json.dumps(c.transcript, indent=2) + "\n")
                c.dispose()
            print(name + ": measured", flush=True)
        report["oracles"] = ORACLES
        failed = [o for o in ORACLES if not o["held"]]
        base.require(not failed, "oracles violated: " + json.dumps(failed))
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
        report["oracles"] = ORACLES
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = rs.sources()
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

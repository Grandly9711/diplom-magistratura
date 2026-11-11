#!/usr/bin/env python3
"""Test additive K24 SQL on a self-owned, network-isolated PostgreSQL stand.

Reuses the frozen SR runner's disposable infrastructure and compatible cases.
New LOGIN roles are fixtures, not production enrollment. Exact mutated copies
must violate their named oracle before GREEN; setup/timeout is never a kill.
"""
import argparse
import copy
import datetime
import difflib
import json
from pathlib import Path
import runpy
import time
import uuid

ROOT = Path(__file__).resolve().parents[3]
BASE_PATH = Path(__file__).with_name("check.py")
BASE = runpy.run_path(str(BASE_PATH), run_name="gate_fixture")
SQL = ROOT / "sql/dispatchgate"
require, literal, digest = [BASE[k] for k in ["require", "literal", "digest"]]
records, consume, refuse = [BASE[k] for k in ["use_records", "consume_sql", "refusal_sql"]]
OracleFailure, SetupFailure = BASE["OracleFailure"], BASE["SetupFailure"]


class Stand(BASE["Stand"]):
    """Extend only the disposable fixtures with independent suspend-only LOGINs."""

    def up(self):
        super().up()
        self.script("postgres", (SQL / "roles_suspender.sql").read_text())
        for role in ["gate_suspender", "gate_suspender_other", "gate_suspender_unmapped", "gate_suspender_wrongpurpose"]:
            self.script("postgres", f"CREATE ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;\n"
                        f"GRANT aprime_gate_suspender TO {role};\nALTER ROLE {role} SET lock_timeout='2s';\n")

    def database(self, name, source):
        super().database(name, (SQL / "001_gate.sql").read_text())
        self.script(name, source)
        self.script(name, """
INSERT INTO aprime_gate.principals VALUES
 ('gate_suspender','suspender',NULL), ('gate_suspender_other','suspender',NULL),
 ('gate_suspender_wrongpurpose','platform',NULL);
""")


class Case(BASE["Case"]):
    """Seed synthetic work and explicit cluster authority; no network identity proof."""

    def seed(self, cluster):
        super().seed(cluster)
        self.stand.script(self.database, f"""
INSERT INTO aprime_gate.suspender_clusters VALUES
 ('gate_suspender','{BASE['STORE']}','{cluster}'),
 ('gate_suspender_wrongpurpose','{BASE['STORE']}','{cluster}');
""")


def observation(c, kind="tls"):
    """Observation-v1 bytes for an intentionally synthetic mismatch, never a verifier."""
    expected = {"kube_system_uid": "synthetic-uid-A", "spki_sha256": "sha256:" + "a"*64, "incarnation": 1}
    observed = dict(expected, error=None)
    observed[{"uid": "kube_system_uid", "tls": "spki_sha256", "generation": "incarnation"}[kind]] = {
        "uid": "synthetic-uid-B", "tls": "sha256:" + "b"*64, "generation": 2}[kind]
    return {"schema_version": 1, "physical_cluster_id": c.cluster, "endpoint": "https://synthetic.invalid:6443",
            "expected": expected, "observed": observed, "mismatch": kind,
            "observed_at": "2026-10-16T00:00:00Z", "session_ref": "synthetic-session-1",
            "gate_version_observed": 1}


def suspend(c, payload=None, request="incident-1"):
    return BASE["gate_call"](c, "suspend_untrusted", request,
                             json.dumps(observation(c) if payload is None else payload))


def unchanged(c, before, diagnostic):
    require((c.snapshot(), records(c)) == before, diagnostic)


def role_boundary(c):
    """K24 EXECUTE boundary: one procedure, no DML, inheritance or opening path."""
    s, worker, platform = [c.connect(r) for r in ["gate_suspender", "gate_worker_a", "gate_platform"]]
    marker = worker.value(c.marker())
    before = c.snapshot(), records(c)
    privileges = c.admin.value("""SELECT coalesce(jsonb_agg(p.proname ORDER BY p.proname),'[]')
FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
WHERE n.nspname='aprime_gate_api' AND has_function_privilege('gate_suspender',p.oid,'EXECUTE');""")
    require(privileges == ["suspend_untrusted"], "suspender has excess API EXECUTE")
    for statement in [c.marker(), consume(c, marker), c.close_sql(), BASE["roster_sql"](c),
                      BASE["generation_sql"](c), refuse(c, marker)]:
        s.expect(statement, "42501", "suspender acquired a non-suspend API")
    for statement in ["UPDATE aprime_gate.gates SET stage='open';", "DELETE FROM aprime_gate.cluster_events;",
                      "INSERT INTO aprime_gate.suspender_clusters SELECT * FROM aprime_gate.suspender_clusters;",
                      "CREATE TABLE public.suspender_bypass(x int);", "SET ROLE aprime_gate_owner;", "SET ROLE aprime_gate_platform;"]:
        s.expect(statement, "42501", "suspender escaped its capability")
    for principal in [worker, platform, c.connect("gate_outsider")]:
        principal.expect(suspend(c), "42501", "non-suspender retains suspend EXECUTE")
    unchanged(c, before, "denied role operation changed gate or history")
    s.value(suspend(c))
    require(c.snapshot()["gate"]["stage"] == "suspended_untrusted", "suspender did not close gate")
    c.observations.append({"executable_api": privileges, "non_suspend_apis_denied": 6, "platform_suspend": "42501"})


def authority(c):
    """Authenticated purpose plus exact cluster, including positive foreign-cluster control."""
    target = c.cluster
    neighbor = str(uuid.uuid5(uuid.NAMESPACE_URL, c.database + "/" + c.name + "/neighbor"))
    c.seed(neighbor)
    c.admin.ok(f"INSERT INTO aprime_gate.suspender_clusters VALUES ('gate_suspender_other','{BASE['STORE']}','{neighbor}');")
    other = c.connect("gate_suspender_other")
    c.cluster = neighbor
    other.value(suspend(c))
    c.cluster = target
    before = c.snapshot(), records(c)
    other.ok("SET aprime_gate.login='gate_suspender';")
    other.ok("SET ROLE aprime_gate_suspender;")
    other.expect(suspend(c), "PGA03", "foreign suspender escaped cluster authority")
    c.connect("gate_suspender_unmapped").expect(suspend(c), "PGA03", "group-only LOGIN acquired suspend authority")
    c.connect("gate_suspender_wrongpurpose").expect(suspend(c), "PGA03", "wrong purpose acquired suspend authority")
    unchanged(c, before, "denied suspender changed target cluster")
    c.connect("gate_suspender").value(suspend(c))
    c.observations.append({"allowed_cluster": neighbor, "denied_cluster": target, "foreign_and_unmapped_and_purpose": "PGA03"})


def bad_observations(c):
    """No bare flag or malformed identity/session/time report can append an incident."""
    s = c.connect("gate_suspender")
    valid = observation(c)
    invalid = [None, [], {}, {"mismatch": "tls"}, dict(valid, schema_version="1"),
               dict(valid, physical_cluster_id=str(uuid.uuid4())), dict(valid, mismatch="other"),
               dict(valid, endpoint="http://synthetic.invalid"), dict(valid, endpoint="https://user:secret@synthetic.invalid"),
               dict(valid, endpoint="https://synthetic.invalid?token=secret"), dict(valid, observed_at="2026-99-16T00:00:00Z"),
               dict(valid, observed_at="yesterday"), dict(valid, session_ref=" "),
               dict(valid, observed_at="2026-10-16T24:00:00Z"), dict(valid, observed_at="2026-10-16T00:00:60Z")]
    for field in ["schema_version", "physical_cluster_id", "endpoint", "expected", "observed", "mismatch", "observed_at", "session_ref"]:
        payload = copy.deepcopy(valid); del payload[field]; invalid.append(payload)
    for side in ["expected", "observed"]:
        for field in ["kube_system_uid", "spki_sha256", "incarnation"]:
            payload = copy.deepcopy(valid); del payload[side][field]; invalid.append(payload)
        for field, value in [("kube_system_uid", 7), ("spki_sha256", "sha256:"+"A"*64),
                             ("incarnation", "1"), ("incarnation", False), ("incarnation", 0),
                             ("incarnation", 1.5), ("incarnation", 9223372036854775808)]:
            payload = copy.deepcopy(valid); payload[side][field] = value; invalid.append(payload)
    payload = copy.deepcopy(valid); payload["observed"]["spki_sha256"] = None; invalid.append(payload)
    payload = copy.deepcopy(valid); payload["observed"]["error"] = False; invalid.append(payload)
    payload = copy.deepcopy(valid); payload["observed"] = dict(valid["expected"], error=None); invalid.append(payload)
    before = c.snapshot(), records(c)
    for payload in invalid:
        s.expect(suspend(c, payload=payload) if payload is not None else
                 BASE["gate_call"](c, "suspend_untrusted", "incident-1", "null"),
                 "PGA01", "malformed observation acquired suspend authority")
        unchanged(c, before, "invalid observation left a partial incident")
    s.expect(BASE["gate_call"](c, "suspend_untrusted", "incident-1", None), "PGA01", "SQL NULL observation accepted")
    s.value(suspend(c))
    c.observations.append({"malformed_json_cases": len(invalid), "sql_null_denied": True})


def valid_kinds(c):
    s = c.connect("gate_suspender")
    for i, kind in enumerate(["uid", "tls", "generation"], 1):
        payload = observation(c, kind)
        receipt = s.value(suspend(c, payload, f"incident-{i}"))
        state, journal = c.snapshot(), records(c)
        require(state["gate"]["stage"] == "suspended_untrusted", "typed mismatch left gate open")
        require(state["gate"]["qualification_ref"] is None, "suspend retained qualification")
        require(journal["recheck"] == 2, "suspend omitted scope recheck")
        require(state["gate"]["gate_version"] == receipt["gate_version"] == i+1, "suspend version differs from receipt")
        event = journal["cluster_events"][-1]
        require(event["actor"] == "gate_suspender" and event["payload"] == payload, "incident lost authenticated actor or typed payload")
    require(receipt["incident_ref"] == "incident-1" and receipt["request_id"] == "incident-3", "later observation replaced active incident")
    c.observations.append({"mismatch_kinds": ["uid", "tls", "generation"], "events": 3, "active_incident": "incident-1"})


def tls_unavailable(c):
    s = c.connect("gate_suspender")
    payload = observation(c)
    payload["observed"] = {"kube_system_uid": None, "spki_sha256": None, "incarnation": None, "error": "tls_handshake_failed"}
    s.value(suspend(c, payload))
    require(records(c)["cluster_events"][0]["payload"] == payload, "unavailable TLS observation was invented or lost")
    require(c.snapshot()["gate"]["stage"] == "suspended_untrusted", "TLS failure could not close gate")


def stale_snapshot(c):
    s, platform = c.connect("gate_suspender"), c.connect("gate_platform")
    payload = observation(c, "uid")
    platform.value(BASE["roster_sql"](c))
    platform.value(c.close_sql())
    platform.value(BASE["generation_sql"](c))
    before = c.snapshot()["gate"]
    state, rows = s.call(suspend(c, payload))
    require(state == "00000", f"stale detector snapshot discarded: {state}: {rows}")
    gate = c.snapshot()["gate"]
    require(gate["stage"] == "suspended_untrusted" and gate["gate_version"] == before["gate_version"]+1,
            "old observation did not suspend current gate")
    require((gate["roster_version"], gate["cluster_generation"], gate["admission_epoch"]) ==
            (before["roster_version"], before["cluster_generation"], before["admission_epoch"]), "suspend changed registration or admission versions")
    c.observations.append({"observation_gate_version": 1, "current_before": before["gate_version"], "current_after": gate["gate_version"]})


def close_wait_refresh(c):
    platform, s = c.connect("gate_platform"), c.connect("gate_suspender")
    platform.ok("BEGIN;"); platform.value(c.close_sql())
    s.start(suspend(c)); c.blocked(s, platform)
    platform.ok("COMMIT;")
    state, rows = s.finish()
    require(state == "00000" and json.loads(rows[0])["gate_version"] == c.snapshot()["gate"]["gate_version"] == 3,
            "suspend overwrote gate version read before parent wait")


def suspend_consume(c, suspend_first):
    worker, s, platform = [c.connect(r) for r in ["gate_worker_a", "gate_suspender", "gate_platform"]]
    marker = worker.value(c.marker())
    if suspend_first:
        s.ok("BEGIN;"); s.value(suspend(c))
        worker.start(consume(c, marker)); c.blocked(worker, s)
        s.ok("COMMIT;")
        state, rows = worker.finish()
        require(state == "PGA01", f"consume escaped suspended gate: {state}: {rows}")
        platform.value(refuse(c, marker))
        require(BASE["latest_state"](records(c), marker) == "refused", "unused marker not available to drainer after suspend")
    else:
        worker.ok("BEGIN;"); worker.value(consume(c, marker))
        s.start(suspend(c)); c.blocked(s, worker)
        worker.ok("COMMIT;")
        state, rows = s.finish()
        require(state == "00000", f"suspend failed after prior consume: {state}: {rows}")
        require(BASE["latest_state"](records(c), marker) == "use_authorized", "suspend revoked prior permit")
        platform.expect(refuse(c, marker), "PGA01", "suspend converted consumed permit to refused")
    require(c.snapshot()["holds"] == 1 and records(c)["unknown"] == [], "suspend released hold or invented generation classification")


def timeout_retry(c):
    worker, s = c.connect("gate_worker_a"), c.connect("gate_suspender")
    marker = worker.value(c.marker()); pending = suspend(c)
    worker.ok("BEGIN;"); worker.value(consume(c, marker))
    s.start(pending); c.blocked(s, worker)
    state, rows = s.finish()
    require(state == "55P03", f"suspender LOGIN lock timeout missing: {state}: {rows}")
    require(c.snapshot()["gate"]["stage"] == "open" and records(c)["cluster_events"] == [], "timeout reported committed incident")
    worker.ok("COMMIT;")
    receipt = s.value(pending)
    before = c.snapshot(), records(c)
    require(s.value(pending) == receipt, "retry/replay changed suspend receipt")
    unchanged(c, before, "retry duplicated incident")
    require(BASE["latest_state"](records(c), marker) == "use_authorized", "retry revoked late permit")
    c.observations.append({"first_sqlstate": "55P03", "retry_sqlstate": "00000", "events": 1, "pending": "exact observation retained in fixture"})


def commit_profile(c):
    s = c.connect("gate_suspender")
    before = c.snapshot(), records(c)
    s.ok("BEGIN;"); s.value(suspend(c)); s.ok("SET LOCAL synchronous_commit=off;")
    s.expect("COMMIT;", "PGA01", "suspend post-call commit profile escaped guard")
    unchanged(c, before, "bad commit profile left suspend changes")


def atomic_fault(c):
    s = c.connect("gate_suspender")
    before = c.snapshot(), records(c)
    s.ok("BEGIN;"); s.value(suspend(c)); unchanged(c, before, "uncommitted suspend became visible")
    s.ok("ROLLBACK;"); unchanged(c, before, "suspend rollback left partial changes")
    c.admin.ok("ALTER TABLE aprime_gate.scopes ADD CONSTRAINT injected_suspend_fault CHECK (NOT needs_recheck) NOT VALID;")
    s.expect(suspend(c), "23514", "injected recheck fault not exercised")
    unchanged(c, before, "recheck fault left gate or incident committed")
    c.admin.ok("ALTER TABLE aprime_gate.scopes DROP CONSTRAINT injected_suspend_fault;")
    s.value(suspend(c))
    require(len(records(c)["cluster_events"]) == 1, "fault recovery duplicated or lost incident")


def receipt_replay(c):
    s, platform = c.connect("gate_suspender"), c.connect("gate_platform")
    platform.value(BASE["roster_sql"](c, request="collision"))
    s.expect(suspend(c, request="collision"), "PGA01", "incident overwrote another event kind")
    first = s.value(suspend(c))
    payload = observation(c, "uid")
    second_sql = suspend(c, payload, "incident-2")
    second = s.value(second_sql)
    before = c.snapshot(), records(c)
    require(second["incident_ref"] == first["incident_ref"] == before[0]["gate"]["incident_ref"] == "incident-1"
            and second["request_id"] == "incident-2", "second incident receipt lost active incident")
    require(s.value(second_sql) == second and second["gate_version"] == first["gate_version"]+1, "historical receipt or increment changed")
    s.expect(suspend(c, observation(c, "generation"), "incident-2"), "PGA01", "changed incident replay payload accepted")
    unchanged(c, before, "incident replay changed history")


# Seven old platform-detector scenarios are superseded explicitly above.
SUPERSEDED = {"mismatch_uid", "mismatch_tls", "mismatch_generation", "platform_commit_profiles",
              "platform_foreign_cluster", "suspend_timeout_retry", "second_incident_receipt"}
REGRESSION = [("regression_"+name, fn) for name, fn in BASE["CASES"] if name not in SUPERSEDED]
CASES = [("k24_roles", role_boundary), ("k24_authority", authority), ("k24_bad_observations", bad_observations),
         ("k24_valid_kinds", valid_kinds), ("k24_tls_unavailable", tls_unavailable),
         ("k24_stale_snapshot", stale_snapshot), ("k24_close_wait_refresh", close_wait_refresh),
         ("k24_suspend_first", lambda c: suspend_consume(c, True)),
         ("k24_consume_first", lambda c: suspend_consume(c, False)), ("k24_timeout_retry", timeout_retry),
         ("k24_commit_profile", commit_profile), ("k24_atomic_fault", atomic_fault), ("k24_receipt_replay", receipt_replay)]
MUTANTS = [
    ("excess_api_grant", "k24_roles", "suspender has excess API EXECUTE", [
        ("GRANT USAGE ON SCHEMA aprime_gate_api TO aprime_gate_suspender;", "GRANT USAGE ON SCHEMA aprime_gate_api TO aprime_gate_suspender;\nGRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA aprime_gate_api TO aprime_gate_suspender;")]),
    ("platform_retains_suspend", "k24_roles", "non-suspender retains suspend EXECUTE", [
        ("FROM PUBLIC, aprime_gate_executor, aprime_gate_platform;", "FROM PUBLIC, aprime_gate_executor;")]),
    ("omit_suspender_cluster", "k24_authority", "foreign suspender escaped cluster authority", [
        ("\n       OR NOT EXISTS (SELECT 1 FROM aprime_gate.suspender_clusters\n          WHERE login=session_user AND store_uuid=p_store AND cluster_id=p_cluster)", "")]),
    ("omit_suspender_purpose", "k24_authority", "wrong purpose acquired suspend authority", [
        ("IF NOT EXISTS (SELECT 1 FROM aprime_gate.principals WHERE login=session_user AND purpose='suspender')\n       OR NOT EXISTS", "IF NOT EXISTS")]),
    ("omit_typed_observation", "k24_bad_observations", "malformed observation acquired suspend authority", [
        ("NOT aprime_gate.valid_mismatch_observation(p_cluster,p_observation)", "false")]),
    ("omit_observation_target", "k24_bad_observations", "malformed observation acquired suspend authority", [
        ("\n       OR p_observation->>'physical_cluster_id' IS DISTINCT FROM p_cluster::text", "")]),
    ("normalize_out_of_range_time", "k24_bad_observations", "malformed observation acquired suspend authority", [
        ("T([01]\\d|2[0-3]):[0-5]\\d:[0-5]\\d", "T\\d{2}:\\d{2}:\\d{2}")]),
    ("stale_gate_cas", "k24_stale_snapshot", "stale detector snapshot discarded", [
        ("IF NOT aprime_gate.valid_mismatch_observation(p_cluster,p_observation)", "IF (p_observation->>'gate_version_observed')::bigint IS DISTINCT FROM g.gate_version\n       OR NOT aprime_gate.valid_mismatch_observation(p_cluster,p_observation)")]),
    ("detached_parent_read", "k24_close_wait_refresh", "suspend overwrote gate version read before parent wait", [
        ("WHERE store_uuid=p_store AND cluster_id=p_cluster FOR UPDATE;", "WHERE store_uuid=p_store AND cluster_id=p_cluster;")]),
    ("omit_suspended_stage", "k24_valid_kinds", "typed mismatch left gate open", [
        ("SET stage='suspended_untrusted',gate_version=g.gate_version+1,", "SET gate_version=g.gate_version+1,")]),
    ("retain_qualification", "k24_valid_kinds", "suspend retained qualification", [
        ("incident_ref=coalesce(incident_ref,p_request),qualification_ref=NULL", "incident_ref=coalesce(incident_ref,p_request)")]),
    ("omit_recheck", "k24_valid_kinds", "suspend omitted scope recheck", [
        ("UPDATE aprime_gate.scopes SET needs_recheck=true WHERE store_uuid=p_store AND cluster_id=p_cluster;", "NULL;")]),
    ("receipt_uses_observation", "k24_receipt_replay", "second incident receipt lost active incident", [
        ("'incident_ref',coalesce(g.incident_ref,p_request),'request_id',p_request", "'incident_ref',p_request,'request_id',p_request")]),
    ("omit_deferred_profile", "k24_commit_profile", "suspend post-call commit profile escaped guard", [
        ("\nCOMMIT;", "\nDROP TRIGGER cluster_commit_profile ON aprime_gate.cluster_events;\nCOMMIT;")]),
]


def run_case(stand, database, name, fn, directory):
    directory.mkdir(parents=True)
    case = None
    started = time.monotonic()
    result = {"name": name, "accepted": False}
    try:
        case = Case(stand, database, name)
        fn(case)
        result["accepted"] = True
    except OracleFailure as exc:
        result["oracle_failure"] = str(exc)
    finally:
        if case:
            case.dispose()
            result.update(observed_lock_barriers=case.barriers, observations=case.observations)
            (directory / "sessions.json").write_text(json.dumps(case.transcript, indent=2) + "\n")
        result["seconds"] = time.monotonic()-started
        (directory / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def sources():
    return {str(p.relative_to(ROOT)): digest(p) for p in [SQL / "roles.sql", SQL / "001_gate.sql", BASE_PATH,
            SQL / "roles_suspender.sql", SQL / "002_suspender.sql", Path(__file__).resolve()]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    stand = Stand(out)
    wall, mono = time.time(), time.monotonic()
    result = {"accepted": False, "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "image": BASE["IMAGE"], "container": stand.name, "sources_before": sources(),
              "mutants": [], "baselines": [], "regression": [], "superseded_legacy_cases": sorted(SUPERSEDED)}
    source = (SQL / "002_suspender.sql").read_text()
    try:
        # Validate all anchors before creating any disposable resource.
        for name, target, diagnostic, edits in MUTANTS:
            for needle, replacement in edits:
                if source.count(needle) != 1: raise SetupFailure("ambiguous mutant anchor: " + name)
        stand.up()
        result.update(postgres_version=stand.version, image_id=stand.image["Id"], image_repo_digests=stand.image["RepoDigests"])
        for path in result["sources_before"]:
            p = ROOT / path
            (out / p.name).write_bytes(p.read_bytes())
        for index, (name, target, diagnostic, edits) in enumerate(MUTANTS):
            changed = source
            for needle, replacement in edits: changed = changed.replace(needle, replacement)
            directory = out / ("mutant-" + name); directory.mkdir()
            (directory / "002_suspender.sql").write_text(changed)
            (directory / "mutation.diff").write_text("".join(difflib.unified_diff(source.splitlines(True),changed.splitlines(True),fromfile="baseline.sql",tofile="mutant.sql")))
            database = "gate_k24_mutant_" + str(index)
            stand.database(database, changed)
            record = run_case(stand, database, target, dict(CASES)[target], directory / "case")
            record.update(mutant=name, diagnostic=diagnostic, built=True)
            record["killed"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
            result["mutants"].append(record)
            print(name + ": " + ("RED (expected oracle)" if record["killed"] else "FAIL"), flush=True)
            if not record["killed"]: raise OracleFailure("mutant survived or wrong oracle: " + name)
        stand.database("gate_k24_baseline", source)
        for group, cases in [("baselines", CASES), ("regression", REGRESSION)]:
            for name, fn in cases:
                record = run_case(stand, "gate_k24_baseline", name, fn, out / group / name)
                result[group].append(record)
                print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
                if not record["accepted"]: raise OracleFailure("baseline failed: " + name)
        result["accepted"] = True
    except Exception as exc:
        result.update(failure_type=type(exc).__name__, failure=str(exc))
    finally:
        try: result["cleanup"] = stand.down()
        except Exception as exc: result.update(cleanup=False, cleanup_error=str(exc))
        result["sources_after"] = sources()
        result["sources_unchanged"] = result["sources_before"] == result["sources_after"]
        result["wall_seconds"], result["monotonic_seconds"] = time.time()-wall, time.monotonic()-mono
        result["host_suspended"] = abs(result["wall_seconds"]-result["monotonic_seconds"]) > 60
        result["accepted"] = bool(result["accepted"] and result["cleanup"] and result["sources_unchanged"] and not result["host_suspended"])
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
        (out / "run.json").write_text(json.dumps(result, indent=2) + "\n")
    if not result["accepted"]: print(json.dumps({k:result.get(k) for k in ["failure_type","failure","cleanup","host_suspended"]}), flush=True)
    raise SystemExit(0 if result["accepted"] else 1)


if __name__ == "__main__":
    main()

"""Observe explicit admission closure on either side of the real store/gate marker.

Used by check-workload-retain while envtest holds the same named CR. The executor
exercises the SQL contract. A distinct read-only identity observes the Kubernetes target.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
import select
import subprocess
import time

HERE = Path(__file__).resolve().parent
attempts = runpy.run_path(str(HERE / "check-workload-attempt.py"))
intake = attempts["intake"]
require = intake["require"]
new_id = attempts["new_id"]
LEDGER = (HERE / "testdata/workload-dispatch-ledger.sql").read_text()
RESERVE = "SELECT pipeline_api.reserve_admitted_dispatch(:'aid',:'lane',:'command',:'episode',0)"
COMMIT = "SELECT pipeline_api.commit_admitted_dispatch(:'store',1,1,:'cluster',:'aid',1)"
READ = "SELECT aprime_gate_api.read_executor_dispatch(:'store',1,1,:'cluster',:'marker')"
CONSUME = "aprime_gate_api.consume_dispatch_use(:'store',1,1,:'cluster',:'marker',:'invocation')"
USE_EVENTS = """SELECT json_agg(to_jsonb(u) ORDER BY u.ledger_version) FROM aprime_gate.use_events u
                WHERE (u.store_uuid,u.cluster_id,u.marker_id)=(:'store',:'cluster',:'marker')"""


def record(case, **fields):
    intake["record"](case, observed_at=datetime.now(timezone.utc).isoformat(), **fields)


def deployment_read(capture, phase, target):
    row = json.loads((capture / ("deployment-" + phase + ".json")).read_bytes())
    require(row["verb"] == "GET" and row["principal"] == "retain-target-reader" and
            (row["namespace"], row["name"]) == (target["namespace"], target["name"]) and
            (row["status"]["code"], row["status"]["reason"]) == (404, "NotFound"),
            f"unexpected target observation at {phase}")
    return {"name": row["name"], "namespace": row["namespace"], "code": row["status"]["code"], "at": row["completed_at"]}


def close_with_executor_waiting(stand, args, statement, refusal):
    """Hold the legitimate closure until PostgreSQL reports this executor blocked by that transaction."""
    holder_role, waiter_role = "fixture_legacy", "fixture_executor"
    command = ["docker", "exec", "-i", stand.name, "psql", "-XqAt", "-h", "/tmp", "-U", holder_role,
               "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-v", "plan=" + args["pid"]]
    with ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as holder:
        try:
            holder.stdin.write(b"BEGIN; SET LOCAL idle_in_transaction_session_timeout='20s';\n"
                               b"SELECT pg_backend_pid(), pipeline_api.cancel_admitted_operation(:'plan');\n")
            holder.stdin.flush()
            ready, _, _ = select.select([holder.stdout], [], [], 12)
            line = holder.stdout.readline().strip() if ready else b""
            require(line.endswith(b"|") and line[:-1].isdigit(), "closure did not acquire the operation")
            pid = line[:-1].decode()
            waiter = pool.submit(stand.sql, statement, waiter_role, refusal, args.items())
            deadline = time.monotonic() + 9
            while True:
                blocking = stand.sql("""SELECT json_build_object('holder_pid',h.pid,'holder_role',h.usename,
                    'waiter_pid',w.pid,'waiter_role',w.usename,'wait_event_type',w.wait_event_type,'wait_event',w.wait_event)
                    FROM pg_stat_activity w JOIN pg_stat_activity h ON h.pid=ANY(pg_blocking_pids(w.pid))
                    WHERE h.pid=:pid AND h.usename=:'holder' AND w.usename=:'waiter' AND w.wait_event_type='Lock'""",
                    variables=[("pid", pid), ("holder", holder_role), ("waiter", waiter_role)])
                if blocking:
                    break
                require(not waiter.done() and time.monotonic() < deadline, "executor did not wait for this closure")
                time.sleep(0.05)
            out, _ = holder.communicate(b"COMMIT;\n", timeout=10)
            require(holder.returncode == 0 and not out.strip(), "closure transaction did not commit")
            return json.loads(blocking), waiter.result(timeout=10)
        finally:
            if holder.poll() is None:
                # An EOF on this private psql connection rolls back an unfinished transaction.
                holder.communicate(timeout=25)


def enroll_lane(stand, target):
    """Provision the test roles and one lane bound to the explicitly enrolled Deployment."""
    args = dict(lane=new_id(), scope=intake["SCOPE"], store=stand.policy["store"]["uuid"],
                cluster="00000000-0000-0000-0000-000000000301", deployment=target["name"], namespace=target["namespace"])
    stand.sql((HERE / "testdata/workload-dispatch-roles.sql").read_text(), variables=args.items())
    return args


def reserve(stand, origin, spec, output, target, lane, release, initial_read, *, before_reservation=None):
    """Reserve the admitted attempt after the scoped Deployment GET and signed Guard check."""
    require(origin["namespace"] == target["namespace"], "CR and Deployment namespaces differ")
    args = dict(lane)
    intent = release["Context"]["Intent"]
    iid = intent["intent_id"]
    args["revision"] = str(intent["revision"])
    work, session = attempts["propose"](stand, origin, spec, iid, intent["revision"], output / "attempt", release=release)
    operation = work["Operation"]
    args.update(iid=iid, pid=operation["PlanID"], op=operation["OperationID"], aid=work["AttemptID"], eid=work["EffectID"],
                sid=session, observer=new_id(), run=new_id(), observation=new_id(), guard=new_id(),
                command=new_id(), episode=new_id(), pin=target["credential_digest"])

    def query(sql, login, error=None):
        return stand.sql(sql, login, error, args.items())

    query("SELECT pipeline_api.issue_admitted_session(:'iid',:revision,'fixture_observer',1,:'observer',:'run',600000,'local-api','read-only')",
          "fixture_coordinator")
    query("SELECT pipeline_api.observe_admitted_item(:'pid',0,:'observer',:'observation','missing','trusted',600000)", "fixture_observer")
    guard = {"AttemptID": args["aid"], "ObservationID": args["observation"], "DecisionID": args["guard"],
             "Reason": "policy:allow", "TTLMillis": 600000}
    receipt = stand.process("guard", "fixture_guard", {**release, "Guard": guard})
    require(receipt["ID"] == args["guard"] and receipt["EnvelopeDigest"] == operation["ReleaseEnvelopeDigest"],
            "Guard receipt differs from the admitted release")
    query("SELECT pipeline_api.pin_dispatch_session(:'sid',:'pin')", "fixture_coordinator")
    query("SELECT pipeline_api.fund_dispatch_budget(:'episode',:'iid',:revision,:'sid',2,2,600000)", "fixture_coordinator")
    if before_reservation is not None:
        before_reservation(work, query)
    command = json.loads(query(RESERVE, "fixture_worker"))
    (output / "attempt/dispatch-command.json").write_text(json.dumps(command, indent=2) + "\n")
    require(command["AttemptID"] == args["aid"] and command["Key"]["Identity"] == {
        "OperationID": args["op"], "PlanID": args["pid"], "EffectID": args["eid"]} and
        command["GuardRef"] == args["guard"] and command["Session"]["ID"] == session and
        command["Session"]["EndpointDigest"] == target["endpoint_digest"] and command["Session"]["LeafSPKIDigest"] == target["server_spki"] and
        command["Session"]["CredentialDigest"] == args["pin"] and command["Context"]["Expected"] == release["Context"]["Expected"],
        "joined preparation differs from the enrolled attempt, target or Guard")
    reserved = json.loads(query(LEDGER, "postgres"))
    budgets = {"attempts": [1, 0], "network_contacts": [1, 0]}
    expected = dict(operation="active", closure=None, closed_by=None, attempt="reserved", version=1, dispatch="not_committed",
                    dispatched_at=None, observed_effect="not_checked", preparation=args["command"], gate_preparation=args["command"],
                    marker=None, gate_marker=None, uses=[], holds=0, budgets=budgets, terminations=0)
    require(reserved == expected, f"unexpected reservation ledger: {reserved}")
    record("dispatch_reserved", uid=origin["uid"], operation=args["op"], attempt=args["aid"], target_read=initial_read,
           guard=receipt, state=reserved)
    return work, args, reserved, command


def commit_marker(query, args, reserved, command, output):
    """Confirm the durable marker transaction, its replay and the unused executor snapshot."""
    marker = json.loads(query(COMMIT, "fixture_executor"))
    args["marker"] = marker["marker_id"]
    before = json.loads(query(LEDGER, "postgres"))
    require(before["dispatched_at"] is not None and before == {
        **reserved, "operation": "indeterminate", "attempt": "executing", "version": 2, "dispatch": "may_have_been_sent",
        "dispatched_at": before["dispatched_at"], "marker": args["marker"], "gate_marker": args["marker"],
        "uses": ["unused"], "holds": 1, "budgets": {"attempts": [0, 1], "network_contacts": [0, 1]}},
        f"marker and stores disagree: {before}")
    require(json.loads(query(COMMIT, "fixture_executor")) == marker, "marker replay differs")
    snap = json.loads(query(READ, "fixture_executor"))
    require(snap["useState"] == "unused" and snap["binding"]["command"] == command, "unexpected executor read before DELETE")
    (output / "attempt/marker.json").write_text(json.dumps(marker, indent=2) + "\n")
    record("dispatch_marked", state=before, executor_read=snap["useState"])
    return before, snap


def authorize_use(stand, args, marked, unused):
    """Commit one use as the enrolled SQL executor and verify its receipt from a new connection."""
    args["invocation"] = new_id()
    executor = "fixture_executor"
    def consume(statement, error=None):
        return stand.sql(statement, executor, error, args.items(), client_cert=True)

    grant = json.loads(consume(f"""SELECT json_build_object('receipt',{CONSUME},
        'login',session_user,'tls',s.version,'client_dn',s.client_dn)
        FROM pg_stat_ssl s WHERE s.pid=pg_backend_pid() AND s.ssl"""))
    require(grant["login"] == executor and grant["tls"] == "TLSv1.3" and
            grant["client_dn"].lstrip("/") == "CN=" + executor, "unexpected SQL executor connection")
    refused = consume("SELECT " + CONSUME, ("PGA01", "permission already consumed or refused"))
    events = json.loads(stand.sql(USE_EVENTS, variables=args.items()))
    require(len(events) == 2 and events[0]["ledger_version"] > 0, "incomplete committed use history")
    first_version = events[0]["ledger_version"]
    identity = {field: args[key] for field, key in (("store_uuid", "store"), ("cluster_id", "cluster"), ("marker_id", "marker"))}
    require(events == [
        {**identity, "ledger_version": first_version, "state": "unused", "invocation_id": None, "proof_ref": None},
        {**identity, "ledger_version": first_version + 1, "state": "use_authorized", "invocation_id": args["invocation"], "proof_ref": None}],
        "committed use history does not identify this invocation and marker")
    require(grant["receipt"] == dict(marker_id=args["marker"], state="use_authorized", use_ledger_version=first_version + 1,
                                     invocation_id=args["invocation"], proof_ref=None), "receipt differs from committed history")
    authorized = json.loads(stand.sql(LEDGER, variables=args.items()))
    snapshot = json.loads(stand.sql(READ, executor, variables=args.items()))
    require(authorized == {**marked, "uses": ["unused", "use_authorized"]} and
            snapshot == {**unused, "useState": "use_authorized", "invocationID": args["invocation"]},
            "grant changed another field in the store ledger or executor binding")
    record("dispatch_use_authorized", gate={"store_uuid": args["store"], "cluster_id": args["cluster"]},
           grant=grant, events=events, replay_refusal=refused, state=authorized,
           executor_read={"useState": snapshot["useState"], "invocationID": snapshot["invocationID"]})
    return authorized, snapshot, events


def check_dispatch(stand, origin, spec, output, target, stage, begin_delete):
    """Hold the actual CR terminating while the closure and the appropriate executor request overlap."""
    initial_read = deployment_read(output / "api/store-publication/capture", "active", target)
    lane = enroll_lane(stand, target)
    release = stand.release(spec, new_id(), "workload/release", 1, deployment=target["name"])
    work, args, before, command = reserve(stand, origin, spec, output, target, lane, release, initial_read)

    def query(sql, login, error=None):
        return stand.sql(sql, login, error, args.items())

    def ledger():
        return json.loads(query(LEDGER, "postgres"))

    def recheck(snapshot=None):
        marker = {"Gate": {"Store": command["Key"]["Store"], "Cluster": args["cluster"]}, "MarkerID": args["marker"]}
        if snapshot is None:
            return stand.process("recheck-use", "fixture_executor", {"Marker": marker},
                                 error=b"recheck: executor: primary gate transaction refused or unconfirmed")
        read = stand.process("recheck-use", "fixture_executor", {"Marker": marker})
        require(read == dict(useState=snapshot["useState"], invocationID=snapshot["invocationID"],
                             attempt=args["aid"], command=args["command"], guard=args["guard"]),
                "Go executor read differs from the SQL binding")
        return read

    marked = stage in ("marked", "authorized")
    if marked:
        before, control_response = commit_marker(query, args, before, command, output)
        if stage == "authorized":
            unused_read = recheck(control_response)
            before, control_response, events = authorize_use(stand, args, before, control_response)
            record("executor_store_recheck", before_grant=unused_read, after_grant=recheck(control_response))
        control_sql, control_role = READ, "fixture_executor"
    else:
        control_sql, control_role, control_response = RESERVE, "fixture_worker", command

    meta = begin_delete()
    observed = json.loads(query(control_sql, control_role))
    require(observed == control_response and ledger() == before, "DELETE changed the store before explicit closure")
    use_read = {}
    if stage == "authorized":
        require(json.loads(query(USE_EVENTS, "postgres")) == events, "deleting CR changed use history")
        use_read = {"executor_read": {k: observed[k] for k in ("useState", "invocationID")}, "go_recheck": recheck(observed)}
    record("dispatch_during_delete", uid=meta["uid"], generation=meta["generation"], deletion_timestamp=meta["deletionTimestamp"],
           target_read=deployment_read(output / "api/store-publication/capture", "deleting", target), state=before,
           control="read_executor_dispatch" if marked else "reserve_admitted_dispatch replay", **use_read)

    refusal = ("23514", "dispatch sent plan or Operation context rejected" if marked else "operation is not active deploy")
    waiting_statement = READ if marked else COMMIT
    blocking, waiting_refusal = close_with_executor_waiting(stand, args, waiting_statement, refusal)
    record("executor_waited_for_closure", blocked_statement="read_executor_dispatch" if marked else "commit_admitted_dispatch",
           lock=blocking, after_commit=waiting_refusal)
    closed = ledger()
    require(closed == {**before, "operation": "indeterminate" if marked else "cancelled",
                       "closure": "cancelled", "closed_by": "fixture_legacy"}, f"unexpected closure: {closed}")
    marker_refusal = query(COMMIT, "fixture_executor", refusal)
    read_or_replay = query(control_sql, control_role, refusal)
    args["version"] = str(closed["version"])
    classify = query("SELECT pipeline_api.cancel_admitted_attempt(:'aid',:version,1,'OperationCancelled')", "fixture_coordinator",
                     ("23514", "cancellation requires proposed or reserved Attempt" if marked else
                               "proposed cancellation requires qualified gate ledger mapping"))
    require(ledger() == closed and json.loads(query("SELECT pipeline_api.read_secureworkload_attempt(:'iid',1,:'aid')", "fixture_intake")) == work,
            "refusals changed persisted history")
    use_history = {}
    if stage == "authorized":
        final_events = json.loads(query(USE_EVENTS, "postgres"))
        require(final_events == events, "closure or refused read changed the grant")
        use_history = {"events": final_events, "go_recheck": recheck()}
    record("dispatch_after_closure", state=closed, marker_refusal=marker_refusal, control_refusal=read_or_replay,
           classification_refusal=classify, historical_lookup_preserved=True, **use_history)
    return work

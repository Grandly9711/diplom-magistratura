#!/usr/bin/env python3
"""Reconcile a saved authorized-stage run across PostgreSQL, the Go reader and Kubernetes audit."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import runpy
from uuid import UUID

retain = runpy.run_path(str(Path(__file__).with_name("check-workload-retain.py")))
require = retain["require"]


def verify(output):
    def read(path):
        return json.loads((output / path).read_bytes())

    rows = [json.loads(line) for line in (output / "store.jsonl").read_bytes().splitlines()]
    by_case = {row["case"]: row for row in rows}
    phases = ("dispatch_reserved", "dispatch_marked", "dispatch_use_authorized", "executor_store_recheck",
              "dispatch_during_delete", "executor_waited_for_closure", "dispatch_after_closure", "deployment_audit", "released_by_fixture")
    require(len(rows) == len(by_case) and [r["case"] for r in rows if r["case"] in phases] == list(phases),
            "missing, duplicated or out-of-order authorized-stage observation")
    times = [datetime.fromisoformat(by_case[p]["observed_at"]) for p in phases]
    require(all(t.utcoffset() is not None for t in times) and times == sorted(times), "SQL/API observation order differs")
    reserved, marked, used, go, deleting, waiting, closed, audit_record, released = [by_case[p] for p in phases]
    work = read("attempt/attempt.json")
    command = read("attempt/dispatch-command.json")
    marker = read("attempt/marker.json")["marker_id"]
    op = work["Operation"]
    identity = command["Key"]["Identity"]
    require(identity == dict(PlanID=op["PlanID"], OperationID=op["OperationID"], EffectID=work["EffectID"]) and
            reserved["operation"] == op["OperationID"] == released["operation"] and
            reserved["attempt"] == command["AttemptID"] == work["AttemptID"] and reserved["guard"]["ID"] == command["GuardRef"],
            "037 operation, attempt or Guard differs from the reserved command")
    grant = used["grant"]
    receipt = grant["receipt"]
    invocation = str(UUID(receipt["invocation_id"]))
    events = used["events"]
    require(len(events) == 2, "expected both committed use events")
    store = command["Key"]["Store"]["UUID"]
    require(work["StoreID"] == store and marker == marked["state"]["marker"] == marked["state"]["gate_marker"] and
            marked["state"]["preparation"] == command["CommandRef"] == marked["state"]["gate_preparation"] and
            reserved["state"]["uses"] == [] and marked["state"]["uses"] == ["unused"], "marker or preparation differs")
    first = events[0]["ledger_version"]
    lane = {**used["gate"], "marker_id": marker}
    require(used["gate"] == {"store_uuid": store, "cluster_id": str(UUID(events[0]["cluster_id"]))}, "Gate enrollment differs")
    require(first > 0 and events == [
        {**lane, "ledger_version": first, "state": "unused", "invocation_id": None, "proof_ref": None},
        {**lane, "ledger_version": first + 1, "state": "use_authorized", "invocation_id": invocation, "proof_ref": None}],
        "registered invocation or use ledger differs")
    require(grant["login"] == "fixture_executor" and grant["tls"] == "TLSv1.3" and
            grant["client_dn"].lstrip("/") == "CN=fixture_executor" and
            receipt == dict(marker_id=marker, state="use_authorized", invocation_id=invocation,
                            use_ledger_version=first + 1, proof_ref=None), "SQL identity or committed receipt differs")
    require(used["replay_refusal"] == {"sqlstate": "PGA01", "diagnostic": "permission already consumed or refused"},
            "duplicate grant was not specifically refused")
    binding = dict(attempt=work["AttemptID"], command=command["CommandRef"], guard=command["GuardRef"])
    view = dict(useState="use_authorized", invocationID=invocation)
    require(go["before_grant"] == {**binding, "useState": "unused", "invocationID": ""} and
            go["after_grant"] == deleting["go_recheck"] == {**binding, **view} and
            deleting["executor_read"] == used["executor_read"] == view, "Go and SQL reads differ on the issued invocation")
    state = used["state"]
    require(state == {**marked["state"], "uses": ["unused", "use_authorized"]} == deleting["state"] and
            state["operation"] == "indeterminate" and state["closure"] is None and state["closed_by"] is None and
            state["attempt"] == "executing" and state["dispatch"] == "may_have_been_sent" and
            state["observed_effect"] == "not_checked" and state["terminations"] == 0 and state["holds"] == 1 and
            state["budgets"] == {"attempts": [0, 1], "network_contacts": [0, 1]}, "ledger changed before explicit closure")
    refusal = {"sqlstate": "23514", "diagnostic": "dispatch sent plan or Operation context rejected"}
    lock = waiting["lock"]
    require(waiting["blocked_statement"] == "read_executor_dispatch" and lock["holder_pid"] != lock["waiter_pid"] and
            (lock["holder_role"], lock["waiter_role"], lock["wait_event_type"]) == ("fixture_legacy", "fixture_executor", "Lock") and
            waiting["after_commit"] == closed["control_refusal"] == closed["marker_refusal"] == refusal, "closure or waiting reader differs")
    require(closed["go_recheck"] == dict(exit=1, stdout_bytes=0, diagnostic="recheck: executor: primary gate transaction refused or unconfirmed") and
            closed["events"] == events and closed["state"] == {**state, "closure": "cancelled", "closed_by": "fixture_legacy"} and
            closed["classification_refusal"] == {"sqlstate": "23514", "diagnostic": "cancellation requires proposed or reserved Attempt"} and
            closed["historical_lookup_preserved"] is True, "post-closure read, history or outcome differs")

    capture = output / "api/store-publication/capture"
    audit = retain["deployment_audit"](capture)
    require(all(audit_record[k] == v for k, v in audit.items()), "recorded summary differs from raw Deployment audit")
    active, held, last, missing, replacement = [json.loads((capture / (name + ".json")).read_bytes()) for name in
        ("active", "deleting", "before-teardown", "after-absent", "after-replacement")]
    meta = held["metadata"]
    uid = op["Target"]["UID"]
    require(uid == reserved["uid"] == active["metadata"]["uid"] == deleting["uid"] == meta["uid"] == released["old_uid"] and
            not active["metadata"].get("deletionTimestamp") and meta["deletionTimestamp"] == deleting["deletion_timestamp"] and
            last == held and missing["code"] == 404 and replacement["metadata"]["uid"] == released["replacement_uid"] != uid and
            replacement["spec"] == held["spec"] == active["spec"], "CR lifecycle differs from the SQL observation")
    target = command["Context"]["Expected"]
    reads = audit["matched_gets"]
    require(all(r["target"] == target["namespace"] + "/" + target["deploymentName"] for r in reads) and
            datetime.fromisoformat(reads[0]["received_at"]) <= times[0] <= times[2] <=
            datetime.fromisoformat(reads[1]["received_at"]) <= times[4] <= times[6] <= datetime.fromisoformat(reads[2]["received_at"]),
            "target observation does not bracket grant, DELETE and closure")
    return dict(operation=op["OperationID"], attempt=work["AttemptID"], marker=marker, invocation=invocation,
                original_cr=uid, replacement_cr=released["replacement_uid"], sql_events=[e["state"] for e in events],
                after_delete=deleting["go_recheck"]["useState"], after_closure=closed["go_recheck"], replay=used["replay_refusal"],
                deployment_codes=[audit["scope_control"]] + [r["code"] for r in reads], deployment_mutations=audit["mutation_requests"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="directory produced by --stage authorized")
    try:
        print(json.dumps(verify(parser.parse_args().output), indent=2))
    except (OSError, KeyError, TypeError, ValueError, RuntimeError) as err:
        parser.exit(1, f"authorized-stage evidence rejected: {err}\n")

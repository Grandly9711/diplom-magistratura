#!/usr/bin/env python3
"""Extend the committed Witness-finalization conformance profile with recovery cases.

The operator supplies --output as in finalize.py. No existing runner, migration
or evidence is rewritten. This loader appends seven cases and two mutants in
memory; its exact bytes join the normal source snapshots. All original cases,
SQLSTATE checks, Docker isolation and cleanup remain enabled.
"""

import importlib.util
from pathlib import Path


HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("finalize_recovery_profile", HERE.with_name("finalize.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def rollback_trust(c, kind):
    """A pending trust change blocks finalization; rollback preserves the old valid proof."""
    a = m.prepared(c)
    p = m.proof(c, a)
    holder = c.connect("opstore_controller" if kind == "invalid" else "postgres" if kind == "epoch" else "opstore_security")
    holder_pid, waiter_pid = holder.value("SELECT pg_backend_pid();"), c.controller.value("SELECT pg_backend_pid();")
    holder.ok("BEGIN;")
    worker = None
    try:
        if kind == "key":
            holder.ok(f"SELECT pipeline_security.revoke_witness_key('{m.base.KEY}','revoked','test','test-operator');")
        elif kind == "bundle":
            holder.ok("SELECT pipeline_security.rotate_witness_trust_bundle('bundle-v2','test','test-operator');")
        elif kind == "epoch":
            # Privileged historical fixture, not a new runtime security API.
            epoch = holder.value("INSERT INTO pipeline_security.trust_epochs(previous_epoch,policy_digest,cause,actor_ref) "
                                 "SELECT current_epoch,'test-policy-v2','policy_change','test-operator' "
                                 "FROM pipeline_security.trust_state RETURNING trust_epoch;")
            holder.ok(f"UPDATE pipeline_security.trust_state SET current_epoch={epoch};")
        else:
            content = c.admin.value(f"SELECT signed_content_digest FROM pipeline_audit.verification_evidence WHERE verification_id='{p}';")
            holder.ok(f"SELECT pipeline_api.record_evidence_signature_check('{p}','ed25519/dsse-v1','canon-v1','{content}',"
                      f"'{m.base.KEY_MATERIAL}','invalid','test invalid','test-build','other-bundle');")
        worker, outcome = m.start_call(c.controller, m.call(a, p))
        m.barrier(c, worker, outcome, holder_pid, waiter_pid, "finalizer waits for rolled-back " + kind)
        holder.ok("ROLLBACK;")
        state, returned = m.completed(worker, outcome)
        if state != "00000":
            raise m.base.SetupFailure("finalizer rejected after trust rollback: " + str(outcome))
        m.base.require(returned == [f"applied|succeeded|4|{p}"], "trust rollback lost valid finalization")
    finally:
        holder.ok("ROLLBACK;")
        if worker:
            worker.join(timeout=5)
    m.stored(c, a, p)
    m.base.require(len(m.journal.rows(c, a)) == 5, "trust rollback produced wrong journal length")


def exact_replay(c, commits):
    """A concurrent identical command observes one durable completion or takes over an aborted one."""
    a = m.prepared(c)
    p = m.proof(c, a)
    waiter = c.connect("opstore_controller")
    holder_pid, waiter_pid = c.controller.value("SELECT pg_backend_pid();"), waiter.value("SELECT pg_backend_pid();")
    c.controller.ok("BEGIN;")
    worker = None
    try:
        m.result(c, a, p, f"applied|succeeded|4|{p}")
        worker, outcome = m.start_call(waiter, m.call(a, p))
        m.barrier(c, worker, outcome, holder_pid, waiter_pid, "exact replay waits for first finalizer")
        c.controller.ok("COMMIT;" if commits else "ROLLBACK;")
        state, returned = m.completed(worker, outcome)
        if state != "00000":
            raise m.base.SetupFailure("concurrent exact replay failed for another reason: " + str(outcome))
        expected = "replayed" if commits else "applied"
        m.base.require(returned == [f"{expected}|succeeded|4|{p}"], "exact replay did not return stored result")
    finally:
        c.controller.ok("ROLLBACK;")
        if worker:
            worker.join(timeout=5)
    m.stored(c, a, p)
    m.base.require(len(m.journal.rows(c, a)) == 5, "exact replay duplicated or lost transition")


def check_binding(c):
    """Another valid check must not become the pinned check for the selected proof."""
    neighbor = m.prepared(c)
    m.proof(c, neighbor)
    neighbor_before = m.snapshot(c, neighbor)
    a = m.prepared(c)
    p = m.proof(c, a)
    m.result(c, a, p, f"applied|succeeded|4|{p}")
    m.stored(c, a, p)
    m.base.require(m.snapshot(c, neighbor) == neighbor_before, "selected check changed another Attempt")


EXTRA_CASES = [
    *[("rollback_trust_" + kind, (lambda c, kind=kind: rollback_trust(c, kind)), None)
      for kind in ["key", "bundle", "epoch", "invalid"]],
    ("exact_replay_commit", lambda c: exact_replay(c, True), None),
    ("exact_replay_rollback", lambda c: exact_replay(c, False), None),
    ("check_binding", check_binding, None),
]
EXTRA_MUTANTS = [
    ("no_exact_replay", "exact_replay_commit", "exact replay did not return stored result",
     [("IF ROW(existing.verification_id, existing.from_state, existing.from_version)\n"
       "           IS NOT DISTINCT FROM ROW(p_verification_id, p_expected_state, p_expected_version) THEN", "IF FALSE THEN")]),
    ("foreign_signature_check", "check_binding", "selected proof not stored",
     [("WHERE c.verification_id = p_verification_id AND c.result = 'valid'",
       "WHERE c.verification_id <> p_verification_id AND c.result = 'valid'")]),
]
original_sources = m.sources


def sources():
    """Keep all committed inputs and add this loader as an executable run input."""
    return {**original_sources(), str(HERE.relative_to(m.base.ROOT)): m.base.digest(HERE)}


m.CASES = [*m.CASES, *EXTRA_CASES]
m.MUTANTS = [*m.MUTANTS, *EXTRA_MUTANTS]
m.sources = sources


if __name__ == "__main__":
    m.main()

#!/usr/bin/env python3
"""Claude read-only reproducers for 003_witness_finalize.sql (review 22.10).

Reuses the committed stand of conformance/operationstore/postgresql/finalize.py
without editing it. Each case prints the API outcome; "applied" where a refusal
is expected means the hypothesis is reproduced.
"""
import importlib.util
import json
from pathlib import Path
import sys
import time
import uuid

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
spec = importlib.util.spec_from_file_location("fin", ROOT / "conformance/operationstore/postgresql/finalize.py")
fin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fin)
base = fin.base


def outcome(c, a, p, state="verifying", version=3):
    st, rows = c.controller.call(fin.call(a, p, state, version))
    return st, rows, c.controller.error


def pre_dispatch_absence(c):
    """H1: absence observed while Attempt is still proposed (nothing could be sent)."""
    a = c.attempt()
    p = fin.proof(c, a, "currently_absent")
    c.walk(a, "reserved", "executing", "verifying")
    return outcome(c, a, p)


def pre_dispatch_match(c):
    """H1b: match observed before reserve/dispatch finalizes as effect_observed."""
    a = c.attempt()
    p = fin.proof(c, a, "matches")
    c.walk(a, "reserved", "executing", "verifying")
    return outcome(c, a, p)


def foreign_resource(c):
    """H2: evidence about another Deployment of the same cluster finalizes this Effect."""
    other = str(uuid.uuid4())
    c.admin.ok("INSERT INTO pipeline_core.resource_identities(resource_id, cluster_identity_id, api_resource, namespace, name) "
               f"VALUES ('{other}', '00000000-0000-0000-0000-000000000301', 'deployments', 'test-ns', 'other-app');")
    a = fin.prepared(c)
    saved = base.RESOURCE
    base.RESOURCE = other
    try:
        p = fin.proof(c, a, "matches")
    finally:
        base.RESOURCE = saved
    return outcome(c, a, p)


def foreign_digest(c):
    """H2b: evidence expected_digest differs from the Effect target_digest (fixture: target-v1 vs desired-v1)."""
    a = fin.prepared(c)
    p = fin.proof(c, a, "matches")
    effect = c.admin.value(f"SELECT target_digest FROM pipeline_core.effects WHERE effect_id='{a['effect']}';")
    evid = c.admin.value(f"SELECT expected_digest FROM pipeline_audit.verification_evidence WHERE verification_id='{p}';")
    st, rows, err = outcome(c, a, p)
    return st, rows + [f"effect.target_digest={effect} evidence.expected_digest={evid}"], err


def older_selected(c):
    """H3: an older success proof finalizes although a newer absence proof exists."""
    a = fin.prepared(c)
    old = fin.proof(c, a, "matches")
    fin.proof(c, a, "currently_absent")
    return outcome(c, a, old)


def stale_evidence(c):
    """H3b: evidence older than store evidence_max_age_ms still finalizes."""
    a = fin.prepared(c)
    p = fin.proof(c, a, "matches")
    c.admin.ok("UPDATE pipeline_core.store_metadata SET evidence_max_age_ms = 1;")
    time.sleep(0.2)
    return outcome(c, a, p)


def expired_key(c):
    """H4: Witness key validity window ended after the check; finalize still accepts."""
    a = fin.prepared(c)
    p = fin.proof(c, a, "matches")
    c.admin.ok(f"UPDATE pipeline_security.witness_keys SET not_after = clock_timestamp() - interval '1 second' "
               f"WHERE witness_key_id = '{base.KEY}';")
    return outcome(c, a, p)


def pre_dispatch_no_effect_retry(c):
    """H5 (001 R2): Witness no_effect_proven taken BEFORE dispatch closes a possibly-sent Attempt and opens same-Effect retry."""
    a = c.attempt()
    c.evidence(a, "no_effect_proven")
    c.walk(a, "reserved", "executing")
    st1, r1 = c.writer.call(c.terminal(a, "failed_no_effect", "absence_proven"))
    e1 = c.writer.error
    st2, r2 = c.writer.call(c.retry(a))
    return st1 + "/" + st2, r1 + r2 + [c.state(a)], e1 + " | " + c.writer.error


def foreign_resource_no_effect(c):
    """H6 (001 R2): no_effect_proven about another Deployment closes this Attempt."""
    other = str(uuid.uuid4())
    c.admin.ok("INSERT INTO pipeline_core.resource_identities(resource_id, cluster_identity_id, api_resource, namespace, name) "
               f"VALUES ('{other}', '00000000-0000-0000-0000-000000000301', 'deployments', 'test-ns', 'other-app');")
    a = c.attempt()
    c.walk(a, "reserved", "executing")
    saved = base.RESOURCE
    base.RESOURCE = other
    try:
        c.evidence(a, "no_effect_proven")
    finally:
        base.RESOURCE = saved
    st, r = c.writer.call(c.terminal(a, "failed_no_effect", "absence_proven"))
    return st, r + [c.state(a)], c.writer.error


CASES = [pre_dispatch_no_effect_retry, foreign_resource_no_effect, pre_dispatch_absence, pre_dispatch_match, foreign_resource, foreign_digest,
         older_selected, stale_evidence, expired_key]


def main():
    OUT.mkdir(parents=True, exist_ok=False)
    stand = fin.Stand(OUT)
    results = {}
    try:
        stand.up()
        stand.database("tpl_green", fin.MIGRATION.read_text())
        for fn in CASES:
            c = base.Case(stand, "tpl_green", fn.__name__)
            try:
                st, rows, err = fn(c)
                results[fn.__name__] = {"sqlstate": st, "rows": rows, "error": err}
            except Exception as exc:
                results[fn.__name__] = {"setup_error": f"{type(exc).__name__}: {exc}"}
            finally:
                (OUT / (fn.__name__ + ".json")).write_text(json.dumps(c.transcript, indent=1))
                c.dispose()
            print(fn.__name__, json.dumps(results[fn.__name__]), flush=True)
        results["postgres_version"] = stand.version
    finally:
        results["cleanup"] = stand.down()
        (OUT / "results.json").write_text(json.dumps(results, indent=1))
    print("cleanup", results["cleanup"])


if __name__ == "__main__":
    main()

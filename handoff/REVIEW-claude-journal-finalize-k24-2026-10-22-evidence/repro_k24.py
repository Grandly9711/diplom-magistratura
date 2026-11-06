#!/usr/bin/env python3
"""Claude read-only reproducer: gate row lock taken before identity check (K24 and 001 APIs).

A LOGIN without authority for cluster B calls a gate API for B inside BEGIN,
receives PGA03 and leaves the aborted transaction open. Oracle: B's gate row
stays locked, so B's own suspender and executor cannot proceed until the
attacker ends its transaction.
"""
import json
from pathlib import Path
import runpy
import sys
import time

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
K = runpy.run_path(str(ROOT / "conformance/dispatchgate/postgresql/check_suspender.py"), run_name="k24_fixture")
BASE = K["BASE"]


def lock_probe(c):
    """Return SQLSTATE of a NOWAIT row lock on B's gate (55P03 = held by someone)."""
    state, _ = c.admin.call(f"SELECT 1 FROM aprime_gate.gates WHERE store_uuid='{BASE['STORE']}' "
                            f"AND cluster_id='{c.cluster}' FOR UPDATE NOWAIT;")
    return state


def held_by_foreign(c, login, statement):
    attacker = c.connect(login)
    result = {"login": login}
    result["idle_timeout"] = attacker.ok("SHOW idle_in_transaction_session_timeout;")
    attacker.ok("SET idle_in_transaction_session_timeout = 0;")  # caller-settable, not a bound
    attacker.ok("BEGIN;")
    result["call_sqlstate"], _ = attacker.call(statement)
    result["probe_while_open"] = lock_probe(c)
    owner = c.connect("gate_suspender")          # legitimately enrolled for B
    started = time.monotonic()
    result["legit_suspend_sqlstate"], _ = owner.call(K["suspend"](c, request="legit-" + login))
    result["legit_suspend_seconds"] = round(time.monotonic() - started, 2)
    time.sleep(1)
    result["probe_after_1s"] = lock_probe(c)
    attacker.ok("ROLLBACK;")
    result["probe_after_rollback"] = lock_probe(c)
    result["legit_suspend_retry"], _ = owner.call(K["suspend"](c, request="legit-" + login))
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=False)
    stand = K["Stand"](OUT)
    results = []
    try:
        stand.up()
        stand.database("gate_k24_repro", (ROOT / "sql/dispatchgate/002_suspender.sql").read_text())
        for i, (login, kind) in enumerate([("gate_suspender_other", "suspend"), ("gate_suspender_unmapped", "suspend"),
                                           ("gate_platform_other", "close")]):
            c = K["Case"](stand, "gate_k24_repro", f"case{i}")
            # gate_suspender_other is enrolled only for a neighbor cluster.
            neighbor = BASE["uuid"].uuid5(BASE["uuid"].NAMESPACE_URL, f"neighbor{i}")
            c.seed(str(neighbor))
            c.admin.ok(f"INSERT INTO aprime_gate.suspender_clusters VALUES ('gate_suspender_other','{BASE['STORE']}','{neighbor}');")
            statement = K["suspend"](c, request="foreign") if kind == "suspend" else c.close_sql()
            try:
                r = held_by_foreign(c, login, statement)
            except Exception as exc:
                r = {"login": login, "setup_error": f"{type(exc).__name__}: {exc}"}
            finally:
                (OUT / f"case{i}.json").write_text(json.dumps(c.transcript, indent=1))
                c.dispose()
            results.append(r)
            print(json.dumps(r), flush=True)
    finally:
        print("cleanup", stand.down())
        (OUT / "results.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()

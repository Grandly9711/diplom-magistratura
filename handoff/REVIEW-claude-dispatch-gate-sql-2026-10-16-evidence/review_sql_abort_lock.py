"""Claude's check for the SQL gate review: does a commit_marker call that fails
authentication after taking the gate FOR UPDATE keep the gate locked while its
transaction stays open in the aborted state? Usage: as review_sql.py."""
import importlib.util, json, pathlib, sys
ROOT, OUT = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("gatecheck", ROOT / "conformance/dispatchgate/postgresql/check.py")
gc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gc)
OUT.mkdir(parents=True)
stand = gc.Stand(OUT)
res = {}
try:
    stand.up()
    stand.database("gate_review_abort", (gc.SQL / "001_gate.sql").read_text())
    c = gc.Case(stand, "gate_review_abort", "abort_lock")
    try:
        x, a = c.connect("gate_unmapped"), c.connect("gate_worker_a")
        x.ok("BEGIN;")
        state, lines = x.call(c.marker(worker="worker-a"))
        res["unmapped_call"] = state
        status = c.admin.value(f"SELECT to_jsonb(state) FROM pg_stat_activity WHERE pid={x.pid};")
        res["unmapped_backend_state"] = status
        res["locks_held_by_unmapped"] = c.admin.value(f"SELECT count(*) FROM pg_locks WHERE pid={x.pid} AND locktype IN ('transactionid','tuple');")
        a.ok("BEGIN;")
        a.start(c.marker())
        st, rows = a.finish(timeout=5)
        res["worker_marker_while_aborted_tx_open"] = st
        a.ok("COMMIT;")
        x.call("ROLLBACK;")
        res["markers_after"] = c.snapshot()["markers"]
    finally:
        c.dispose()
finally:
    res["cleanup"] = stand.down()
(OUT / "review.json").write_text(json.dumps(res, indent=2) + "\n")
print(json.dumps(res))

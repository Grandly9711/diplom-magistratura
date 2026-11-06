"""Claude's reproducer for the SQL gate review (SG-01), on its own disposable
container through the classes of Codex's runner (imported, not modified).
Usage: python3 -I -B review_sql.py REPO_ROOT NEW_OUTPUT_DIR"""
import importlib.util, json, pathlib, sys
ROOT, OUT = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("gatecheck", ROOT / "conformance/dispatchgate/postgresql/check.py")
gc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gc)
OUT.mkdir(parents=True)
FIX = """
BEGIN;
SET LOCAL ROLE aprime_gate_owner;
CREATE FUNCTION aprime_gate.require_commit_profile() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF current_setting('synchronous_commit') <> 'on' THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'unsupported commit profile';
    END IF;
    RETURN NULL;
END $$;
REVOKE ALL ON FUNCTION aprime_gate.require_commit_profile() FROM PUBLIC;
CREATE CONSTRAINT TRIGGER marker_commit_profile AFTER INSERT ON aprime_gate.markers
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION aprime_gate.require_commit_profile();
COMMIT;
"""
results = {}
stand = gc.Stand(OUT)
try:
    stand.up()
    results["postgres"] = stand.version.strip()
    source = (gc.SQL / "001_gate.sql").read_text()
    stand.database("gate_review_base", source)
    stand.database("gate_review_fix", source)
    stand.script("gate_review_fix", FIX)

    def post_call_off(db, label, immediate=False):
        c = gc.Case(stand, db, label)
        try:
            a = c.connect("gate_worker_a")
            a.ok("BEGIN;")
            if immediate:
                a.ok("SET CONSTRAINTS ALL IMMEDIATE;")
            receipt = a.value(c.marker())
            a.ok("SET LOCAL synchronous_commit = off;")
            shown = a.ok("SHOW synchronous_commit;")
            state, lines = a.call("COMMIT;")
            snap = c.snapshot()
            return {"receipt": receipt, "shown_before_commit": shown, "commit_sqlstate": state,
                    "commit_output": lines[-2:], "markers_after": snap["markers"], "uses_after": snap["uses"],
                    "transcript": c.transcript}
        finally:
            c.dispose()

    def call_time_off(db, label):
        c = gc.Case(stand, db, label)
        try:
            a = c.connect("gate_worker_a")
            a.ok("BEGIN;")
            a.ok("SET LOCAL synchronous_commit = off;")
            state, lines = a.call(c.marker())
            a.call("ROLLBACK;")
            return {"call_sqlstate": state, "markers_after": c.snapshot()["markers"]}
        finally:
            c.dispose()

    def normal(db, label):
        c = gc.Case(stand, db, label)
        try:
            a = c.connect("gate_worker_a")
            a.ok("BEGIN;")
            a.value(c.marker())
            state, _ = a.call("COMMIT;")
            return {"commit_sqlstate": state, "markers_after": c.snapshot()["markers"]}
        finally:
            c.dispose()

    results["base_call_time_off"] = call_time_off("gate_review_base", "call_time_off")
    results["base_post_call_off"] = post_call_off("gate_review_base", "post_call_off")
    results["fix_normal_commit"] = normal("gate_review_fix", "fix_normal")
    results["fix_post_call_off"] = post_call_off("gate_review_fix", "fix_post_call_off")
    results["fix_post_call_off_after_set_constraints_immediate"] = post_call_off("gate_review_fix", "fix_immediate", immediate=True)
finally:
    results["cleanup"] = stand.down()
(OUT / "review.json").write_text(json.dumps(results, indent=2) + "\n")
(OUT / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
for k, v in results.items():
    if isinstance(v, dict):
        print(k, {kk: vv for kk, vv in v.items() if kk not in ("transcript", "receipt")})
    else:
        print(k, v)

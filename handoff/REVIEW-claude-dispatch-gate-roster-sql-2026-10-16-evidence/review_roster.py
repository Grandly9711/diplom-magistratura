"""Claude's checks for the K22/K23 SQL gate review (read-only for Codex files).

Imports Codex's runner classes, starts its own disposable container and runs:
  P1 role separation: can a drainer-only principal exist; what else it can call;
  P2 post-call synchronous_commit=off on the new platform APIs;
  P3 lock wait of suspend_untrusted behind an open consume;
  P4 second incident on an already suspended gate;
  P5 consume/commit_marker against a fixture-reopened gate with needs_recheck;
  M  extra SQL variants run against ALL of Codex's baseline scenarios
     (a variant that passes every scenario is a coverage gap, not a defect).
Usage: python3 -I -B review_roster.py <repo> <new output dir>
"""
import importlib.util, json, pathlib, sys, time
ROOT, OUT = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("gatecheck", ROOT / "conformance/dispatchgate/postgresql/check.py")
gc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gc)
OUT.mkdir(parents=True)
SOURCE = (gc.SQL / "001_gate.sql").read_text()
res = {"sources_before": gc.sources()}


def in_function(source, function, needle, replacement):
    start = source.index("CREATE FUNCTION " + function + "(")
    end = source.index("END $$;", start)
    body = source[start:end]
    if body.count(needle) != 1:
        raise gc.SetupFailure("ambiguous anchor in " + function)
    return source[:start] + body.replace(needle, replacement) + source[end:]


VARIANTS = {
    "no_cluster_commit_profile": SOURCE.replace(
        "CREATE CONSTRAINT TRIGGER cluster_commit_profile AFTER INSERT ON aprime_gate.cluster_events\n"
        "    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION aprime_gate.require_commit_profile();\n", ""),
}
for fn in ["change_roster", "announce_generation", "suspend_untrusted", "refuse_unused_dispatch"]:
    VARIANTS[fn + "_no_cluster_scope"] = in_function(
        SOURCE, "aprime_gate_api." + fn, "PERFORM aprime_gate.require_platform(p_store,p_cluster);", "PERFORM 1;")
for name, text in VARIANTS.items():
    if text == SOURCE:
        raise gc.SetupFailure("variant not built: " + name)


def probe(name, fn):
    c = gc.Case(stand, "gate_review", name)
    out = {}
    try:
        fn(c, out)
        out["completed"] = True
    except gc.OracleFailure as exc:
        out["unexpected"] = str(exc)
    finally:
        c.dispose()
        (OUT / ("probe-" + name + ".sessions.json")).write_text(json.dumps(c.transcript, indent=2) + "\n")
    res[name] = out


def p1_roles(c, out):
    # The only principal purposes are executor/platform; a narrower drainer is rejected by CHECK.
    st, rows = c.admin.call("INSERT INTO aprime_gate.principals VALUES ('gate_drainer','drainer',NULL);")
    out["insert_purpose_drainer"] = st
    c.admin.ok("INSERT INTO aprime_gate.principals VALUES ('gate_drainer','platform',NULL);")
    c.admin.ok(f"INSERT INTO aprime_gate.platform_clusters VALUES ('gate_drainer','{gc.STORE}','{c.cluster}');")
    worker, drainer = c.connect("gate_worker_a"), c.connect("gate_drainer")
    marker = worker.value(c.marker())
    out["drainer_close"] = drainer.call(c.close_sql())[0]
    out["drainer_refuse_after_close"] = drainer.call(gc.refusal_sql(c, marker))[0]
    out["drainer_change_roster"] = drainer.call(gc.roster_sql(c))[0]
    out["drainer_announce_generation"] = drainer.call(gc.generation_sql(c))[0]
    out["drainer_suspend_untrusted"] = drainer.call(gc.gate_call(c, "suspend_untrusted", "incident-d", json.dumps({"mismatch": "uid"})))[0]
    out["actors"] = c.admin.value(f"SELECT jsonb_agg(jsonb_build_object('kind',kind,'actor',actor) ORDER BY request_id) FROM aprime_gate.cluster_events WHERE {c.where()};")


def p2_profile(c, out):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    calls = [("change_roster", gc.roster_sql(c)),
             ("suspend_untrusted", gc.gate_call(c, "suspend_untrusted", "incident-p", json.dumps({"mismatch": "tls"}))),
             ("announce_generation", gc.generation_sql(c))]
    for name, sql in calls:
        before = c.snapshot(), gc.use_records(c)
        platform.ok("BEGIN;")
        platform.value(sql)
        platform.ok("SET LOCAL synchronous_commit=off;")
        st, rows = platform.call("COMMIT;")
        out[name] = {"commit": st, "unchanged": (c.snapshot(), gc.use_records(c)) == before}
    platform.value(c.close_sql())
    before = c.snapshot(), gc.use_records(c)
    platform.ok("BEGIN;")
    platform.value(gc.refusal_sql(c, marker))
    platform.ok("SET LOCAL synchronous_commit=off;")
    st, rows = platform.call("COMMIT;")
    out["refuse_unused_dispatch"] = {"commit": st, "unchanged": (c.snapshot(), gc.use_records(c)) == before}


def p3_suspend_wait(c, out):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    out["platform_lock_timeout"] = platform.ok("SHOW lock_timeout;")[0]
    worker.ok("BEGIN;")
    worker.value(gc.consume_sql(c, marker))
    sql = gc.gate_call(c, "suspend_untrusted", "incident-w", json.dumps({"mismatch": "uid"}))
    t0 = time.monotonic()
    platform.start(sql)
    c.blocked(platform, worker)
    st, rows = platform.finish()
    out["suspend_while_consume_open"] = {"sqlstate": st, "seconds": round(time.monotonic() - t0, 2), "output": rows}
    g = c.snapshot()["gate"]
    out["after_timeout_gate"] = {"stage": g["stage"], "incident_ref": g["incident_ref"]}
    worker.ok("COMMIT;")
    out["retry"] = platform.call(sql)[0]
    records = gc.use_records(c)
    out["consumed_state_after_retry"] = gc.latest_state(records, marker)
    out["gate_after_retry"] = c.snapshot()["gate"]["stage"]


def p4_second_incident(c, out):
    platform = c.connect("gate_platform")
    r1 = platform.value(gc.gate_call(c, "suspend_untrusted", "incident-1", json.dumps({"mismatch": "uid"})))
    v1 = c.snapshot()["gate"]["gate_version"]
    r2 = platform.value(gc.gate_call(c, "suspend_untrusted", "incident-2", json.dumps({"mismatch": "tls"})))
    g = c.snapshot()["gate"]
    out.update({"receipt_1": r1, "receipt_2": r2, "gate_incident_ref": g["incident_ref"],
                "gate_version_after_1": v1, "gate_version_after_2": g["gate_version"],
                "events": c.admin.value(f"SELECT jsonb_agg(request_id ORDER BY request_id) FROM aprime_gate.cluster_events WHERE {c.where()};")})


def p5_recheck(c, out):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    platform.value(gc.generation_sql(c))
    # Privileged fixture re-open WITHOUT clearing needs_recheck (no API exists for either).
    c.admin.ok(f"UPDATE aprime_gate.gates SET stage='open',qualification_ref='fixture-requalified' WHERE {c.where()};")
    c.admin.ok(f"UPDATE aprime_gate.prepared_attempts SET cluster_generation=2,gate_version=2 WHERE {c.where()} AND attempt_id='attempt-2';")
    g = c.snapshot()["gate"]
    st, rows = worker.call(c.marker(2, version=g["gate_version"]))
    out["marker_on_needs_recheck_scope"] = st
    if st == "00000":
        fresh = json.loads(rows[0])
        st2, rows2 = worker.call(gc.consume_sql(c, fresh, "inv-recheck"))
        out["consume_on_needs_recheck_scope"] = {"sqlstate": st2, "output": rows2}


stand = gc.Stand(OUT)
try:
    stand.up()
    stand.script("postgres", "CREATE ROLE gate_drainer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;\n"
                 "GRANT aprime_gate_platform TO gate_drainer;\nALTER ROLE gate_drainer SET lock_timeout='2s';\n")
    stand.database("gate_review", SOURCE)
    for name, fn in [("p1_roles", p1_roles), ("p2_profile", p2_profile), ("p3_suspend_wait", p3_suspend_wait),
                     ("p4_second_incident", p4_second_incident), ("p5_recheck", p5_recheck)]:
        probe(name, fn)
    res["variants"] = {}
    for index, (name, text) in enumerate(VARIANTS.items()):
        database = "gate_variant_" + str(index)
        stand.database(database, text)
        (OUT / ("variant-" + name + ".sql")).write_text(text)
        passed, failed = [], {}
        for case_name, fn in gc.CASES:
            r = gc.run_case(stand, database, case_name, fn, OUT / ("variant-" + name) / case_name)
            if r["accepted"]:
                passed.append(case_name)
            else:
                failed[case_name] = r.get("oracle_failure")
        res["variants"][name] = {"baseline_scenarios_passed": len(passed), "of": len(gc.CASES), "failed": failed}
        print(name, len(passed), "/", len(gc.CASES), flush=True)
except Exception as exc:
    res["failure"] = f"{type(exc).__name__}: {exc}"
finally:
    res["cleanup"] = stand.down()
    res["sources_after"] = gc.sources()
    res["sources_unchanged"] = res["sources_before"] == res["sources_after"]
    (OUT / "review.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k not in ("sources_before", "sources_after")}, indent=1))

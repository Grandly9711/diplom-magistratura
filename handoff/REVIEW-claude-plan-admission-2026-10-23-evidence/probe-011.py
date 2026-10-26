#!/usr/bin/env python3
"""Claude acceptance probe of Codex 011 authority hygiene on owned disposable PostgreSQL.

Usage: python3 -I -B probe-011.py <tree with 001-011> <new output directory>
Installs base + 001-010 through Codex's operation_outcome bootstrap without
legacy grant fixtures, then 011 into the template. Each case clone gets the
platform bootstrap REVOKE TEMPORARY, because database ACLs are not copied from
a template. Never edits the tree.

Oracles (exit 1 if violated): every function in pipeline_* schemas, whatever its
owner, has pg_catalog first and pg_temp last; the reviewer's SECURITY DEFINER
query finds nothing; no runtime LOGIN has TEMP in a case clone; a bootstrap
worker recreated under its name, or renamed, is refused; a full vertical with
TEMP restored and 212 relation names shadowed is unchanged. `requalified` is an
observation.
"""
import importlib.util
import json
from pathlib import Path
import sys
import time
import uuid

root, out = (Path(value).resolve() for value in sys.argv[1:])
spec = importlib.util.spec_from_file_location("hygiene_review",
                                              root / "conformance/operationstore/postgresql/authority_hygiene.py")
hy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hy)
oo, scope, ad, base, sql = hy.outcome, hy.scope, hy.ad, hy.base, hy.sql
assert base.ROOT == root, "fixture ROOT differs from the requested root"
ad.Flow, ad.witness_proof = scope.ScopedFlow, scope.witness_proof
report = {"accepted": False, "chain": "base + 001-011, operation_outcome bootstrap without legacy grants"}
ORACLES = []


def call(session, statement):
    state, rows = session.call(statement)
    return {"sqlstate": state, "error": session.error, "rows": rows}


def expect(name, result, state, fragment=""):
    ORACLES.append({"name": name, "expected": [state, fragment], "actual": [result["sqlstate"], result["error"]],
                    "held": result["sqlstate"] == state and fragment in result["error"]})
    return result


def expect_value(name, actual, expected):
    ORACLES.append({"name": name, "expected": expected, "actual": actual, "held": actual == expected})
    return actual


def bootstrap(c):
    c.admin.ok(f'REVOKE TEMPORARY ON DATABASE "{c.database}" FROM PUBLIC;')


def catalog(c):
    rows = c.admin.ok("""SELECT p.oid::regprocedure||E'\\t'||pg_get_userbyid(p.proowner)||E'\\t'||p.prosecdef||E'\\t'||
  coalesce((SELECT substr(x,13) FROM unnest(p.proconfig) x WHERE x LIKE 'search_path=%'),'')
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname LIKE 'pipeline\\_%' ORDER BY 1;""")
    owners, unsafe = {}, []
    for row in rows:
        name, owner, definer, path = row.split("\t")
        owners[owner] = owners.get(owner, 0) + 1
        parts = [p.strip() for p in path.split(",")] if path else []
        if not parts or parts[0] != "pg_catalog" or parts[-1] != "pg_temp":
            unsafe.append(f"{name} owner={owner} definer={definer} path={path or '-'}")
    expect_value("every pipeline_* function: pg_catalog first, pg_temp last", unsafe, [])
    reviewer = c.admin.ok("""SELECT p.oid::regprocedure FROM pg_proc p
  WHERE p.prosecdef AND NOT EXISTS (
    SELECT 1 FROM unnest(p.proconfig) c WHERE c ~ '^search_path=.*\\mpg_temp$');""")
    expect_value("reviewer query: no SECURITY DEFINER without pg_temp", reviewer, [])
    bootstrap(c)
    temp = c.admin.ok("""SELECT rolname FROM pg_roles WHERE rolcanlogin AND NOT rolsuper
  AND has_database_privilege(oid, current_database(), 'TEMPORARY') ORDER BY 1;""")
    expect_value("no runtime LOGIN has TEMP in the case clone", temp, [])
    return {"functions": len(rows), "owners": owners, "unsafe": unsafe, "reviewer_query": reviewer, "login_temp": temp}


class ShadowCase:
    """Stronger attacker: TEMP restored per runtime LOGIN, then 212 names shadowed."""
    def __init__(self, case):
        self.case = case

    def __getattr__(self, name):
        return getattr(self.case, name)

    def connect(self, login):
        self.case.admin.ok(f'GRANT TEMPORARY ON DATABASE "{self.case.database}" TO {login};')
        session = self.case.connect(login)
        base.require(session.call(hy.SHADOW)[0] == "00000", "shadow tables not created for " + login)
        return session


def shadow_vertical(c):
    bootstrap(c)
    for login, session in [("opstore_controller", c.controller), ("opstore_witness", c.witness)]:
        c.admin.ok(f'GRANT TEMPORARY ON DATABASE "{c.database}" TO {login};')
        session.ok(hy.SHADOW)
    s = ShadowCase(c)
    f = ad.Flow(s)
    shadows = f.worker.value("SELECT count(*) FROM pg_catalog.pg_class WHERE relnamespace=pg_my_temp_schema();")
    f.step("reserved", 0)
    f.step("executing", 1)
    f.step("verifying", 2)
    oo.classify(f)
    expect_value("shadowed vertical: classified outcome", oo.status(f), "succeeded|true|Succeeded")
    g = ad.Flow(s, suffix="b")
    g.step("reserved", 0)
    expect("shadowed cancel", call(g.intake, sql("cancel_admitted_operation", g.pid)), "00000")
    return {"shadow_tables": shadows, "cancelled": oo.status(g)}


def recreated_role(c):
    """Claude's 468560e trace on a bootstrap LOGIN. Runs last: roles are cluster-wide."""
    bootstrap(c)
    f = ad.Flow(c, suffix="b", effect=False)
    old = c.admin.value("SELECT oid FROM pg_roles WHERE rolname='admit_worker_b';")
    sid = str(uuid.uuid4())
    c.connect("admit_worker_b").value(sql("admit_session", f.iid, 1, sid, str(uuid.uuid4()), 600000, "before", "label"))
    c.admin.ok("ALTER ROLE admit_worker_b RENAME TO admit_worker_b_old;")
    result = {"renamed_old_role": expect("renamed role is refused", call(
        c.connect("admit_worker_b_old"), sql("create_admitted_effect", f.pid, 0)), "42501", "admission principal")}
    c.admin.ok("CREATE ROLE admit_worker_b LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;"
               "GRANT pipeline_writer TO admit_worker_b;")
    new = c.admin.value("SELECT oid FROM pg_roles WHERE rolname='admit_worker_b';")
    recreated = c.connect("admit_worker_b")
    result["new_role_effect"] = expect("recreated role cannot create Effect", call(
        recreated, sql("create_admitted_effect", f.pid, 0)), "42501", "admission principal")
    result["new_role_session"] = expect("recreated role cannot mint a session", call(
        recreated, sql("admit_session", f.iid, 1, str(uuid.uuid4()), str(uuid.uuid4()), 600000, "after", "label")),
        "42501", "admission principal")
    # Observation: an explicit operator requalification moves the name-owned history too.
    c.admin.ok(f"UPDATE pipeline_admission.principals SET role_oid={new} WHERE login='admit_worker_b';")
    result["requalified"] = {"effect": call(recreated, sql("create_admitted_effect", f.pid, 0))["sqlstate"],
                             "old_session_owner": c.admin.value(
                                 f"SELECT login FROM pipeline_admission.sessions WHERE session_id='{sid}';")}
    result.update(old_oid=old, new_oid=new)
    return result


MEASUREMENTS = {"catalog": catalog, "shadow_vertical": shadow_vertical, "recreated_role": recreated_role}


def main():
    out.mkdir(parents=True, exist_ok=False)
    stand = oo.finalize.Stand(out)
    wall, mono = time.time(), time.monotonic()
    report["sources_before"] = hy.sources()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        oo.install(stand, "tpl_review", oo.MIGRATION.read_text())
        stand.script("tpl_review", hy.MIGRATION.read_text())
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
        report["sources_after"] = hy.sources()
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

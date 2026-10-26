#!/usr/bin/env python3
"""Claude check of two external SQL findings on owned disposable PostgreSQL.

Usage: python3 -I -B probe.py <tree with 001-010> <new output directory>
Installs base + 001-010 through Codex's operation_outcome bootstrap and never
edits the tree. Measurements, not oracles:
- search_path: SECURITY DEFINER inventory, TEMP privilege of runtime LOGINs,
  unqualified relation names in owner function bodies, and a full admitted
  vertical where every runtime session first shadows all pg_catalog relations
  with temporary tables;
- principals: a new role created under a registered LOGIN name.
The role rename runs last because roles are cluster-wide.
"""
import importlib.util
import json
from pathlib import Path
import re
import sys
import time
import uuid

root, out = (Path(value).resolve() for value in sys.argv[1:])
spec = importlib.util.spec_from_file_location("outcome_check",
                                              root / "conformance/operationstore/postgresql/operation_outcome.py")
oo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oo)
scope, ad, base, finalize, sql = oo.scope, oo.ad, oo.base, oo.finalize, oo.sql
assert base.ROOT == root, "fixture ROOT differs from the requested root"
ad.Flow, ad.witness_proof = scope.ScopedFlow, scope.witness_proof
report = {"chain": "base + 001-010 + operation_outcome bootstrap"}

OWNED = """n.nspname IN ('pipeline_core','pipeline_audit','pipeline_security','pipeline_api','pipeline_admission')"""
SHADOW = """DO $$ DECLARE r RECORD; BEGIN
  FOR r IN SELECT DISTINCT c.relname FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
    WHERE (n.nspname='pg_catalog' OR n.nspname LIKE 'pipeline\\_%') AND c.relkind IN ('r','v','m','p','f') LOOP
    EXECUTE pg_catalog.format('CREATE TEMP TABLE %I(shadow_marker int)', r.relname);
  END LOOP; END $$;"""


def call(session, statement):
    state, rows = session.call(statement)
    return {"sqlstate": state, "error": session.error, "rows": rows}


def inventory(c):
    definers = c.admin.ok(f"""SELECT p.oid::regprocedure||' '||coalesce(array_to_string(p.proconfig,','),'-')
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE p.prosecdef ORDER BY 1;""")
    # The reviewer's proposed CI query, verbatim.
    unsafe = c.admin.ok("""SELECT p.oid::regprocedure FROM pg_proc p
  WHERE p.prosecdef AND NOT EXISTS (
    SELECT 1 FROM unnest(p.proconfig) c WHERE c ~ '^search_path=.*\\mpg_temp$');""")
    # Helpers without SECURITY DEFINER still run with owner rights when a definer API calls them.
    owner_helpers = c.admin.ok(f"""SELECT count(*) FILTER (WHERE NOT p.prosecdef)||'|'||count(*) FILTER (WHERE NOT p.prosecdef AND NOT
  EXISTS (SELECT 1 FROM unnest(p.proconfig) x WHERE x ~ '^search_path=.*\\mpg_temp'))
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE {OWNED};""")
    temp = c.admin.ok("""SELECT r.rolname||':'||has_database_privilege(r.oid, current_database(), 'TEMP')
  FROM pg_roles r WHERE r.rolcanlogin AND NOT r.rolsuper ORDER BY 1;""")
    public_temp = c.admin.value("""SELECT coalesce((SELECT bool_or(a.grantee=0 AND a.privilege_type='TEMPORARY')
  FROM pg_database d CROSS JOIN LATERAL aclexplode(coalesce(d.datacl, acldefault('d', d.datdba))) a
  WHERE d.datname=current_database()), false);""")
    return {"security_definer": definers, "reviewer_query_unsafe": unsafe, "owner_helpers_total|no_pg_temp": owner_helpers,
            "login_temp_privilege": temp, "public_has_temporary": public_temp}


def unqualified(c):
    """Relation-like names after FROM/JOIN/UPDATE/INTO/DELETE FROM without a schema, in owned plpgsql bodies."""
    rows = c.admin.ok(f"""SELECT p.oid::regprocedure||E'\\t'||p.prosecdef||E'\\t'||replace(replace(p.prosrc,E'\\n',' '),E'\\t',' ')
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace JOIN pg_language l ON l.oid=p.prolang
  WHERE {OWNED} AND l.lanname IN ('plpgsql','sql');""")
    pattern = re.compile(r"(?<!DISTINCT )\b(?:FROM|JOIN|UPDATE|INSERT\s+INTO|DELETE\s+FROM)\s+([A-Za-z_][A-Za-z0-9_]*)\b(?!\s*[.(])",
                         re.IGNORECASE)
    words = {"only", "lateral", "unnest", "select", "row", "jsonb_each_text", "generate_series"}
    found = {}
    for row in rows:
        name, definer, body = row.split("\t", 2)
        hits = sorted({m.group(1) for m in pattern.finditer(body) if m.group(1).lower() not in words})
        if hits:
            found[name] = {"security_definer": definer, "names": hits}
    return {"functions_scanned": len(rows), "candidates": found}


class ShadowCase:
    """Every runtime LOGIN session shadows all pg_catalog relations before its first API call."""
    def __init__(self, case):
        self.case = case

    def __getattr__(self, name):
        return getattr(self.case, name)

    def connect(self, login):
        session = self.case.connect(login)
        base.require(session.call(SHADOW)[0] == "00000", "shadow tables not created for " + login)
        return session


def shadow_vertical(c):
    """Full admitted path with shadowed catalogs: intake, plan, seal, Effect, Guard, marker, finalize, cancel."""
    s = ShadowCase(c)
    c.controller.ok(SHADOW)
    c.witness.ok(SHADOW)
    f = ad.Flow(s)
    result = {"shadowed_in_worker": f.worker.value("SELECT count(*) FROM pg_temp.pg_roles;") == "0"
              and f.worker.value("SELECT count(*) FROM pg_temp.effect_attempts;") == "0",
              "shadow_tables": f.worker.value("SELECT count(*) FROM pg_catalog.pg_class WHERE relnamespace=pg_my_temp_schema();")}
    f.step("reserved", 0)
    f.step("executing", 1)
    f.step("verifying", 2)
    oo.classify(f)
    result["operation"] = c.admin.value(f"SELECT state FROM pipeline_core.operations WHERE operation_id='{f.op}';")
    g = ad.Flow(s, suffix="b")
    g.step("reserved", 0)
    result["cancel"] = call(g.intake, sql("cancel_admitted_operation", g.pid))["sqlstate"]
    result["cancelled"] = c.admin.value(f"SELECT state FROM pipeline_core.operations WHERE operation_id='{g.op}';")
    return result


def recreated_role(c):
    """A new role under a registered LOGIN name. Runs last: roles are cluster-wide."""
    f = ad.Flow(c, suffix="b", effect=False)
    old = c.admin.value("SELECT oid FROM pg_roles WHERE rolname='admit_worker_b';")
    c.admin.ok("ALTER ROLE admit_worker_b RENAME TO admit_worker_b_old;")
    renamed = call(c.connect("admit_worker_b_old"), sql("create_admitted_effect", f.pid, 0))
    c.admin.ok("CREATE ROLE admit_worker_b LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;")
    new = c.admin.value("SELECT oid FROM pg_roles WHERE rolname='admit_worker_b';")
    no_group = call(c.connect("admit_worker_b"), sql("create_admitted_effect", f.pid, 0))
    c.admin.ok("GRANT pipeline_writer TO admit_worker_b;")
    with_group = call(c.connect("admit_worker_b"), sql("create_admitted_effect", f.pid, 0))
    return {"old_oid": old, "new_oid": new, "renamed_old_role": renamed, "new_role_without_group": no_group,
            "new_role_with_pipeline_writer": with_group}


def main():
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    wall, mono = time.time(), time.monotonic()
    report["sources_before"] = oo.sources()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        oo.install(stand, "tpl_check", oo.MIGRATION.read_text())
        for name, fn in {"inventory": inventory, "unqualified": unqualified, "shadow_vertical": shadow_vertical,
                         "recreated_role": recreated_role}.items():
            c = base.Case(stand, "tpl_check", name)
            try:
                report[name] = fn(c)
            except Exception as error:
                report[name] = {"error": type(error).__name__ + ": " + str(error)}
            finally:
                (out / (name + ".sessions.json")).write_text(json.dumps(c.transcript, indent=2) + "\n")
                c.dispose()
            print(name + ": measured", flush=True)
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = oo.sources()
        report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
        report["seconds"] = time.monotonic() - mono
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
    print(json.dumps({k: report.get(k) for k in ["error", "cleanup", "sources_unchanged"]}))
    return 0 if report.get("cleanup") and "error" not in report else 1


if __name__ == "__main__":
    raise SystemExit(main())

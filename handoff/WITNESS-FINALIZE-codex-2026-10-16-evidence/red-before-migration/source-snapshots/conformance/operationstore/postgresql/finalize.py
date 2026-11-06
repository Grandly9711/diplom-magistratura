#!/usr/bin/env python3
"""Check selected Witness proof finalization on an owned disposable PostgreSQL.

The operator supplies a fresh evidence directory, never a target endpoint.
Reuse the committed journal stand and historical fixtures. RED demonstrates
direct writer bypass on 002; new API cases require 003. Only named semantic
outcomes kill mutants; setup, timeout and wrong SQLSTATE never do.
"""

import argparse
import datetime
import difflib
import importlib.util
import json
from pathlib import Path
import subprocess
import threading
import time
import uuid


HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("journal_conformance", HERE.with_name("journal.py"))
journal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(journal)
base = journal.base
MIGRATION = base.ROOT / "sql/operationstore/003_witness_finalize.sql"
base.LOGINS["opstore_security"] = "pipeline_incident_responder"


class Stand(journal.Stand):
    """Install 001/002 and optional 003 before data, preserving existing inputs."""

    def database(self, name, migration, fixtures=True):
        super().database(name, journal.MIGRATION.read_text() + ("\n" + migration if migration else ""), fixtures)
        # Expose the schema in this fixture so an API privilege test cannot be
        # masked by a schema-USAGE denial. No function privilege is added.
        self.script(name, "GRANT USAGE ON SCHEMA pipeline_api TO opstore_writer;\n")


def proof(c, a, verdict="matches", check="valid"):
    """Return the exact immutable verification UUID submitted by the Witness LOGIN."""
    ch = c.evidence(a, verdict, check)
    return c.admin.value("SELECT verification_id FROM pipeline_audit.verification_evidence "
                         f"WHERE observation_request_id='{ch['request']}';")


def prepared(c):
    """An actual writer walks a new Attempt to verifying with a fresh allow fixture."""
    a = c.attempt()
    c.walk(a, "reserved", "executing", "verifying")
    return a


def call(a, verification, state="verifying", version=3):
    return ("SELECT * FROM pipeline_api.finalize_witness_attempt(" +
            ",".join(base.literal(value) for value in [a["attempt"], state, version, verification]) + ");")


def direct(c, verdict):
    """Even a valid Witness proof does not authorize the writer's raw terminal UPDATE."""
    a = prepared(c)
    proof(c, a, verdict)
    state, observed = (("succeeded", "effect_observed") if verdict == "matches" else
                       ("reconciled_absent", "currently_absent"))
    c.writer.expect(c.terminal(a, state, observed), "23514", "Witness finalization API required",
                    "direct " + state + " bypass accepted")


CASES = [
    ("direct_success", lambda c: direct(c, "matches"), "direct succeeded bypass accepted"),
    ("direct_absence", lambda c: direct(c, "currently_absent"), "direct reconciled_absent bypass accepted"),
]
MUTANTS = []


def sources():
    result = journal.sources()
    result[str(HERE.relative_to(base.ROOT))] = base.digest(HERE)
    if MIGRATION.exists():
        result[str(MIGRATION.relative_to(base.ROOT))] = base.digest(MIGRATION)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--red-only", action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = Stand(out)
    wall, mono = time.time(), time.monotonic()
    result = {"accepted": False, "red_only": args.red_only,
              "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "image": base.IMAGE, "container": stand.name, "sources_before": sources(),
              "red": [], "mutants": [], "green": [], "regression": []}
    for path in result["sources_before"]:
        target = out / "source-snapshots" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((base.ROOT / path).read_bytes())
    try:
        stand.up()
        result["postgres_version"] = stand.version
        result["image_repo_digests"] = stand.image["RepoDigests"]
        stand.database("tpl_base", None)
        for name, fn, diagnostic in CASES:
            if diagnostic is None:
                continue
            record = base.run_case(stand, "tpl_base", name, fn, out / "red" / name)
            record["red"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
            result["red"].append(record)
            print(name + ": " + ("RED (defect shown)" if record["red"] else "NOT RED"), flush=True)
            if not record["red"]:
                raise base.OracleFailure("002 did not show direct bypass: " + name)
        if not args.red_only:
            raise NotImplementedError("API/mutants follow the recorded RED")
        result["accepted"] = True
    except Exception as exc:
        result["failure_type"], result["failure"] = type(exc).__name__, str(exc)
    finally:
        try:
            result["cleanup"] = stand.down()
        except Exception as exc:
            result["cleanup"], result["cleanup_error"] = False, str(exc)
        result["sources_after"] = sources()
        result["sources_unchanged"] = result["sources_before"] == result["sources_after"]
        result["wall_seconds"], result["monotonic_seconds"] = time.time() - wall, time.monotonic() - mono
        result["host_suspended"] = abs(result["wall_seconds"] - result["monotonic_seconds"]) > 60
        result["accepted"] = bool(result["accepted"] and result["cleanup"] and result["sources_unchanged"]
                                  and not result["host_suspended"])
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
        (out / "run.json").write_text(json.dumps(result, indent=2) + "\n")
    if not result["accepted"]:
        print(json.dumps({key: result.get(key) for key in ["failure_type", "failure", "cleanup"]}), flush=True)
    raise SystemExit(0 if result["accepted"] else 1)


if __name__ == "__main__":
    main()

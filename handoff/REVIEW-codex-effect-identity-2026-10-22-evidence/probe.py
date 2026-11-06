#!/usr/bin/env python3
"""Independently check 006's future-column rule and rejection diagnostics.

The reviewer supplies a repository snapshot and a new output directory. Loads
the owned disposable operationstore stand, never an external database. Exact
installed function bytes, a future identity column, and sorted DETAIL are
checked; any setup failure or unexpected SQL outcome rejects the run. No peer
source or earlier evidence is changed.
"""
import importlib.util
import hashlib
import json
from pathlib import Path
import re
import sys
import time


def main():
    root, out = (Path(value).resolve() for value in sys.argv[1:])
    spec = importlib.util.spec_from_file_location("effect_identity_review", root / "conformance/operationstore/postgresql/effect_identity.py")
    ei = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ei)
    base, finalize = ei.base, ei.finalize
    if base.ROOT != root:
        raise ValueError("fixture source root differs from the requested snapshot")
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    source = ei.MIGRATION.read_text()
    before = {**ei.sources(), str(Path(__file__).resolve()): base.digest(Path(__file__).resolve())}
    result = {"accepted": False, "sources_before": before, "cases": [], "image": base.IMAGE}
    wall, mono = time.time(), time.monotonic()

    def future_column(c):
        """A later column cannot bypass the allowlist; same-value writes remain valid."""
        effect = c.effect()
        c.admin.ok("ALTER TABLE pipeline_core.effects ADD COLUMN future_identity TEXT;")
        c.writer.expect(f"UPDATE pipeline_core.effects SET future_identity='other' WHERE effect_id='{effect}';",
                        "23514", ei.IDENTITY, "future identity column was mutable")
        base.require(c.admin.value(f"SELECT future_identity IS NULL FROM pipeline_core.effects WHERE effect_id='{effect}';") == "t",
                     "rejection changed future identity")
        c.writer.accept(f"UPDATE pipeline_core.effects SET future_identity=NULL, state='active', state_version=state_version+1 "
                        f"WHERE effect_id='{effect}';", "same-value future column refused")

    def detail(c):
        """Two changed identity fields must be named in deterministic sorted DETAIL."""
        effect = c.effect()
        before_row = c.admin.value(f"SELECT to_jsonb(e)::text FROM pipeline_core.effects e WHERE effect_id='{effect}';")
        c.writer.ok(f"""DO $$
        DECLARE details TEXT;
        BEGIN
            BEGIN
                UPDATE pipeline_core.effects SET target_digest=target_digest||'-other',
                    request_digest=request_digest||'-other' WHERE effect_id='{effect}';
                RAISE EXCEPTION 'identity update unexpectedly accepted' USING ERRCODE='P0001';
            EXCEPTION WHEN check_violation THEN
                GET STACKED DIAGNOSTICS details = PG_EXCEPTION_DETAIL;
                IF details IS DISTINCT FROM 'changed: request_digest, target_digest' THEN
                    RAISE EXCEPTION 'wrong identity refusal detail: %', details;
                END IF;
            END;
        END;
        $$;""")
        base.require(c.admin.value(f"SELECT to_jsonb(e)::text FROM pipeline_core.effects e WHERE effect_id='{effect}';") == before_row,
                     "detail probe changed Effect")

    def function_bytes(c):
        """Receipt from pg_proc must match the exact SQL body inspected by reviewer."""
        expected = re.search(r"AS \$\$(.*?)\$\$;", source, re.S).group(1).encode()
        actual = bytes.fromhex(c.admin.value("SELECT encode(convert_to(prosrc,'UTF8'),'hex') FROM pg_proc "
                                             "WHERE oid='pipeline_core.reject_effect_identity_change()'::regprocedure;"))
        base.require(actual == expected, "installed 006 function differs from reviewed source")
        result["installed_function_sha256"] = hashlib.sha256(actual).hexdigest()

    try:
        stand.up()
        result["postgres_version"] = stand.version
        chain = "\n".join(path.read_text() for path in [finalize.MIGRATION, ei.binding.MIGRATION, ei.selected.MIGRATION, ei.MIGRATION])
        stand.database("tpl_review", chain)
        for name, fn in [("future_column", future_column), ("detail", detail), ("function_bytes", function_bytes)]:
            record = base.run_case(stand, "tpl_review", name, fn, out / name)
            result["cases"].append(record)
            base.require(record["accepted"], "independent 006 check failed: " + name)
        result["accepted"] = True
    except Exception as error:
        result["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            result["cleanup"] = stand.down()
        except Exception as error:
            result["cleanup"] = False
            result["cleanup_error"] = str(error)
        result["sources_after"] = {**ei.sources(), str(Path(__file__).resolve()): base.digest(Path(__file__).resolve())}
        result["sources_unchanged"] = before == result["sources_after"]
        result["seconds"] = time.monotonic() - mono
        result["host_suspended"] = abs(time.time() - wall - result["seconds"]) > 60
        result["accepted"] = result["accepted"] and result["cleanup"] and result["sources_unchanged"] and not result["host_suspended"]
        (out / "run.json").write_text(json.dumps(result, indent=2) + "\n")
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
    print(json.dumps({key: result.get(key) for key in ["accepted", "error", "cleanup", "sources_unchanged"]}))
    return 0 if result["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Exercise the evidence reader against one real capture and isolated, inconsistent copies."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import tempfile

verify = runpy.run_path(str(Path(__file__).with_name("check-authorized-use.py")))["verify"]


def controls(source):
    accepted = verify(source)
    print(json.dumps({"case": "observed_run", "invocation": accepted["invocation"], "result": "accepted"}))
    with tempfile.TemporaryDirectory(dir=source.parent) as private:
        copy = Path(private)
        shutil.copytree(source / "attempt", copy / "attempt")
        capture = Path("api/store-publication/capture")
        shutil.copytree(source / capture, copy / capture)
        journal = Path("store.jsonl")
        shutil.copyfile(source / journal, copy / journal)

        def rejects(name, file, change, reason):
            rows = [json.loads(line) for line in (source / file).read_bytes().splitlines()]
            change(rows)
            path = copy / file
            path.write_text("".join(json.dumps(r) + "\n" for r in rows))
            try:
                verify(copy)
            except RuntimeError as err:
                if reason not in str(err):
                    raise
                print(json.dumps({"case": name, "result": "rejected", "reason": str(err)}))
            else:
                raise RuntimeError("inconsistent capture accepted: " + name)
            finally:
                shutil.copyfile(source / file, path)

        def row(rows, case):
            return next(r for r in rows if r["case"] == case)

        rejects("marked_only", journal, lambda rows: rows.remove(row(rows, "dispatch_use_authorized")), "missing")
        rejects("missing_use_event", journal, lambda rows: row(rows, "dispatch_use_authorized")["events"].pop(),
                "expected both committed use events")
        rejects("different_invocation", journal, lambda rows: row(rows, "dispatch_use_authorized")["events"][1].update(
            invocation_id="00000000-0000-0000-0000-000000000000"), "registered invocation")
        rejects("go_reports_unused", journal, lambda rows: row(rows, "dispatch_during_delete")["go_recheck"].update(
            useState="unused"), "Go and SQL reads")
        rejects("grant_erased_on_close", journal, lambda rows: row(rows, "dispatch_after_closure")["events"].pop(),
                "post-closure read, history or outcome")
        rejects("wrong_closure_connection", journal, lambda rows: row(rows, "executor_waited_for_closure")["lock"].update(
            holder_role="fixture_executor"), "closure or waiting reader")
        rejects("extra_api_write", capture / "deployments.audit.jsonl", lambda rows: rows.append(
            {**rows[-1], "auditID": "another-request", "verb": "create"}), "unexpected Deployment requests")
        rejects("wrong_api_reader", capture / "deployments.audit.jsonl", lambda rows: rows[-1]["user"].update(
            username="another-reader"), "unexpected Deployment scope")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="original authorized-stage directory")
    controls(parser.parse_args().output)

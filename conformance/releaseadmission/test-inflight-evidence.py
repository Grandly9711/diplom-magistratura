#!/usr/bin/env python3
"""Check the two observed runs and ensure that inconsistent copies cannot support the same conclusions."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import tempfile

verify = runpy.run_path(str(Path(__file__).with_name("check-inflight-evidence.py")))["verify"]


def controls(source):
    result = verify(source)
    if result != json.loads((source / "result.json").read_bytes()):
        raise ValueError("saved summary differs from primary observations")
    print(json.dumps({"case": "unchanged", "result": "accepted", "deployment": result["deployment_uid"]}))
    with tempfile.TemporaryDirectory(dir=source.parent) as private:
        copy = Path(private) / "capture"
        shutil.copytree(source, copy)

        def reject(name, relative, change, reason):
            path = copy / relative
            raw = path.read_bytes()
            lines = path.suffix == ".jsonl"
            if path.suffix == ".log":
                path.write_text(change(raw.decode()))
            else:
                value = [json.loads(line) for line in raw.splitlines()] if lines else json.loads(raw)
                change(value)
                path.write_text("".join(json.dumps(row) + "\n" for row in value) if lines else json.dumps(value))
            try:
                verify(copy)
            except ValueError as err:
                if reason not in str(err):
                    raise
                print(json.dumps({"case": name, "result": "rejected", "reason": str(err)}))
            else:
                raise ValueError("inconsistent evidence accepted: " + name)
            finally:
                path.write_bytes(raw)

        reject("other_signed_body", "deliver/active.json",
               lambda d: d["spec"].update(deploymentTemplate=d["spec"]["deploymentTemplate"] + " "), "CR, release")
        reject("absent_grant", "cancel/dispatch.json", lambda d: d["events"].pop(), "committed use")
        reject("other_process", "cancel/prewrite-read.json", lambda d: d.update(Invocation="other"), "callback identity")
        reject("closure_before_tls", "cancel/dispatch.json",
               lambda d: d["closure_row"].update(requested_at="2000-01-01T00:00:00Z"), "outside transport barrier")
        reject("other_sql_outcome", "cancel/dispatch.json", lambda d: d["sql_refusal"].update(sqlstate="08006"), "post-TLS refusal")
        reject("different_backend_refusal", "cancel/postgres-after.log",
               lambda log: log.replace("23514: dispatch sent plan or Operation context rejected", "08006: connection failure"),
               "PostgreSQL final read diagnostic")
        reject("extra_server_write", "deployments.audit.jsonl", lambda a: a.insert(2, {**a[4], "auditID": "another-create"}),
               "extra, missing or duplicate")
        reject("other_actor", "deployments.audit.jsonl", lambda a: a[4]["user"].update(username="setup"), "API request identity")
        reject("extra_field_in_server_request", "deployments.audit.jsonl",
               lambda a: a[4]["requestObject"]["spec"]["template"]["spec"].update(nodeName="other"), "request body")
        reject("other_response", "deliver/deployment-final.json",
               lambda d: d["object"]["metadata"].update(uid=result["cases"][0]["cr_uid"]), "stored Deployment differs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    controls(parser.parse_args().output)

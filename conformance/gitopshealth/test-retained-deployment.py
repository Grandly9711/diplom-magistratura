#!/usr/bin/env python3
"""Check the live capture and reject individual inconsistencies in disposable copies."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import tempfile


verify = runpy.run_path(str(Path(__file__).with_name("check-retained-deployment.py")))["verify"]


def replace_field(path, keys, value):
    doc = json.loads(path.read_bytes())
    parent = doc
    for key in keys[:-1]:
        parent = parent[key]
    parent[keys[-1]] = value
    path.write_text(json.dumps(doc))


def controls(source):
    original = verify(source)
    saved = json.loads((source / "retained-deployment.json").read_bytes())
    if original != saved:
        raise ValueError("saved summary differs from raw evidence")
    print(json.dumps({"case": "unaltered", "deployment_uid": original["deployment_uid"], "result": "accepted"}))
    with tempfile.TemporaryDirectory() as temp:
        capture = Path(temp) / "capture"
        shutil.copytree(source, capture)

        def reject(name, filename, edit, reason):
            path = capture / filename
            baseline = path.read_bytes()
            edit(path)
            try:
                verify(capture)
            except ValueError as err:
                if reason not in str(err):
                    raise
                print(json.dumps({"case": name, "result": "rejected", "diagnostic": str(err)}))
            else:
                raise ValueError(f"accepted inconsistent evidence: {name}")
            finally:
                path.write_bytes(baseline)

        last = "deployment-replacement.json"
        meta = ("object", "metadata")
        reject("same_name_new_uid", last, lambda p: replace_field(p, (*meta, "uid"), original["replacement_cr_uid"]),
               "Deployment identity or version changed")
        reject("changed_image", last, lambda p: replace_field(p, ("object", "spec", "template", "spec", "containers", 0, "image"), "changed"),
               "Deployment spec changed")
        reject("cr_owner_reference", last, lambda p: replace_field(p, (*meta, "ownerReferences"), [{"uid": original["original_cr_uid"]}]),
               "Deployment ownership or tracking differs")
        reject("argo_tracking", last, lambda p: replace_field(p, (*meta, "annotations", "argocd.argoproj.io/tracking-id"), "other"),
               "Deployment ownership or tracking differs")
        reject("wrong_phase_same_object", last, lambda p: shutil.copyfile(capture / "deployment-absent.json", p),
               "response and server audit differ")
        reject("original_cr_still_present", "after-absent.json", lambda p: replace_field(p, ("code",), 200),
               "missing original CR observation")

        def extra_request(path):
            event = json.loads(path.read_bytes().splitlines()[-1])
            event.update(auditID="another-request", verb="patch")
            event["responseStatus"]["code"] = 403
            with path.open("a") as out:
                print(json.dumps(event), file=out)

        reject("extra_denied_write", "deployments.audit.jsonl", extra_request, "unexpected Deployment request count")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    controls(parser.parse_args().capture)

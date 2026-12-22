#!/usr/bin/env python3
"""Check the offline verifier against private copies of real scenario journals."""
import argparse
import base64
import json
from pathlib import Path
import runpy
import shutil
import tempfile

mod = runpy.run_path(str(Path(__file__).with_name("check-lifecycle-evidence.py")))
verify, read, lines = (mod[k] for k in ("verify", "read", "lines"))


def omit_get(rows):
    return [e for e in rows if not (e["verb"] == "get" and e["userAgent"].startswith("aprime-secureworkload-retain/") and
                                    e["responseStatus"]["code"] == 404)]


def patch(rows, i):
    e = next(e for e in rows if e["verb"] == "patch" and e["responseStatus"]["code"] == 200)
    e["requestObject"][i]["value"] = "other" if i < 2 else [mod["KEY"]]
    return rows


def set_last(name, value):
    def mutate(rows):
        rows[-1][name] = value
        return rows
    return mutate


def cancel_at_pin(rows):
    return [dict(row, operation="cancelled") if row["stage"] == "both_ready" else row for row in rows]


def release_before_pin(rows):
    # The same receipts and SQL call count remain, only their per-process order changes.
    release = next(i for i, row in enumerate(rows) if row["Action"] == "released")
    return [rows[release], *rows[:release], *rows[release+1:]]


def change_signature(current):
    saved = current["saved"]
    envelope = json.loads(base64.b64decode(saved["envelope"]))
    signature = bytearray(base64.b64decode(envelope["signatures"][0]["sig"]))
    signature[-1] ^= 1
    envelope["signatures"][0]["sig"] = base64.b64encode(signature).decode()
    saved["envelope"] = base64.b64encode(json.dumps(envelope).encode()).decode()
    return current


def run(folder):
    case = verify(folder)["case"]
    changes = [("primary.jsonl", set_last("uid", "other"), "primary UID"),
               ("audit.jsonl", lambda rs: [e for e in rs if e["objectRef"]["resource"] != "deployments"], "independent GETs")]
    cases = {
        "baseline": [("audit.jsonl", omit_get, "baseline 404"), ("primary.jsonl", set_last("operation","cancelled"), "baseline state")],
        "sole": [("audit.jsonl", omit_get, "post-removal GET"), ("primary.jsonl", set_last("release_observation","not_found"), "release cause")],
        "missing": [("audit.jsonl", omit_get, "missing UID GET"), ("primary.jsonl", set_last("released_at", None), "release confirmation")],
        "recreated": [("replacement.json", lambda obj: {**obj,"metadata":{**obj["metadata"],"uid":"other"}}, "replacement UID")],
        "marked": [("attempt/marker.json", lambda o: {**o,"marker_id":"other"}, "committed marker"),
                   ("primary.jsonl", set_last("attempts", []), "unclassified attempt")],
        "bound": [("primary.jsonl", set_last("bindings", []), "persisting binding"),
                  ("primary.jsonl", set_last("phase", "released"), "release without retirement")],
    }
    cases["restart"] = [
        ("audit.jsonl", lambda rs: patch(rs,0), "PATCH UID"),
        ("audit.jsonl", lambda rs: patch(rs,1), "PATCH resourceVersion"),
        ("audit.jsonl", lambda rs: patch(rs,2), "foreign finalizer"),
        ("primary.jsonl", lambda rs: [r for r in rs if r["stage"] != "closure_before_patch"], "pre-PATCH closure"),
        ("processes.json", lambda ps: [dict(p,killed=False) for p in ps], "process deaths"),
        ("injected-failures.json", lambda errs: errs[:1], "failed SQL acknowledgement"),
    ]
    closure = ("closure-history.json", lambda obj: {**obj,"closures":obj["closures"] * 2}, "repeated closure row")
    finalizer = ("final.json", lambda obj: {**obj,"metadata":{**obj["metadata"],"finalizers":[]}}, "foreign finalizer")
    for mode in mod["PAIR"]:
        cases[mode] = [closure, finalizer,
                       ("primary.jsonl", cancel_at_pin, "inactive operation at pin"),
                       ("second.jsonl", release_before_pin, "replica decision order"),
                       ("processes.json", lambda ps: [dict(p,api_credential=ps[0]["api_credential"]) for p in ps],
                        "independent replica identity"),
                       ("restarted.jsonl", lambda rows: [], "decision after restart"),
                       ("primary.jsonl", set_last("version", 2), "version after restart")]
    cases["retired"] = [closure, finalizer,
                        ("owner-change.json", lambda owner: {**owner,"role":"fixture_retain"}, "binding owner"),
                        ("primary.jsonl", set_last("bindings",[]), "retired binding")]
    for mode in mod["WITNESS"]:
        cases[mode] = [closure, finalizer,
                       ("current-observation.json", change_signature, "Witness signature"),
                       ("current-observation.json", lambda o: {**o,"responseBody":"e30="}, "GET bytes"),
                       ("audit.jsonl", lambda es: [e for e in es if e["user"]["username"] != "retain-outcome-witness"], "signed GET in API audit"),
                       ("executor-use.json", lambda rows: rows[:1], "committed executor use"),
                       ("observation-match.json", lambda o: {**o,"EffectHistory":"confirmed"}, "scope of the observation")]
    for filename, change, label in [*changes, *cases[case]]:
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            copy = Path(tmp)/"copy"
            shutil.copytree(folder, copy)
            path = copy/filename
            if path.suffix == ".jsonl":
                path.write_text("".join(json.dumps(r)+"\n" for r in change(lines(path))))
            else:
                path.write_text(json.dumps(change(read(path))))
            try:
                verify(copy)
            except (ValueError, KeyError, TypeError, IndexError):
                print(case, label, "rejected")
            else:
                raise AssertionError(f"{case}: accepted inconsistent {label}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", nargs="+", type=Path)
    for capture in parser.parse_args().captures:
        run(capture)

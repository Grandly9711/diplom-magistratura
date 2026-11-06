#!/usr/bin/env python3
"""Inject a lost Docker run reply after real creation, then verify cleanup.

The test operator runs this only with Docker access. Old and new Stand classes
create their own random network-none containers. The old cleanup defect must
reproduce, its resource is explicitly repaired, and the fixed class must remove
its resource without repair. No supplied DB/container target is accepted.
"""

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def absent(name):
    p = subprocess.run(["docker", "container", "ls", "--all", "--quiet", "--filter", "name=^/" + name + "$"],
                       capture_output=True, text=True, timeout=10)
    if p.returncode:
        raise RuntimeError("Docker cannot verify container absence: " + p.stderr)
    return p.stdout.strip() == ""


def probe(source, output):
    output.mkdir()
    original = runpy.run_path(str(source), run_name="cleanup_probe")["Stand"]

    class LostReply(original):
        def run(self, command, data=None, timeout=60):
            result = super().run(command, data, timeout)
            if command[:2] == ["docker", "run"]:
                raise subprocess.TimeoutExpired(command, timeout, output=result)
            return result

    stand = LostReply(output)
    result = {"source_sha256": digest(source), "container": stand.name, "fault_exercised": False}
    try:
        try:
            stand.up()
        except subprocess.TimeoutExpired:
            result["fault_exercised"] = True
        if not result["fault_exercised"]:
            raise RuntimeError("lost-reply fault was not exercised")
        result["cleanup_reported"] = stand.down()
        result["actually_absent"] = absent(stand.name)
    finally:
        # Repair the deliberately reproduced old leak, or any failed probe.
        if not absent(stand.name):
            stand.created = True
            result["repair_cleanup"] = stand.down()
        result["absent_after_repair"] = absent(stand.name)
        (output / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
        (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    old_source = HERE / "check.py.run2.snapshot"
    expected = json.loads((HERE / "run2/run.json").read_text())["sources_after"]["conformance/dispatchgate/postgresql/check.py"]
    assert digest(old_source) == expected
    old = probe(old_source, out / "old")
    new = probe(ROOT / "conformance/dispatchgate/postgresql/check.py", out / "new")
    assert old["cleanup_reported"] and not old["actually_absent"] and old["absent_after_repair"]
    assert new["cleanup_reported"] and new["actually_absent"] and new["absent_after_repair"]
    (out / "result.json").write_text(json.dumps({"accepted": True, "old": old, "new": new}, indent=2) + "\n")
    print("Lost Docker create reply: old leak RED (repaired), fixed cleanup GREEN; both containers absent")


if __name__ == "__main__":
    main()

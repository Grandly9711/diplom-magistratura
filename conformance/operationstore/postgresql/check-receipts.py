"""Check the five native PostgreSQL test receipts before distributing a fresh run.

Read the source gate output directory. Report module names and check results only.
A failed run, missing log or an inline marker prevents acceptance.
"""
import argparse
import json
from pathlib import Path
import re
import runpy
import sys


MARKERS = {"attemptpg": "APRIME_ATTEMPT_TOKEN", "finalizationpg": "APRIME_FZ_TOKEN",
           "initialpg": "APRIME_INITIAL_TOKEN", "uncertainpg": "APRIME_UNCERTAINTY_TOKEN",
           "uncertaintyflowpg": "APRIME_UNCERTAINTY_TOKEN"}
INLINE = re.compile(rb"APRIME_[A-Z_]+_TOKEN=[0-9a-fA-F]{32}\b")


def event_error(test, events, package):
    """Require one complete test2json package and agreement with the recorded Go process."""
    if type(test.get("exit_code")) is not int or test["exit_code"] != 0:
        return "native test did not exit successfully"
    listed = test.get("pass")
    if (not isinstance(listed, list) or not listed or not all(isinstance(name, str) and name for name in listed)
            or len(set(listed)) != len(listed) or test.get("fail") != [] or test.get("skip") != []):
        return "invalid baseline test results"
    if not events or events[0].get("Action") != "start" or events[-1].get("Action") != "pass":
        return "missing package start or completion"
    started, passed = set(), set()
    for index, event in enumerate(events):
        action, name = event.get("Action"), event.get("Test")
        if event.get("Package") != package:
            return "event belongs to another package"
        if not name:
            if ((action == "start" and index == 0) or (action == "pass" and index == len(events) - 1)
                    or action == "output"):
                continue
            return "unexpected package event"
        if not isinstance(name, str):
            return "invalid test name"
        if action == "run" and name not in started:
            started.add(name)
        elif action == "pass" and name in started and name not in passed:
            passed.add(name)
        elif action not in ("output", "pause", "cont") or name not in started or name in passed:
            return "unsuccessful, repeated or out-of-order test event"
    if events[-1].get("Test") or started != passed or passed != set(listed):
        return "named results differ from completed package"
    return None


def check_module(directory, marker):
    with (directory / "run.json").open() as source:
        receipt = json.load(source)
    if receipt.get("accepted") is not True or receipt.get("cleanup") is not True:
        return "missing successful test or cleanup"
    if receipt.get("variant") != "baseline" or receipt.get("sources_unchanged") is not True:
        return "expected a baseline with stable source inputs"
    test = receipt["test"]
    with (directory / "tests.jsonl").open() as stream:
        events = [json.loads(line) for line in stream]
    problem = event_error(test, events, "pipeline-tool/conformance/" + directory.name)
    if problem:
        return problem
    # Use the module's trusted validator for its expected named tests and fixture observations.
    # The directory supplied by the operator contains data only.
    runner = Path(__file__).resolve().parents[2] / directory.name / "run.py"
    native = runpy.run_path(str(runner))
    validate = native.get("validate") or native["check_events"]
    try:
        validate(events, test["exit_code"], (directory / "tests-stderr.txt").read_text(), "baseline")
    except (native["base"].SetupFailure, native["base"].OracleFailure):
        return "native baseline inventory or required observation differs"
    args = test["command"]
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        return "invalid test command"
    if args.count(marker) != 1 or ("-e", marker) not in zip(args, args[1:]):
        return "expected one Docker environment switch forwarding the marker by name"
    if any(re.fullmatch(r"[0-9a-fA-F]{32}", arg) for arg in args):
        return "unexpected literal value in test command"
    for name in ("run.json", "tests.jsonl", "tests-stderr.txt", "postgres.txt"):
        if INLINE.search((directory / name).read_bytes()):
            return f"inline fixture marker in {name}"
    return "ok"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gate_output", type=Path)
    args = parser.parse_args()
    status = 0
    for module, marker in MARKERS.items():
        try:
            message = check_module(args.gate_output / module, marker)
            if message != "ok":
                status = max(status, 1)
        except (OSError, KeyError, TypeError, AttributeError, ValueError):
            status, message = 2, "missing or unreadable receipt"
        print(f"{module}\t{message}")
    return status


if __name__ == "__main__":
    sys.exit(main())

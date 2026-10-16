#!/usr/bin/env python3
"""Run bounded TLC safety checks, semantic mutants and reachability witnesses."""

import argparse
import datetime
import difflib
import hashlib
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path


HERE = Path(__file__).resolve().parent
TOOL_SHA256 = "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88"
TOOL_URL = "https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar"
BASELINES = ["DispatchGate", "Isolation", "UnknownContinuity", "TwoChanges", "CorruptProjection",
             "Roster", "Registration", "RegistrationIsolation"]
# Each mutant is checked against its named invariant. No syntax/setup failure,
# Java exception, timeout or different violated invariant counts as a kill.
MUTANTS = [
    ("consume-replay", "SingleUse", "DispatchGate", [
        ('/\\ marker[a].state = "Unused"\n    /\\ gate[c].stage = "Open"',
         '/\\ marker[a].state \\in {"Unused", "UseAuthorized"}\n    /\\ gate[c].stage = "Open"')]),
    ("transport-reuses-permit", "NoBlindRedispatch", "DispatchGate", [
        ('/\\ worker\' = [worker EXCEPT ![a].permit = FALSE]\n    /\\ UNCHANGED <<gate, command>>',
         '/\\ worker\' = [worker EXCEPT ![a].permit = TRUE]\n    /\\ UNCHANGED <<gate, command>>')]),
    ("lost-consume-reply-grants", "LostReplyHasNoPermit", "DispatchGate", [
        ("![a].permit = reply", "![a].permit = TRUE")]),
    ("consume-ignores-close", "UseRequiresCurrentOpen", "DispatchGate", [
        ('/\\ gate[c].stage = "Open"\n    /\\ marker[a].version = gate[c].version /\\ marker[a].epoch = gate[c].epoch',
         '/\\ TRUE')]),
    ("refuse-consumed", "RefusedNeverAuthorized", "DispatchGate", [
        ('/\\ marker[a].state = "Unused"\n    /\\ \\/ gate[c].stage',
         '/\\ marker[a].state \\in {"Unused", "UseAuthorized"}\n    /\\ \\/ gate[c].stage')]),
    ("forget-supersession", "SupersededRefusalAvailable", "DispatchGate", [
        ('       \\/ marker[a].claim < worker[a].claim\n', '')]),
    ("expiry-is-supersession", "CurrentClaimNotRefused", "DispatchGate", [
        ('       \\/ marker[a].claim < worker[a].claim\n',
         '       \\/ marker[a].claim < worker[a].claim\n       \\/ ~worker[a].live\n')]),
    ("abort-reuses-epoch", "AbortAdvancesGeneration", "DispatchGate", [
        ('![c].epoch = @ + 1, ![c].abortVersion', '![c].epoch = @, ![c].abortVersion')]),
    ("certify-incomplete-late-set", "ChangingNeedsCompletion", "DispatchGate", [
        ('gate[c].stage = "Draining" /\\ AllComplete(c)', 'gate[c].stage = "Draining"')]),
    ("abort-forgets-changing-history", "NoAbortAfterChanging", "CorruptProjection", [
        (' /\\ ~gate[c].changingEver', '')]),
    ("close-misses-marker", "ClosureComplete", "DispatchGate", [
        ('![c].cutoff = gate[c].tail,', '![c].cutoff = IF gate[c].tail > 0 THEN gate[c].tail - 1 ELSE 0,')]),
    ("abort-erases-holds", "HoldsRetained", "DispatchGate", [
        ('/\\ UNCHANGED <<command, marker, worker>>\n\n\\* InvalidateTrust',
         '/\\ marker\' = [a \\in Attempts |-> [marker[a] EXCEPT !.hold = FALSE]]\n    /\\ UNCHANGED <<command, worker>>\n\n\\* InvalidateTrust')]),
    ("unknown-continuity-issues-proof", "NoChangeWithoutContinuity", "UnknownContinuity", [
        (' /\\ ContinuityKnown\n', '\n')]),
    ("marker-ignores-prepared-roster", "CommitBindsRegistration", "Roster", [
        ('    /\\ command[a].roster = gate[c].roster\n', '')]),
    ("consume-ignores-roster", "UseBindsRegistration", "Roster", [
        ('    /\\ marker[a].roster = gate[c].roster\n', '')]),
    ("refusal-forgets-roster", "InvalidatedRegistrationRefusalAvailable", "Roster", [
        ('       \\/ marker[a].roster # gate[c].roster\n', '')]),
    ("changing-accepts-stale-roster-certificate", "ChangingBindsRegistration", "Roster", [
        ('    /\\ gate[c].certificateRoster = gate[c].roster\n', '')]),
    ("generation-reopens", "NewGenerationNeedsQualification", "Registration", [
        ('![c].stage = IF gate[c].incident THEN "Suspended" ELSE "Closed",',
         '![c].stage = "Open",')]),
    ("generation-keeps-qualification", "NewGenerationNeedsQualification", "Registration", [
        ('![c].version = @ + 1, ![c].qualified = FALSE, ![c].recheck = TRUE,\n        ![c].ledger',
         '![c].version = @ + 1, ![c].qualified = TRUE, ![c].recheck = TRUE,\n        ![c].ledger')]),
    ("generation-skips-binding-recheck", "NewGenerationNeedsQualification", "Registration", [
        ('![c].version = @ + 1, ![c].qualified = FALSE, ![c].recheck = TRUE,\n        ![c].ledger',
         '![c].version = @ + 1, ![c].qualified = FALSE, ![c].recheck = FALSE,\n        ![c].ledger')]),
    ("generation-keeps-unused", "OldGenerationUnusedRetired", "Registration", [
        ('IF marker[a].state = "Unused" THEN', 'IF FALSE THEN')]),
    ("generation-forgets-unknown", "ConsumedGenerationUnknown", "Registration", [
        ('[marker[a] EXCEPT !.unknown = TRUE]', '[marker[a] EXCEPT !.unknown = FALSE]')]),
    ("generation-affects-other-cluster", "UnknownRequiresNewGeneration", "RegistrationIsolation", [
        ('IF ClusterOf[a] = c THEN', 'IF TRUE THEN')]),
]
WITNESSES = [(name, "DispatchGate") for name in ["NoLateSend", "NoSendAfterSupersession", "NoLostConsumeReply",
             "NoAbortWithUnknown", "NoOpenFailoverRefusal"]]
WITNESSES += [("NoSendAfterRoster", "Roster"), ("NoSendAfterGeneration", "Registration"),
              ("NoOpenRosterRefusal", "Roster"), ("NoMixedGenerationStates", "Registration"),
              ("NoStaleRosterCertificate", "Roster")]
# Controls restrict only effective model copies, never the protocol. The late
# send witness must disappear, while Send -> registration change stays reachable.
CONTROLS = [
    ("roster-order", "Roster", "NoSendAfterRoster", "NoRosterAfterSend", [
        ('    /\\ gate[c].roster < MaxRosterVersion /\\ ~gate[c].incident\n',
         '    /\\ gate[c].roster < MaxRosterVersion /\\ ~gate[c].incident\n    /\\ ~(\\E a \\in Attempts : ClusterOf[a] = c /\\ worker[a].permit)\n')]),
    ("generation-order", "Registration", "NoSendAfterGeneration", "NoGenerationAfterSend", [
        ('    /\\ gate[c].incarnation < MaxClusterGeneration\n',
         '    /\\ gate[c].incarnation < MaxClusterGeneration\n    /\\ ~(\\E a \\in Attempts : ClusterOf[a] = c /\\ worker[a].permit)\n')]),
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    return {p.name: digest(p) for p in sorted(HERE.iterdir()) if p.suffix in {".tla", ".cfg", ".py"}}


def only_invariant(config, invariant):
    return re.sub(r"INVARIANTS\n.*?CHECK_DEADLOCK", "INVARIANTS\n    " + invariant + "\nCHECK_DEADLOCK", config, flags=re.S)


def run_case(jar, out, name, model, config, expected, timeout):
    case = out / name
    case.mkdir()
    # Keep the exact effective input next to its log and trace. TLC metadata is
    # disposable; temporary directories are removed by their own context only.
    (case / "DispatchGate.tla").write_text(model)
    (case / "DispatchGate.cfg").write_text(config)
    with tempfile.TemporaryDirectory(prefix="aprime-tlc-") as temporary:
        command = ["java", "-XX:+UseParallelGC", "-Xmx768m", "-cp", str(jar), "tlc2.TLC",
                   "-workers", "1", "-fp", "0", "-seed", "1", "-metadir", temporary,
                   "-config", str(case / "DispatchGate.cfg"), str(case / "DispatchGate.tla")]
        wall, mono = time.time(), time.monotonic()
        try:
            p = subprocess.run(command, cwd=case, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, timeout=timeout)
            output, code, timed_out = p.stdout, p.returncode, False
        except subprocess.TimeoutExpired as exc:
            output = exc.stdout or b""
            output = output.decode(errors="replace") if isinstance(output, bytes) else output
            code, timed_out = None, True
        elapsed, wall_elapsed = time.monotonic() - mono, time.time() - wall
    (case / "tlc.txt").write_text(output)
    counts = re.search(r"([\d,]+) states generated, ([\d,]+) distinct states found, ([\d,]+) states left on queue", output)
    depth = re.search(r"depth of the complete state graph search is (\d+)", output)
    suspended = abs(elapsed - wall_elapsed) > 60
    trace = "Error: The behavior up to this point is:" in output and "State 1:" in output
    if expected:
        accepted = code == 12 and f"Error: Invariant {expected} is violated." in output and trace
        accepted = accepted and "unexpected exception" not in output and "Parsing or semantic analysis failed" not in output
    else:
        accepted = code == 0 and "Model checking completed. No error has been found." in output
        accepted = accepted and counts is not None and int(counts[3].replace(",", "")) == 0
    record = {"name": name, "command": command, "exit_code": code, "expected_counterexample": expected,
              "accepted": bool(accepted and not timed_out and not suspended),
              "timeout": timed_out, "host_suspended": suspended,
              "started_at": datetime.datetime.fromtimestamp(wall, datetime.timezone.utc).isoformat(),
              "monotonic_seconds": elapsed, "wall_seconds": wall_elapsed,
              "source_sha256": digest(case / "DispatchGate.tla"), "config_sha256": digest(case / "DispatchGate.cfg"),
              "log_sha256": digest(case / "tlc.txt")}
    if counts:
        record["states"] = {k: int(v.replace(",", "")) for k, v in zip(["generated", "distinct", "queue"], counts.groups())}
    if depth:
        record["depth"] = int(depth[1])
    print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()
    jar, out = args.jar.resolve(), args.output.resolve()
    if digest(jar) != TOOL_SHA256:
        raise SystemExit("Pinned tla2tools v1.7.4 SHA-256 mismatch; no tool is downloaded implicitly")
    out.mkdir(parents=True, exist_ok=False)
    before = sources()
    model = (HERE / "DispatchGate.tla").read_text()
    configs = {name: (HERE / (name + ".cfg")).read_text() for name in BASELINES}
    run_wall, run_mono = time.time(), time.monotonic()
    report = {"accepted": False, "tool_url": TOOL_URL, "tool_sha256": TOOL_SHA256,
              "started_at": datetime.datetime.fromtimestamp(run_wall, datetime.timezone.utc).isoformat(),
              "java_version": subprocess.run(["java", "-version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout,
              "sources_before": before, "baselines": [], "mutants": [], "witnesses": [], "controls": []}
    try:
        for name, invariant, config_name, edits in MUTANTS:
            changed = model
            for needle, replacement in edits:
                if changed.count(needle) != 1:
                    raise RuntimeError("Mutation anchor not unique: " + name)
                changed = changed.replace(needle, replacement, 1)
            config = configs[config_name].replace("Attempts = {requestA, requestB}", "Attempts = {requestA}")
            record = run_case(jar, out, "mutant-" + name, changed, only_invariant(config, invariant), invariant, args.timeout)
            (out / ("mutant-" + name) / "model.diff").write_text("".join(difflib.unified_diff(
                model.splitlines(True), changed.splitlines(True), fromfile="DispatchGate.tla", tofile="DispatchGate.tla (mutant)")))
            report["mutants"].append(record)
            if not record["accepted"]:
                raise RuntimeError("Named semantic counterexample missing: " + name)
        for name in BASELINES:
            record = run_case(jar, out, "baseline-" + name, model, configs[name], None, args.timeout)
            report["baselines"].append(record)
            if not record["accepted"]:
                raise RuntimeError("baseline failed: " + name)
        for invariant, config_name in WITNESSES:
            config = configs[config_name]
            if invariant != "NoMixedGenerationStates":
                config = config.replace("Attempts = {requestA, requestB}", "Attempts = {requestA}")
            record = run_case(jar, out, "witness-" + invariant, model,
                              config.replace("CHECK_DEADLOCK", "    " + invariant + "\nCHECK_DEADLOCK"), invariant, args.timeout)
            report["witnesses"].append(record)
            if not record["accepted"]:
                raise RuntimeError("Reachability witness missing: " + invariant)
        for name, config_name, late_probe, reverse_probe, edits in CONTROLS:
            changed = model
            for needle, replacement in edits:
                if changed.count(needle) != 1:
                    raise RuntimeError("Control anchor not unique: " + name)
                changed = changed.replace(needle, replacement, 1)
            config = configs[config_name].replace("Attempts = {requestA, requestB}", "Attempts = {requestA}")
            for suffix, probe, expected in [("holds", late_probe, None), ("reverse", reverse_probe, reverse_probe)]:
                case_name = "control-" + name + "-" + suffix
                record = run_case(jar, out, case_name, changed,
                                  config.replace("CHECK_DEADLOCK", "    " + probe + "\nCHECK_DEADLOCK"),
                                  expected, args.timeout)
                (out / case_name / "model.diff").write_text("".join(difflib.unified_diff(
                    model.splitlines(True), changed.splitlines(True), fromfile="DispatchGate.tla", tofile="DispatchGate.tla (control)")))
                report["controls"].append(record)
                if not record["accepted"]:
                    raise RuntimeError("Reachability discrimination failed: " + case_name)
        report["sources_after"] = sources()
        if report["sources_after"] != before:
            raise RuntimeError("Formal sources changed during model checking")
        if abs((time.time()-run_wall) - (time.monotonic()-run_mono)) > 60:
            raise RuntimeError("Host suspension during the complete TLC bundle")
        report["accepted"] = True
    except Exception as exc:
        report["failure_type"] = type(exc).__name__
        report["failure"] = str(exc)
        raise
    finally:
        report["sources_after"] = sources()
        report["wall_seconds"] = time.time()-run_wall
        report["monotonic_seconds"] = time.monotonic()-run_mono
        report["host_suspended"] = abs(report["wall_seconds"]-report["monotonic_seconds"]) > 60
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

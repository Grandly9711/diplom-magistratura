#!/usr/bin/env python3
"""Run the B08 ambiguity probes on a fresh disposable stand, without edits.

The runner creates a new stand (kind with controllers, or the bare
etcd + kube-apiserver), runs the whole conformance/b08ext package with -race
and APRIME_B08_RACE_ROUNDS rounds, and on kind also runs the three prepared
mutants through `go test -overlay`. A mutant counts as killed only when its
test fails with the expected semantic diagnostic and the package built. The
stand is always torn down with `down --purge`; kubeconfig, certificates and
keys stay in the stand directory and are never copied. Source hashes of the
probe package and stand scripts are compared before and after. Every step
records wall-clock and monotonic seconds; a gap over SUSPEND_GAP seconds means
the host was suspended during the step, and the run is then not accepted.
The same check covers the whole run, so a sleep between steps is caught too.
A step that outlives its timeout is killed with its whole process group; its
partial log is kept and the step counts as failed (exit null, timed_out true),
so a hung stand still leaves result.json. A background sampler writes
MemAvailable and SwapFree to memory.tsv every MEMORY_PERIOD seconds, to tell a
stalled stand under memory pressure from a probe failure.

Usage from the repository root, with a new output directory:
    python3 -I handoff/B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py \
        --stand kind|bare --bin-dir DIR --output DIR [--rounds 200] [--mutant-rounds 30]
"""

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time

PKG = "./conformance/b08ext"
SOURCE = "conformance/b08ext/ambiguity_test.go"
STANDS = {
    "kind": {"script": "scripts/b08-kind-stand.sh", "port": "18002", "controllers": True, "skip": None},
    # The admission plan pins the admission probes to kind; the bare stand runs everything else.
    "bare": {"script": "scripts/b08-disposable-stand.sh", "port": "18001", "controllers": False, "skip": "^TestAdmission"},
}
MUTANTS = [
    ("m1-late-a-unconditional", "TestTimedOutUpdateThenLateA",
     '\t\tfrozenA := updateBody(t, tmpl, observed, image("c"))\n',
     '\t\tfrozenA := updateBody(t, tmpl, observed, image("c"))\n'
     '\t\tdelete(metadata(t, frozenA), "uid")\n\t\tdelete(metadata(t, frozenA), "resourceVersion")\n',
     r"both succeeded on one UID/RV|want exactly one spec change|is not exactly one Update"),
    ("m2-create-as-apply", "TestConcurrentCreateDelete",
     '\t\t\t{http.MethodPost, collection, "application/json", template(namespace, name, image("b"))},\n',
     '\t\t\t{http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", template(namespace, name, image("b"))},\n',
     r"want 201 or 409 AlreadyExists"),
    ("m3-wide-update-no-rv", "TestWideConcurrentK13Update",
     "\t\t\tpaths = append(paths, applyPath(namespace, name))\n\t\t\tbodies = append(bodies, updateBody(t, tmpl, observed, img))\n",
     "\t\t\tpaths = append(paths, applyPath(namespace, name))\n\t\t\tbody := updateBody(t, tmpl, observed, img)\n"
     '\t\t\tdelete(metadata(t, body), "resourceVersion")\n\t\t\tbodies = append(bodies, body)\n',
     r"two requests succeeded"),
]
SUSPEND_GAP = 60
MEMORY_PERIOD = 15
SUMMARY = re.compile(r"(outcome classes|Create/Delete rounds|winners by request index|NOTE: no (B with|typed 500 etcd timeout))")
REPLANS = re.compile(r"K13 migration accepted after (\d+) re-plans")


def hashes(root):
    paths = sorted(root.glob("conformance/b08ext/*.go")) + [root / s["script"] for s in STANDS.values()]
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def run(command, root, env, log, timeout):
    wall, mono = time.time(), time.monotonic()
    process = subprocess.Popen(command, cwd=root, env=env, text=True, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, start_new_session=True)
    try:
        stdout, _ = process.communicate(timeout=timeout)
        code, timed_out = process.returncode, False
    except subprocess.TimeoutExpired:
        # go test leaves the test binary as a child; the whole group goes.
        os.killpg(process.pid, signal.SIGKILL)
        stdout, _ = process.communicate()
        stdout += f"\n[runner: killed after {timeout} s timeout]\n"
        code, timed_out = None, True
    wall, mono = time.time() - wall, time.monotonic() - mono
    log.write_text(stdout)
    return {"command": command, "exit": code, "timed_out": timed_out, "log": log.name,
            "wall_seconds": round(wall, 1), "monotonic_seconds": round(mono, 1),
            "suspended": wall - mono > SUSPEND_GAP}, stdout


def meminfo():
    fields = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    return {k: int(fields[k].split()[0]) for k in ("MemAvailable", "SwapFree")}


def sample_memory(path, stop):
    with path.open("w") as log:
        log.write("utc\tmonotonic\tMemAvailable_kB\tSwapFree_kB\n")
        while True:
            info = meminfo()
            log.write(f"{datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}\t"
                      f"{time.monotonic():.0f}\t{info['MemAvailable']}\t{info['SwapFree']}\n")
            log.flush()
            if stop.wait(MEMORY_PERIOD):
                return


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stand", choices=sorted(STANDS), required=True)
    parser.add_argument("--bin-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=200)
    parser.add_argument("--mutant-rounds", type=int, default=30)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    stand = STANDS[args.stand]
    go = shutil.which("go")
    if go is None:
        parser.error("go is not available in PATH")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = hashes(root)
    run_wall, run_mono = time.time(), time.monotonic()
    result = {"started_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "stand": args.stand,
              "go_version": subprocess.check_output([go, "version"], text=True).strip(),
              "rounds": args.rounds, "source_hashes_before": before,
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "memory_kB_at_start": meminfo()}
    stop_sampler = threading.Event()
    sampler = threading.Thread(target=sample_memory, args=(out / "memory.tsv", stop_sampler), daemon=True)
    sampler.start()
    state = Path(tempfile.mkdtemp(prefix=f"aprime-b08-ambiguity-{args.stand}-"))
    env = dict(os.environ, B08_STAND_DIR=str(state / "stand"), B08_BIN_DIR=str(args.bin_dir.resolve()),
               B08_PROXY_PORT=stand["port"])
    script = ["bash", stand["script"]]
    test_env = dict(os.environ, APRIME_B08_ENDPOINT=f"http://127.0.0.1:{stand['port']}",
                    APRIME_B08_DISPOSABLE="true", APRIME_B08_RACE_ROUNDS=str(args.rounds))
    if stand["controllers"]:
        test_env["APRIME_B08_CONTROLLERS"] = "true"
    try:
        result["stand_up"], _ = run(script + ["up"], root, env, out / "stand-up.txt", 900)
        if result["stand_up"]["exit"] == 0:
            result["stand_status"], _ = run(script + ["status"], root, env, out / "stand-status.txt", 120)
            manifest = state / "stand" / "manifest.txt"
            if manifest.exists():
                shutil.copyfile(manifest, out / "stand-manifest.txt")
            command = [go, "test", "-buildvcs=false", "-race", "-tags", "b08", "-count=1", "-v", "-timeout", "150m"]
            if stand["skip"]:
                command += ["-skip", stand["skip"]]
            result["baseline"], text = run(command + [PKG], root, test_env, out / "baseline.txt", 150 * 60 + 120)
            result["baseline"]["pass"] = text.count("--- PASS: ")
            result["baseline"]["fail"] = text.count("--- FAIL: ")
            result["baseline"]["skip"] = text.count("--- SKIP: ")
            result["baseline"]["summary"] = [line.strip() for line in text.splitlines() if SUMMARY.search(line)]
            replans = [int(n) for n in REPLANS.findall(text)]
            result["baseline"]["k13_replans"] = {"calls_with_replans": len(replans), "max": max(replans, default=0),
                                                 "by_depth": {str(d): replans.count(d) for d in sorted(set(replans))}}
            if args.stand == "kind":
                original = (root / SOURCE).read_text(encoding="utf-8")
                mutant_env = dict(test_env, APRIME_B08_RACE_ROUNDS=str(args.mutant_rounds))
                result["mutants"] = []
                with tempfile.TemporaryDirectory(prefix="aprime-b08-ambiguity-mutants-") as tmp:
                    for name, test, old, new, diagnostic in MUTANTS:
                        if original.count(old) != 1:
                            raise SystemExit(f"{name}: pattern occurs {original.count(old)} times")
                        mutated = Path(tmp) / (name + ".go")
                        mutated.write_text(original.replace(old, new), encoding="utf-8")
                        overlay = Path(tmp) / (name + ".json")
                        overlay.write_text(json.dumps({"Replace": {str(root / SOURCE): str(mutated)}}))
                        (out / (name + ".diff")).write_text(f"--- old\n{old}+++ new\n{new}")
                        entry, text = run([go, "test", "-buildvcs=false", "-tags", "b08", "-count=1", "-v",
                                           "-timeout", "30m", "-overlay", str(overlay), "-run", f"^{test}$", PKG],
                                          root, mutant_env, out / (name + ".txt"), 30 * 60 + 120)
                        built = "[build failed]" not in text and "[setup failed]" not in text
                        entry.update(name=name, test=test, diagnostic=diagnostic, built=built,
                                     killed_for_expected_reason=entry["exit"] == 1 and built
                                     and f"--- FAIL: {test}" in text and re.search(diagnostic, text) is not None)
                        result["mutants"].append(entry)
    finally:
        result["stand_down"], _ = run(script + ["down", "--purge"], root, env, out / "stand-down.txt", 300)
        result["state_dir_removed"] = not (state / "stand").exists()
        if result["state_dir_removed"]:
            state.rmdir()
        result["source_hashes_after"] = hashes(root)
        result["sources_unchanged"] = before == result["source_hashes_after"]
        steps = [v for v in result.values() if isinstance(v, dict) and "suspended" in v] + result.get("mutants", [])
        # Steps alone miss a sleep between them; the whole run is checked too.
        run_wall, run_mono = time.time() - run_wall, time.monotonic() - run_mono
        result["run"] = {"wall_seconds": round(run_wall, 1), "monotonic_seconds": round(run_mono, 1),
                         "suspended": run_wall - run_mono > SUSPEND_GAP}
        result["host_suspended"] = result["run"]["suspended"] or any(step["suspended"] for step in steps)
        stop_sampler.set()
        sampler.join()
        samples = [line.split("\t") for line in (out / "memory.tsv").read_text().splitlines()[1:]]
        result["memory_kB_min"] = {"MemAvailable": min(int(s[2]) for s in samples),
                                   "SwapFree": min(int(s[3]) for s in samples)}
        result["finished_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    baseline = result.get("baseline", {"exit": None, "pass": 0, "fail": 0, "skip": 0, "summary": []})
    ok = (result["stand_up"]["exit"] == 0 and baseline["exit"] == 0 and baseline["fail"] == 0
          and result["stand_down"]["exit"] == 0 and result["state_dir_removed"] and result["sources_unchanged"]
          and not result["host_suspended"]
          and all(m["killed_for_expected_reason"] for m in result.get("mutants", [])))
    print(json.dumps({k: result[k] for k in ("stand", "sources_unchanged", "state_dir_removed", "host_suspended")}))
    print("baseline:", {k: baseline[k] for k in ("exit", "pass", "fail", "skip")})
    for line in baseline["summary"]:
        print("  ", line)
    if "k13_replans" in baseline:
        print("K13 re-plans:", baseline["k13_replans"])
    for m in result.get("mutants", []):
        print(f'{m["name"]}: exit {m["exit"]} killed_for_expected_reason={m["killed_for_expected_reason"]}')
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()

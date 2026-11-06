#!/usr/bin/env python3
"""Audit saved B08 runs; no cluster or peer source writes."""
import hashlib
import json
from pathlib import Path
import re

evidence = Path(__file__).resolve().parent
root = evidence.parents[1]
peer = root / "handoff/B08-ambiguity-evidence-claude-2026-10-08"
summary = {}
for stand in ("kind", "bare"):
    result = json.loads((peer / stand / "result.json").read_text())
    baseline = (peer / stand / "baseline.txt").read_text()
    top_pass = re.findall(r"^--- PASS: (\S+)", baseline, re.M)
    sub_pass = re.findall(r"^    --- PASS: (\S+)", baseline, re.M)
    top_skip = re.findall(r"^--- SKIP: (\S+)", baseline, re.M)
    top_fail = re.findall(r"^--- FAIL: (\S+)", baseline, re.M)
    samples = [line.split("\t") for line in (peer / stand / "memory.tsv").read_text().splitlines()[1:]]
    minimum = {"MemAvailable": min(int(s[2]) for s in samples), "SwapFree": min(int(s[3]) for s in samples)}
    assert minimum == result["memory_kB_min"]
    assert len(top_pass) + len(sub_pass) == result["baseline"]["pass"]
    assert len(top_fail) == result["baseline"]["fail"] == 0
    assert len(top_skip) == result["baseline"]["skip"]
    assert result["baseline"]["exit"] == result["stand_down"]["exit"] == 0
    assert result["sources_unchanged"] and result["state_dir_removed"] and not result["host_suspended"]
    assert all(hashlib.sha256((root / p).read_bytes()).hexdigest() == h for p, h in result["source_hashes_after"].items())
    mutants = []
    for m in result.get("mutants", []):
        log = (peer / stand / m["log"]).read_text()
        assert m["exit"] == 1 and m["built"] and m["killed_for_expected_reason"]
        assert re.search(m["diagnostic"], log)
        mutants.append({"name": m["name"], "exit": m["exit"],
                        "diagnostics": [line.strip() for line in log.splitlines() if re.search(m["diagnostic"], line)]})
    summary[stand] = {
        "baseline_exit": result["baseline"]["exit"], "top_level_pass": top_pass, "subtest_pass": sub_pass,
        "top_level_skip": top_skip, "command": result["baseline"]["command"], "rounds": result["rounds"],
        "mutants": mutants, "memory_kB_min": minimum,
        "swap_free_unchanged_in_samples": all(int(s[3]) == result["memory_kB_at_start"]["SwapFree"] for s in samples),
        "summary": result["baseline"]["summary"], "host_suspended": result["host_suspended"],
        "state_dir_removed": result["state_dir_removed"], "current_hashes_match": True,
    }
kind = json.loads((peer / "kind/result.json").read_text())
bare = json.loads((peer / "bare/result.json").read_text())
assert kind["source_hashes_after"] == bare["source_hashes_after"]
summary["kind_bare_same_sources"] = True
summary["gate_is_peer_evidence_only"] = True
summary["gate_command_exits"] = re.findall(r"^\$ ([^\n]+)\n[\s\S]*?^exit=(\d+)$", (peer / "gate.txt").read_text(), re.M)
(evidence / "peer-evidence-audit.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
for stand in ("kind", "bare"):
    s = summary[stand]
    print(stand, "top PASS", len(s["top_level_pass"]), "sub PASS", len(s["subtest_pass"]), "SKIP", len(s["top_level_skip"]), "all audit assertions passed")
print("same sources; current hashes match; gates", summary["gate_command_exits"])

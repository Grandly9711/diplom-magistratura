#!/usr/bin/env python3
"""Offline mutants of the A-08 inventory completeness check (review AD2-02).

Each mutant weakens one condition of readInventory or inventoryGap through
`go test -overlay`; TestInventoryCompleteness must fail on the named subtests.
Sources are hashed before and after; nothing is rewritten.
Usage from the repository root:
    python3 -I -B handoff/B08-admission-2-evidence-claude-2026-10-09/inventory-mutants.py
"""
import hashlib, json, pathlib, subprocess, sys, tempfile

root = pathlib.Path(__file__).resolve().parents[2]
src = root / "conformance/b08ext/admission_test.go"
orig = src.read_text()
TEST = "^TestInventoryCompleteness$"
M = {
    "i1-non-200-not-unread": ("\t\t\tinv.unread = append(inv.unread, line)\n", "",
        ["one_collection_forbidden", "one_collection_fails_with_500", "unsupported_API"]),
    "i2-missing-items-not-unread": ('\t\t\tinv.unread = append(inv.unread, resource+": no items list")\n', "\t\t\t_ = ok\n",
        ["answer_without_an_items_list"]),
    "i3-no-unread-check": ("\tif len(inv.unread) > 0 {\n", "\tif false {\n",
        ["one_collection_forbidden", "one_collection_fails_with_500", "unsupported_API", "answer_without_an_items_list"]),
    "i4-no-empty-check": ("\tif len(inv.uids) == 0 {\n", "\tif false {\n",
        ["empty_inventory"]),
    "i5-no-missing-check": ("\tif len(missing) > 0 {\n", "\tif false {\n",
        ["wanted_object_missing"]),
}


def go_test(overlay=None):
    cmd = ["go", "test", "-buildvcs=false", "-race", "-tags", "b08", "-count=1", "-v", "-run", TEST]
    if overlay:
        cmd += ["-overlay", str(overlay)]
    p = subprocess.run(cmd + ["./conformance/b08ext"], cwd=root, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


before = hashlib.sha256(src.read_bytes()).hexdigest()
print("admission_test.go sha256", before)
code, out = go_test()
ok = code == 0 and "--- FAIL" not in out
print(f"baseline: exit {code} pass={out.count('--- PASS: ')} fail={out.count('--- FAIL: ')}")
with tempfile.TemporaryDirectory() as tmp:
    for name, (old, new, expect) in M.items():
        if orig.count(old) != 1:
            sys.exit(f"{name}: pattern occurs {orig.count(old)} times")
        f = pathlib.Path(tmp) / (name + ".go")
        f.write_text(orig.replace(old, new))
        ov = pathlib.Path(tmp) / (name + ".json")
        ov.write_text(json.dumps({"Replace": {str(src): str(f)}}))
        code, out = go_test(ov)
        built = "build failed" not in out and "setup failed" not in out
        failed = sorted({l.strip().split()[2].split("/", 1)[-1] for l in out.splitlines() if l.strip().startswith("--- FAIL: TestInventoryCompleteness/")})
        killed = code == 1 and built and all(e in failed for e in expect)
        ok &= killed
        print(f"{name}: exit {code} built={built} killed={killed}")
        print(f"    expected failing: {expect}")
        print(f"    failed: {failed}")
after = hashlib.sha256(src.read_bytes()).hexdigest()
print("source unchanged", before == after)
ok &= before == after
print(f"exit={0 if ok else 1}")
sys.exit(0 if ok else 1)

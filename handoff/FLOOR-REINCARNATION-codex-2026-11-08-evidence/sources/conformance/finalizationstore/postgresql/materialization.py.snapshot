#!/usr/bin/env python3
"""Check the Go read codec, negative variants and real PostgreSQL JSONB transport.

The operator supplies a NEW output directory; no DB endpoint is accepted. This
uses the existing pinned disposable stand, never historical schemas or runtime
writers. Go-created fixtures pass through actual JSONB and back into the same Go
expectations. Operator rows and local trust transport are not read authority,
Go sql.DB integration, TLS, Witness crypto or the full FZ conformance factory.
"""

import argparse
import difflib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time


ROOT = Path(__file__).resolve().parents[3]
PKG = "internal/adapters/postgresql/finalizationcodec"
TRANSPORT = ROOT / "conformance/operationstore/postgresql/check.py"
spec = importlib.util.spec_from_file_location("codec_stand", TRANSPORT)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

# Each variant must COMPILE and fail its exact assertion. SQL/setup failures,
# unrelated tests and race diagnostics never count as a semantic mutant kill.
MUTANTS = [
    ("format", "document.go", "TestRejectsInconsistentDomainData/format", 'if d.Format != Format {', 'if false && d.Format != Format {'),
    ("precondition", "document.go", "TestRejectsInconsistentDomainData/create_uid", 'if p.Precondition() != pc {', 'if false && p.Precondition() != pc {'),
    ("projection", "document.go", "TestRejectsInconsistentDomainData/projection_dispatch", 'if !slices.Equal(e.Attempts(), d.Effect.Attempts) {', 'if false && !slices.Equal(e.Attempts(), d.Effect.Attempts) {'),
    ("plan_identity", "document.go", "TestRejectsInconsistentDomainData/plan_identity", 'if err := p.MatchesEffect(e); err != nil {', 'if err := p.MatchesEffect(e); false && err != nil {'),
    ("committed_version", "document.go", "TestRejectsInconsistentDomainData/effect_version", 'effect.Replay(d.Effect.Identity, d.Journal, d.Effect.Version)', 'effect.Replay(d.Effect.Identity, d.Journal, int64(len(d.Journal)))'),
    ("duplicate", "strict.go", "TestRejectsAmbiguousJSON/duplicate", 'if !ok || !exists || seen[name] {', 'if !ok || !exists {'),
    ("missing", "strict.go", "TestRejectsAmbiguousJSON/missing", 'if len(seen) != len(fields) {', 'if false && len(seen) != len(fields) {'),
    ("case_fold", "strict.go", "TestRejectsAmbiguousJSON/case", 'field, exists := fields[name]', 'field, exists := fields[name]\n\t\t\tif !exists { for n, t := range fields { if strings.EqualFold(n, name) { name, field, exists = n, t, true; break } } }'),
    ("raw_utf8", "strict.go", "TestRejectsAmbiguousJSON/invalid_utf8", 'if !utf8.Valid(data) {', 'if false && !utf8.Valid(data) {'),
    ("unicode_escapes", "strict.go", "TestRejectsAmbiguousJSON/high_surrogate", 'if err := unicodeEscapes(data); err != nil {', 'if err := unicodeEscapes(data); false && err != nil {'),
    ("source_unicode", "document.go", "TestEncodeRejectsUnicodeLoss/invalid_utf8", 'if err := sourceStrings(reflect.ValueOf(d)); err != nil {', 'if err := sourceStrings(reflect.ValueOf(d)); false && err != nil {'),
    ("permissive_json", "document.go", "TestRejectsAmbiguousJSON/unknown", 'if err := strictDecode(data, &d); err != nil {', 'if err := json.Unmarshal(data, &d); err != nil {'),
    ("null_boolean", "strict.go", "TestRejectsAmbiguousJSON/null_scalar", 'if _, ok := tok.(bool); !ok {', 'if _, ok := tok.(bool); false && !ok {'),
    ("empty_completion", "document.go", "TestRejectsInconsistentDomainData/empty_completion", 'if *d.Record == (app.WitnessFinalizationRecord{}) {', 'if false && *d.Record == (app.WitnessFinalizationRecord{}) {'),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    paths = [Path(__file__).resolve(), TRANSPORT, ROOT / "go.mod"]
    paths += sorted((ROOT / "internal/aprime").rglob("*.go"))
    paths += sorted((ROOT / PKG).rglob("*.go"))
    paths += sorted((ROOT / PKG / "testdata").glob("*.json"))
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in paths}


def go_run(out, name, selector=None, extra_env=None, overlay=None):
    command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-json"]
    if overlay:
        command += ["-overlay", str(overlay)]
    if selector:
        command += ["-run", "/".join("^" + p + "$" for p in selector.split("/"))]
    command += ["./" + PKG]
    env = dict(os.environ, GOCACHE="/tmp/diplom-go-cache")
    # Do not inherit an unrelated fixture export/import mode from the caller.
    env.pop("APRIME_CODEC_EXPORT_DIR", None)
    env.pop("APRIME_CODEC_IMPORT_DIR", None)
    env.update(extra_env or {})
    started = time.monotonic()
    p = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=90)
    (out / (name + ".jsonl")).write_text(p.stdout)
    (out / (name + ".stderr.txt")).write_text(p.stderr)
    events = [json.loads(line) for line in p.stdout.splitlines()]
    tests_failed = [e["Test"] for e in events if e.get("Action") == "fail" and "Test" in e]
    raw = p.stdout + p.stderr
    base.require(not any(token in raw for token in ["[build failed]", "WARNING: DATA RACE", "panic:", "test timed out"]), "Go setup/race failure")
    base.require(not any(e.get("Action") == "skip" for e in events), "codec tests skipped")
    return {"name": name, "command": command, "exit_code": p.returncode, "seconds": time.monotonic() - started,
            "tests_failed": tests_failed,
            "tests_passed": [e["Test"] for e in events if e.get("Action") == "pass" and "Test" in e],
            "stdout_sha256": sha(p.stdout.encode()), "stderr_sha256": sha(p.stderr.encode())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = sources()
    for path in before:
        dest = out / "sources" / (path + ".snapshot")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((ROOT / path).read_bytes())
    (out / "snapshots.json").write_text(json.dumps(before, indent=2) + "\n")
    exported, returned = out / "exported", out / "returned"
    exported.mkdir()
    returned.mkdir()
    stand, session = base.Stand(out), None
    report = {"accepted": False, "base": "ebb01e0", "sources_before": before, "mutants": [], "sql": []}
    wall, mono = time.time(), time.monotonic()
    try:
        report["go_version"] = subprocess.check_output(["go", "version"], text=True).strip()
        report["baseline"] = go_run(out, "baseline", extra_env={"APRIME_CODEC_EXPORT_DIR": str(exported)})
        base.require(report["baseline"]["exit_code"] == 0, "codec baseline failed")
        docs = sorted(exported.glob("*.json"))
        base.require(len(docs) == 16, "fixture set incomplete")
        stand.up()
        report["postgres_version"], report["image"] = stand.version, base.IMAGE
        stand.script("postgres", "CREATE DATABASE a_prime_test_codec; CREATE ROLE codec_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;")
        stand.script("a_prime_test_codec", "CREATE SCHEMA codec_fixture; REVOKE ALL ON SCHEMA codec_fixture FROM PUBLIC; "
                     "CREATE TABLE codec_fixture.documents(name text PRIMARY KEY, body jsonb NOT NULL); "
                     "GRANT USAGE ON SCHEMA codec_fixture TO codec_reader; GRANT SELECT ON codec_fixture.documents TO codec_reader;")
        for doc in docs:
            stand.script("a_prime_test_codec", "INSERT INTO codec_fixture.documents VALUES(" + base.literal(doc.stem) + "," + base.literal(doc.read_text()) + "::jsonb);")
        session = base.Session(stand, "a_prime_test_codec", "codec_reader", report["sql"])
        session.ok("BEGIN READ ONLY;")
        report["documents"] = []
        for doc in docs:
            actual = session.value("SELECT body::text FROM codec_fixture.documents WHERE name=" + base.literal(doc.stem) + ";")
            base.require(json.loads(actual) == json.loads(doc.read_text()), "JSONB changed exact fixture metadata")
            (returned / doc.name).write_text(actual + "\n")
            report["documents"].append({"name": doc.stem, "input_sha256": sha(doc.read_bytes()), "output_sha256": sha((actual + "\n").encode())})
        session.ok("COMMIT;")
        session.expect("UPDATE codec_fixture.documents SET body='null'::jsonb;", "42501", "permission denied", "codec reader changed fixture documents")
        base.require(session.value("SELECT count(*) FROM codec_fixture.documents;") == "16", "reader created/deleted fixtures")
        report["jsonb"] = go_run(out, "jsonb", "TestDocumentRoundTrip", {"APRIME_CODEC_IMPORT_DIR": str(returned)})
        base.require(report["jsonb"]["exit_code"] == 0, "JSONB cannot materialize exact Go fixtures")
        session.close()
        session = None
        report["cleanup"] = stand.down()
        base.require(report["cleanup"], "disposable stand cleanup failed")
        for name, file, selector, needle, replacement in MUTANTS:
            path = ROOT / PKG / file
            source = path.read_text()
            base.require(source.count(needle) == 1, "mutation anchor not unique: " + name)
            changed = source.replace(needle, replacement)
            (out / (name + ".diff")).write_text("".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True), fromfile=str(path.relative_to(ROOT)), tofile=name + ".go")))
            with tempfile.TemporaryDirectory(prefix="aprime-codec-variant-") as temp:
                tmp = Path(temp)
                substitute = tmp / file
                substitute.write_text(changed)
                overlay = tmp / "overlay.json"
                overlay.write_text(json.dumps({"Replace": {str(path): str(substitute)}}))
                result = go_run(out, name, selector, overlay=overlay)
            raw = (out / (name + ".jsonl")).read_text()
            diagnostic = "opaque string normalized during Encode" if name == "source_unicode" else "accepted invalid document or exposed partial snapshot"
            base.require(result["exit_code"] == 1 and selector in result["tests_failed"] and diagnostic in raw, "mutant survived or failed for wrong reason: " + name)
            result.update({"killed": True, "selector": selector, "diagnostic": diagnostic, "source_sha256": sha(changed.encode())})
            report["mutants"].append(result)
        report["accepted"] = True
    except Exception as exc:
        report["error"] = repr(exc)
        raise
    finally:
        if session is not None:
            session.close()
        if "cleanup" not in report:
            report["cleanup"] = stand.down()
        report["commands"] = stand.commands
        report["sources_after"] = sources()
        report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
        report["seconds"] = time.monotonic() - mono
        report["host_suspended"] = abs((time.time() - wall) - report["seconds"]) > 5
        report["accepted"] &= report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"accepted": report["accepted"], "documents": len(report["documents"]), "mutants": len(report["mutants"]), "seconds": report["seconds"], "cleanup": report["cleanup"]}))
    if not report["accepted"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

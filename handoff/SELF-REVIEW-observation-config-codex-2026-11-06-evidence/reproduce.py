#!/usr/bin/env python3
"""Reproduce configuration RED/GREEN and four named semantic mutants offline.

Uses the actual config loader/test files, without the pgx composition dependency.
Temporary copies stay under the root module for Go's internal-import rules. No
network, credentials, database, Kubernetes or historical packet writes occur.
This is author self-review; full-process compilation is a separate gate.
"""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PACKET = Path(__file__).resolve().parent
SOURCE = ROOT / "internal/aprime/bootstrap/observation"
MUTANTS = [
    ("duplicate", " || seen[key]", "", "duplicate_login"),
    ("case-fold", "field := dst.FieldByName(key)", """field := dst.FieldByName(key)
        if !field.IsValid() {
            for i := 0; i < dst.NumField(); i++ {
                if strings.EqualFold(dst.Type().Field(i).Name, key) {
                    field = dst.Field(i)
                    break
                }
            }
        }""", "tls_alias"),
    ("null", 'bytes.Equal(raw, []byte("null"))', "false", "null_credentials"),
    ("utf8", "!utf8.Valid(data)", "false && !utf8.Valid(data)", "invalid_utf8"),
]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def inputs():
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [SOURCE / "config.go", SOURCE / "config_test.go", SOURCE / "run.go",
                         PACKET / "before/config.go.snapshot", PACKET / "before/run.go.snapshot"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    output = parser.parse_args().output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    environment = dict(os.environ, GOTOOLCHAIN="local", GOPROXY="off", GOSUMDB="off",
                       GOCACHE="/tmp/diplom-go-cache")
    before = inputs()
    results = []

    def run(label, command, cwd):
        completed = subprocess.run(command, cwd=cwd, env=environment, capture_output=True,
                                   text=True, timeout=60)
        record = dict(command=command, cwd=str(cwd), exit_code=completed.returncode,
                      stdout=completed.stdout, stderr=completed.stderr)
        (output / (label + ".json")).write_text(json.dumps(record, indent=2) + "\n")
        results.append(dict(name=label, exit_code=completed.returncode))
        return record

    version = run("go-version", ["go", "version"], ROOT)
    require(version["exit_code"] == 0, "Go unavailable")
    source = (SOURCE / "config.go").read_text()
    with tempfile.TemporaryDirectory(prefix=".observation-config-", dir=ROOT) as temporary:
        scratch = Path(temporary)
        (scratch / "config_test.go").write_bytes((SOURCE / "config_test.go").read_bytes())
        (scratch / "config.go").write_bytes((PACKET / "before/config.go.snapshot").read_bytes())
        red = run("red", ["go", "test", "-buildvcs=false", "-count=1", "-v", "config.go", "config_test.go"], scratch)
        require(red["exit_code"] == 1 and red["stdout"].count("ambiguous authority accepted:") == 12,
                "baseline did not reproduce all twelve ambiguity cases")
        green = run("green", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", "config.go", "config_test.go"], SOURCE)
        require(green["exit_code"] == 0, "current config tests failed")
        vet = run("vet", ["go", "vet", "-buildvcs=false", "config.go", "config_test.go"], SOURCE)
        require(vet["exit_code"] == 0, "config vet failed")
        for name, old, new, oracle in MUTANTS:
            require(source.count(old) == 1, "mutant anchor changed: " + name)
            changed = source.replace(old, new)
            if name == "case-fold":
                changed = changed.replace('"reflect"', '"reflect"\n "strings"')
            (scratch / "config.go").write_text(changed)
            diff = difflib.unified_diff(source.splitlines(True), changed.splitlines(True),
                                        fromfile="config.go", tofile="mutant-" + name + ".go")
            (output / ("mutant-" + name + ".diff")).write_text("".join(diff))
            result = run("mutant-" + name, ["go", "test", "-buildvcs=false", "-count=1", "-run",
                         "^TestConfigRejectsAmbiguousAuthority$/^" + oracle + "$", "config.go", "config_test.go"], scratch)
            require(result["exit_code"] == 1 and "ambiguous authority accepted:" in result["stdout"]
                    and "[build failed]" not in result["stdout"] + result["stderr"],
                    "semantic mutant survived: " + name)
    original = (PACKET / "before/run.go.snapshot").read_text()
    current = (SOURCE / "run.go").read_text()
    require(original[original.index("func Run("):original.index("\nfunc readConfig(")].rstrip()
            == current[current.index("func Run("):].rstrip(), "Run wiring changed")
    require(before == inputs(), "review inputs changed")
    report = dict(accepted=True, independent_review=False, scope="config-file-loader-only",
                  sources=before, sources_unchanged=True, run_body_unchanged=True,
                  semantic_mutants_killed=4, checks=results)
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: value for key, value in report.items() if key != "sources"}))


if __name__ == "__main__":
    main()

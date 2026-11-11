#!/usr/bin/env python3
"""Check named semantic oracles on disposable source copies, using Docker only.

This developer self-review does not edit the working implementation or historical
packets. A compile error never counts as a killed mutant: the named subtest must
run and fail for the expected semantic assertion. No broad audit is invoked.
"""

import argparse
import difflib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("release_check", HERE / "check.py")
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)
ROOT = HERE.parents[1]
APP = "internal/aprime/application/releaseauth/service.go"
CODEC = "internal/aprime/adapters/releasecrypto/verify.go"
DSSE = "internal/aprime/adapters/dsse/envelope.go"

# Each entry removes one meaningful rule, with its specific counterexample. The
# positive revision case also detects accidental over-restriction, not only bypass.
MUTANTS = [
    ("domain", APP, "c.ControlDomainID != e.ControlDomainID || ", "", "TestEveryReleaseBinding/domain", "foreign signed release accepted"),
    ("canonicalization", APP, "c.CanonicalizationVersion != e.CanonicalizationVersion ||", "false ||", "TestEveryReleaseBinding/canonicalization", "foreign signed release accepted"),
    ("principal", APP, "c.Principal != a.Principal || ", "", "TestEveryReleaseBinding/principal", "foreign signed release accepted"),
    ("request", APP, "c.ClientRequestID != e.ClientRequestID || ", "", "TestEveryReleaseBinding/request", "foreign signed release accepted"),
    ("purpose", APP, 'a.Purpose != "release_authority"', 'a.Purpose == ""', "TestTrustAndClockFailClosed/purpose", "trust/time refusal lost"),
    ("stale-time", APP, "now, err = s.clock.Now(ctx)", "now, err = now, nil", "TestTrustAndClockFailClosed/during-verify", "trust/time refusal lost"),
    ("duplicate", CODEC, "if _, duplicate := fields[key]; duplicate {", "if _, duplicate := fields[key]; duplicate && false {", "TestSignedMalformedStatementsRefuse/duplicate", "ambiguous signed statement accepted"),
    ("alias", CODEC, "if field != key && strings.EqualFold(field, key) {\n\t\t\t\treturn nil, ErrEncoding\n\t\t\t}", "if field != key && strings.EqualFold(field, key) {\n\t\t\t\tkey = field\n\t\t\t}", "TestSignedMalformedStatementsRefuse/alias", "ambiguous signed statement accepted"),
    ("crypto-bypass", DSSE, "if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) {", "if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) || len(signature) == ed25519.SignatureSize {", "TestEnvelopeBindingAndKey/key", "wrong byte/key binding accepted"),
    ("config-source-equality", APP, "!revision.MatchString(c.IntentRevision)", "c.IntentRevision != e.SourceRevision || !revision.MatchString(c.IntentRevision)", "TestSignedConfigRevisionIsNotSourceRevision", "signed config revision lost"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new evidence directory")
    parser.add_argument("--image", default="golang:latest", help="cached ordinary Docker image")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    run = checker.Run(output, args.image)
    records = []
    try:
        info = json.loads(run.require(["docker", "image", "inspect", args.image]))[0]
        run.image = info["Id"]
        distro = run.checked_container([], ["cat", "/etc/os-release"])
        if "alpine" in distro.lower():
            raise ValueError("Alpine is outside the owner's selected Docker profile")
        with tempfile.TemporaryDirectory(prefix="aprime-release-mutants-") as temporary:
            temporary = Path(temporary)
            original, cache = temporary / "original", temporary / "cache"
            original.mkdir()
            cache.mkdir()
            for filename in ("go.mod", "go.sum"):
                shutil.copy2(ROOT / filename, original / filename)
            for directory in ("internal/aprime/target", "internal/aprime/application/signature",
                    "internal/aprime/application/releaseauth", "internal/aprime/adapters/releasecrypto", "internal/aprime/adapters/dsse"):
                shutil.copytree(ROOT / directory, original / directory)
            env = ["GOTOOLCHAIN=local", "GOPROXY=off", "GOSUMDB=off", "GOMODCACHE=/tmp/modules", "GOCACHE=/cache", "CGO_ENABLED=0"]
            # A matching unmodified baseline must pass in the same environment.
            run.checked_container([(original, "/src", True), (cache, "/cache", False)],
                ["go", "test", "-buildvcs=false", "-count=1", "./internal/aprime/application/releaseauth", "./internal/aprime/adapters/releasecrypto"], env=env, work="/src")
            for name, filename, old, new, test, assertion in MUTANTS:
                source = temporary / name
                shutil.copytree(original, source)
                path = source / filename
                before = path.read_text()
                if before.count(old) != 1:
                    raise RuntimeError(f"mutation anchor is not unique: {name}")
                after = before.replace(old, new, 1)
                path.write_text(after)
                package = "./internal/aprime/application/releaseauth" if filename == APP else "./internal/aprime/adapters/releasecrypto"
                selection = "/".join("^" + part + "$" for part in test.split("/"))
                result = run.container([(source, "/src", True), (cache, "/cache", False)],
                    ["go", "test", "-buildvcs=false", "-count=1", "-json", "-run", selection, package], env=env, work="/src")
                events = [json.loads(line) for line in result["stdout"].splitlines()]
                ran = any(e.get("Action") == "run" and e.get("Test") == test for e in events)
                failed = any(e.get("Action") == "fail" and e.get("Test") == test for e in events)
                killed = result["exitCode"] == 1 and ran and failed and assertion in result["stdout"]
                records.append(dict(name=name, file=filename, test=test, killed=killed, commandIndex=len(run.commands)-1,
                    originalDigest=checker.digest(before.encode()), mutantDigest=checker.digest(after.encode())))
                (output / (name + ".diff")).write_text("".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile=filename, tofile=filename)))
                print(f"{name}: {'KILLED' if killed else 'SURVIVED/INVALID'}", flush=True)
                if not killed:
                    raise RuntimeError(f"semantic mutant was not killed: {name}")
    finally:
        clean = run.command(["docker", "ps", "-a", "--filter", "label=" + run.label, "--format", "{{.Names}}"])
        names = clean["stdout"].split()
        if names:
            run.command(["docker", "rm", "--force"] + names)
            clean = run.command(["docker", "ps", "-a", "--filter", "label=" + run.label, "--format", "{{.Names}}"])
        good = len(records) == len(MUTANTS) and all(item["killed"] for item in records) and clean["exitCode"] == 0 and not clean["stdout"]
        report = dict(passed=good, cleanup=clean["exitCode"] == 0 and not clean["stdout"], imageID=run.image, mutants=records, commands=run.commands)
        (output / "report.json").write_bytes(checker.encoded(report, pretty=True))
    if not good:
        raise SystemExit(1)
    print(f"PASS: {len(records)}/{len(MUTANTS)} semantic mutants killed", flush=True)


if __name__ == "__main__":
    main()

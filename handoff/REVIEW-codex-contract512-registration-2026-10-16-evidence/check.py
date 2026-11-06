#!/usr/bin/env python3
"""Check frozen contract/RG review scope and canonical identity byte vectors."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sections(text):
    parts = re.split(r"(?m)^## (\d+)\. ", text)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def main():
    inputs = json.loads((HERE / "inputs.json").read_text())
    for name, expected in inputs["reviewed"].items():
        snapshot = HERE / ("sql-check.py.snapshot" if name.endswith("check.py") else Path(name).name)
        assert digest(snapshot) == expected, name
        if name.endswith("DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md") or name.endswith("CLUSTER-REGISTRATION-claude-2026-10-16.md"):
            assert digest(ROOT / name) == expected, ("peer document changed", name)
    contract = (HERE / "DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md").read_text()
    rg = (HERE / "CLUSTER-REGISTRATION-claude-2026-10-16.md").read_text()
    previous = (ROOT / "handoff/REVIEW-codex-contract511-2026-10-16-evidence/reviewed.md").read_text()
    before, after = sections(previous), sections(contract)
    assert before.keys() == after.keys()
    assert {s for s in before if before[s] != after[s]} == {"1", "2", "9"}
    assert before["7"] == after["7"] and "store_uuid uuid not null unique" in after["7"].lower()
    for number in [21, 22, 23]:
        assert f"К{number}" in contract and f"К{number}" in rg
    assert all(f"RG-{number:02d}" in rg for number in range(1, 9))
    assert all(f"RG-T{number}" in rg for number in range(1, 15))
    assert "SuspendUntrusted" in rg and "ConsumeDispatchUse" in rg and "roster_version" in rg
    store = "00000000-0000-4000-8000-000000000001"
    physical = "00000000-0000-4000-8000-000000000002"
    vectors = []
    for domain_store, cluster in [(store, physical), (physical, physical), (store, store)]:
        raw = ("a-prime/physical-cluster/v1\n" + domain_store + "\n" + cluster).encode("ascii")
        value = hashlib.sha256(raw).hexdigest()
        external = subprocess.run(["openssl", "dgst", "-sha256"], input=raw, capture_output=True)
        assert external.returncode == 0 and external.stdout.decode().split()[-1] == value
        vectors.append({"store_uuid": domain_store, "physical_cluster_id": cluster,
                        "bytes_hex": raw.hex(), "clusterIdentity": "sha256:" + value})
    assert len({v["clusterIdentity"] for v in vectors}) == 3
    assert all(line == line.rstrip() for line in contract.splitlines())
    output = {"accepted": True, "contract": "5.12", "registration": 3,
              "changed_sections_after_511": [1, 2, 9], "section7_unchanged": True,
              "codec_vectors_only": vectors, "registration_runtime_tests": "NOT RUN",
              "peer_documents_unchanged": True}
    (HERE / "checks.json").write_text(json.dumps(output, indent=2) + "\n")
    print("Contract 5.12/RG rev3: scope/hashes/bindings and 3 canonical identity vectors verified")


if __name__ == "__main__":
    main()

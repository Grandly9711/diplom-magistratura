#!/usr/bin/env python3
"""Audit read-only contract inputs, canonical byte vectors and textual scope.

This checks saved documents and local references; it executes no registration
DDL, grant, transition or Kubernetes request and makes no runtime claim.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONTRACT = "handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md"
REGISTRATION = "handoff/CLUSTER-REGISTRATION-claude-2026-10-16.md"


def read(path):
    return json.loads(path.read_text())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sections(text):
    positions = list(re.finditer(r"(?m)^## (\d+)\.", text))
    return {int(m[1]): text[m.start():positions[i+1].start() if i+1 < len(positions) else len(text)]
            for i, m in enumerate(positions)}


def changed(before, after):
    a, b = sections(before), sections(after)
    assert a.keys() == b.keys()
    return sorted(k for k in a if a[k] != b[k])


def markdown_links(path, base):
    checked = 0
    text = path.read_text(encoding="utf-8")
    assert "\ufffd" not in text
    assert all(line == line.rstrip() for line in text.splitlines()), path
    for match in re.finditer(r"\]\(([^)]+)\)", text):
        target = match[1].strip().strip("<>").split("#", 1)[0]
        if not target or re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            continue
        assert (base / unquote(target)).exists(), (path, target)
        checked += 1
    return checked


def main():
    (HERE / "checks.json").write_text('{"accepted": false, "state": "auditing"}\n')
    inputs = read(HERE / "inputs.json")
    texts = {}
    for path, expected in inputs["reviewed"].items():
        snapshot = HERE / Path(path).name
        assert digest(snapshot.read_bytes()) == expected, path
        before = HERE / ("before-" + Path(path).name)
        assert subprocess.check_output(["git", "show", inputs["base"] + ":" + path], cwd=ROOT) == before.read_bytes()
        texts[path] = snapshot.read_text()
    contract, registration = texts[CONTRACT], texts[REGISTRATION]
    original_changed = changed((HERE / ("before-" + Path(CONTRACT).name)).read_text(), contract)
    assert original_changed == [1, 2, 7, 11], original_changed
    old = sections((HERE / ("before-" + Path(CONTRACT).name)).read_text())
    current = sections(contract)
    physical = current[7].split("\nphysical_clusters(", 1)[1].split("\n\nplacements(", 1)[0]
    assert "cluster_identity text not null unique" in physical
    assert "state text not null default 'active'" in physical
    assert "check (state in ('active', 'retired'))" in physical
    assert "roster_version" not in physical and "cluster_generation" not in physical
    for key in ["unique (control_domain_id, physical_cluster_id, namespace, deployment_name)",
                "unique (control_domain_id, scope_id)",
                "references coordination_scopes (control_domain_id, scope_id)",
                "foreign key (control_domain_id, physical_cluster_id)", "references physical_clusters"]:
        assert key in old[7] and key in current[7], key
    assert "store_uuid uuid not null unique" in current[7]
    assert "только для регистрации в состоянии `active`" in current[7]
    assert "закрытом gate и доказанном завершении late-set, под блокировкой gate" in current[7]
    assert "никогда не используется повторно" in registration
    assert "Регистрацию можно перевести в Retired только при закрытом gate и доказанном завершении late-set" in registration
    assert "её история, gate и markers сохраняются" in registration
    assert "64 символа в нижнем регистре" in registration
    assert "64 hex-символа в нижнем регистре" in current[2]
    assert '"a-prime/physical-cluster/v1\\n" + store_uuid + "\\n" + physical_cluster_id' in registration
    sql = (ROOT / "sql/dispatchgate/001_gate.sql").read_text()
    gate = sql.split("CREATE TABLE aprime_gate.gates (", 1)[1].split("\n);", 1)[0]
    for field in ["roster_version", "cluster_generation"]:
        assert field + " bigint NOT NULL DEFAULT 1" in gate
    consume = sql.split("CREATE FUNCTION aprime_gate_api.consume_dispatch_use(", 1)[1].split("COMMENT ON FUNCTION", 1)[0]
    assert consume.index("FOR UPDATE") < consume.index("m.roster_version IS DISTINCT FROM g.roster_version")
    assert "m.cluster_generation IS DISTINCT FROM g.cluster_generation" in consume
    spec = (ROOT / "handoff/DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md").read_text()
    for field in ["roster_version", "cluster_generation"]:
        assert f"| `{field}` |" in spec
    vectors = read(ROOT / "handoff/REVIEW-codex-contract512-registration-2026-10-16-evidence/checks.json")["codec_vectors_only"]
    for vector in vectors:
        store, cluster = vector["store_uuid"], vector["physical_cluster_id"]
        assert str(uuid.UUID(store)) == store and str(uuid.UUID(cluster)) == cluster
        data = ("a-prime/physical-cluster/v1\n" + store + "\n" + cluster).encode("ascii")
        assert data.hex() == vector["bytes_hex"]
        calculated = "sha256:" + hashlib.sha256(data).hexdigest()
        external = subprocess.run(["openssl", "dgst", "-sha256"], input=data, capture_output=True, check=True)
        assert external.stdout.decode().split()[-1] == calculated[7:]
        assert calculated == vector["clusterIdentity"] and re.fullmatch(r"sha256:[0-9a-f]{64}", calculated)
    updates = read(HERE / "updates/inputs.json")
    updated = {}
    for path, expected in updates["reviewed"].items():
        snapshot = HERE / "updates" / Path(path).name
        assert digest(snapshot.read_bytes()) == expected
        assert digest((ROOT / path).read_bytes()) == expected, ("peer updated since snapshot", path)
        updated[path] = snapshot.read_text()
    update_changed = changed(contract, updated[CONTRACT])
    assert update_changed == [1, 9], update_changed
    assert sections(updated[CONTRACT])[7] == current[7]
    for phrase in ["К24 — принят", "**Без CAS по `gate_version`.**", "**Вход — типизированное наблюдение:**",
                   "**PEP Executor отказывает локально**", "**Открывает только platform-роль**",
                   "deployments/scale", "deployments/status", "deployments/*"]:
        assert phrase in updated[CONTRACT], phrase
    # A textual, reproducible status inconsistency; no inferred runtime exploit.
    assert "Открыт вопрос владельцу SR-01" in updated[CONTRACT]
    links = 0
    for path in [CONTRACT, REGISTRATION]:
        links += markdown_links(HERE / Path(path).name, ROOT / "handoff")
        links += markdown_links(HERE / "updates" / Path(path).name, ROOT / "handoff")
    report = ROOT / "handoff/REVIEW-codex-contract513-registration4-2026-10-16.md"
    links += markdown_links(report, report.parent)
    diff = subprocess.run(["git", "diff", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert diff.returncode == 0, diff.stdout + diff.stderr
    output = {"accepted": True, "contract": "5.13", "registration": 4,
              "original_supplied_sha256_match": True, "original_changed_sections": original_changed,
              "concurrent_update_changed_sections": update_changed,
              "concurrent_update_sha256": updates["reviewed"],
              "physical_cluster_versions_only_in_gate": True, "c2_c3_c4_preserved": True,
              "codec_vectors_only": vectors, "openssl_crosscheck": True,
              "active_retired_runtime_tests": "NOT RUN", "k24_runtime_tests": "NOT RUN",
              "peer_documents_unchanged_since_update_snapshot": True,
              "local_markdown_links_checked": links,
              "nonblocking_findings": ["CR513-01: stale SR-01 owner-question status after K24"]}
    (HERE / "checks.json").write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    print("Contract 5.13/RG4: hashes, C2/C3/C4, gate versions, 3 byte vectors and K24 delta verified; runtime NOT RUN")


if __name__ == "__main__":
    main()

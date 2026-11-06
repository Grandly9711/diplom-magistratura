#!/usr/bin/env python3
"""Validate the read-only contract snapshot and scope of revision 5.11."""

import hashlib
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sections(text):
    matches = list(re.finditer(r"(?m)^## (\d+)\.", text))
    return {m[1]: text[m.start():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            for i, m in enumerate(matches)}


def main():
    inputs = json.loads((HERE / "inputs.json").read_text())
    path = ROOT / "handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md"
    assert digest(path) == inputs["reviewed_contract_sha256"] == digest(HERE / "reviewed.md")
    assert digest(HERE / "before.md") == inputs["old_contract_sha256"]
    old, new = sections((HERE / "before.md").read_text()), sections(path.read_text())
    assert old.keys() == new.keys() and len(new) >= 10
    assert all(old[k] == new[k] for k in old if k != "7")
    for required in ["store_uuid uuid not null unique", "primary key (control_domain_id, physical_cluster_id)",
                     "unique (control_domain_id, physical_cluster_id, namespace, deployment_name)",
                     "references coordination_scopes (control_domain_id, scope_id)",
                     "unique (control_domain_id, scope_id)"]:
        assert required in new["7"]
    assert "cluster_identity text" not in re.sub(r"--[^\n]*", "", new["7"])
    assert "CR-значение сначала разрешается через удостоверенную регистрацию" in new["7"]
    text = path.read_text(encoding="utf-8", errors="strict")
    assert not any(line.rstrip() != line for line in text.splitlines())
    result = {"accepted": True, "changed_numbered_sections": ["7"],
              "contract_sha256": digest(path), "read_only": True, "ddl_executed": False}
    (HERE / "checks.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Contract 5.11: only section 7 changed; C2/C3/C4 and store/domain uniqueness verified")


if __name__ == "__main__":
    main()

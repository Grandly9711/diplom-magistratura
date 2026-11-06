#!/usr/bin/env python3
"""Repeat the existing contract mutants and add the AP-01 Placement mutations."""

import importlib.util
from pathlib import Path


def main():
    source = Path("handoff/STORE-CONTRACT-codex-2026-10-08-evidence/run-mutants.py").resolve()
    spec = importlib.util.spec_from_file_location("store_contract_mutations", source)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    gate = (
        "\tfields := metadata.Target.Fields()\n"
        "\tif record.Placement != (app.Placement{ClusterIdentity: fields.ClusterIdentity,\n"
        "\t\tNamespace: fields.Namespace, Deployment: fields.Name}) {\n"
        "\t\treturn app.ErrSnapshot\n"
        "\t}\n"
    )
    runner.MUTANTS.append(("ignore-entire-placement-gate", [(gate, "")],
                           "placement-at-commit/cluster", "store admitted work through placement gate"))
    for name, field, placement_field in [
        ("cluster", "ClusterIdentity", "ClusterIdentity"),
        ("namespace", "Namespace", "Namespace"),
        ("deployment", "Name", "Deployment"),
    ]:
        runner.MUTANTS.append(("ignore-placement-" + name,
                              [(f"{placement_field}: fields.{field}", f"{placement_field}: record.Placement.{placement_field}")],
                              "placement-at-commit/" + name, "store admitted work through placement gate"))
    runner.main()


if __name__ == "__main__":
    main()

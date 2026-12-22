#!/usr/bin/env python3
"""Report declared Kubernetes and delivery entry points and dependency findings for this checkout.

Run on an ephemeral CI worker with PyYAML, govulncheck, cargo-audit and a CISA
KEV snapshot. The only inputs for asset discovery are local manifest files.
Reports describe declarations and scanner reachability, not live endpoints.
Exit 0 means the checks completed, 1 means an actionable finding or exposure change,
and 2 means coverage is incomplete.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

import yaml


ROOT = Path(__file__).resolve().parents[2]
go_modules = runpy.run_path(str(Path(__file__).with_name("go_modules.py")))["go_modules"]


def manifests(root):
    """List declared exposure from Kubernetes sources, preserving the declaring path."""
    rows = []
    files = sorted(p for p in (root / "k8s").rglob("*") if p.is_file() and
                   (p.suffix in (".yaml", ".yml", ".json") or p.name == "Kustomization"))
    for path in files:
        documents = yaml.safe_load_all(path.read_text(encoding="utf-8"))
        for doc in documents:
            if doc is None:
                continue
            if not isinstance(doc, dict):
                raise ValueError(f"expected a Kubernetes object in {path.relative_to(root)}")
            objects = doc.get("items", []) if doc.get("kind") == "List" else [doc]
            for obj in objects:
                kind = obj.get("kind")
                meta, spec = obj.get("metadata", {}), obj.get("spec", {})
                entry = dict(file=str(path.relative_to(root)), kind=kind, namespace=meta.get("namespace"),
                             name=meta.get("name"))
                if kind == "Service":
                    rows.append(dict(entry, type=spec.get("type", "ClusterIP"), externalIPs=spec.get("externalIPs", []),
                                     externalName=spec.get("externalName"), loadBalancerIP=spec.get("loadBalancerIP"),
                                     ports=[{k: p[k] for k in ("port", "protocol", "targetPort", "nodePort") if k in p}
                                            for p in spec.get("ports", [])]))
                elif kind in ("Ingress", "Gateway", "HTTPRoute", "TLSRoute", "TCPRoute", "UDPRoute", "GRPCRoute"):
                    hosts = [r["host"] for r in spec.get("rules", []) if isinstance(r, dict) and r.get("host")]
                    hosts.extend(spec.get("hostnames", []))
                    for tls in spec.get("tls", []):
                        hosts.extend(tls.get("hosts", []))
                    listeners = [{k: v for k, v in r.items() if k in ("hostname", "protocol", "port")}
                                 for r in spec.get("listeners", [])]
                    rows.append(dict(entry, hosts=sorted(set(hosts)), listeners=listeners, addresses=spec.get("addresses", [])))
                elif kind in ("Pod", "Deployment", "StatefulSet", "DaemonSet", "ReplicaSet", "Job", "CronJob"):
                    if kind == "CronJob":
                        spec = spec.get("jobTemplate", {}).get("spec", {})
                    pod = spec if kind == "Pod" else spec.get("template", {}).get("spec", {})
                    containers = pod.get("containers", []) + pod.get("initContainers", [])
                    ports = [{"port": p["hostPort"], "protocol": p.get("protocol", "TCP"), "hostIP": p.get("hostIP")}
                             for c in containers for p in c.get("ports", []) if p.get("hostPort")]
                    if ports or pod.get("hostNetwork"):
                        rows.append(dict(entry, hostNetwork=bool(pod.get("hostNetwork")), hostPorts=ports))
    if not files:
        raise ValueError("no Kubernetes manifest files")
    return {"source_files": len(files), "declarations": rows, "external_reachability": "unmeasured"}


def delivery_declarations(root):
    """Read published Compose ports, shared host networks and systemd listener declarations in delivery profiles."""
    directory = root / "scripts/docker-delivery"
    rows = []
    for file in sorted(directory.rglob("*compose.yaml")):
        compose = yaml.safe_load(file.read_bytes())
        for name, service in compose.get("services", {}).items():
            ports = service.get("ports", [])
            host_network = service.get("network_mode") == "host"
            if ports or host_network:
                rows.append(dict(kind="ComposeService", file=str(file.relative_to(root)),
                                 name=name, hostNetwork=host_network, ports=ports))
    for file in sorted(directory.rglob("*.socket")):
        section = ""
        listeners = {}
        for line in file.read_text().splitlines():
            line = line.strip()
            if line.startswith("[") and line.endswith("]"):
                section = line
                continue
            key, equal, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if section == "[Socket]" and equal and key in ("ListenStream", "ListenDatagram", "ListenSequentialPacket"):
                if value:
                    listeners.setdefault(key, []).append(value)
                else:
                    listeners.pop(key, None)
        if listeners:
            rows.append(dict(kind="SystemdSocket", file=str(file.relative_to(root)), listeners=listeners))
    return rows


def exposure_changes(declarations, expected):
    """Compare potential ingress declarations on disk with the project's reviewed baseline."""
    def external_candidate(row):
        if row["kind"] == "Service":
            return row["type"] in ("NodePort", "LoadBalancer") or bool(row["externalIPs"])
        return True  # Other emitted rows are routes, interfaces shared with the host, or listener declarations.
    def keyed(rows):
        return {json.dumps(r, sort_keys=True, ensure_ascii=False): r for r in rows}
    if not isinstance(expected, list) or any(not isinstance(r, dict) for r in expected):
        raise ValueError("expected a JSON list of reviewed declarations")
    actual = keyed(r for r in declarations if external_candidate(r))
    baseline = keyed(expected)
    return {"added": [actual[k] for k in sorted(actual.keys() - baseline.keys())],
            "removed": [baseline[k] for k in sorted(baseline.keys() - actual.keys())]}


def scanner(argv, cwd, output, accepted):
    """Keep each native report and diagnostics even when the scanner exits unsuccessfully."""
    with output.open("xb") as stdout, output.with_suffix(".stderr").open("xb") as stderr:
        env = {**os.environ, "GOWORK": "off"} if argv[0] == "govulncheck" else None
        proc = subprocess.run(argv, cwd=cwd, env=env, stdout=stdout, stderr=stderr, stdin=subprocess.DEVNULL,
                              timeout=600, check=False)
    if proc.returncode not in accepted:
        raise ValueError(f"{argv[0]} exited {proc.returncode}, see {output.with_suffix('.stderr').name}")
    return proc.returncode


def go_findings(text):
    """Read actionable and informational traces, ignoring OSV records for unaffected versions."""
    decoder = json.JSONDecoder()
    index = 0
    config = sbom = None
    advisories, levels = {}, {}
    while index < len(text):
        if text[index].isspace():
            index += 1
            continue
        row, index = decoder.raw_decode(text, index)
        if "config" in row:
            config = row["config"]
        if "SBOM" in row:
            sbom = row["SBOM"]
        if "osv" in row:
            osv = row["osv"]
            advisories[osv["id"]] = osv.get("aliases", [])
        if "finding" in row:
            finding = row["finding"]
            frame = finding["trace"][0]
            level = 3 if frame.get("function") else (2 if frame.get("package") else 1)
            key = (finding["osv"], frame["module"], frame.get("version"), finding.get("fixed_version"))
            levels[key] = max(levels.get(key, 0), level)
    if not config or config.get("scan_level") != "symbol" or not sbom or not sbom.get("modules"):
        raise ValueError("missing symbol scan configuration or SBOM")
    return [{"id": ident, "package": mod, "version": ver, "fixed": fixed,
             "level": ("module", "imported", "called")[level - 1], "aliases": advisories[ident]}
            for (ident, mod, ver, fixed), level in levels.items()]


def rust_findings(report):
    group = report["vulnerabilities"]
    if type(group["count"]) is not int or group["count"] != len(group["list"]) or group["found"] is not bool(group["list"]):
        raise ValueError("inconsistent cargo-audit report")
    return [{"id": item["advisory"]["id"], "aliases": item["advisory"].get("aliases", []),
             "package": item["package"]["name"], "version": item["package"]["version"],
             "fixed": item["versions"].get("patched", []), "level": "locked"} for item in group["list"]]


def load_kev(path):
    raw = path.read_bytes()
    data = json.loads(raw)
    ids = {entry["cveID"] for entry in data["vulnerabilities"]}
    if not ids or len(ids) != data["count"]:
        raise ValueError("empty or inconsistent KEV catalog")
    return ids, {"version": data["catalogVersion"], "released": data["dateReleased"],
                 "sha256": hashlib.sha256(raw).hexdigest()}


def summarize(report, catalog):
    """Classify scanner matches and exposure drift. Missing inputs take precedence over a clean result."""
    actionable = 0
    kev_count = 0
    for item in report["findings"]:
        item["kev"] = sorted(catalog.intersection([item["id"], *item["aliases"]])) if "kev" in report else None
        if item["level"] in ("called", "locked"):
            actionable += 1
            kev_count += bool(item["kev"])
            item["priority"] = "urgent" if item["kev"] else "patch-review"
        else:
            item["priority"] = "verify-reachability" if item["kev"] else "informational"
    drift = report.get("exposure_changes", {})
    changes = len(drift.get("added", [])) + len(drift.get("removed", []))
    code = 2 if report["errors"] else int(bool(actionable or changes))
    report["exit"] = code
    summary = (f"# Отчёт программы «NeGNU SHUE» за {report['checked_at'][:10]}\n\n"
               f"| Показатель | Значение |\n|---|---:|\n"
               f"| Завершённые проверки зависимостей | {len(report['checks'])} |\n"
               f"| Вызовы Go и совпадения Cargo.lock с бюллетенями | {actionable} |\n"
               f"| Из них в CISA KEV | {kev_count if 'kev' in report else 'нет данных'} |\n"
               f"| Изменения объявленных внешних точек | {changes if 'exposure_changes' in report else 'нет данных'} |\n"
               f"| Незавершённые проверки | {len(report['errors'])} |\n\n"
               "Сетевые данные относятся к исходным манифестам. Подробности и ошибки сохранены в report.json.\n")
    return code, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="new directory for reports")
    parser.add_argument("--kev", type=Path, required=True, help="official CISA catalog JSON")
    parser.add_argument("--go-db", type=Path, help="local Go vulnerability database")
    parser.add_argument("--rust-db", type=Path, help="local RustSec Git database")
    parser.add_argument("--exposure-baseline", type=Path,
                        default=Path(__file__).with_name("expected-exposure.json"))
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    report = {"checked_at": datetime.now(timezone.utc).isoformat(), "checks": [], "errors": {}, "findings": []}
    kev = set()
    errors = (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, yaml.YAMLError,
              subprocess.SubprocessError)
    try:
        report["revision"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                                     text=True, timeout=10).strip()
    except errors as err:
        report["errors"]["revision"] = str(err)
    try:
        kev, report["kev"] = load_kev(args.kev)
    except errors as err:
        report["errors"]["KEV"] = str(err)
    try:
        report["kubernetes"] = manifests(ROOT)
        report["delivery_declarations"] = delivery_declarations(ROOT)
        expected = json.loads(args.exposure_baseline.read_bytes())
        report["exposure_changes"] = exposure_changes(
            report["kubernetes"]["declarations"] + report["delivery_declarations"], expected)
    except errors as err:
        report["errors"]["declarations"] = str(err)
    for module in go_modules(ROOT):
        name = str(module.relative_to(ROOT))
        file = out / "go" / name / "govulncheck.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        flags = ["-db", args.go_db.resolve().as_uri()] if args.go_db else []
        if name.startswith(("internal/", "conformance/")):
            flags.append("-test")
        try:
            scanner(["govulncheck", "-json", *flags, "./..."], module, file, {0})
            report["findings"].extend(dict(f, source=name) for f in go_findings(file.read_text()))
            report["checks"].append(name)
        except errors as err:
            report["errors"][name] = str(err)
    locks = sorted((ROOT / "scripts").rglob("Cargo.lock"))
    if not locks:
        report["errors"]["Rust"] = "no laboratory lockfile"
    for i, lock in enumerate(locks):
        name = str(lock.relative_to(ROOT))
        file = out / f"rust-{i}.json"
        flags = ["--db", str(args.rust_db.resolve()), "--no-fetch"] if args.rust_db else []
        try:
            code = scanner(["cargo-audit", "audit", *flags, "--file", str(lock), "--json"], out, file, {0, 1})
            data = json.loads(file.read_bytes())
            hits = rust_findings(data)
            if code and not hits:
                raise ValueError("nonzero scanner exit without an advisory")
            report["findings"].extend(dict(f, source=name) for f in hits)
            report["checks"].append(name)
        except errors as err:
            report["errors"][name] = str(err)
    status, summary = summarize(report, kev)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    (out / "report.md").write_text(summary)
    print(summary, end="")
    return status


if __name__ == "__main__":
    sys.exit(main())

#!/bin/sh
# Fetch build dependencies inside the disposable builder, then let the caller disconnect its network.
set -eu
packet=/project/handoff/retain-2026-11-27
mkdir -p /tmp/tools /tmp/bin
python3 -I -B - "$packet" <<'PY'
from pathlib import Path
import hashlib, json, sys
p = Path(sys.argv[1])
with (p / "source.bundle").open("rb") as f:
    if hashlib.file_digest(f, "sha256").hexdigest() != json.loads((p / "provenance.json").read_bytes())["source_bundle_sha256"]:
        raise SystemExit("Retain source bundle differs")
PY
git clone --quiet --branch retain-linux-amd64 "$packet/source.bundle" /tmp/frozen
source_commit=$(python3 -I -B -c 'import json; print(json.load(open("/project/handoff/retain-2026-11-27/provenance.json"))["source_commit"])')
test "$(git -C /tmp/frozen rev-parse HEAD)" = "$source_commit"
for module in /tmp/frozen /tmp/frozen/internal/aprime/adapters/secureworkload /tmp/frozen/cmd/aprime-secureworkload-retain; do
    go -C "$module" mod download
done
(cd /tmp && GOBIN=/tmp/bin go install github.com/opencontainers/umoci/cmd/umoci@v0.5.1)
archive=/assets/envtest.tar.gz
if [ ! -f "$archive" ]; then
    archive=/tmp/envtest.tar.gz
    curl --fail --silent --show-error --location --retry 2 --max-time 300 \
        -o "$archive" https://github.com/kubernetes-sigs/controller-tools/releases/download/envtest-v1.37.0/envtest-v1.37.0-linux-amd64.tar.gz
fi
printf '%s  %s\n' f03faedfc68d2a78cee5cb02618bb44e7f67044f4c5fc957f72d3307fda61a9c "$archive" | sha256sum -c -
tar -xzf "$archive" -C /tmp/tools controller-tools/envtest/kubectl

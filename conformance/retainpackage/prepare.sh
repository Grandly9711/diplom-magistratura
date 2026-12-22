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
mkdir -p /tmp/tools/controller-tools/envtest
sh /project/conformance/gitopshealth/prepare-tool.sh kubectl /tmp/tools/controller-tools/envtest/kubectl /assets/kubectl /assets/envtest.tar.gz

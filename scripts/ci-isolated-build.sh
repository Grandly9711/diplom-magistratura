#!/usr/bin/env bash
set -euo pipefail
# An untrusted build runs only in the registered disposable agent. Public source
# and dependency cache are prepared by the operator; no cluster/registry/control
# credential or Docker socket is needed. The artifact is not NeGNU SHUE clearance.
[[ "$(id -u)" == 10001 ]] || { echo 'isolated build UID required' >&2; exit 1; }
/usr/local/bin/ci-probe inspect
[[ -d /fixture/project && -d /fixture/modcache ]] || { echo 'offline source/cache missing' >&2; exit 1; }
[[ -n "${WORKSPACE:-}" && "$WORKSPACE" == /workspace/* ]] || { echo 'private workspace required' >&2; exit 1; }
mkdir -p "$WORKSPACE"
cp -R /fixture/project/. "$WORKSPACE/"
cp -R /fixture/modcache "$WORKSPACE/modcache"
chmod -R u+w "$WORKSPACE/modcache"
export GOCACHE="$WORKSPACE/go-cache" GOMODCACHE="$WORKSPACE/modcache"
export GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local CGO_ENABLED=0
cd "$WORKSPACE"
go build -buildvcs=false -mod=readonly -o aprime-verify ./cmd/aprime-verify
./aprime-verify --help
echo 'isolated offline CLI build completed'

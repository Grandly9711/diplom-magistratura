#!/bin/sh
# Run the source gate, envtest and the Argo CD CLI in a disposable Linux/amd64
# container. Only the new report directory is writable on the host.
set -eu
profile=full
project=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd -P)
if [ "$#" -eq 2 ] && [ "$1" = "--retain-api" ]; then
    # The PostgreSQL experiment owns the parent and waits for this API.
    profile=retain
    mkdir -- "$2"
    reports=$(CDPATH= cd -- "$2" && pwd -P)
elif [ "$#" -eq 1 ] && [ "$1" = "--manifests-only" ]; then
    profile=manifests
elif [ "$#" -ne 0 ]; then
    echo 'usage: run-docker.sh [--manifests-only | --retain-api NEW_DIRECTORY]' >&2
    exit 2
fi
set --
if [ "$profile" = retain ]; then
    set -- --cidfile "$reports/stand.cid"
else
    mkdir -p "$project/tmp"
    reports=$(mktemp -d "$project/tmp/gitops-check-XXXXXX")
fi
for entry in "argocd:${APRIME_GITOPS_ARGOCD_FILE:-}" "envtest.tar.gz:${APRIME_GITOPS_ENVTEST_ARCHIVE:-}" \
             "etcd.tar.gz:${APRIME_GITOPS_ETCD_ARCHIVE:-}" "kubectl:${APRIME_GITOPS_KUBECTL_FILE:-}" \
             "kube-apiserver:${APRIME_GITOPS_APISERVER_FILE:-}"; do
    path=${entry#*:}
    [ -n "$path" ] || continue
    path=$(realpath -e -- "$path") || exit 2
    case "$path" in "$project"/*) ;; *) echo "expected an input inside the project" >&2; exit 2 ;; esac
    [ -f "$path" ] || { echo "expected a file at $path" >&2; exit 2; }
    set -- "$@" --mount "type=bind,src=$path,dst=/inputs/${entry%%:*},readonly"
done
printf 'Reports: %s\n' "$reports"
image=golang@sha256:5b84eb2e384a72edcde80ff00651b4236c44313cee5df7246c53d0d030aa8f5e
exec docker run --rm --init -i --platform linux/amd64 --cap-drop ALL --security-opt no-new-privileges \
    --label aprime.fixture=secureworkload-envtest --user "$(id -u):$(id -g)" \
    --mount "type=bind,src=$project,dst=/project,readonly" --tmpfs /project/tmp:rw,nosuid,nodev,mode=1777 \
    --mount "type=bind,src=$reports,dst=/reports" --workdir /project \
    --env GOPATH=/tmp/go --env GOMODCACHE=/tmp/go/pkg/mod --env GOCACHE=/tmp/build --env GOENV=off --env GOWORK=off \
    --env GOTELEMETRY=off --env GOTOOLCHAIN=local --env GOTMPDIR=/tmp --env XDG_CACHE_HOME=/tmp/cache --env KUBECONFIG=/dev/null \
    --env APRIME_CHECK_PROFILE="$profile" \
    "$@" "$image" sh -eu <<'CONTAINER'
mkdir -p /tmp/tools /tmp/build/bin
cd /tmp/tools
assets=/tmp/tools/controller-tools/envtest
prepare=/project/conformance/gitopshealth/prepare-tool.sh
mkdir -p "$assets"
if [ "$APRIME_CHECK_PROFILE" != manifests ]; then
    sh "$prepare" kube-apiserver "$assets/kube-apiserver" /inputs/kube-apiserver /inputs/envtest.tar.gz
    sh "$prepare" etcd "$assets/etcd" /inputs/etcd.tar.gz
fi
sh "$prepare" kubectl "$assets/kubectl" /inputs/kubectl /inputs/envtest.tar.gz
sh "$prepare" argocd /tmp/tools/argocd /inputs/argocd
{
    go version
    python3 --version
    "$assets/kubectl" version --client --output=json
    if [ "$APRIME_CHECK_PROFILE" != manifests ]; then
        "$assets/kube-apiserver" --version
        "$assets/etcd" --version
    fi
    /tmp/tools/argocd version --client --short
} > /reports/versions.txt
cd /project
if [ "$APRIME_CHECK_PROFILE" = retain ]; then
    for dir in . internal/aprime/adapters/secureworkload cmd/aprime-secureworkload-status; do
        (cd "$dir" && go mod download)
    done
    mkdir -p /reports/coordinate
    export GOPROXY=off APRIME_ENVTEST_ASSETS="$assets" APRIME_RETAIN_BARRIER=/reports/coordinate
    export APRIME_STORE_PUBLICATION_DIR=/reports/store-publication
    go -C internal/aprime/adapters/secureworkload test -buildvcs=false -mod=readonly -race -tags=envtest \
        -count=1 -timeout=240s -v -run '^TestStorePublicationEnvtest$' .
    python3 -I -B conformance/gitopshealth/check.py --argocd /tmp/tools/argocd \
        --retain-snapshots /reports/store-publication/capture > /reports/health.jsonl
    exit 0
fi
if [ "$APRIME_CHECK_PROFILE" = manifests ]; then
    cd internal/aprime/adapters/secureworkload
    go mod download
    result=0
    APRIME_KUBECTL="$assets/kubectl" APRIME_ARGOCD=/tmp/tools/argocd GOPROXY=off \
        go test -buildvcs=false -mod=readonly -tags=rehearsal -count=1 -v -run '^TestStatusRehearsalManifests$' . \
        > /reports/manifests.log 2>&1 || result=$?
    cat /reports/manifests.log
    if [ "$result" -ne 0 ]; then exit "$result"; fi
    cd /project
    mkdir /reports/manifests
    "$assets/kubectl" kustomize k8s/argocd/status-rehearsal/platform > /reports/manifests/platform.yaml
    "$assets/kubectl" kustomize k8s/argocd/status-rehearsal/workload > /reports/manifests/workload.yaml
    "$assets/kubectl" kustomize conformance/gitopshealth/testdata/argocd-settings > /reports/manifests/argocd-cm.yaml
    cp k8s/argocd/status-rehearsal/publisher-audit.yaml /reports/manifests/
    (cd /reports/manifests && sha256sum *.yaml > SHA256SUMS)
    exit 0
fi
for manifest in go.mod conformance/*/go.mod internal/aprime/adapters/secureworkload/go.mod cmd/aprime-secureworkload-status/go.mod cmd/aprime-secureworkload-retain/go.mod; do
    (cd "$(dirname "$manifest")" && go mod download)
done
go mod verify
# Local modules are source inputs. Verify downloaded dependencies without
# looking up the public verifier, publisher or command in a module registry.
mkdir /tmp/verify-workspace
(cd /tmp/verify-workspace && go work init /project /project/internal/aprime/adapters/secureworkload /project/cmd/aprime-secureworkload-status /project/cmd/aprime-secureworkload-retain)
(cd internal/aprime/adapters/secureworkload && GOWORK=/tmp/verify-workspace/go.work go mod verify)
(cd cmd/aprime-secureworkload-status && GOWORK=/tmp/verify-workspace/go.work go mod verify)
(cd cmd/aprime-secureworkload-retain && GOWORK=/tmp/verify-workspace/go.work go mod verify)
export GOPROXY=off
go build -buildvcs=false -mod=readonly -o /tmp/build/bin/ ./cmd/...
(cd cmd/aprime-secureworkload-status && go build -buildvcs=false -mod=readonly -o /tmp/build/bin/aprime-secureworkload-status .)
(cd cmd/aprime-secureworkload-retain && go build -buildvcs=false -mod=readonly -o /tmp/build/bin/aprime-secureworkload-retain .)
python3 -I -B scripts/check-aprime.py --output /reports/gate --envtest-assets "$assets" --argocd /tmp/tools/argocd
CONTAINER

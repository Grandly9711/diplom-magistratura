#!/bin/sh
# Build and stream the local lab into the disposable database container's tmpfs.
# stdout carries the tar stream. Tool diagnostics stay on stderr.
set -eu
kit=/tmp/inflight-kit
assets="$kit/controller-tools/envtest"
mkdir -p "$assets"
prepare=conformance/gitopshealth/prepare-tool.sh
sh "$prepare" kube-apiserver "$assets/kube-apiserver" /assets/kube-apiserver /assets/envtest.tar.gz
sh "$prepare" etcd "$assets/etcd" /assets/etcd.tar.gz
sh "$prepare" kubectl "$assets/kubectl" /assets/kubectl /assets/envtest.tar.gz
go version >&2
go build -buildvcs=false -mod=readonly -o "$kit/fixture" ./conformance/releaseadmission/fixture
go build -buildvcs=false -mod=readonly -o "$kit/executor" ./conformance/executor/process
go build -buildvcs=false -mod=readonly -o "$kit/" ./cmd/aprime-witness-capture ./cmd/aprime-observation-check ./cmd/aprime-observation-inspect
mod=internal/aprime/adapters/secureworkload
go -C "$mod" test -buildvcs=false -mod=readonly -tags=envtest -c -o "$kit/wire.test" .
go -C cmd/aprime-secureworkload-retain build -buildvcs=false -mod=readonly -o "$kit/retain" .
mkdir "$kit/testdata"
cp "$mod/testdata/secureworkload.yaml" "$kit/testdata/"
cp k8s/argocd/lifecycle-finalizer/policy.yaml "$kit/lifecycle-policy.yaml"
if [ "${1:-}" = measure-queue ]; then
    go -C cmd/aprime-secureworkload-retain test -buildvcs=false -mod=readonly -tags=envtest -c -o "$kit/retain-queue.test" .
    set -- retain-queue.test
fi
tar -C "$kit" -cf - "$@" fixture executor retain wire.test testdata lifecycle-policy.yaml controller-tools/envtest \
    aprime-witness-capture aprime-observation-check aprime-observation-inspect

#!/bin/sh
# Build and inspect the frozen source using container-private storage, then render local files.
set -eu
export PATH=/tmp/bin:$PATH
cd /project
tools=conformance/retainpackage
go version
umoci --version
kubectl=/tmp/tools/controller-tools/envtest/kubectl
"$kubectl" version --client
sh "$tools/build-oci.sh" /tmp/frozen /tmp/retain-oci
python3 -I -B "$tools/layout.py" /tmp/retain-oci > /reports/image.json
"$kubectl" kustomize k8s/argocd/retain-pair > /reports/manifests.yaml
CGO_ENABLED=0 go -C /tmp/frozen/cmd/aprime-secureworkload-retain build -mod=readonly -buildvcs=false \
    -o /tmp/read-manifests "/project/$tools/testdata/read-manifests.go"
/tmp/read-manifests < /reports/manifests.yaml > /reports/manifests.json
python3 -I -B "$tools/test-egress.py" "$kubectl" /tmp/read-manifests > /reports/egress.json
digest=$(python3 -I -B -c 'import json; print(json.load(open("/reports/image.json"))["manifest"])')
python3 -I -B "$tools/check-manifests.py" /reports/manifests.json "$digest" > /reports/replicas.json
python3 -I -B "$tools/test-manifests.py" /reports/manifests.json "$digest"
python3 -I -B "$tools/test-profiles.py" /tmp/retain-oci > /reports/profiles.json

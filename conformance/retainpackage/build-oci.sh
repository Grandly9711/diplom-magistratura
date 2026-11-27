#!/bin/sh
# Run in the Linux/amd64 builder. Only the new OCI layout leaves the work directory.
set -eu
test "$#" -eq 2 || { echo 'usage: build-oci.sh SOURCE_ROOT NEW_LAYOUT' >&2; exit 2; }
src=$(CDPATH= cd -- "$1" && pwd -P)
layout=$2
[ ! -e "$layout" ] || { echo 'layout already exists' >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export CGO_ENABLED=0 GOOS=linux GOARCH=amd64 GOENV=off GOWORK=off GOTOOLCHAIN=local GOTELEMETRY=off GOPROXY=off
go -C "$src/cmd/aprime-secureworkload-retain" build -trimpath -buildvcs=false -mod=readonly -o "$work/retain" .
chmod 0555 "$work/retain"
tar --format=ustar --mtime=@0 --owner=0 --group=0 --numeric-owner -C "$work" -cf "$work/layer.tar" retain
umoci init --layout "$layout"
umoci new --image "$layout:retain"
umoci raw add-layer --image "$layout:retain" --no-history --compress gzip "$work/layer.tar"
umoci config --image "$layout:retain" --created 1970-01-01T00:00:00Z --architecture amd64 --os linux \
    --config.user 65532:65532 --config.entrypoint /retain --no-history
umoci gc --layout "$layout"

#!/usr/bin/env bash
# Pipes the compiled binaries between disposable containers. The private
# floor, its keys and its Unix socket exist only in the runtime container.
set -eu -o pipefail
revision=
test_pattern='^TestTorWorkerPostgres(BeforeClaim|SignedDelivery|CheckpointRecovery|PolicyOutage)$'
if [[ $# == 1 && $1 == --review-baseline ]]; then
    revision=d15004d3c2e0077ca194351bf67e151c239f0911
    test_pattern='^TestTorWorkerPostgresBeforeClaim$'
elif [[ $# != 0 ]]; then
    echo 'usage: run-tor-postgres.sh [--review-baseline]' >&2
    exit 2
fi
root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
mkdir -p "$root/tmp"
out=$(mktemp -d "$root/tmp/tor-postgres-XXXXXX")
label="aprime.fixture=${out##*/}"
printf 'Reports: %s\n' "$out"
git -C "$root" rev-parse HEAD > "$out/harness-revision.txt"
printf '%s\n' "${revision:-working-tree}" > "$out/worker-source.txt"
go_image=golang@sha256:5b84eb2e384a72edcde80ff00651b4236c44313cee5df7246c53d0d030aa8f5e
pg_image=postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
docker version --format '{{.Server.Version}}' > "$out/docker-version.txt"
fetched=()
cleanup() {
    local result=$? ids image
    trap - EXIT
    set +e
    ids=$(docker ps -aq --filter "label=$label") || result=1
    if [[ -n $ids ]]; then
        # Only containers labeled for this fresh result directory belong to this run.
        docker rm -fv $ids >&2
    fi
    for ((i=0; i<50; i++)); do
        ids=$(docker ps -aq --filter "label=$label") || { result=1; break; }
        [[ -z $ids ]] && break
        sleep 0.2
    done
    printf '%s' "$ids" > "$out/remaining-containers.txt"
    [[ -z $ids ]] || result=1
    for image in "${fetched[@]}"; do
        docker image rm "$image" >> "$out/image-removal.txt" || result=1
    done
    exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
for image in "$go_image" "$pg_image"; do
    if ! docker image inspect "$image" >/dev/null 2>&1; then
        docker pull --platform linux/amd64 "$image" >> "$out/pull.txt"
        fetched+=("$image")
    fi
done
mounts=(--mount "type=bind,src=$root,dst=/project,readonly" --tmpfs /project/tmp:rw,nosuid,nodev,mode=1777)
common=(--rm --init --platform linux/amd64 --label "$label" --pull=never --read-only --cap-drop ALL --security-opt no-new-privileges
        --tmpfs /tmp:rw,exec,nosuid,nodev,mode=1777 "${mounts[@]}")
cache=()
if [[ -n ${APRIME_GO_DOWNLOAD_CACHE:-} ]]; then
    cache=(--network none --mount "type=bind,src=$APRIME_GO_DOWNLOAD_CACHE,dst=/cache/download,readonly" --env GOPROXY=file:///cache/download)
fi
set +e
docker run "${common[@]}" "${cache[@]}" --workdir /project --user "$(id -u):$(id -g)" --env GOTOOLCHAIN=local \
    --env GOENV=off --env GOWORK=off --env GOTELEMETRY=off --env CGO_ENABLED=0 --env GOPATH=/tmp/go --env GOCACHE=/tmp/build \
    --env GOMAXPROCS=6 --env "WORKER_REVISION=$revision" "$go_image" sh -eu -c '
    go version >&2
    mkdir /tmp/bin
    go test -buildvcs=false -mod=readonly -tags=floorpostgres -c -o /tmp/bin/test ./conformance/podobservation
    if [ -n "$WORKER_REVISION" ]; then
        mkdir /tmp/baseline
        git --no-replace-objects archive "$WORKER_REVISION" go.mod go.sum cmd/aprime-pod-trust-state-delivery-job internal > /tmp/baseline.tar
        tar -xf /tmp/baseline.tar -C /tmp/baseline
        cd /tmp/baseline
    else
        go build -buildvcs=false -mod=readonly -o /tmp/bin/current ./cmd/aprime-pod-outcome-current
        sha256sum /tmp/bin/current >&2
    fi
    go build -buildvcs=false -mod=readonly -o /tmp/bin/worker ./cmd/aprime-pod-trust-state-delivery-job
    sha256sum /tmp/bin/worker >&2
    tar -C /tmp/bin -cf - .' 2>"$out/build.log" |
docker run -i "${common[@]}" --network none --env "TEST_PATTERN=$test_pattern" --tmpfs /var/lib/postgresql:rw,nosuid,nodev \
    --workdir /project/conformance/podobservation --user postgres --entrypoint /bin/sh "$pg_image" -eu -c '
    postgres --version
    printf "Runtime network interfaces: "
    ls -1 /sys/class/net
    mkdir /tmp/bin
    tar --no-same-owner -xf - -C /tmp/bin
    # The official image sets PG variables. The product requires an explicit
    # database profile and rejects ambient PG credentials or routing.
    exec env -i PATH="$PATH" LANG=C TMPDIR=/tmp APRIME_DELIVERY_WORKER=/tmp/bin/worker APRIME_CURRENT_VERIFIER=/tmp/bin/current \
        /tmp/bin/test -test.v -test.count=1 -test.timeout=75s -test.run "$TEST_PATTERN"' 2>&1 |
tee "$out/test.log"
codes=("${PIPESTATUS[@]}")
set -e
printf 'build=%s test=%s tee=%s\n' "${codes[@]}" | tee "$out/exit.txt"
[[ ${codes[0]} == 0 && ${codes[1]} == 0 && ${codes[2]} == 0 ]] || exit 1
required=(TestTorWorkerPostgresBeforeClaim)
if [[ -z $revision ]]; then
    required+=(TestTorWorkerPostgresSignedDelivery/previous_revision TestTorWorkerPostgresSignedDelivery/pinned_revision
        TestTorWorkerPostgresCheckpointRecovery TestTorWorkerPostgresPolicyOutage)
fi
for name in "${required[@]}"; do
    if ! grep -Fq -- "--- PASS: $name (" "$out/test.log"; then
        echo "Missing passing Go test: $name" >&2
        exit 1
    fi
done

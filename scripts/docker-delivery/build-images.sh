#!/usr/bin/env bash
# Build one static worker per image using a locally cached Go image and modules.
set -euo pipefail

usage() {
  printf 'Usage: %s CACHED_GO_IMAGE GO_MODULE_CACHE IMAGE_TAG [schedule|publication]\n' "$0" >&2
  exit 2
}

if [[ $# -lt 3 || $# -gt 4 ]]; then
  usage
fi

case "${4:-schedule}" in
  schedule)
    roles=(relay consumer)
    packages=(./cmd/aprime-v2-delivery-schedule ./cmd/aprime-pod-trust-state-delivery-relay ./cmd/aprime-pod-trust-state-delivery-job)
    ;;
  publication)
    roles=(publisher feed)
    packages=(./cmd/aprime-pod-trust-state-job ./cmd/aprime-trust-state-serve)
    ;;
  *) usage ;;
esac

profile=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
repo=$(cd -- "$profile/../.." && pwd -P)
builder=$(docker image inspect --format '{{.Id}}' -- "$1")
modules=$(realpath -e -- "$2")
tag=$3

mkdir -p -- "$repo/tmp"
scratch=$(realpath -e -- "$repo/tmp")
if [[ "$scratch" != "$repo/"* || ! -d "$modules" || -z "$tag" ]]; then
  printf 'Expected a scratch directory in the repository, a module cache directory and an image tag\n' >&2
  exit 2
fi
build=$(mktemp -d -- "$scratch/delivery-images.XXXXXXXX")
trap 'rm -rf -- "$build"' EXIT
mkdir -- "$build/context" "$build/cache"
cache=$(realpath -e -- "${APRIME_GO_CACHE:-$build/cache}")

docker run --rm --pull=never --network none --read-only --cap-drop=ALL \
  --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
  --tmpfs /tmp:rw,exec,mode=1777 --tmpfs /src/tmp:ro \
  --mount "type=bind,src=$repo,dst=/src,readonly" \
  --mount "type=bind,src=$modules,dst=/modules,readonly" \
  --mount "type=bind,src=$cache,dst=/cache" \
  --mount "type=bind,src=$build/context,dst=/out" \
  --env CGO_ENABLED=0 --env GOTOOLCHAIN=local --env GOPROXY=off --env GOSUMDB=off \
  --env GOMODCACHE=/modules --env GOCACHE=/cache --workdir /src --entrypoint go "$builder" \
  build -buildvcs=false -mod=readonly -trimpath -o /out/ \
  "${packages[@]}"

for role in "${roles[@]}"; do
  docker build --network none --pull=false --target "$role" \
    --tag "aprime-v2-delivery-$role:$tag" --file "$profile/Dockerfile" "$build/context"
done

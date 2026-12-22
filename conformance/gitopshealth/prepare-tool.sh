#!/bin/sh
# Install one approved Linux/amd64 tool inside a disposable builder. A mounted
# copy goes through the same checksum check as a release download.
set -eu
tool=${1:?expected tool name}
destination=${2:?expected the binary destination}
cache=${3:?expected the optional read-only input path}
envtest_archive=${4:-}
case "$tool" in
    etcd)
        member=etcd-v3.7.4-linux-amd64
        url="https://github.com/etcd-io/etcd/releases/download/v3.7.4/$member.tar.gz"
        digest=a0d47d07d081c12611fe69dc81a16ae8dd758401c0fe3a83d508823a1dac558e ;;
    kubectl)
        url=https://dl.k8s.io/release/v1.37.3/bin/linux/amd64/kubectl
        previous=6129359f4e1f3848a5572ccb0b26cf28b8ca08cef38c95a765b2f64a2c961a2f
        digest=9a1b55af2795b25dd288dbef62387db9b5530087ab918d28c6ad067f2e3cb07c ;;
    kube-apiserver)
        url=https://dl.k8s.io/release/v1.37.3/bin/linux/amd64/kube-apiserver
        previous=6207beb6d74effa86ccfdbd624c1699477755993d6056e41f90b65e6341b7f78
        digest=2c834e8bdf2c75ecdf8688634da436eddd972a8222358189171f927ed3356fd9 ;;
    argocd)
        url=https://github.com/argoproj/argo-cd/releases/download/v3.6.4/argocd-linux-amd64
        digest=918edd91b3e2d5444fc0c682336707cf3fd9eca73bb80a95b890a46494ebef7c ;;
    *) echo "unknown tool: $tool" >&2; exit 2 ;;
esac
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
asset="$work/$tool"
if [ -e "$cache" ] || [ -L "$cache" ]; then
    [ -f "$cache" ] || { echo "expected a regular file at $cache" >&2; exit 2; }
    cp -- "$cache" "$asset"
elif [ -n "$envtest_archive" ] && [ -e "$envtest_archive" ]; then
    case "$tool" in kubectl|kube-apiserver) ;; *) echo "unexpected envtest archive for $tool" >&2; exit 2 ;; esac
    tar -xzOf "$envtest_archive" "controller-tools/envtest/$tool" > "$asset"
    # The old pinned bundle is a cache miss after the upgrade. All other
    # supplied bytes must pass the current component checksum.
    if printf '%s  %s\n' "$previous" "$asset" | sha256sum -c --status -; then
        echo "Refreshing cached $tool 1.37.0 from the pinned release" >&2
        rm -- "$asset"
    fi
fi
if [ ! -f "$asset" ]; then
    curl -fsSL --proto '=https' --retry 2 --connect-timeout 15 --max-time 2400 \
        --speed-time 60 --speed-limit 1024 -o "$asset" "$url"
fi
printf '%s  %s\n' "$digest" "$asset" | sha256sum -c --strict - >&2
if [ "$tool" = etcd ]; then
    tar -xzf "$asset" -C "$work" "$member/etcd"
    asset="$work/$member/etcd"
fi
install -m 0755 "$asset" "$destination"

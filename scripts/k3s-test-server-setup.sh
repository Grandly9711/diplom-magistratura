#!/usr/bin/env bash
set -euo pipefail

# Bootstrap a fresh Ubuntu/Debian VPS (KVM) for testing pipeline-tool on k3s.
#
# What it does, in order:
#   1. install base packages (curl, git, ca-certificates, jq, iptables);
#   2. install Go (only if missing or older than the version go.mod needs);
#   3. build pipeline-tool from this repository;
#   4. install k3s, wait for the node to become Ready;
#   5. install helm / kompose / kubescape (non-fatal extras);
#   6. deploy the lightweight example-voting-app (5 small public images);
#   7. run `pipeline-tool test-pipeline --run-kubernetes` against k3s.
#
# Requirements: root (sudo), apt-based distro, KVM virtualization (not OpenVZ),
# amd64 or arm64, outbound internet. Re-runnable: each step is skippable and
# mostly idempotent.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PIPELINE_TOOL="$ROOT_DIR/pipeline-tool"

GO_MIN_MINOR=25                                  # go.mod needs go >= 1.25
GO_VERSION="${GO_VERSION:-}"                      # empty = fetch latest stable
NAMESPACE="${NAMESPACE:-vote}"
VOTING_REPO="${VOTING_REPO:-https://github.com/dockersamples/example-voting-app}"
VOTING_DIR="${VOTING_DIR:-$HOME/example-voting-app}"
KUBECONFIG_PATH="/etc/rancher/k3s/k3s.yaml"

SKIP_GO=false
SKIP_K3S=false
SKIP_EXTRAS=false
SKIP_APP=false
SKIP_CHECKS=false
REBUILD=false

usage() {
  cat <<'EOF'
Set up a VPS for testing pipeline-tool on k3s.

Usage:
  sudo bash scripts/k3s-test-server-setup.sh [options]

Options:
      --namespace <name>   Namespace for the test app (default: vote)
      --voting-repo <url>  example-voting-app git URL (default: dockersamples)
      --skip-go            Do not install Go (use existing)
      --skip-k3s           Do not install k3s (assume a cluster is ready)
      --skip-extras        Skip helm / kompose / kubescape
      --skip-app           Do not deploy example-voting-app
      --skip-checks        Do not run pipeline-tool live checks
      --rebuild            Rebuild pipeline-tool even if the binary exists
  -h, --help               Show this help

Environment overrides:
  GO_VERSION   pin Go version, e.g. go1.25.5 (default: latest stable)
  NAMESPACE    target namespace (default: vote)
  VOTING_DIR   clone target (default: $HOME/example-voting-app)
EOF
}

log()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
info() { printf '    %s\n' "$*"; }
warn() { printf '\033[1;33mWARN: %s\033[0m\n' "$*" >&2; }
die()  { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

require_root() {
  if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
    die "run as root: sudo bash scripts/k3s-test-server-setup.sh"
  fi
}

arch() {
  case "$(uname -m)" in
    x86_64|amd64) echo amd64 ;;
    aarch64|arm64) echo arm64 ;;
    *) die "unsupported architecture: $(uname -m) (need amd64 or arm64)" ;;
  esac
}

export_kubeconfig() {
  export KUBECONFIG="$KUBECONFIG_PATH"
}

install_base() {
  log "Installing base packages"
  if ! have apt-get; then
    warn "apt-get not found; assuming curl/git/jq are already installed"
    return 0
  fi
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq curl git ca-certificates jq iptables tar python3 >/dev/null
  info "base packages ready"
}

go_ok() {
  have go || return 1
  local v minor
  v="$(go version 2>/dev/null | awk '{print $3}' | sed 's/go//')" || return 1
  minor="$(echo "$v" | cut -d. -f2)"
  [[ -n "$minor" && "$minor" -ge "$GO_MIN_MINOR" ]]
}

install_go() {
  if [[ "$SKIP_GO" == true ]]; then info "skip Go (--skip-go)"; return 0; fi
  if go_ok; then info "Go already present: $(go version)"; ensure_go_path; return 0; fi
  log "Installing Go"
  local ver a
  ver="$GO_VERSION"
  if [[ -z "$ver" ]]; then
    ver="$(curl -fsSL https://go.dev/VERSION?m=text | head -1)" || die "cannot resolve latest Go version"
  fi
  a="$(arch)"
  info "downloading ${ver}.linux-${a}"
  curl -fsSL "https://go.dev/dl/${ver}.linux-${a}.tar.gz" -o /tmp/go.tgz
  rm -rf /usr/local/go
  tar -C /usr/local -xzf /tmp/go.tgz
  rm -f /tmp/go.tgz
  printf 'export PATH=$PATH:/usr/local/go/bin\n' >/etc/profile.d/go.sh
  ensure_go_path
  go_ok || die "Go install failed or too old: $(go version 2>/dev/null || echo none)"
  info "installed $(go version)"
}

ensure_go_path() {
  case ":$PATH:" in *":/usr/local/go/bin:"*) ;; *) export PATH="$PATH:/usr/local/go/bin" ;; esac
}

build_tool() {
  if [[ -x "$PIPELINE_TOOL" && "$REBUILD" != true ]]; then
    info "pipeline-tool binary present (use --rebuild to force)"
    return 0
  fi
  log "Building pipeline-tool"
  ensure_go_path
  ( cd "$ROOT_DIR" && CGO_ENABLED=0 go build -o pipeline-tool . )
  info "built $PIPELINE_TOOL"
}

verify_k3s_admin_config() {
  # Inspect persistent/effective systemd launch plus root:root 0600 metadata.
  # Existing credentials are never copied, printed, repaired or rotated here.
  have python3 || die "python3 is required to verify the private admin installation"
  python3 -I -B "$SCRIPT_DIR/check-k3s-admin.py"
}

install_k3s() {
  if [[ "$SKIP_K3S" == true ]]; then
    info "skip install, retaining admin safety verification (--skip-k3s)"
    verify_k3s_admin_config
    export_kubeconfig
    return 0
  fi
  if have k3s && [[ -f "$KUBECONFIG_PATH" ]]; then
    info "k3s already installed"
  else
    log "Installing k3s"
    curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="server --write-kubeconfig /etc/rancher/k3s/k3s.yaml --write-kubeconfig-mode 0600 --write-kubeconfig-group root" sh -
  fi
  verify_k3s_admin_config
  export_kubeconfig
  log "Waiting for the node to become Ready"
  local i
  for i in $(seq 1 60); do
    if kubectl get nodes 2>/dev/null | grep -qw Ready; then
      info "node Ready"; kubectl get nodes; return 0
    fi
    sleep 5
  done
  die "k3s node did not become Ready in time"
}

install_extras() {
  if [[ "$SKIP_EXTRAS" == true ]]; then info "skip extras (--skip-extras)"; return 0; fi
  local a; a="$(arch)"

  log "Installing helm"
  if have helm; then info "helm present: $(helm version --short 2>/dev/null || true)"
  else curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash || warn "helm install failed (non-fatal)"; fi

  log "Installing kompose"
  if have kompose; then info "kompose present"
  else
    if curl -fsSL "https://github.com/kubernetes/kompose/releases/latest/download/kompose-linux-${a}" -o /usr/local/bin/kompose; then
      chmod +x /usr/local/bin/kompose; info "kompose installed"
    else warn "kompose install failed (non-fatal)"; fi
  fi

  log "Installing kubescape"
  if have kubescape; then info "kubescape present"
  else
    if curl -fsSL https://raw.githubusercontent.com/kubescape/kubescape/master/install.sh | /bin/bash; then
      [[ -x "$HOME/.kubescape/bin/kubescape" ]] && ln -sf "$HOME/.kubescape/bin/kubescape" /usr/local/bin/kubescape
      info "kubescape installed"
    else warn "kubescape install failed (non-fatal)"; fi
  fi
}

deploy_app() {
  if [[ "$SKIP_APP" == true ]]; then info "skip app deploy (--skip-app)"; return 0; fi
  export_kubeconfig
  log "Deploying example-voting-app"
  if [[ ! -d "$VOTING_DIR" ]]; then
    git clone --depth 1 "$VOTING_REPO" "$VOTING_DIR"
  else
    info "reusing existing clone at $VOTING_DIR"
  fi
  # pipeline-tool detects strategy "kubernetes" from a k8s/ directory; the
  # manifests use prebuilt public images, so no build/registry is needed on k3s.
  rm -rf "$VOTING_DIR/k8s"
  cp -r "$VOTING_DIR/k8s-specifications" "$VOTING_DIR/k8s"
  kubectl create namespace "$NAMESPACE" --dry-run=client -o yaml | kubectl apply -f -
  kubectl -n "$NAMESPACE" apply -f "$VOTING_DIR/k8s/"
  log "Waiting for rollouts (up to 5 min)"
  kubectl -n "$NAMESPACE" wait --for=condition=available deploy --all --timeout=300s || \
    warn "not all deployments became available; the live checks will show what is degraded"
  kubectl -n "$NAMESPACE" get pods,svc
}

run_checks() {
  if [[ "$SKIP_CHECKS" == true ]]; then info "skip live checks (--skip-checks)"; return 0; fi
  [[ -x "$PIPELINE_TOOL" ]] || die "pipeline-tool binary not found at $PIPELINE_TOOL"
  export_kubeconfig
  log "Running pipeline-tool live Kubernetes checks (k3s)"
  # No --deploy on purpose: live checks inspect the already-deployed app and
  # avoid the k3s registry-qualified-image requirement of the deploy stage.
  "$PIPELINE_TOOL" test-pipeline "$VOTING_DIR" \
    --output "$VOTING_DIR/pipeline-out" --keep-output \
    --run-kubernetes --kubernetes-runtime k3s \
    --namespace "$NAMESPACE" --metrics --events || \
    warn "live checks reported failures (see output above)"
}

summary() {
  export_kubeconfig
  local ip host vote_np
  ip="$(curl -4 -fsSL --max-time 5 https://ifconfig.me 2>/dev/null)"
  [ -n "$ip" ] || ip="$(ip -4 -o addr show scope global 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | head -1)"
  [ -n "$ip" ] || ip="$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -v ':' | head -1)"
  [ -n "$ip" ] || ip="<SERVER_IP>"
  host="$ip"; case "$host" in *:*) host="[$host]" ;; esac   # скобки для IPv6 в URL
  vote_np="$(kubectl -n "$NAMESPACE" get svc vote -o jsonpath='{.spec.ports[0].nodePort}' 2>/dev/null || true)"
  log "Done"
  info "kubeconfig:   export KUBECONFIG=$KUBECONFIG_PATH"
  info "namespace:    $NAMESPACE"
  info "pipeline-tool: $PIPELINE_TOOL"
  if [[ -n "$vote_np" ]]; then
    info "vote UI:      http://${host}:${vote_np}/   (NodePort 30000-32767: открыть в фаерволе или kubectl port-forward)"
  fi
  info "re-run checks: KUBECONFIG=$KUBECONFIG_PATH $PIPELINE_TOOL test-pipeline $VOTING_DIR --run-kubernetes --kubernetes-runtime k3s --namespace $NAMESPACE --metrics --events"
}

main() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --namespace) NAMESPACE="$2"; shift 2 ;;
      --voting-repo) VOTING_REPO="$2"; shift 2 ;;
      --skip-go) SKIP_GO=true; shift ;;
      --skip-k3s) SKIP_K3S=true; shift ;;
      --skip-extras) SKIP_EXTRAS=true; shift ;;
      --skip-app) SKIP_APP=true; shift ;;
      --skip-checks) SKIP_CHECKS=true; shift ;;
      --rebuild) REBUILD=true; shift ;;
      -h|--help) usage; exit 0 ;;
      *) echo "Unknown argument: $1" >&2; usage >&2; exit 1 ;;
    esac
  done

  require_root
  install_base
  install_go
  build_tool
  install_k3s
  install_extras
  deploy_app
  run_checks
  summary
}

main "$@"

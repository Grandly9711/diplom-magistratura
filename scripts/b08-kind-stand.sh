#!/usr/bin/env bash
set -euo pipefail

# Disposable kind cluster for the B08 controller probes.
#
# Purpose: start a fresh single-node kind cluster (kube-controller-manager,
# scheduler, kubelet included) and a loopback kubectl proxy, so that the
# controller-dependent probes of conformance/b08ext can run with
# APRIME_B08_ENDPOINT/APRIME_B08_DISPOSABLE/APRIME_B08_CONTROLLERS. The node
# image is pinned by digest; versions and hashes go to a manifest.
#
# Lifecycle: `up` creates a new state directory (it refuses an existing one)
# and a cluster with a fresh random name recorded there; `status` inspects it;
# `down` stops the proxy and deletes only that recorded cluster; `down --purge`
# then removes the directory.
#
# Authority: a test fixture operator tool, not part of NeGNU SHUE. It never reads or
# writes ambient kubeconfig (kind gets an explicit --kubeconfig inside the
# state directory), never downloads tools itself (kind pulls the pinned node
# image through Docker) and its proxy listens on 127.0.0.1 only.
#
# Failure: any failed step of `up` stops the proxy and deletes the cluster it
# created, then exits non-zero. A busy proxy port, a missing tool, a cluster
# name that already exists or a proxy that does not lead to this cluster are
# refusals, not warnings.
#
# Audit (optional, exactly B08_AUDIT=1): the apiserver gets the fixed policy of
# write_audit_config and writes audit events to its own stdout, so a probe reads
# them through the pod log API of kube-apiserver with the same proxy and matches
# them by the Audit-Id response header. The policy records Deployment writes
# of kubernetes-admin (the kind admin identity behind the proxy) and every
# write of the six admissionregistration.k8s.io kinds by any user, both at
# RequestResponse; it is a probe instrument, not an audit profile of NeGNU SHUE. The
# stand does not check that events arrive: a probe that finds no event for its
# request reports NOT EXERCISED. Any other value of B08_AUDIT is refused.

STAND_DIR="${B08_STAND_DIR:-}"
BIN_DIR="${B08_BIN_DIR:-}"
PROXY_PORT="${B08_PROXY_PORT:-18002}"
READY_TIMEOUT="${B08_READY_TIMEOUT:-300}"
STOP_TIMEOUT="${B08_STOP_TIMEOUT:-10}"
AUDIT="${B08_AUDIT:-}"
NODE_IMAGE="${B08_NODE_IMAGE:-kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5}"
MARKER=".b08-kind-stand"
NAME_PREFIX="aprime-b08k-"

usage() {
  cat <<'EOF'
Usage: b08-kind-stand.sh up|status|down [--purge]

Environment:
  B08_STAND_DIR     state directory (required; `up` requires it not to exist)
  B08_BIN_DIR       directory with kind and kubectl (required)
  B08_PROXY_PORT    loopback proxy port (default 18002)
  B08_NODE_IMAGE    kind node image pinned by digest (default kindest/node v1.37.0)
  B08_READY_TIMEOUT seconds to wait for the cluster and proxy (default 300)
  B08_STOP_TIMEOUT  seconds to wait after TERM and again after KILL (default 10)
  B08_AUDIT         1: apiserver audit of Deployment writes to its stdout (default off)

Tools are not downloaded. One way to obtain them:
  GOBIN=<dir> go install sigs.k8s.io/kind@v0.33.0
  curl -Lo <dir>/kubectl https://dl.k8s.io/release/v1.37.0/bin/linux/amd64/kubectl  (verify .sha256)

After `up`, run the probes with the printed APRIME_B08_* variables.
EOF
}

die() {
  echo "b08-kind: $*" >&2
  exit 1
}

require_stand_dir() {
  [[ -n "$STAND_DIR" ]] || die "B08_STAND_DIR is required"
  [[ "$STAND_DIR" == /* ]] || die "B08_STAND_DIR must be an absolute path"
}

require_bin_dir() {
  [[ -n "$BIN_DIR" ]] || die "B08_BIN_DIR is required"
  for bin in kind kubectl; do
    [[ -x "$BIN_DIR/$bin" ]] || die "missing executable $BIN_DIR/$bin"
  done
}

port_busy() {
  (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null
}

alive() {
  local state
  state="$(sed 's/^.*) //' "/proc/$1/stat" 2>/dev/null)" || return 1
  [[ -n "$state" && "${state%% *}" != Z ]]
}

# proxy_pid prints the proxy PID only if it is alive and its command line still
# references this stand directory; a reused PID is never trusted.
proxy_pid() {
  local pid
  [[ -f "$STAND_DIR/proxy.pid" ]] || return 1
  pid="$(<"$STAND_DIR/proxy.pid")"
  [[ "$pid" =~ ^[0-9]+$ ]] || return 1
  alive "$pid" || return 1
  tr '\0' ' ' < "/proc/$pid/cmdline" | grep -qF -- "$STAND_DIR/" || return 2
  printf '%s\n' "$pid"
}

wait_exit() {
  local pid="$1" deadline=$((SECONDS + STOP_TIMEOUT))
  while (( SECONDS < deadline )); do
    alive "$pid" || return 0
    sleep 0.1
  done
  ! alive "$pid"
}

stop_proxy() {
  local pid status=0
  pid="$(proxy_pid)" || status=$?
  if [[ "$status" -eq 2 ]]; then
    echo "b08-kind: proxy.pid points to a process outside this stand; not stopped" >&2
    return 1
  fi
  if [[ "$status" -ne 0 ]]; then
    rm -f -- "$STAND_DIR/proxy.pid"
    return 0
  fi
  kill -TERM "$pid" 2>/dev/null || true
  if ! wait_exit "$pid"; then
    [[ "$(proxy_pid || true)" == "$pid" ]] || { echo "b08-kind: proxy (pid $pid) ownership changed; not killed" >&2; return 1; }
    kill -KILL "$pid" 2>/dev/null || true
    wait_exit "$pid" || { echo "b08-kind: proxy (pid $pid) still alive after KILL" >&2; return 1; }
  fi
  rm -f -- "$STAND_DIR/proxy.pid"
  echo "stopped proxy (pid $pid)"
}

# recorded_cluster prints the cluster name this stand created; any name
# without the stand prefix is refused so `down` can never delete another cluster.
recorded_cluster() {
  local name
  [[ -f "$STAND_DIR/cluster-name" ]] || return 1
  name="$(<"$STAND_DIR/cluster-name")"
  if [[ ! "$name" =~ ^${NAME_PREFIX}[0-9a-f]{12}$ ]]; then
    echo "b08-kind: cluster-name in $STAND_DIR is not a B08 kind name; refusing" >&2
    return 2
  fi
  printf '%s\n' "$name"
}

delete_cluster() {
  local name clusters status=0
  name="$(recorded_cluster)" || status=$?
  [[ "$status" -eq 1 ]] && return 0
  [[ "$status" -eq 0 ]] || return 1
  if ! clusters="$("$BIN_DIR/kind" get clusters)"; then
    echo "b08-kind: cannot list clusters; recorded cluster name kept" >&2
    return 1
  fi
  if grep -qxF -- "$name" <<< "$clusters"; then
    "$BIN_DIR/kind" delete cluster --name "$name" --kubeconfig "$STAND_DIR/kubeconfig" || return 1
  fi
  rm -f -- "$STAND_DIR/cluster-name"
}

kube() {
  "$BIN_DIR/kubectl" --kubeconfig "$STAND_DIR/kubeconfig" "$@"
}

proxy_get() {
  curl --silent --show-error --fail --noproxy '*' --max-time 5 "http://127.0.0.1:$PROXY_PORT$1"
}

# write_audit_config writes the audit policy and the kind config that mounts
# it into the node and passes it to kube-apiserver (--audit-log-path=- is the
# apiserver's stdout). The stand directory path goes into YAML unquoted-safe
# only, so cmd_up refuses other characters before calling this.
write_audit_config() {
  cat > "$STAND_DIR/audit-policy.yaml" <<'EOF' || return 1
apiVersion: audit.k8s.io/v1
kind: Policy
omitStages: ["RequestReceived"]
omitManagedFields: true
rules:
- level: RequestResponse
  users: ["kubernetes-admin"]
  verbs: ["create", "update", "patch", "delete"]
  resources: [{group: apps, resources: [deployments]}]
- level: RequestResponse
  verbs: ["create", "update", "patch", "delete", "deletecollection"]
  resources:
  - group: admissionregistration.k8s.io
    resources: [mutatingadmissionpolicies, mutatingadmissionpolicybindings, mutatingwebhookconfigurations, validatingadmissionpolicies, validatingadmissionpolicybindings, validatingwebhookconfigurations]
- level: None
EOF
  cat > "$STAND_DIR/kind-config.yaml" <<EOF || return 1
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
- role: control-plane
  extraMounts:
  - hostPath: $STAND_DIR/audit-policy.yaml
    containerPath: /etc/kubernetes/b08-audit/policy.yaml
    readOnly: true
  kubeadmConfigPatches:
  - |
    kind: ClusterConfiguration
    apiServer:
      extraArgs:
        audit-policy-file: /etc/kubernetes/b08-audit/policy.yaml
        audit-log-path: "-"
      extraVolumes:
      - name: b08-audit
        hostPath: /etc/kubernetes/b08-audit
        mountPath: /etc/kubernetes/b08-audit
        readOnly: true
        pathType: DirectoryOrCreate
EOF
}

json_uid() {
  grep -o '"uid": *"[^"]*"' | head -n1 | sed 's/.*"\([^"]*\)"$/\1/'
}

cmd_up() {
  require_stand_dir
  require_bin_dir
  [[ ! -e "$STAND_DIR" ]] || die "$STAND_DIR already exists; a stand is never reused"
  for tool in curl docker sha256sum; do
    command -v "$tool" > /dev/null || die "missing tool $tool"
  done
  [[ "$NODE_IMAGE" == *@sha256:* ]] || die "B08_NODE_IMAGE must be pinned by digest"
  [[ -z "$AUDIT" || "$AUDIT" == 1 ]] || die "B08_AUDIT must be unset or 1"
  if [[ "$AUDIT" == 1 && ! "$STAND_DIR" =~ ^/[A-Za-z0-9._/+-]+$ ]]; then
    die "B08_AUDIT=1 needs a stand directory path of [A-Za-z0-9._/+-] only"
  fi
  port_busy "$PROXY_PORT" && die "127.0.0.1:$PROXY_PORT is already in use; refusing to attach to an unknown server"

  local name clusters
  name="$NAME_PREFIX$(head -c 6 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  clusters="$("$BIN_DIR/kind" get clusters)" || die "cannot list existing kind clusters; refusing to create"
  grep -qxF -- "$name" <<< "$clusters" && die "kind cluster $name already exists"

  umask 077
  mkdir -p -- "$STAND_DIR"
  touch "$STAND_DIR/$MARKER"
  printf '%s\n' "$name" > "$STAND_DIR/cluster-name"
  trap 'echo "b08-kind: up failed, removing what was started" >&2; stop_proxy || true; delete_cluster || true' EXIT
  local create_args=(create cluster --name "$name" --image "$NODE_IMAGE" --kubeconfig "$STAND_DIR/kubeconfig")
  if [[ "$AUDIT" == 1 ]]; then
    write_audit_config || die "cannot write the audit config"
    create_args+=(--config "$STAND_DIR/kind-config.yaml")
  fi

  {
    echo "# B08 kind stand manifest"
    echo "created_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "stand_dir: $STAND_DIR"
    echo "cluster: $name"
    echo "node_image: $NODE_IMAGE"
    for bin in kind kubectl; do
      echo "sha256 $bin: $(sha256sum "$BIN_DIR/$bin" | cut -d' ' -f1)"
    done
    echo "version kind: $("$BIN_DIR/kind" version 2>&1 | head -n1)"
    echo "version kubectl: $("$BIN_DIR/kubectl" version --client 2>&1 | head -n1)"
    echo "version docker: $(docker version --format '{{.Server.Version}}' 2>&1 | head -n1)"
    echo "controllers: kind defaults (kube-controller-manager, scheduler, kubelet); no metrics-server"
    echo "admission/authorization: kind defaults; proxy uses the kind admin client certificate (not recorded here)"
    if [[ "$AUDIT" == 1 ]]; then
      echo "audit: kube-apiserver stdout (--audit-log-path=-); Deployment writes of kubernetes-admin and admission-object writes at RequestResponse"
      echo "sha256 audit-policy.yaml: $(sha256sum "$STAND_DIR/audit-policy.yaml" | cut -d' ' -f1)"
      echo "sha256 kind-config.yaml: $(sha256sum "$STAND_DIR/kind-config.yaml" | cut -d' ' -f1)"
    else
      echo "audit: kind defaults (off)"
    fi
  } > "$STAND_DIR/manifest.txt"

  "$BIN_DIR/kind" "${create_args[@]}" --wait "${READY_TIMEOUT}s" > "$STAND_DIR/kind-create.log" 2>&1 \
    || die "kind create cluster failed; see $STAND_DIR/kind-create.log"

  printf 'proxy: %q --kubeconfig %q proxy --address=127.0.0.1 --port=%q\n' \
    "$BIN_DIR/kubectl" "$STAND_DIR/kubeconfig" "$PROXY_PORT" >> "$STAND_DIR/manifest.txt"
  nohup "$BIN_DIR/kubectl" --kubeconfig "$STAND_DIR/kubeconfig" proxy --address=127.0.0.1 --port="$PROXY_PORT" \
    > "$STAND_DIR/proxy.log" 2>&1 < /dev/null &
  echo "$!" > "$STAND_DIR/proxy.pid"
  disown "$!" 2>/dev/null || true

  local deadline=$((SECONDS + READY_TIMEOUT))
  until proxy_get /readyz > /dev/null 2>&1; do
    proxy_pid > /dev/null || die "proxy exited; see $STAND_DIR/proxy.log"
    (( SECONDS < deadline )) || die "proxy not ready after ${READY_TIMEOUT}s"
    sleep 0.2
  done

  local direct_uid proxied_uid version
  direct_uid="$(kube get --raw /api/v1/namespaces/kube-system | json_uid)"
  proxied_uid="$(proxy_get /api/v1/namespaces/kube-system | json_uid)"
  [[ -n "$direct_uid" && "$direct_uid" == "$proxied_uid" ]] \
    || die "proxy does not lead to this cluster's apiserver (kube-system UID mismatch)"
  version="$(proxy_get /version | grep -o '"gitVersion": *"[^"]*"' | sed 's/.*"\([^"]*\)"$/\1/')"
  {
    echo "apiserver gitVersion via proxy: $version"
    echo "kube-system uid: $direct_uid"
    echo "endpoint: http://127.0.0.1:$PROXY_PORT"
  } >> "$STAND_DIR/manifest.txt"

  trap - EXIT
  echo "B08 kind stand is up: $STAND_DIR (manifest.txt)"
  echo "APRIME_B08_ENDPOINT=http://127.0.0.1:$PROXY_PORT APRIME_B08_DISPOSABLE=true APRIME_B08_CONTROLLERS=true$([[ "$AUDIT" == 1 ]] && echo " APRIME_B08_AUDIT=true")"
}

cmd_status() {
  require_stand_dir
  require_bin_dir
  [[ -f "$STAND_DIR/$MARKER" ]] || die "$STAND_DIR is not a B08 kind stand"
  local all=0 status=0 name clusters
  proxy_pid > /dev/null || status=$?
  case "$status" in
    0) echo "proxy: running" ;;
    2) echo "proxy: PID file points outside this stand"; all=1 ;;
    *) echo "proxy: stopped"; all=1 ;;
  esac
  if ! clusters="$("$BIN_DIR/kind" get clusters)"; then
    echo "cluster: inventory unavailable"
    return 1
  fi
  if name="$(recorded_cluster)" && grep -qxF -- "$name" <<< "$clusters"; then
    echo "cluster $name: present"
  else
    echo "cluster: absent"; all=1
  fi
  return "$all"
}

cmd_down() {
  require_stand_dir
  require_bin_dir
  [[ -f "$STAND_DIR/$MARKER" ]] || die "$STAND_DIR is not a B08 kind stand"
  stop_proxy || die "proxy was not stopped; cluster and state directory kept"
  delete_cluster || die "cluster was not deleted; state directory kept"
  if [[ "${1:-}" == --purge ]]; then
    rm -rf -- "$STAND_DIR"
    echo "removed $STAND_DIR"
  fi
}

[[ "${BASH_SOURCE[0]}" == "$0" ]] || return 0

case "${1:-}" in
  up) cmd_up ;;
  status) cmd_status ;;
  down) shift; cmd_down "$@" ;;
  -h|--help) usage ;;
  *) usage >&2; exit 2 ;;
esac

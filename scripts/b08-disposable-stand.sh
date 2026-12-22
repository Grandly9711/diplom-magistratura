#!/usr/bin/env bash
set -euo pipefail

# Disposable bare control plane for the B08 conditional-SSA conformance probe.
#
# Purpose: start a fresh etcd + kube-apiserver (no controllers, no scheduler)
# and a loopback kubectl proxy, so that conformance/kubernetes can be run with
# APRIME_B08_ENDPOINT/APRIME_B08_DISPOSABLE. It records binary hashes, versions
# and the exact argv of every process in a manifest for the B08 report.
#
# Lifecycle: `up` creates a new state directory (it refuses an existing one),
# `status` inspects it, `down` stops only processes whose PID file and
# command line both point into that directory; `down --purge` then removes it.
#
# Authority: this is a test fixture operator tool, not part of NeGNU SHUE. It never
# reads ambient kubeconfig, never downloads binaries and listens on 127.0.0.1
# only. The apiserver uses AlwaysAllow with a one-time token stored 0600 in the
# state directory; the token is never printed or written to the manifest.
#
# Failure: any failed step of `up` stops the processes it has started and
# exits non-zero. A busy port, a missing binary or a proxy that does not lead
# to this stand's apiserver are refusals, not warnings.

STAND_DIR="${B08_STAND_DIR:-}"
BIN_DIR="${B08_BIN_DIR:-}"
ETCD_PORT="${B08_ETCD_PORT:-23791}"
ETCD_PEER_PORT="${B08_ETCD_PEER_PORT:-23792}"
APISERVER_PORT="${B08_APISERVER_PORT:-26443}"
PROXY_PORT="${B08_PROXY_PORT:-18001}"
READY_TIMEOUT="${B08_READY_TIMEOUT:-60}"
STOP_TIMEOUT="${B08_STOP_TIMEOUT:-10}"
MARKER=".b08-disposable-stand"

usage() {
  cat <<'EOF'
Usage: b08-disposable-stand.sh up|status|down [--purge]

Environment:
  B08_STAND_DIR   state directory (required; `up` requires it not to exist)
  B08_BIN_DIR     directory with etcd, kube-apiserver and kubectl (required for up)
  B08_ETCD_PORT, B08_ETCD_PEER_PORT, B08_APISERVER_PORT, B08_PROXY_PORT
                  loopback ports (defaults 23791, 23792, 26443, 18001)
  B08_READY_TIMEOUT
                  seconds to wait for each component (default 60)
  B08_STOP_TIMEOUT
                  seconds to wait after TERM and again after KILL (default 10)

Binaries are not downloaded. One way to obtain them:
  setup-envtest use -p path 1.37.0 --bin-dir <dir>

After `up`, run the probe with the printed APRIME_B08_* variables.
EOF
}

die() {
  echo "b08-stand: $*" >&2
  exit 1
}

require_stand_dir() {
  [[ -n "$STAND_DIR" ]] || die "B08_STAND_DIR is required"
  [[ "$STAND_DIR" == /* ]] || die "B08_STAND_DIR must be an absolute path"
}

port_busy() {
  (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null
}

# alive treats a zombie (an exited child not yet reaped) as stopped.
alive() {
  local state
  state="$(sed 's/^.*) //' "/proc/$1/stat" 2>/dev/null)" || return 1
  [[ -n "$state" && "${state%% *}" != Z ]]
}

# owned_pid prints the PID of a component only if it is alive and its command
# line still references this stand directory; a reused PID is never trusted.
owned_pid() {
  local name="$1" pid
  [[ -f "$STAND_DIR/$name.pid" ]] || return 1
  pid="$(<"$STAND_DIR/$name.pid")"
  [[ "$pid" =~ ^[0-9]+$ ]] || return 1
  alive "$pid" || return 1
  tr '\0' ' ' < "/proc/$pid/cmdline" | grep -qF -- "$STAND_DIR/" || return 2
  printf '%s\n' "$pid"
}

# wait_exit waits up to STOP_TIMEOUT seconds; success means the PID is gone.
wait_exit() {
  local pid="$1" deadline=$((SECONDS + STOP_TIMEOUT))
  while (( SECONDS < deadline )); do
    alive "$pid" || return 0
    sleep 0.1
  done
  ! alive "$pid"
}

# stop_component removes a PID file only after the process is confirmed gone.
# Ownership is re-checked before KILL so a reused PID is never escalated to.
stop_component() {
  local name="$1" pid status=0
  pid="$(owned_pid "$name")" || status=$?
  if [[ "$status" -eq 2 ]]; then
    echo "b08-stand: $name.pid points to a process outside this stand; not stopped" >&2
    return 1
  fi
  if [[ "$status" -ne 0 ]]; then
    rm -f -- "$STAND_DIR/$name.pid"
    return 0
  fi
  if ! kill -TERM "$pid" 2>/dev/null && alive "$pid"; then
    echo "b08-stand: TERM to $name (pid $pid) failed; PID file kept" >&2
    return 1
  fi
  if ! wait_exit "$pid"; then
    local again status=0
    again="$(owned_pid "$name")" || status=$?
    if [[ "$status" -eq 1 ]] && ! alive "$pid"; then
      : # exited between the wait and the ownership re-check
    elif [[ "$status" -ne 0 || "$again" != "$pid" ]]; then
      echo "b08-stand: $name (pid $pid) no longer verifiably belongs to this stand; not killed, PID file kept" >&2
      return 1
    elif ! kill -KILL "$pid" 2>/dev/null && alive "$pid"; then
      echo "b08-stand: KILL to $name (pid $pid) failed; PID file kept" >&2
      return 1
    elif ! wait_exit "$pid"; then
      echo "b08-stand: $name (pid $pid) still alive after KILL; PID file kept" >&2
      return 1
    fi
  fi
  rm -f -- "$STAND_DIR/$name.pid"
  echo "stopped $name (pid $pid)"
}

stop_all() {
  local failed=0
  for name in proxy kube-apiserver etcd; do
    stop_component "$name" || failed=1
  done
  return "$failed"
}

start_component() {
  local name="$1"
  shift
  printf '%s:' "$name" >> "$STAND_DIR/manifest.txt"
  printf ' %q' "$@" >> "$STAND_DIR/manifest.txt"
  printf '\n' >> "$STAND_DIR/manifest.txt"
  nohup "$@" > "$STAND_DIR/$name.log" 2>&1 < /dev/null &
  echo "$!" > "$STAND_DIR/$name.pid"
  disown "$!" 2>/dev/null || true
}

wait_for() {
  local what="$1" name="$2"
  shift 2
  local deadline=$((SECONDS + READY_TIMEOUT))
  while (( SECONDS < deadline )); do
    owned_pid "$name" > /dev/null \
      || die "$name exited or its command line does not reference $STAND_DIR (argv-rewriting multicall binary?); see $STAND_DIR/$name.log"
    if "$@" > /dev/null 2>&1; then
      return 0
    fi
    sleep 0.2
  done
  die "$what not ready after ${READY_TIMEOUT}s; see $STAND_DIR/$name.log"
}

kube() {
  "$BIN_DIR/kubectl" --kubeconfig "$STAND_DIR/kubeconfig" "$@"
}

proxy_get() {
  curl --silent --show-error --fail --noproxy '*' --max-time 5 "http://127.0.0.1:$PROXY_PORT$1"
}

json_uid() {
  grep -o '"uid": *"[^"]*"' | head -n1 | sed 's/.*"\([^"]*\)"$/\1/'
}

cmd_up() {
  require_stand_dir
  [[ -n "$BIN_DIR" ]] || die "B08_BIN_DIR is required"
  [[ ! -e "$STAND_DIR" ]] || die "$STAND_DIR already exists; a stand is never reused"
  for bin in etcd kube-apiserver kubectl; do
    [[ -x "$BIN_DIR/$bin" ]] || die "missing executable $BIN_DIR/$bin"
  done
  for tool in curl openssl sha256sum; do
    command -v "$tool" > /dev/null || die "missing tool $tool"
  done
  for port in "$ETCD_PORT" "$ETCD_PEER_PORT" "$APISERVER_PORT" "$PROXY_PORT"; do
    if port_busy "$port"; then
      die "127.0.0.1:$port is already in use; refusing to attach to an unknown server"
    fi
  done

  umask 077
  mkdir -p -- "$STAND_DIR/etcd" "$STAND_DIR/certs"
  touch "$STAND_DIR/$MARKER"
  trap 'echo "b08-stand: up failed, stopping started components" >&2; stop_all || true' EXIT

  local token
  token="$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  printf '%s,b08-operator,b08-operator,system:masters\n' "$token" > "$STAND_DIR/tokens.csv"
  openssl genrsa -out "$STAND_DIR/certs/sa.key" 2048 2>/dev/null

  {
    echo "# B08 disposable stand manifest"
    echo "created_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "stand_dir: $STAND_DIR"
    for bin in etcd kube-apiserver kubectl; do
      echo "sha256 $bin: $(sha256sum "$BIN_DIR/$bin" | cut -d' ' -f1)"
    done
    echo "version etcd: $("$BIN_DIR/etcd" --version 2>&1 | head -n1)"
    echo "version kube-apiserver: $("$BIN_DIR/kube-apiserver" --version 2>&1 | head -n1)"
    echo "version kubectl: $("$BIN_DIR/kubectl" version --client 2>&1 | head -n1)"
    echo "controllers: none (no kube-controller-manager, no scheduler)"
    echo "admission: apiserver defaults minus ServiceAccount"
    echo "authorization: AlwaysAllow, one-time token (not recorded here)"
  } > "$STAND_DIR/manifest.txt"

  start_component etcd "$BIN_DIR/etcd" \
    --data-dir "$STAND_DIR/etcd" \
    --listen-client-urls "http://127.0.0.1:$ETCD_PORT" \
    --advertise-client-urls "http://127.0.0.1:$ETCD_PORT" \
    --listen-peer-urls "http://127.0.0.1:$ETCD_PEER_PORT" \
    --initial-advertise-peer-urls "http://127.0.0.1:$ETCD_PEER_PORT" \
    --initial-cluster "default=http://127.0.0.1:$ETCD_PEER_PORT"
  wait_for "etcd" etcd curl --silent --fail --noproxy '*' --max-time 2 "http://127.0.0.1:$ETCD_PORT/health"

  start_component kube-apiserver "$BIN_DIR/kube-apiserver" \
    --etcd-servers "http://127.0.0.1:$ETCD_PORT" \
    --bind-address 127.0.0.1 \
    --secure-port "$APISERVER_PORT" \
    --cert-dir "$STAND_DIR/certs" \
    --authorization-mode AlwaysAllow \
    --token-auth-file "$STAND_DIR/tokens.csv" \
    --disable-admission-plugins ServiceAccount \
    --service-account-issuer https://b08.invalid \
    --service-account-key-file "$STAND_DIR/certs/sa.key" \
    --service-account-signing-key-file "$STAND_DIR/certs/sa.key" \
    --service-cluster-ip-range 10.0.0.0/24

  # TLS verification is skipped only for this loopback self-signed apiserver;
  # the identity check below binds the proxy to it via the kube-system UID.
  cat > "$STAND_DIR/kubeconfig" <<EOF
apiVersion: v1
kind: Config
clusters:
- name: b08
  cluster:
    server: https://127.0.0.1:$APISERVER_PORT
    insecure-skip-tls-verify: true
users:
- name: b08-operator
  user:
    token: $token
contexts:
- name: b08
  context:
    cluster: b08
    user: b08-operator
current-context: b08
EOF
  wait_for "kube-apiserver" kube-apiserver kube get --raw /readyz

  start_component proxy "$BIN_DIR/kubectl" --kubeconfig "$STAND_DIR/kubeconfig" \
    proxy --address=127.0.0.1 --port="$PROXY_PORT"
  wait_for "kubectl proxy" proxy proxy_get /version

  local direct_uid proxied_uid version
  direct_uid="$(kube get --raw /api/v1/namespaces/kube-system | json_uid)"
  proxied_uid="$(proxy_get /api/v1/namespaces/kube-system | json_uid)"
  [[ -n "$direct_uid" && "$direct_uid" == "$proxied_uid" ]] \
    || die "proxy does not lead to this stand's apiserver (kube-system UID mismatch)"
  version="$(proxy_get /version | grep -o '"gitVersion": *"[^"]*"' | sed 's/.*"\([^"]*\)"$/\1/')"
  {
    echo "apiserver gitVersion via proxy: $version"
    echo "kube-system uid: $direct_uid"
    echo "endpoint: http://127.0.0.1:$PROXY_PORT"
  } >> "$STAND_DIR/manifest.txt"

  trap - EXIT
  echo "B08 stand is up: $STAND_DIR (manifest.txt)"
  echo "APRIME_B08_ENDPOINT=http://127.0.0.1:$PROXY_PORT APRIME_B08_DISPOSABLE=true"
}

cmd_status() {
  require_stand_dir
  [[ -f "$STAND_DIR/$MARKER" ]] || die "$STAND_DIR is not a B08 stand"
  local all=0 status
  for name in etcd kube-apiserver proxy; do
    status=0
    owned_pid "$name" > /dev/null || status=$?
    case "$status" in
      0) echo "$name: running" ;;
      2) echo "$name: PID file points outside this stand"; all=1 ;;
      *) echo "$name: stopped"; all=1 ;;
    esac
  done
  return "$all"
}

cmd_down() {
  require_stand_dir
  [[ -f "$STAND_DIR/$MARKER" ]] || die "$STAND_DIR is not a B08 stand"
  stop_all || die "some components were not stopped; state directory kept"
  if [[ "${1:-}" == --purge ]]; then
    rm -rf -- "$STAND_DIR"
    echo "removed $STAND_DIR"
  fi
}

# Sourcing (for offline fault-injection tests) defines functions only.
[[ "${BASH_SOURCE[0]}" == "$0" ]] || return 0

case "${1:-}" in
  up) cmd_up ;;
  status) cmd_status ;;
  down) shift; cmd_down "$@" ;;
  -h|--help) usage ;;
  *) usage >&2; exit 2 ;;
esac

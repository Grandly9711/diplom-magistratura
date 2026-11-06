#!/usr/bin/env bash
set -euo pipefail

# Offline test for b08-disposable-stand.sh: fake etcd/kube-apiserver/kubectl,
# curl and openssl; nothing listens on a port and no cluster is contacted.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$ROOT_DIR/scripts/b08-disposable-stand.sh"
TEST_DIR="$(mktemp -d "$ROOT_DIR/.test-b08-stand.XXXXXX")"
FOREIGN_PID=""
cleanup() {
  [[ -n "$FOREIGN_PID" ]] && kill "$FOREIGN_PID" 2>/dev/null || true
  pkill -f -- "$TEST_DIR/" 2>/dev/null || true
  rm -rf -- "$TEST_DIR"
}
trap cleanup EXIT
mkdir -p "$TEST_DIR/k8s" "$TEST_DIR/tools"

for name in etcd kube-apiserver; do
  cat > "$TEST_DIR/k8s/$name" <<'EOF'
#!/usr/bin/env bash
if [[ "${1:-}" == --version ]]; then echo "fake $0 v0"; exit 0; fi
while :; do sleep 1; done
EOF
done
cat > "$TEST_DIR/k8s/kubectl" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *" proxy "*) while :; do sleep 1; done ;;
  *"version --client"*) echo "Client Version: fake" ;;
  *"get --raw /readyz") echo ok ;;
  *"get --raw /api/v1/namespaces/kube-system") echo '{"metadata":{"uid": "uid-direct"}}' ;;
  *) exit 90 ;;
esac
EOF
cat > "$TEST_DIR/tools/curl" <<'EOF'
#!/usr/bin/env bash
case "${!#}" in
  */health) echo '{"health":"true"}' ;;
  */version) echo '{"gitVersion": "v0.0.0-fake"}' ;;
  */api/v1/namespaces/kube-system) printf '{"metadata":{"uid": "%s"}}\n' "${FAKE_PROXY_UID:-uid-direct}" ;;
  *) exit 22 ;;
esac
EOF
cat > "$TEST_DIR/tools/openssl" <<'EOF'
#!/usr/bin/env bash
while [[ "$#" -gt 0 ]]; do
  if [[ "$1" == -out ]]; then echo fake-key > "$2"; exit 0; fi
  shift
done
exit 91
EOF
chmod +x "$TEST_DIR/k8s/"* "$TEST_DIR/tools/"*

# High ports chosen per run; nothing listens on them because fakes do not bind.
base=$((40000 + RANDOM % 20000))
stand() {
  B08_STAND_DIR="$1" B08_BIN_DIR="$TEST_DIR/k8s" B08_READY_TIMEOUT=5 \
    B08_ETCD_PORT="$base" B08_ETCD_PEER_PORT="$((base + 1))" \
    B08_APISERVER_PORT="$((base + 2))" B08_PROXY_PORT="$((base + 3))" \
    PATH="$TEST_DIR/tools:$PATH" bash "$SCRIPT" "${@:2}"
}
fail() {
  echo "FAIL: $*" >&2
  exit 1
}
running_in() {
  pgrep -f -- "$1/" > /dev/null
}

# 1. up records the manifest without the token; status and down manage only
#    this stand's processes.
S1="$TEST_DIR/s1"
stand "$S1" up > "$TEST_DIR/up.log"
grep -q "^APRIME_B08_ENDPOINT=http://127.0.0.1:$((base + 3)) APRIME_B08_DISPOSABLE=true$" "$TEST_DIR/up.log" || fail "endpoint line"
[[ "$(grep -c '^sha256 ' "$S1/manifest.txt")" -eq 3 ]] || fail "binary hashes"
grep -q '^kube-system uid: uid-direct$' "$S1/manifest.txt" || fail "identity in manifest"
grep -q '^kube-apiserver: .*--bind-address 127.0.0.1 ' "$S1/manifest.txt" || fail "apiserver argv"
token="$(cut -d, -f1 "$S1/tokens.csv")"
[[ -n "$token" ]] && ! grep -qF -- "$token" "$S1/manifest.txt" "$TEST_DIR/up.log" || fail "token leaked"
[[ "$(stat -c %a "$S1/tokens.csv")" == 600 && "$(stat -c %a "$S1")" == 700 ]] || fail "permissions"
stand "$S1" status > /dev/null || fail "status after up"
running_in "$S1" || fail "no processes after up"

# 2. An existing stand directory is never reused.
if stand "$S1" up > /dev/null 2>&1; then fail "reused existing stand directory"; fi

stand "$S1" down --purge > /dev/null
[[ ! -e "$S1" ]] || fail "purge kept directory"
running_in "$S1" && fail "processes survived down"

# 3. A proxy that leads to another apiserver aborts up and stops what started.
S2="$TEST_DIR/s2"
if FAKE_PROXY_UID=uid-other stand "$S2" up > /dev/null 2> "$TEST_DIR/mismatch.log"; then
  fail "accepted proxy to another apiserver"
fi
grep -q 'kube-system UID mismatch' "$TEST_DIR/mismatch.log" || fail "mismatch reason"
running_in "$S2" && fail "processes left after failed up"
[[ ! -e "$S2/etcd.pid" && ! -e "$S2/proxy.pid" ]] || fail "stale PID files after failed up"

# 4. down never signals a PID that does not belong to the stand.
S3="$TEST_DIR/s3"
mkdir -p "$S3"
touch "$S3/.b08-disposable-stand"
sleep 30 &
FOREIGN_PID=$!
echo "$FOREIGN_PID" > "$S3/kube-apiserver.pid"
if stand "$S3" down > /dev/null 2>&1; then fail "down accepted a foreign PID"; fi
kill -0 "$FOREIGN_PID" 2>/dev/null || fail "foreign process was signalled"

# 5. A relative stand directory is refused.
if stand relative-dir up > /dev/null 2>&1; then fail "accepted relative stand directory"; fi

# 6. A component that ignores TERM is escalated to KILL and only then cleaned up.
S4="$TEST_DIR/s4"
mkdir -p "$S4"
touch "$S4/.b08-disposable-stand"
bash -c 'trap "" TERM; while :; do sleep 0.2; done' "$S4/stubborn" &
stubborn=$!
disown "$stubborn"
echo "$stubborn" > "$S4/kube-apiserver.pid"
B08_STOP_TIMEOUT=1 stand "$S4" down > /dev/null || fail "TERM-ignoring component was not stopped"
state="$(sed 's/^.*) //' "/proc/$stubborn/stat" 2>/dev/null | cut -c1 || true)"
[[ -z "$state" || "$state" == Z ]] || fail "TERM-ignoring component survived"
[[ ! -e "$S4/kube-apiserver.pid" ]] || fail "PID file kept after confirmed stop"

# 7. Fault injection: a failed signal or a process that outlives KILL keeps the
#    PID file, makes down fail and blocks purge. No real process is signalled.
S5="$TEST_DIR/s5"
for fault in term-fails kill-fails survives-kill; do
  rm -rf -- "$S5"
  mkdir -p "$S5"
  touch "$S5/.b08-disposable-stand"
  echo 999999 > "$S5/kube-apiserver.pid"
  (
    # shellcheck source=b08-disposable-stand.sh
    source "$SCRIPT"
    STAND_DIR="$S5"
    STOP_TIMEOUT=0
    owned_pid() { [[ "$1" == kube-apiserver ]] && echo 999999 || return 1; }
    alive() { return 0; }
    case "$fault" in
      term-fails) kill() { return 1; } ;;
      kill-fails) kill() { [[ "$1" == -TERM ]]; } ;;
      survives-kill) kill() { return 0; } ;;
    esac
    if stop_component kube-apiserver 2> /dev/null; then exit 10; fi
    [[ -f "$S5/kube-apiserver.pid" ]] || exit 11
    if (cmd_down --purge) > /dev/null 2>&1; then exit 12; fi
    [[ -f "$S5/kube-apiserver.pid" ]] || exit 13
  ) || fail "fault $fault: stop reported success or dropped state (exit $?)"
done

echo "b08-disposable-stand: all offline checks passed"

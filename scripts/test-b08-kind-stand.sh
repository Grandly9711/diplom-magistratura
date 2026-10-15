#!/usr/bin/env bash
set -euo pipefail

# Offline test for b08-kind-stand.sh: fake kind/kubectl/docker/curl; no
# container is started, nothing listens on a port and no cluster is contacted.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$ROOT_DIR/scripts/b08-kind-stand.sh"
TEST_DIR="$(mktemp -d "$ROOT_DIR/.test-b08-kind.XXXXXX")"
cleanup() {
  pkill -f -- "$TEST_DIR/" 2>/dev/null || true
  rm -rf -- "$TEST_DIR"
}
trap cleanup EXIT
mkdir -p "$TEST_DIR/bin" "$TEST_DIR/tools"
CLUSTERS="$TEST_DIR/clusters"
CALLS="$TEST_DIR/kind-calls"
touch "$CLUSTERS" "$CALLS"

cat > "$TEST_DIR/bin/kind" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$CALLS"
name=""
args=("\$@")
for ((i = 0; i < \${#args[@]}; i++)); do
  [[ "\${args[i]}" == --name ]] && name="\${args[i + 1]}"
done
case "\$1 \${2:-}" in
  "version ") echo "kind fake" ;;
  "get clusters") [[ -z "\${FAKE_KIND_GET_FAIL:-}" ]] || exit 1; cat "$CLUSTERS" ;;
  "create cluster") [[ -z "\${FAKE_KIND_CREATE_FAIL:-}" ]] || exit 1; echo "\$name" >> "$CLUSTERS" ;;
  "delete cluster") [[ -z "\${FAKE_KIND_DELETE_FAIL:-}" ]] || exit 1; grep -vxF -- "\$name" "$CLUSTERS" > "$CLUSTERS.tmp" || true; mv "$CLUSTERS.tmp" "$CLUSTERS" ;;
  *) exit 90 ;;
esac
EOF
cat > "$TEST_DIR/bin/kubectl" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *" proxy "*) while :; do sleep 1; done ;;
  *"version --client"*) echo "Client Version: fake" ;;
  *"get --raw /api/v1/namespaces/kube-system") echo '{"metadata":{"uid": "uid-direct"}}' ;;
  *) exit 90 ;;
esac
EOF
cat > "$TEST_DIR/tools/curl" <<'EOF'
#!/usr/bin/env bash
case "${!#}" in
  */readyz) echo ok ;;
  */version) echo '{"gitVersion": "v0.0.0-fake"}' ;;
  */api/v1/namespaces/kube-system) printf '{"metadata":{"uid": "%s"}}\n' "${FAKE_PROXY_UID:-uid-direct}" ;;
  *) exit 22 ;;
esac
EOF
cat > "$TEST_DIR/tools/docker" <<'EOF'
#!/usr/bin/env bash
echo "0.0.0-fake"
EOF
chmod +x "$TEST_DIR/bin/"* "$TEST_DIR/tools/"*

port=$((40000 + RANDOM % 20000))
stand() {
  PATH="$TEST_DIR/tools:$PATH" B08_STAND_DIR="$1" B08_BIN_DIR="$TEST_DIR/bin" \
    B08_READY_TIMEOUT=5 B08_STOP_TIMEOUT=2 B08_PROXY_PORT="$port" \
    bash "$SCRIPT" "${@:2}"
}
fail() {
  echo "FAIL: $*" >&2
  exit 1
}

# Happy path: up records a prefixed cluster, prints the opt-ins, down deletes
# exactly that cluster and stops the proxy.
ok="$TEST_DIR/ok"
stand "$ok" up > "$TEST_DIR/up.out" || fail "up failed"
grep -q "APRIME_B08_CONTROLLERS=true" "$TEST_DIR/up.out" || fail "up did not print opt-ins"
name="$(<"$ok/cluster-name")"
[[ "$name" =~ ^aprime-b08k-[0-9a-f]{12}$ ]] || fail "unexpected cluster name $name"
grep -qxF -- "$name" "$CLUSTERS" || fail "cluster not created"
grep -q -- "--image kindest/node:v1.37.0@sha256:" "$CALLS" || fail "node image not pinned in create"
grep -q -- "--kubeconfig $ok/kubeconfig" "$CALLS" || fail "kind did not get the stand kubeconfig"
! grep -q -- "--config" "$CALLS" || fail "default stand passed a kind config"
! grep -q "APRIME_B08_AUDIT" "$TEST_DIR/up.out" || fail "default stand announced audit"
grep -qxF "audit: kind defaults (off)" "$ok/manifest.txt" || fail "manifest does not record audit off"
stand "$ok" status > /dev/null || fail "status of running stand failed"
echo "other-cluster" >> "$CLUSTERS"
stand "$ok" down --purge > /dev/null || fail "down failed"
[[ ! -e "$ok" ]] || fail "purge left the state directory"
! grep -qxF -- "$name" "$CLUSTERS" || fail "cluster not deleted"
grep -qxF other-cluster "$CLUSTERS" || fail "down touched another cluster"

# B08_AUDIT=1 passes the written kind config, which mounts the written policy
# and sends audit to the apiserver's stdout; the manifest pins both files.
audit="$TEST_DIR/audit"
: > "$CALLS"
B08_AUDIT=1 stand "$audit" up > "$TEST_DIR/audit-up.out" || fail "audit up failed"
grep -q "APRIME_B08_CONTROLLERS=true APRIME_B08_AUDIT=true" "$TEST_DIR/audit-up.out" || fail "audit stand did not announce audit"
grep -q -- "create cluster .* --config $audit/kind-config.yaml" "$CALLS" || fail "audit create did not pass the kind config"
grep -qxF "  - hostPath: $audit/audit-policy.yaml" "$audit/kind-config.yaml" || fail "kind config does not mount the policy"
grep -qF 'audit-log-path: "-"' "$audit/kind-config.yaml" || fail "kind config does not send audit to stdout"
grep -qF 'resources: [{group: apps, resources: [deployments]}]' "$audit/audit-policy.yaml" || fail "policy does not select Deployments"
grep -qF 'resources: [mutatingadmissionpolicies, mutatingadmissionpolicybindings, mutatingwebhookconfigurations, validatingadmissionpolicies, validatingadmissionpolicybindings, validatingwebhookconfigurations]' "$audit/audit-policy.yaml" || fail "policy does not select admission-object writes"
for file in audit-policy.yaml kind-config.yaml; do
  grep -qxF "sha256 $file: $(sha256sum "$audit/$file" | cut -d' ' -f1)" "$audit/manifest.txt" || fail "manifest does not pin $file"
done
stand "$audit" down --purge > /dev/null || fail "audit down failed"
: > "$CALLS"
B08_AUDIT=yes stand "$TEST_DIR/audit-yes" up 2> /dev/null && fail "B08_AUDIT=yes accepted"
B08_AUDIT=1 stand "$TEST_DIR/audit dir" up 2> /dev/null && fail "audit stand accepted a path unsafe for YAML"
! grep -q "create cluster" "$CALLS" || fail "audit refusal still created a cluster"
[[ ! -e "$TEST_DIR/audit-yes" && ! -e "$TEST_DIR/audit dir" ]] || fail "audit refusal created stand state"

# Docker/listing failure is not proof that a cluster is absent: down must keep
# its recorded name and block purge, and up must refuse before creating state.
unreachable="$TEST_DIR/unreachable"
stand "$unreachable" up > /dev/null || fail "unreachable fixture up failed"
unreachable_name="$(<"$unreachable/cluster-name")"
FAKE_KIND_GET_FAIL=1 stand "$unreachable" down --purge > /dev/null 2>&1 && fail "listing failure reported successful down"
[[ -f "$unreachable/cluster-name" ]] || fail "listing failure dropped cluster state"
grep -qxF -- "$unreachable_name" "$CLUSTERS" || fail "listing failure removed cluster"
FAKE_KIND_DELETE_FAIL=1 stand "$unreachable" down --purge > /dev/null 2>&1 && fail "delete failure reported successful down"
[[ -f "$unreachable/cluster-name" ]] || fail "delete failure dropped cluster state"
stand "$unreachable" down --purge > /dev/null || fail "down after Docker recovery failed"
: > "$CALLS"
FAKE_KIND_GET_FAIL=1 stand "$TEST_DIR/list-fail" up > /dev/null 2>&1 && fail "up accepted unavailable cluster inventory"
[[ ! -e "$TEST_DIR/list-fail" ]] || fail "inventory failure created stand state"
! grep -q "create cluster" "$CALLS" || fail "inventory failure still created a cluster"

# An existing directory and an unpinned image are refused before any create.
mkdir -p "$TEST_DIR/exists"
: > "$CALLS"
stand "$TEST_DIR/exists" up 2> /dev/null && fail "existing directory accepted"
B08_NODE_IMAGE=kindest/node:v1.37.0 stand "$TEST_DIR/unpinned" up 2> /dev/null && fail "unpinned image accepted"
! grep -q "create cluster" "$CALLS" || fail "refusal still created a cluster"

# A failed create and a proxy that leads elsewhere both remove what was started.
FAKE_KIND_CREATE_FAIL=1 stand "$TEST_DIR/create-fail" up 2> /dev/null && fail "failed create reported success"
FAKE_PROXY_UID=uid-other stand "$TEST_DIR/mismatch" up 2> /dev/null && fail "proxy UID mismatch accepted"
[[ ! -e "$TEST_DIR/mismatch/cluster-name" ]] || fail "mismatch left a recorded cluster"
! grep -q aprime-b08k- "$CLUSTERS" || fail "failed up left a cluster: $(cat "$CLUSTERS")"
! pgrep -f -- "$TEST_DIR/mismatch/" > /dev/null || fail "failed up left the proxy running"

# A tampered cluster name is refused and nothing is deleted.
tampered="$TEST_DIR/tampered"
stand "$tampered" up > /dev/null || fail "second up failed"
echo other-cluster > "$tampered/cluster-name"
: > "$CALLS"
stand "$tampered" down 2> /dev/null && fail "down accepted a foreign cluster name"
! grep -q "delete cluster" "$CALLS" || fail "down tried to delete a foreign cluster"
grep -qxF other-cluster "$CLUSTERS" || fail "foreign cluster deleted"

# Failed signals and a process surviving KILL must retain PID/cluster state
# and prevent purge. These injected functions never signal a real process.
for fault in term-fails kill-fails survives-kill; do
  failed_stop="$TEST_DIR/stop-$fault"
  mkdir -p "$failed_stop"
  touch "$failed_stop/.b08-kind-stand"
  echo 999999 > "$failed_stop/proxy.pid"
  echo aprime-b08k-0123456789ab > "$failed_stop/cluster-name"
  (
    # shellcheck source=b08-kind-stand.sh
    source "$SCRIPT"
    STAND_DIR="$failed_stop"
    BIN_DIR="$TEST_DIR/bin"
    STOP_TIMEOUT=0
    proxy_pid() { echo 999999; }
    alive() { return 0; }
    case "$fault" in
      term-fails) kill() { return 1; } ;;
      kill-fails) kill() { [[ "$1" == -TERM ]]; } ;;
      survives-kill) kill() { return 0; } ;;
    esac
    if stop_proxy > /dev/null 2>&1; then exit 10; fi
    [[ -f "$STAND_DIR/proxy.pid" ]] || exit 11
    if (cmd_down --purge) > /dev/null 2>&1; then exit 12; fi
    [[ -f "$STAND_DIR/proxy.pid" && -f "$STAND_DIR/cluster-name" ]] || exit 13
  ) || fail "fault $fault dropped state or reported success (exit $?)"
done

echo "test-b08-kind-stand: PASS"

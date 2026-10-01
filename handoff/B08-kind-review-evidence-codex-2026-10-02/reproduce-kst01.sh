#!/usr/bin/env bash
set -euo pipefail

# Offline regression oracle for KST-01. It creates only its own temporary
# files. Fake kind refuses inventory; no Docker, cluster or process is touched.
# Exit 1 on the reviewed bug, exit 0 when inventory failure preserves state.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SCRIPT="${1:-$ROOT_DIR/scripts/b08-kind-stand.sh}"
TEST_DIR="$(mktemp -d /tmp/aprime-kst01.XXXXXX)"
trap 'rm -rf -- "$TEST_DIR"' EXIT
mkdir -p "$TEST_DIR/bin" "$TEST_DIR/stand"
cat > "$TEST_DIR/bin/kind" <<'EOF'
#!/usr/bin/env bash
echo 'injected: Docker inventory unavailable' >&2
exit 1
EOF
cat > "$TEST_DIR/bin/kubectl" <<'EOF'
#!/usr/bin/env bash
exit 0
EOF
chmod +x "$TEST_DIR/bin/kind" "$TEST_DIR/bin/kubectl"
touch "$TEST_DIR/stand/.b08-kind-stand"
echo aprime-b08k-0123456789ab > "$TEST_DIR/stand/cluster-name"
down_exit=0
B08_BIN_DIR="$TEST_DIR/bin" B08_STAND_DIR="$TEST_DIR/stand" \
  bash "$SCRIPT" down --purge || down_exit=$?
printf 'observed down exit: %s\n' "$down_exit"
if [[ "$down_exit" -eq 0 || ! -f "$TEST_DIR/stand/cluster-name" ]]; then
  echo 'FAIL: inventory failure reported successful down or lost cluster state'
  exit 1
fi
echo 'PASS: inventory failure keeps cluster state and blocks purge'

#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEST_DIR="$(mktemp -d "$ROOT_DIR/.test-context.XXXXXX")"
trap 'rm -rf -- "$TEST_DIR"' EXIT
mkdir -p "$TEST_DIR/bin"

cat > "$TEST_DIR/bin/minikube" <<'EOF'
#!/usr/bin/env bash
printf 'minikube %s\n' "$*" >> "$COMMAND_LOG"
if [[ "$*" == *' service '* ]]; then
  printf 'http://127.0.0.1:30000\n'
fi
EOF

cat > "$TEST_DIR/bin/kubectl" <<'EOF'
#!/usr/bin/env bash
printf 'kubectl %s\n' "$*" >> "$COMMAND_LOG"
if [[ "$1" != --context || "$2" != demo ]]; then
  printf 'kubectl call was not bound to demo: %s\n' "$*" >&2
  exit 99
fi
EOF
chmod +x "$TEST_DIR/bin/minikube" "$TEST_DIR/bin/kubectl"

COMMAND_LOG="$TEST_DIR/commands.log" PATH="$TEST_DIR/bin:$PATH" \
  MINIKUBE_PROFILE=demo START_MINIKUBE=true \
  bash "$ROOT_DIR/minikube.sh" > "$TEST_DIR/output.log"

grep -q '^minikube start -p demo --keep-context ' "$TEST_DIR/commands.log"
if grep -q 'update-context' "$TEST_DIR/commands.log"; then
  echo 'minikube attempted to switch the shared context' >&2
  exit 1
fi
if grep '^kubectl ' "$TEST_DIR/commands.log" | grep -v '^kubectl --context demo ' >/dev/null; then
  echo 'kubectl was called without the selected context' >&2
  exit 1
fi
echo 'minikube context isolation: passed (fake commands only)'

#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEST_DIR="$(mktemp -d "$ROOT_DIR/.test-context.XXXXXX")"
trap 'rm -rf -- "$TEST_DIR"' EXIT
mkdir -p "$TEST_DIR/bin" "$TEST_DIR/repo/scripts" "$TEST_DIR/project/k8s"
cp "$ROOT_DIR/scripts/check-pipeline-on-project.sh" "$TEST_DIR/repo/scripts/"
printf 'kind: Namespace\n' > "$TEST_DIR/project/k8s/namespace.yaml"
printf 'kind: Deployment\n' > "$TEST_DIR/project/k8s/deployment.yaml"

cat > "$TEST_DIR/bin/minikube" <<'EOF'
#!/usr/bin/env bash
printf 'minikube %s\n' "$*" >> "$COMMAND_LOG"
if [[ "$*" == *' status' ]]; then
  [[ -e "$CLUSTER_STARTED" ]]
elif [[ "$1" == start ]]; then
  touch "$CLUSTER_STARTED"
fi
EOF
cat > "$TEST_DIR/bin/kubectl" <<'EOF'
#!/usr/bin/env bash
printf 'kubectl %s KUBECONFIG=%s\n' "$*" "${KUBECONFIG:-}" >> "$COMMAND_LOG"
if [[ "$1" == config && "$2" == view ]]; then
  echo 'apiVersion: v1'
  exit 0
fi
if [[ "$1" == config && "$2" == use-context && "$3" == demo ]]; then
  [[ -n "${KUBECONFIG:-}" && -f "$KUBECONFIG" ]] || exit 96
  printf 'selected=demo\n' >> "$KUBECONFIG"
  exit 0
fi
if [[ "$1" == --context && "$2" == demo ]]; then
  exit 0
fi
[[ -n "${KUBECONFIG:-}" && -f "$KUBECONFIG" ]] || exit 97
grep -q '^selected=demo$' "$KUBECONFIG" || exit 98
EOF
cat > "$TEST_DIR/repo/pipeline-tool" <<'EOF'
#!/usr/bin/env bash
if [[ "$1" == generate ]]; then
  while [[ "$#" -gt 0 ]]; do
    if [[ "$1" == --output ]]; then
      mkdir -p "$2"
      printf 'pipeline {\n}\n' > "$2/Jenkinsfile"
      exit 0
    fi
    shift
  done
  exit 99
fi
EOF
cat > "$TEST_DIR/repo/scripts/realtime-service-watch.sh" <<'EOF'
#!/usr/bin/env bash
kubectl get svc -n demo
EOF
cat > "$TEST_DIR/repo/scripts/minikube-service-integration.sh" <<'EOF'
#!/usr/bin/env bash
kubectl get svc -n demo
EOF
chmod +x "$TEST_DIR/bin/"* "$TEST_DIR/repo/pipeline-tool" "$TEST_DIR/repo/scripts/"*

COMMAND_LOG="$TEST_DIR/commands.log" CLUSTER_STARTED="$TEST_DIR/started" \
  PATH="$TEST_DIR/bin:$PATH" TMPDIR="$TEST_DIR" MINIKUBE_PROFILE=demo \
  bash "$TEST_DIR/repo/scripts/check-pipeline-on-project.sh" \
    --project "$TEST_DIR/project" --skip-smoke --tmp-output \
    --minikube-check --start-minikube > "$TEST_DIR/output.log"

grep -q '^minikube start -p demo --keep-context ' "$TEST_DIR/commands.log"
grep -q '^kubectl --context demo apply -f ' "$TEST_DIR/commands.log"
grep -q '^kubectl config use-context demo KUBECONFIG=' "$TEST_DIR/commands.log"
[[ "$(grep -c '^kubectl get svc -n demo ' "$TEST_DIR/commands.log")" -eq 2 ]]
if grep -q 'update-context' "$TEST_DIR/commands.log"; then
  echo 'shared context was switched' >&2
  exit 1
fi
if grep '^kubectl get svc -n demo ' "$TEST_DIR/commands.log" | grep -v "KUBECONFIG=$TEST_DIR/pipeline-kubeconfig" >/dev/null; then
  echo 'a child command did not inherit the private kubeconfig' >&2
  exit 1
fi
if compgen -G "$TEST_DIR/pipeline-kubeconfig.*" >/dev/null; then
  echo 'private kubeconfig was not removed' >&2
  exit 1
fi
echo 'pipeline helper context isolation: passed (fake commands only)'

#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEST_DIR="$(mktemp -d "${TMPDIR:-/tmp}/pipeline-live-target.XXXXXX")"
trap 'rm -rf -- "$TEST_DIR"' EXIT
mkdir -p "$TEST_DIR/repo/scripts" "$TEST_DIR/project"
cp "$ROOT_DIR/scripts/check-pipeline-on-project.sh" "$TEST_DIR/repo/scripts/"

cat > "$TEST_DIR/repo/pipeline-tool" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$TOOL_LOG"
case "$1" in
  generate)
    while [[ $# -gt 0 ]]; do
      if [[ "$1" == --output ]]; then
        mkdir -p "$2"
        printf 'pipeline {\n}\n' > "$2/Jenkinsfile"
        exit 0
      fi
      shift
    done
    exit 99
    ;;
  test-pipeline)
    [[ " $* " == *' --run-kubernetes-checks '* ]] || exit 41
    [[ " $* " == *' --kube-context demo '* ]] || exit 42
    [[ " $* " == *' --workload api '* ]] || exit 43
    [[ " $* " == *' --container application '* ]] || exit 44
    [[ " $* " == *' --namespace demo '* ]] || exit 45
    ;;
esac
EOF
chmod +x "$TEST_DIR/repo/pipeline-tool"

TOOL_LOG="$TEST_DIR/tool.log" MINIKUBE_PROFILE=demo \
  bash "$TEST_DIR/repo/scripts/check-pipeline-on-project.sh" \
    --project "$TEST_DIR/project" --skip-smoke --tmp-output \
    --run-kubernetes-checks --namespace demo --workload api --container application \
    > "$TEST_DIR/output.log"

grep -q '^generate .*--kube-context demo --workload api --container application' "$TEST_DIR/tool.log"
grep -q '^test-pipeline .*--kube-context demo --workload api --container application' "$TEST_DIR/tool.log"

if TOOL_LOG="$TEST_DIR/no-namespace-tool.log" MINIKUBE_PROFILE=demo \
  bash "$TEST_DIR/repo/scripts/check-pipeline-on-project.sh" \
    --project "$TEST_DIR/project" --skip-smoke --tmp-output \
    --run-kubernetes-checks --workload api --container application \
    > "$TEST_DIR/no-namespace-output.log" 2>&1; then
  echo 'live checks accepted an omitted namespace' >&2
  exit 1
fi
grep -q -- '--namespace is required' "$TEST_DIR/no-namespace-output.log"
if [[ -e "$TEST_DIR/no-namespace-tool.log" ]]; then
  echo 'the helper invoked pipeline-tool before requiring an explicit namespace' >&2
  exit 1
fi

if TOOL_LOG="$TEST_DIR/missing-tool.log" MINIKUBE_PROFILE=demo \
  bash "$TEST_DIR/repo/scripts/check-pipeline-on-project.sh" \
    --project "$TEST_DIR/project" --skip-smoke --tmp-output \
    --run-kubernetes-checks --namespace demo --workload api \
    > "$TEST_DIR/missing-output.log" 2>&1; then
  echo 'live checks accepted a missing container' >&2
  exit 1
fi
grep -q -- '--container is required' "$TEST_DIR/missing-output.log"
if [[ -e "$TEST_DIR/missing-tool.log" ]]; then
  echo 'the helper invoked pipeline-tool before validating the live target' >&2
  exit 1
fi

if TOOL_LOG="$TEST_DIR/foreign-tool.log" MINIKUBE_PROFILE=demo \
  bash "$TEST_DIR/repo/scripts/check-pipeline-on-project.sh" \
    --project "$TEST_DIR/project" --skip-smoke --tmp-output \
    --run-kubernetes-checks --namespace demo --kube-context prod --workload api --container application \
    > "$TEST_DIR/foreign-output.log" 2>&1; then
  echo 'live checks accepted a context outside the minikube profile' >&2
  exit 1
fi
grep -q -- '--kube-context must match MINIKUBE_PROFILE' "$TEST_DIR/foreign-output.log"
if [[ -e "$TEST_DIR/foreign-tool.log" ]]; then
  echo 'the helper invoked pipeline-tool before rejecting the foreign context' >&2
  exit 1
fi

if TOOL_LOG="$TEST_DIR/k3s-tool.log" \
  bash "$TEST_DIR/repo/scripts/check-pipeline-on-project.sh" \
    --project "$TEST_DIR/project" --skip-smoke --tmp-output \
    --run-kubernetes-checks --kubernetes-runtime k3s --namespace demo --workload api --container application \
    > "$TEST_DIR/k3s-output.log" 2>&1; then
  echo 'live k3s checks accepted an omitted context' >&2
  exit 1
fi
grep -q -- '--kube-context is required' "$TEST_DIR/k3s-output.log"
if [[ -e "$TEST_DIR/k3s-tool.log" ]]; then
  echo 'the helper invoked pipeline-tool before requiring the k3s context' >&2
  exit 1
fi

echo 'pipeline helper live target: passed (fake pipeline-tool only)'

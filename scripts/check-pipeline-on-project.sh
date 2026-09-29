#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

PROJECT_PATH=""
PIPELINE_TOOL="$ROOT_DIR/pipeline-tool"
PIPELINE_IMAGE="${PIPELINE_IMAGE:-}"
KEEP_OUTPUT=false
SKIP_SMOKE=false
OUTPUT_DIR=""
SCOPED_KUBECONFIG=""
TMP_OUTPUT=false
MINIKUBE_CHECK=false
START_MINIKUBE=false
MINIKUBE_NAMESPACE="default"
MINIKUBE_NAMESPACE_EXPLICIT=false
K8S_MANIFEST_DIR=""
MINIKUBE_SERVICES=""
MINIKUBE_PATHS=""
MINIKUBE_SCHEME="http"
ROLLOUT_TIMEOUT="240s"
MINIKUBE_CPUS="${MINIKUBE_CPUS:-2}"
MINIKUBE_MEMORY="${MINIKUBE_MEMORY:-4096}"
MINIKUBE_DISK_SIZE="${MINIKUBE_DISK_SIZE:-10g}"
MINIKUBE_DRIVER="${MINIKUBE_DRIVER:-docker}"
MINIKUBE_PROFILE="${MINIKUBE_PROFILE:-minikube}"
PYTHON_DOCKER_IMAGE="${PYTHON_DOCKER_IMAGE:-python:latest}"
MINIKUBE_HOSTPATH_OWNER="${MINIKUBE_HOSTPATH_OWNER:-1000:1000}"
RUN_PIPELINE_INTEGRATION=false
INTEGRATION_REPORT=""
KUBERNETES_SELECTOR=""
KUBERNETES_RUNTIME="${KUBERNETES_RUNTIME:-minikube}"
KUBERNETES_IMAGE_INJECTION="${KUBERNETES_IMAGE_INJECTION:-none}"
KUBERNETES_CONTEXT=""
KUBERNETES_WORKLOAD=""
KUBERNETES_CONTAINER=""
KUBERNETES_SMOKE_URL=""
KUBERNETES_WATCH=false
KUBERNETES_WATCH_INTERVAL="5s"
KUBERNETES_WATCH_DURATION="1m"
KUBERNETES_METRICS=false
KUBERNETES_EVENTS=false
KUBERNETES_LOGS=false
RUN_KUBERNETES_CHECKS=false
KUBERNETES_FAILURE_TESTS=false
KUBERNETES_SCALE_FAILURE_TEST=false
KUBE_BENCH=false
KUBE_BENCH_BENCHMARK=""
KUBE_BENCH_CONFIG=""
KUBESCAPE=false
KUBESCAPE_FRAMEWORK=""
KUBESCAPE_POLICY=""
KUBESCAPE_THRESHOLD=""
GENERATE_OBSERVABILITY=false
GENERATE_BENCHMARKS=false
GENERATE_DORA=false
DORA_INPUT=""
DORA_REPORT=""
DORA_PROMETHEUS_OUTPUT=""
SERVE_DORA=false
DORA_LISTEN=":9091"
GENERATE_CMD=()
TEST_PIPELINE_CMD=()
DORA_CMD=()

usage() {
  cat <<'EOF'
Check generated CI/CD pipelines on a test project.

Usage:
  ./scripts/check-pipeline-on-project.sh --project <path> [options]

Options:
  -p, --project <path>       Path to target test project (required)
      --tool <path>          Path to pipeline-tool binary (default: ./pipeline-tool)
      --image <name>         Container image name passed to generated pipeline
      --tmp-output           Generate into temp dir instead of project directory
      --keep-output          Keep generated output directory
      --skip-smoke           Skip local smoke commands
      --minikube-check       Apply manifests and validate services in minikube
      --start-minikube       Start minikube before deploy (used with --minikube-check)
      --namespace <name>     Namespace for checks (required for live checks; minikube demo defaults to default)
      --k8s-dir <path>       Manifests directory (default: <project>/k8s)
      --services <list>      Comma-separated services for integration checks
      --paths <spec>         Per-service HTTP paths: svc1=/health,svc2=/login
      --scheme <http|https>  Scheme for integration checks (default: http)
      --rollout-timeout <t>  Rollout timeout, example: 240s
      --python-image <img>   Docker image for Python smoke checks (default: python:latest)
      --hostpath-owner <uid:gid> Owner for minikube hostPath dirs (default: 1000:1000)
      --integration-report <path> Run pipeline-tool test-pipeline and write JSON report
      --run-kubernetes            Run live Kubernetes checks through pipeline-tool test-pipeline
      --run-kubernetes-checks     Alias for --run-kubernetes
      --kubernetes-runtime <name> Kubernetes runtime: minikube, k3s, external (default: minikube)
      --kube-context <name>       Context for live checks (minikube defaults to selected profile)
      --workload <name>           Exact Deployment for live checks
      --container <name>          Exact container for live checks
      --image-injection <mode>    Image injection mode: none, workloads (default: none)
      --selector <selector>       Kubernetes selector for live/failure checks
      --smoke-url <url>           HTTP smoke URL for pipeline-tool live checks
      --watch                     Enable realtime snapshots in pipeline-tool live checks
      --watch-interval <t>        Snapshot interval for --watch (default: 5s)
      --watch-duration <t>        Snapshot duration for --watch (default: 1m)
      --metrics                   Collect kubectl top metrics when available
      --events                    Collect Kubernetes warning events
      --logs                      Collect degraded pod logs
      --failure-tests             Run opt-in rollout/pod resilience checks (requires --run-kubernetes)
      --scale-failure-test        Include destructive scale down/up check (requires --failure-tests and --selector)
      --kube-bench                Add opt-in kube-bench CIS scan stage to the pipeline
      --kube-bench-benchmark <n>  kube-bench CIS benchmark target (e.g. cis-1.9, k3s-cis-1.7)
      --kube-bench-config <dir>   kube-bench custom controls directory
      --kubescape                 Add opt-in kubescape framework scan stage
      --kubescape-framework <l>   kubescape frameworks, e.g. nsa,mitre,cis
      --kubescape-policy <file>   kubescape custom framework/controls file
      --kubescape-threshold <n>   Fail build when kubescape compliance score is below n
      --observability             Generate observability starter assets
      --benchmarks                Add benchmark stage/report to generated Jenkinsfile
      --dora                      Add DORA report stage and aggregate DORA reports
      --dora-input <path>         Directory with archived dora-report.json files
      --dora-report <path>        Write aggregated DORA JSON report
      --dora-prometheus <path>    Write DORA metrics in Prometheus text format
      --prometheus-output <path>  Alias for --dora-prometheus
      --serve-dora                Start DORA /metrics exporter after aggregation
      --dora-listen <addr>        Listen address for --serve-dora (default: :9091)
  -h, --help                 Show help

Examples:
  ./scripts/check-pipeline-on-project.sh --project ../tests_projects/Jarvis-Desktop-Voice-Assistant
  ./scripts/check-pipeline-on-project.sh -p ../tests_projects/python-beginner-projects --skip-smoke
  ./scripts/check-pipeline-on-project.sh -p ../tests_projects/SomeProject --minikube-check --namespace demo
  ./scripts/check-pipeline-on-project.sh -p ./demo --integration-report ./reports/integration.json --run-kubernetes --namespace demo --workload api --container application --watch --metrics
EOF
}

require_cmd() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: command not found: $cmd" >&2
    exit 1
  fi
}

# All direct kubectl calls select the requested profile, regardless of the
# user's current context. Child health scripts inherit a private kubeconfig.
kube() {
  command kubectl --context "$MINIKUBE_PROFILE" "$@"
}

scope_kubeconfig_for_children() {
  SCOPED_KUBECONFIG="$(mktemp "${TMPDIR:-/tmp}/pipeline-kubeconfig.XXXXXX")"
  if ! kubectl config view --raw --flatten > "$SCOPED_KUBECONFIG"; then
    echo "Error: cannot snapshot kubeconfig for isolated minikube checks." >&2
    return 1
  fi
  export KUBECONFIG="$SCOPED_KUBECONFIG"
  kubectl config use-context "$MINIKUBE_PROFILE" >/dev/null
}

print_command() {
  printf '>>'
  printf ' %q' "$@"
  printf '\n'
}

docker_daemon_available() {
  if ! command -v docker >/dev/null 2>&1; then
    return 1
  fi
  docker info >/dev/null 2>&1
}

has_test_files() {
  local project="$1"
  if find "$project" -type f -name '*_test.go' -print -quit | grep -q .; then
    return 0
  fi
  if find "$project" -type f \( -name '*.test.js' -o -name '*.spec.js' -o -name '*.test.ts' -o -name '*.spec.ts' \) -print -quit | grep -q .; then
    return 0
  fi
  if find "$project" -type f \( -name 'test_*.py' -o -name '*_test.py' \) -print -quit | grep -q .; then
    return 0
  fi
  return 1
}

run_in_project() {
  local project="$1"
  local cmd="$2"
  echo ">> $cmd"
  (
    cd "$project"
    bash -lc "$cmd"
  )
}

run_npm_smoke() {
  local project="$1"
  local pkg="$project/package.json"
  [[ -f "$pkg" ]] || return 0

  if [[ -f "$project/pnpm-lock.yaml" ]] && command -v pnpm >/dev/null 2>&1; then
    run_in_project "$project" "pnpm install --frozen-lockfile"
    if grep -q '"test"[[:space:]]*:' "$pkg"; then
      run_in_project "$project" "pnpm test"
    fi
    if grep -q '"build"[[:space:]]*:' "$pkg"; then
      run_in_project "$project" "pnpm run build"
    fi
    return 0
  fi

  if [[ -f "$project/yarn.lock" ]] && command -v yarn >/dev/null 2>&1; then
    run_in_project "$project" "yarn install --frozen-lockfile"
    if grep -q '"test"[[:space:]]*:' "$pkg"; then
      run_in_project "$project" "yarn test"
    fi
    if grep -q '"build"[[:space:]]*:' "$pkg"; then
      run_in_project "$project" "yarn build"
    fi
    return 0
  fi

  require_cmd npm
  run_in_project "$project" "npm ci"
  if grep -q '"test"[[:space:]]*:' "$pkg"; then
    run_in_project "$project" "npm test"
  fi
  if grep -q '"build"[[:space:]]*:' "$pkg"; then
    run_in_project "$project" "npm run build"
  fi
}

run_go_smoke() {
  local project="$1"
  [[ -f "$project/go.mod" ]] || return 0

  require_cmd go
  run_in_project "$project" "go mod download"
  if has_test_files "$project"; then
    run_in_project "$project" "go test ./..."
  fi
  run_in_project "$project" "go build ./..."
}

run_python_smoke() {
  local project="$1"
  local has_python=false
  if [[ -f "$project/requirements.txt" || -f "$project/pyproject.toml" ]]; then
    has_python=true
  fi
  if [[ "$has_python" != "true" ]]; then
    return 0
  fi

  local commands=()
  commands+=("python -m pip install --upgrade pip")

  if [[ -f "$project/requirements.txt" ]]; then
    commands+=("python -m pip install -r requirements.txt")
  fi

  if has_test_files "$project"; then
    commands+=("python -m pip install pytest")
    commands+=("python -m pytest")
  fi

  local cmd_script="set -e"
  local one
  for one in "${commands[@]}"; do
    cmd_script="${cmd_script}; ${one}"
  done

  if docker_daemon_available; then
    echo ">> docker run --rm -v $project:/workspace -w /workspace $PYTHON_DOCKER_IMAGE sh -lc \"$cmd_script\""
    docker run --rm \
      -v "$project:/workspace" \
      -w /workspace \
      "$PYTHON_DOCKER_IMAGE" \
      sh -lc "$cmd_script"
    return 0
  fi

  echo "Warning: Docker daemon is unavailable; falling back to local venv for Python smoke checks."
  if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 not found and Docker is unavailable." >&2
    echo "Start Docker daemon or install python3 to run Python smoke checks." >&2
    return 1
  fi

  local venv_dir
  venv_dir="$(mktemp -d "${TMPDIR:-/tmp}/pipeline-py-venv.XXXXXX")"
  (
    cd "$project"
    python3 -m venv "$venv_dir"
    # shellcheck source=/dev/null
    source "$venv_dir/bin/activate"
    bash -lc "$cmd_script"
  )
  rm -rf "$venv_dir"
}

validate_generated_files() {
  local output="$1"
  local jf="$output/Jenkinsfile"

  [[ -s "$jf" ]] || { echo "Missing or empty: $jf" >&2; return 1; }

  grep -q '^pipeline {' "$jf" || { echo "Jenkinsfile looks invalid: $jf" >&2; return 1; }
}

start_minikube_if_needed() {
  if [[ "$START_MINIKUBE" != "true" ]]; then
    return 0
  fi

  require_cmd minikube
  echo "Starting minikube profile '$MINIKUBE_PROFILE'..."
  minikube start \
    -p "$MINIKUBE_PROFILE" \
    --keep-context \
    --cpus="$MINIKUBE_CPUS" \
    --memory="$MINIKUBE_MEMORY" \
    --disk-size="$MINIKUBE_DISK_SIZE" \
    --driver="$MINIKUBE_DRIVER"
}

resolve_k8s_manifest_dir() {
  if [[ -n "$K8S_MANIFEST_DIR" ]]; then
    K8S_MANIFEST_DIR="$(cd "$K8S_MANIFEST_DIR" && pwd)"
    return 0
  fi

  if [[ -d "$PROJECT_PATH/k8s" ]]; then
    K8S_MANIFEST_DIR="$PROJECT_PATH/k8s"
    return 0
  fi

  echo "Error: k8s manifests directory not found. Use --k8s-dir <path>." >&2
  return 1
}

apply_manifests_to_minikube() {
  require_cmd kubectl
  resolve_k8s_manifest_dir

  echo "Applying Kubernetes manifests from: $K8S_MANIFEST_DIR"

  # Apply namespace first when present.
  if [[ -f "$K8S_MANIFEST_DIR/namespace.yaml" ]]; then
    kube apply -f "$K8S_MANIFEST_DIR/namespace.yaml"
  fi
  if [[ -f "$K8S_MANIFEST_DIR/namespace.yml" ]]; then
    kube apply -f "$K8S_MANIFEST_DIR/namespace.yml"
  fi

  local manifests=()
  mapfile -t manifests <<< "$(
    find "$K8S_MANIFEST_DIR" -maxdepth 1 -type f \
      \( -name '*.yaml' -o -name '*.yml' \) \
      ! -name '*example*' \
      ! -name 'namespace.yaml' \
      ! -name 'namespace.yml' | sort
  )"

  if [[ -z "${manifests[0]:-}" ]]; then
    echo "No manifests found to apply in $K8S_MANIFEST_DIR (excluding *example*)." >&2
    return 1
  fi

  local manifest
  for manifest in "${manifests[@]}"; do
    kube apply -f "$manifest"
  done
}

extract_hostpaths_from_manifest() {
  local manifest="$1"
  awk '
    /^[[:space:]]*hostPath:[[:space:]]*$/ {
      in_hostpath = 1
      next
    }
    in_hostpath && /^[[:space:]]*path:[[:space:]]*/ {
      value = $0
      sub(/^[[:space:]]*path:[[:space:]]*/, "", value)
      gsub(/[[:space:]]+$/, "", value)
      print value
      in_hostpath = 0
      next
    }
    in_hostpath && /^[[:space:]]*[A-Za-z0-9_-]+:[[:space:]]*/ {
      in_hostpath = 0
    }
  ' "$manifest"
}

prepare_minikube_hostpaths() {
  if ! command -v minikube >/dev/null 2>&1; then
    return 0
  fi

  local manifests=()
  mapfile -t manifests <<< "$(
    find "$K8S_MANIFEST_DIR" -maxdepth 1 -type f \
      \( -name '*.yaml' -o -name '*.yml' \) \
      ! -name '*example*' | sort
  )"
  if [[ -z "${manifests[0]:-}" ]]; then
    return 0
  fi

  local host_paths=()
  local manifest
  for manifest in "${manifests[@]}"; do
    while IFS= read -r hp; do
      [[ -n "$hp" ]] && host_paths+=("$hp")
    done <<< "$(extract_hostpaths_from_manifest "$manifest")"
  done

  if [[ "${#host_paths[@]}" -eq 0 ]]; then
    return 0
  fi

  mapfile -t host_paths <<< "$(printf '%s\n' "${host_paths[@]}" | sort -u)"

  local path
  for path in "${host_paths[@]}"; do
    echo "Preparing minikube hostPath: $path (owner $MINIKUBE_HOSTPATH_OWNER)"
    minikube -p "$MINIKUBE_PROFILE" ssh \
      "sudo mkdir -p '$path' && sudo chown -R $MINIKUBE_HOSTPATH_OWNER '$path'"
  done
}

wait_rollout_in_namespace() {
  require_cmd kubectl

  local deployments
  mapfile -t deployments <<< "$(kube get deploy -n "$MINIKUBE_NAMESPACE" -o name 2>/dev/null || true)"
  if [[ -z "${deployments[0]:-}" ]]; then
    echo "Warning: no deployments found in namespace '$MINIKUBE_NAMESPACE' after apply."
    return 0
  fi

  local dep
  for dep in "${deployments[@]}"; do
    echo "Waiting rollout: $dep"
    kube rollout status -n "$MINIKUBE_NAMESPACE" "$dep" --timeout="$ROLLOUT_TIMEOUT"
  done
}

run_minikube_state_checks() {
  local watch_script="$ROOT_DIR/scripts/realtime-service-watch.sh"
  local integration_script="$ROOT_DIR/scripts/minikube-service-integration.sh"

  if [[ ! -x "$watch_script" ]]; then
    chmod +x "$watch_script"
  fi
  if [[ ! -x "$integration_script" ]]; then
    chmod +x "$integration_script"
  fi

  echo "Checking real-time service health snapshot..."
  "$watch_script" -n "$MINIKUBE_NAMESPACE" --once --fail-on-degraded

  echo "Running integration checks for services in minikube..."
  local integration_cmd=("$integration_script" "-n" "$MINIKUBE_NAMESPACE" "--scheme" "$MINIKUBE_SCHEME")
  if [[ -n "$MINIKUBE_SERVICES" ]]; then
    integration_cmd+=("--services" "$MINIKUBE_SERVICES")
  else
    echo "No --services provided, running integration checks for all services in namespace '$MINIKUBE_NAMESPACE'."
  fi
  if [[ -n "$MINIKUBE_PATHS" ]]; then
    integration_cmd+=("--paths" "$MINIKUBE_PATHS")
  fi

  "${integration_cmd[@]}"
}

ensure_kube_api_available() {
  require_cmd kubectl
  require_cmd minikube

  if ! minikube -p "$MINIKUBE_PROFILE" status >/dev/null 2>&1 && [[ "$START_MINIKUBE" == "true" ]]; then
    start_minikube_if_needed
  fi
  if minikube -p "$MINIKUBE_PROFILE" status >/dev/null 2>&1 &&
    kube cluster-info >/dev/null 2>&1; then
    scope_kubeconfig_for_children
    return 0
  fi

  echo "Error: minikube profile '$MINIKUBE_PROFILE' is unavailable for kubectl." >&2
  echo "Fix options:" >&2
  echo "  1) run this script with --start-minikube" >&2
  echo "  2) or start the selected profile manually; the shared current context will not be changed" >&2
  return 1
}

validate_dangerous_options() {
  case "$KUBERNETES_RUNTIME" in
    minikube|k3s|external)
      ;;
    *)
      echo "Error: unsupported Kubernetes runtime: $KUBERNETES_RUNTIME (supported: minikube, k3s, external)" >&2
      return 1
      ;;
  esac
  case "$KUBERNETES_IMAGE_INJECTION" in
    none|workloads)
      ;;
    *)
      echo "Error: unsupported image injection mode: $KUBERNETES_IMAGE_INJECTION (supported: none, workloads)" >&2
      return 1
      ;;
  esac
  if [[ "$KUBERNETES_RUNTIME" != "minikube" && "$MINIKUBE_CHECK" == "true" ]]; then
    echo "Error: --minikube-check can only be used with --kubernetes-runtime minikube" >&2
    return 1
  fi
  if [[ "$KUBERNETES_RUNTIME" != "minikube" && "$START_MINIKUBE" == "true" ]]; then
    echo "Error: --start-minikube can only be used with --kubernetes-runtime minikube" >&2
    return 1
  fi
  if [[ "$KUBERNETES_FAILURE_TESTS" == "true" && "$RUN_KUBERNETES_CHECKS" != "true" ]]; then
    echo "Error: --failure-tests requires --run-kubernetes" >&2
    return 1
  fi
  if [[ "$KUBERNETES_SCALE_FAILURE_TEST" == "true" && "$KUBERNETES_FAILURE_TESTS" != "true" ]]; then
    echo "Error: --scale-failure-test requires --failure-tests" >&2
    return 1
  fi
  if [[ "$KUBERNETES_SCALE_FAILURE_TEST" == "true" && -z "$KUBERNETES_SELECTOR" ]]; then
    echo "Error: --scale-failure-test requires --selector <selector>" >&2
    return 1
  fi
  if [[ "$KUBERNETES_IMAGE_INJECTION" == "workloads" && -z "$PIPELINE_IMAGE" ]]; then
    echo "Error: --image-injection workloads requires --image <name> or PIPELINE_IMAGE" >&2
    return 1
  fi
  if [[ "$RUN_KUBERNETES_CHECKS" == "true" ]]; then
    if [[ "$MINIKUBE_NAMESPACE_EXPLICIT" != "true" || -z "${MINIKUBE_NAMESPACE//[[:space:]]/}" ]]; then
      echo "Error: --namespace is required for live Kubernetes checks" >&2
      return 1
    fi
    if [[ -z "$KUBERNETES_CONTEXT" && "$KUBERNETES_RUNTIME" == "minikube" ]]; then
      KUBERNETES_CONTEXT="$MINIKUBE_PROFILE"
    fi
    if [[ -z "${KUBERNETES_CONTEXT//[[:space:]]/}" ]]; then
      echo "Error: --kube-context is required for live Kubernetes checks" >&2
      return 1
    fi
    if [[ -z "${KUBERNETES_WORKLOAD//[[:space:]]/}" ]]; then
      echo "Error: --workload is required for live Kubernetes checks" >&2
      return 1
    fi
    if [[ -z "${KUBERNETES_CONTAINER//[[:space:]]/}" ]]; then
      echo "Error: --container is required for live Kubernetes checks" >&2
      return 1
    fi
  fi
  if [[ "$KUBERNETES_RUNTIME" == "minikube" && -n "$KUBERNETES_CONTEXT" && "$KUBERNETES_CONTEXT" != "$MINIKUBE_PROFILE" ]]; then
    echo "Error: --kube-context must match MINIKUBE_PROFILE for minikube" >&2
    return 1
  fi
}

has_dora_reports() {
  local input_dir="$1"
  find "$input_dir" -type f -name 'dora-report.json' -print -quit | grep -q .
}

build_generate_command() {
  GENERATE_CMD=("$PIPELINE_TOOL" "generate" "$PROJECT_PATH" "--platform" "jenkins" "--output" "$OUTPUT_DIR")
  GENERATE_CMD+=("--kubernetes-runtime" "$KUBERNETES_RUNTIME")
  GENERATE_CMD+=("--image-injection" "$KUBERNETES_IMAGE_INJECTION")
  if [[ "$MINIKUBE_NAMESPACE_EXPLICIT" == "true" ]]; then
    GENERATE_CMD+=("--namespace" "$MINIKUBE_NAMESPACE")
  fi
  if [[ -n "$KUBERNETES_CONTEXT" ]]; then
    GENERATE_CMD+=("--kube-context" "$KUBERNETES_CONTEXT")
  fi
  if [[ -n "$KUBERNETES_WORKLOAD" ]]; then
    GENERATE_CMD+=("--workload" "$KUBERNETES_WORKLOAD")
  fi
  if [[ -n "$KUBERNETES_CONTAINER" ]]; then
    GENERATE_CMD+=("--container" "$KUBERNETES_CONTAINER")
  fi
  if [[ -n "$PIPELINE_IMAGE" ]]; then
    GENERATE_CMD+=("--image" "$PIPELINE_IMAGE")
  fi
  if [[ "$MINIKUBE_CHECK" == "true" || "$START_MINIKUBE" == "true" ]]; then
    GENERATE_CMD+=("--deploy")
  fi
  if [[ "$GENERATE_OBSERVABILITY" == "true" ]]; then
    GENERATE_CMD+=("--observability" "--prometheus" "--grafana" "--jenkins-metrics")
  fi
  if [[ "$GENERATE_BENCHMARKS" == "true" ]]; then
    GENERATE_CMD+=("--benchmarks")
  fi
  if [[ "$GENERATE_DORA" == "true" ]]; then
    GENERATE_CMD+=("--dora")
  fi
  if [[ "$KUBE_BENCH" == "true" ]]; then
    GENERATE_CMD+=("--kube-bench")
    if [[ -n "$KUBE_BENCH_BENCHMARK" ]]; then
      GENERATE_CMD+=("--kube-bench-benchmark" "$KUBE_BENCH_BENCHMARK")
    fi
    if [[ -n "$KUBE_BENCH_CONFIG" ]]; then
      GENERATE_CMD+=("--kube-bench-config" "$KUBE_BENCH_CONFIG")
    fi
  fi
  if [[ "$KUBESCAPE" == "true" ]]; then
    GENERATE_CMD+=("--kubescape")
    if [[ -n "$KUBESCAPE_FRAMEWORK" ]]; then
      GENERATE_CMD+=("--kubescape-framework" "$KUBESCAPE_FRAMEWORK")
    fi
    if [[ -n "$KUBESCAPE_POLICY" ]]; then
      GENERATE_CMD+=("--kubescape-policy" "$KUBESCAPE_POLICY")
    fi
    if [[ -n "$KUBESCAPE_THRESHOLD" ]]; then
      GENERATE_CMD+=("--kubescape-threshold" "$KUBESCAPE_THRESHOLD")
    fi
  fi
}

build_test_pipeline_command() {
  TEST_PIPELINE_CMD=("$PIPELINE_TOOL" "test-pipeline" "$PROJECT_PATH" "--output" "$OUTPUT_DIR" "--keep-output")
  TEST_PIPELINE_CMD+=("--kubernetes-runtime" "$KUBERNETES_RUNTIME")
  TEST_PIPELINE_CMD+=("--image-injection" "$KUBERNETES_IMAGE_INJECTION")
  if [[ -n "$KUBERNETES_CONTEXT" ]]; then
    TEST_PIPELINE_CMD+=("--kube-context" "$KUBERNETES_CONTEXT")
  fi
  if [[ -n "$KUBERNETES_WORKLOAD" ]]; then
    TEST_PIPELINE_CMD+=("--workload" "$KUBERNETES_WORKLOAD")
  fi
  if [[ -n "$KUBERNETES_CONTAINER" ]]; then
    TEST_PIPELINE_CMD+=("--container" "$KUBERNETES_CONTAINER")
  fi
  if [[ -n "$PIPELINE_IMAGE" ]]; then
    TEST_PIPELINE_CMD+=("--image" "$PIPELINE_IMAGE")
  fi
  if [[ -n "$INTEGRATION_REPORT" ]]; then
    mkdir -p "$(dirname "$INTEGRATION_REPORT")"
    TEST_PIPELINE_CMD+=("--output-report" "$INTEGRATION_REPORT")
  fi
  if [[ "$MINIKUBE_CHECK" == "true" || "$START_MINIKUBE" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--deploy")
  fi
  if [[ "$RUN_PIPELINE_INTEGRATION" == "true" && "$RUN_KUBERNETES_CHECKS" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--run-kubernetes-checks")
  fi
  if [[ -n "$MINIKUBE_NAMESPACE" ]]; then
    TEST_PIPELINE_CMD+=("--namespace" "$MINIKUBE_NAMESPACE")
  fi
  if [[ -n "$KUBERNETES_SELECTOR" ]]; then
    TEST_PIPELINE_CMD+=("--selector" "$KUBERNETES_SELECTOR")
  fi
  if [[ -n "$KUBERNETES_SMOKE_URL" ]]; then
    TEST_PIPELINE_CMD+=("--smoke-url" "$KUBERNETES_SMOKE_URL")
  fi
  if [[ "$KUBERNETES_WATCH" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--watch" "--watch-interval" "$KUBERNETES_WATCH_INTERVAL" "--watch-duration" "$KUBERNETES_WATCH_DURATION")
  fi
  if [[ "$KUBERNETES_METRICS" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--metrics")
  fi
  if [[ "$KUBERNETES_EVENTS" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--events")
  fi
  if [[ "$KUBERNETES_LOGS" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--logs")
  fi
  if [[ "$GENERATE_OBSERVABILITY" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--observability" "--prometheus" "--grafana" "--jenkins-metrics")
  fi
  if [[ "$GENERATE_BENCHMARKS" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--benchmarks")
  fi
  if [[ "$GENERATE_DORA" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--dora")
  fi
  if [[ "$KUBERNETES_FAILURE_TESTS" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--failure-tests")
  fi
  if [[ "$KUBERNETES_SCALE_FAILURE_TEST" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--scale-failure-test")
  fi
  if [[ "$KUBE_BENCH" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--kube-bench")
    if [[ -n "$KUBE_BENCH_BENCHMARK" ]]; then
      TEST_PIPELINE_CMD+=("--kube-bench-benchmark" "$KUBE_BENCH_BENCHMARK")
    fi
    if [[ -n "$KUBE_BENCH_CONFIG" ]]; then
      TEST_PIPELINE_CMD+=("--kube-bench-config" "$KUBE_BENCH_CONFIG")
    fi
  fi
  if [[ "$KUBESCAPE" == "true" ]]; then
    TEST_PIPELINE_CMD+=("--kubescape")
    if [[ -n "$KUBESCAPE_FRAMEWORK" ]]; then
      TEST_PIPELINE_CMD+=("--kubescape-framework" "$KUBESCAPE_FRAMEWORK")
    fi
    if [[ -n "$KUBESCAPE_POLICY" ]]; then
      TEST_PIPELINE_CMD+=("--kubescape-policy" "$KUBESCAPE_POLICY")
    fi
    if [[ -n "$KUBESCAPE_THRESHOLD" ]]; then
      TEST_PIPELINE_CMD+=("--kubescape-threshold" "$KUBESCAPE_THRESHOLD")
    fi
  fi
}

build_dora_command() {
  DORA_CMD=("$PIPELINE_TOOL" "report-dora" "--input" "$DORA_INPUT")
  if [[ -n "$DORA_REPORT" ]]; then
    mkdir -p "$(dirname "$DORA_REPORT")"
    DORA_CMD+=("--output-report" "$DORA_REPORT")
  fi
  if [[ -n "$DORA_PROMETHEUS_OUTPUT" ]]; then
    mkdir -p "$(dirname "$DORA_PROMETHEUS_OUTPUT")"
    DORA_CMD+=("--prometheus-output" "$DORA_PROMETHEUS_OUTPUT")
  fi
}

run_pipeline_tool_integration() {
  if [[ "$RUN_PIPELINE_INTEGRATION" != "true" ]]; then
    return 0
  fi

  echo "Running pipeline-tool integration checks..."
  build_test_pipeline_command
  print_command "${TEST_PIPELINE_CMD[@]}"
  "${TEST_PIPELINE_CMD[@]}"
}

run_dora_aggregation() {
  if [[ "$GENERATE_DORA" != "true" ]]; then
    return 0
  fi
  if [[ -z "$DORA_INPUT" ]]; then
    DORA_INPUT="$OUTPUT_DIR"
  fi
  if [[ ! -d "$DORA_INPUT" ]]; then
    echo "Skipping DORA aggregation: input directory not found: $DORA_INPUT"
    return 0
  fi
  if ! has_dora_reports "$DORA_INPUT"; then
    echo "Warning: no dora-report.json files found in $DORA_INPUT; DORA metrics will be empty." >&2
  fi

  echo "Running DORA aggregation..."
  build_dora_command
  print_command "${DORA_CMD[@]}"
  "${DORA_CMD[@]}"
}

run_dora_exporter() {
  if [[ "$SERVE_DORA" != "true" ]]; then
    return 0
  fi
  if [[ -z "$DORA_INPUT" ]]; then
    DORA_INPUT="$OUTPUT_DIR"
  fi
  echo "Starting DORA exporter. Press Ctrl+C to stop."
  exec "$PIPELINE_TOOL" serve-dora --input "$DORA_INPUT" --listen "$DORA_LISTEN"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -p|--project)
      PROJECT_PATH="$2"
      shift 2
      ;;
    --tool)
      PIPELINE_TOOL="$2"
      shift 2
      ;;
    --image)
      PIPELINE_IMAGE="$2"
      shift 2
      ;;
    --tmp-output)
      TMP_OUTPUT=true
      shift
      ;;
    --keep-output)
      KEEP_OUTPUT=true
      shift
      ;;
    --skip-smoke)
      SKIP_SMOKE=true
      shift
      ;;
    --minikube-check)
      MINIKUBE_CHECK=true
      shift
      ;;
    --start-minikube)
      START_MINIKUBE=true
      shift
      ;;
    --namespace)
      MINIKUBE_NAMESPACE="$2"
      MINIKUBE_NAMESPACE_EXPLICIT=true
      shift 2
      ;;
    --k8s-dir)
      K8S_MANIFEST_DIR="$2"
      shift 2
      ;;
    --services)
      MINIKUBE_SERVICES="$2"
      shift 2
      ;;
    --paths)
      MINIKUBE_PATHS="$2"
      shift 2
      ;;
    --scheme)
      MINIKUBE_SCHEME="$2"
      shift 2
      ;;
    --rollout-timeout)
      ROLLOUT_TIMEOUT="$2"
      shift 2
      ;;
    --python-image)
      PYTHON_DOCKER_IMAGE="$2"
      shift 2
      ;;
    --hostpath-owner)
      MINIKUBE_HOSTPATH_OWNER="$2"
      shift 2
      ;;
    --integration-report)
      RUN_PIPELINE_INTEGRATION=true
      INTEGRATION_REPORT="$2"
      shift 2
      ;;
    --run-kubernetes|--run-kubernetes-checks)
      RUN_PIPELINE_INTEGRATION=true
      RUN_KUBERNETES_CHECKS=true
      shift
      ;;
    --kubernetes-runtime)
      KUBERNETES_RUNTIME="$2"
      shift 2
      ;;
    --kube-context)
      KUBERNETES_CONTEXT="$2"
      shift 2
      ;;
    --workload)
      KUBERNETES_WORKLOAD="$2"
      shift 2
      ;;
    --container)
      KUBERNETES_CONTAINER="$2"
      shift 2
      ;;
    --image-injection)
      KUBERNETES_IMAGE_INJECTION="$2"
      shift 2
      ;;
    --selector)
      KUBERNETES_SELECTOR="$2"
      shift 2
      ;;
    --smoke-url)
      RUN_PIPELINE_INTEGRATION=true
      RUN_KUBERNETES_CHECKS=true
      KUBERNETES_SMOKE_URL="$2"
      shift 2
      ;;
    --watch)
      RUN_PIPELINE_INTEGRATION=true
      RUN_KUBERNETES_CHECKS=true
      KUBERNETES_WATCH=true
      shift
      ;;
    --watch-interval)
      KUBERNETES_WATCH_INTERVAL="$2"
      shift 2
      ;;
    --watch-duration)
      KUBERNETES_WATCH_DURATION="$2"
      shift 2
      ;;
    --metrics)
      RUN_PIPELINE_INTEGRATION=true
      RUN_KUBERNETES_CHECKS=true
      KUBERNETES_METRICS=true
      shift
      ;;
    --events)
      RUN_PIPELINE_INTEGRATION=true
      RUN_KUBERNETES_CHECKS=true
      KUBERNETES_EVENTS=true
      shift
      ;;
    --logs)
      RUN_PIPELINE_INTEGRATION=true
      RUN_KUBERNETES_CHECKS=true
      KUBERNETES_LOGS=true
      shift
      ;;
    --failure-tests)
      RUN_PIPELINE_INTEGRATION=true
      KUBERNETES_FAILURE_TESTS=true
      shift
      ;;
    --scale-failure-test)
      RUN_PIPELINE_INTEGRATION=true
      KUBERNETES_SCALE_FAILURE_TEST=true
      shift
      ;;
    --observability)
      GENERATE_OBSERVABILITY=true
      shift
      ;;
    --benchmarks)
      GENERATE_BENCHMARKS=true
      shift
      ;;
    --dora)
      GENERATE_DORA=true
      shift
      ;;
    --dora-input)
      DORA_INPUT="$2"
      shift 2
      ;;
    --dora-report)
      GENERATE_DORA=true
      DORA_REPORT="$2"
      shift 2
      ;;
    --dora-prometheus|--prometheus-output)
      GENERATE_DORA=true
      DORA_PROMETHEUS_OUTPUT="$2"
      shift 2
      ;;
    --serve-dora)
      GENERATE_DORA=true
      SERVE_DORA=true
      shift
      ;;
    --dora-listen)
      DORA_LISTEN="$2"
      shift 2
      ;;
    --kube-bench)
      KUBE_BENCH=true
      shift
      ;;
    --kube-bench-benchmark)
      KUBE_BENCH=true
      KUBE_BENCH_BENCHMARK="$2"
      shift 2
      ;;
    --kube-bench-config)
      KUBE_BENCH=true
      KUBE_BENCH_CONFIG="$2"
      shift 2
      ;;
    --kubescape)
      KUBESCAPE=true
      shift
      ;;
    --kubescape-framework)
      KUBESCAPE=true
      KUBESCAPE_FRAMEWORK="$2"
      shift 2
      ;;
    --kubescape-policy)
      KUBESCAPE=true
      KUBESCAPE_POLICY="$2"
      shift 2
      ;;
    --kubescape-threshold)
      KUBESCAPE=true
      KUBESCAPE_THRESHOLD="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ -z "$PROJECT_PATH" ]]; then
  echo "Error: --project is required" >&2
  usage >&2
  exit 1
fi

PROJECT_PATH="$(cd "$PROJECT_PATH" && pwd)"
if [[ ! -d "$PROJECT_PATH" ]]; then
  echo "Error: project path not found: $PROJECT_PATH" >&2
  exit 1
fi

validate_dangerous_options

if [[ "$TMP_OUTPUT" == "true" ]]; then
  OUTPUT_DIR="$(mktemp -d "${TMPDIR:-/tmp}/pipeline-check.XXXXXX")"
else
  OUTPUT_DIR="$PROJECT_PATH"
fi

cleanup() {
  if [[ -n "$SCOPED_KUBECONFIG" ]]; then
    rm -f -- "$SCOPED_KUBECONFIG"
  fi
  if [[ "$TMP_OUTPUT" == "true" && "$KEEP_OUTPUT" != "true" ]]; then
    rm -rf -- "$OUTPUT_DIR"
  fi
}
trap cleanup EXIT

echo "Project: $PROJECT_PATH"
echo "Output:  $OUTPUT_DIR"

if [[ ! -x "$PIPELINE_TOOL" ]]; then
  require_cmd go
  echo "Building pipeline-tool..."
  (
    cd "$ROOT_DIR"
    go build -o "$PIPELINE_TOOL" .
  )
fi

echo "Running analysis..."
"$PIPELINE_TOOL" analyze "$PROJECT_PATH" --verbose

echo "Generating Jenkins pipeline..."
build_generate_command
print_command "${GENERATE_CMD[@]}"
"${GENERATE_CMD[@]}"

echo "Validating generated files..."
validate_generated_files "$OUTPUT_DIR"

if [[ "$SKIP_SMOKE" == "true" ]]; then
  echo "Smoke checks skipped (--skip-smoke)."
else
  echo "Running local smoke checks based on project type..."
  run_npm_smoke "$PROJECT_PATH"
  run_go_smoke "$PROJECT_PATH"
  run_python_smoke "$PROJECT_PATH"
fi

if [[ "$MINIKUBE_CHECK" == "true" ]]; then
  echo "Running minikube deployment and service validation..."
  ensure_kube_api_available
  resolve_k8s_manifest_dir
  prepare_minikube_hostpaths
  apply_manifests_to_minikube
  wait_rollout_in_namespace
  run_minikube_state_checks
fi

run_pipeline_tool_integration
run_dora_aggregation
run_dora_exporter

echo
echo "Pipeline check passed."
if [[ "$TMP_OUTPUT" == "true" && "$KEEP_OUTPUT" == "true" ]]; then
  echo "Generated files kept at: $OUTPUT_DIR"
elif [[ "$TMP_OUTPUT" != "true" ]]; then
  echo "Generated files saved to project: $OUTPUT_DIR"
fi

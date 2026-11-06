#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="default"
SERVICE_FILTER=""
SERVICES_RAW=""
PATH_OVERRIDES="${SERVICE_PATHS:-}"
DEFAULT_PATH="/"
SCHEME="http"
PORT_NAME=""
PORT_NUMBER=""
TIMEOUT_SECONDS=180
INTERVAL_SECONDS=5
RUNNER_IMAGE="${RUNNER_IMAGE:-curlimages/curl:8.7.1}"
REQUEST_TIMEOUT=10
KEEP_RUNNER=false
FAILURES=0

declare -A PATH_BY_SERVICE

usage() {
  cat <<'EOF'
Integration smoke tests for Kubernetes services running in minikube.

Usage:
  ./scripts/minikube-service-integration.sh [options]

Options:
  -n, --namespace <name>       Kubernetes namespace (default: default)
  -s, --service <name>         Test only one service
      --services <list>        Comma-separated list of services
      --path <value>           Default HTTP path for all services (default: /)
      --paths <spec>           Per-service paths, format: svc1=/health,svc2=/login
      --scheme <http|https>    Request scheme (default: http)
      --port-name <name>       Use a named service port
      --port <number>          Use an explicit service port
      --timeout <seconds>      Wait timeout for ready endpoints (default: 180)
      --interval <seconds>     Poll interval while waiting (default: 5)
      --request-timeout <sec>  Timeout for each HTTP request (default: 10)
      --runner-image <image>   Image used for in-cluster curl pod
      --keep-runner            Do not delete test pod after completion
  -h, --help                   Show help

Environment:
  SERVICE_PATHS                Same format as --paths
  RUNNER_IMAGE                 Same as --runner-image

Examples:
  ./scripts/minikube-service-integration.sh -n jenkins --service jenkins --path /login
  ./scripts/minikube-service-integration.sh -n demo --services api,auth --paths api=/health,auth=/ready
EOF
}

require_cmd() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: command not found: $cmd" >&2
    exit 1
  fi
}

parse_path_overrides() {
  local raw="$1"
  [[ -z "$raw" ]] && return

  IFS=',' read -r -a pairs <<< "$raw"
  for pair in "${pairs[@]}"; do
    [[ -z "$pair" ]] && continue
    if [[ "$pair" != *"="* ]]; then
      echo "Warning: invalid --paths item: $pair" >&2
      continue
    fi
    local service="${pair%%=*}"
    local path="${pair#*=}"
    service="$(echo "$service" | xargs)"
    path="$(echo "$path" | xargs)"
    [[ -z "$service" ]] && continue
    [[ -z "$path" ]] && path="/"
    [[ "$path" == /* ]] || path="/$path"
    PATH_BY_SERVICE["$service"]="$path"
  done
}

service_path() {
  local service="$1"
  if [[ -n "${PATH_BY_SERVICE[$service]:-}" ]]; then
    printf '%s' "${PATH_BY_SERVICE[$service]}"
    return
  fi
  printf '%s' "$DEFAULT_PATH"
}

list_services() {
  if [[ -n "$SERVICE_FILTER" ]]; then
    printf '%s\n' "$SERVICE_FILTER"
    return
  fi

  if [[ -n "$SERVICES_RAW" ]]; then
    tr ',' '\n' <<< "$SERVICES_RAW" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//' | sed '/^$/d'
    return
  fi

  kubectl get svc -n "$NAMESPACE" -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}'
}

service_port() {
  local service="$1"
  if [[ -n "$PORT_NUMBER" ]]; then
    printf '%s' "$PORT_NUMBER"
    return
  fi

  if [[ -n "$PORT_NAME" ]]; then
    local port
    port="$(kubectl get svc "$service" -n "$NAMESPACE" -o jsonpath="{.spec.ports[?(@.name=='$PORT_NAME')].port}" 2>/dev/null || true)"
    if [[ -n "$port" ]]; then
      printf '%s' "$port"
      return
    fi
  fi

  kubectl get svc "$service" -n "$NAMESPACE" -o jsonpath='{.spec.ports[0].port}' 2>/dev/null || true
}

endpoint_count() {
  local service="$1"
  kubectl get endpoints "$service" -n "$NAMESPACE" -o jsonpath='{range .subsets[*].addresses[*]}{.ip}{"\n"}{end}' 2>/dev/null \
    | sed '/^$/d' | wc -l | tr -d ' '
}

wait_for_service_endpoints() {
  local service="$1"
  local elapsed=0

  echo "Waiting for endpoints: $service"
  while (( elapsed < TIMEOUT_SECONDS )); do
    local count
    count="$(endpoint_count "$service")"
    if [[ -n "$count" && "$count" -gt 0 ]]; then
      echo "Endpoints ready for $service: $count"
      return 0
    fi
    sleep "$INTERVAL_SECONDS"
    elapsed=$((elapsed + INTERVAL_SECONDS))
  done

  echo "Timeout waiting for endpoints of service $service" >&2
  return 1
}

RUNNER_POD=""

cleanup() {
  if [[ -n "$RUNNER_POD" && "$KEEP_RUNNER" != "true" ]]; then
    kubectl delete pod "$RUNNER_POD" -n "$NAMESPACE" --ignore-not-found >/dev/null 2>&1 || true
  fi
}

create_runner() {
  RUNNER_POD="svc-int-$(date +%s)-$$"
  kubectl run "$RUNNER_POD" \
    -n "$NAMESPACE" \
    --image="$RUNNER_IMAGE" \
    --restart=Never \
    --labels="app=service-integration-test" \
    --command -- sleep 3600 >/dev/null

  kubectl wait -n "$NAMESPACE" --for=condition=Ready "pod/$RUNNER_POD" --timeout=120s >/dev/null
}

http_code_for_service() {
  local service="$1"
  local port="$2"
  local path="$3"
  local url="${SCHEME}://${service}.${NAMESPACE}.svc.cluster.local:${port}${path}"

  kubectl exec -n "$NAMESPACE" "$RUNNER_POD" -- \
    curl -ksS -o /tmp/service-response.out -w '%{http_code}' \
    --connect-timeout "$REQUEST_TIMEOUT" \
    --max-time "$REQUEST_TIMEOUT" \
    "$url"
}

test_one_service() {
  local service="$1"

  if ! kubectl get svc "$service" -n "$NAMESPACE" >/dev/null 2>&1; then
    echo "Service not found: $service" >&2
    FAILURES=$((FAILURES + 1))
    return
  fi

  if ! wait_for_service_endpoints "$service"; then
    FAILURES=$((FAILURES + 1))
    return
  fi

  local port
  port="$(service_port "$service")"
  if [[ -z "$port" ]]; then
    echo "Could not resolve port for service: $service" >&2
    FAILURES=$((FAILURES + 1))
    return
  fi

  local path
  path="$(service_path "$service")"

  local code
  if ! code="$(http_code_for_service "$service" "$port" "$path")"; then
    echo "HTTP request failed for $service on ${SCHEME}://${service}:${port}${path}" >&2
    FAILURES=$((FAILURES + 1))
    return
  fi

  if [[ "$code" =~ ^2[0-9][0-9]$ || "$code" =~ ^3[0-9][0-9]$ ]]; then
    echo "PASS  $service  ${SCHEME}://${service}:${port}${path}  -> HTTP $code"
    return
  fi

  echo "FAIL  $service  ${SCHEME}://${service}:${port}${path}  -> HTTP $code" >&2
  FAILURES=$((FAILURES + 1))
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -n|--namespace)
      NAMESPACE="$2"
      shift 2
      ;;
    -s|--service)
      SERVICE_FILTER="$2"
      shift 2
      ;;
    --services)
      SERVICES_RAW="$2"
      shift 2
      ;;
    --path)
      DEFAULT_PATH="$2"
      shift 2
      ;;
    --paths)
      PATH_OVERRIDES="$2"
      shift 2
      ;;
    --scheme)
      SCHEME="$2"
      shift 2
      ;;
    --port-name)
      PORT_NAME="$2"
      shift 2
      ;;
    --port)
      PORT_NUMBER="$2"
      shift 2
      ;;
    --timeout)
      TIMEOUT_SECONDS="$2"
      shift 2
      ;;
    --interval)
      INTERVAL_SECONDS="$2"
      shift 2
      ;;
    --request-timeout)
      REQUEST_TIMEOUT="$2"
      shift 2
      ;;
    --runner-image)
      RUNNER_IMAGE="$2"
      shift 2
      ;;
    --keep-runner)
      KEEP_RUNNER=true
      shift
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

require_cmd kubectl
parse_path_overrides "$PATH_OVERRIDES"

[[ "$DEFAULT_PATH" == /* ]] || DEFAULT_PATH="/$DEFAULT_PATH"

trap cleanup EXIT

echo "Creating in-cluster runner pod in namespace $NAMESPACE"
create_runner

mapfile -t services < <(list_services)
if [[ "${#services[@]}" -eq 0 ]]; then
  echo "No services found in namespace $NAMESPACE" >&2
  exit 1
fi

for service in "${services[@]}"; do
  [[ -z "$service" ]] && continue
  test_one_service "$service"
done

if (( FAILURES > 0 )); then
  echo "Integration checks failed: $FAILURES" >&2
  exit 1
fi

echo "All requested services passed integration checks."

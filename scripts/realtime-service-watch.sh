#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="default"
INTERVAL=5
SERVICE_FILTER=""
NODEPORT_HTTP=false
RUN_ONCE=false
FAIL_ON_DEGRADED=false
PATH_OVERRIDES="${SERVICE_PATHS:-}"
NODEPORT_HOST="${NODEPORT_HOST:-}"
SNAPSHOT_DEGRADED=0

declare -A PATH_BY_SERVICE

usage() {
  cat <<'EOF'
Real-time health view for Kubernetes services.

Usage:
  ./scripts/realtime-service-watch.sh [options]

Options:
  -n, --namespace <name>       Kubernetes namespace (default: default)
  -i, --interval <seconds>     Refresh interval in seconds (default: 5)
  -s, --service <name>         Watch only one service
      --nodeport-http          Run HTTP smoke checks for NodePort services
      --paths <spec>           Override HTTP paths, format: svc1=/login,svc2=/healthz
      --host <ip-or-host>      Host for NodePort checks (default: minikube ip)
      --once                   Print one snapshot and exit
      --fail-on-degraded       Exit with code 1 if snapshot has degraded services
  -h, --help                   Show help

Environment:
  SERVICE_PATHS                Same format as --paths
  NODEPORT_HOST                Same as --host

Examples:
  ./scripts/realtime-service-watch.sh -n jenkins
  ./scripts/realtime-service-watch.sh -n jenkins --nodeport-http --paths jenkins=/login
EOF
}

require_cmd() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: command not found: $cmd" >&2
    exit 1
  fi
}

trim_trailing_comma() {
  local value="$1"
  value="${value%,}"
  printf '%s' "$value"
}

shorten() {
  local value="$1"
  local max_len="$2"
  if (( ${#value} <= max_len )); then
    printf '%s' "$value"
    return
  fi
  printf '%s...' "${value:0:max_len-3}"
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

service_selector() {
  local service="$1"
  local selector
  selector="$(kubectl get svc "$service" -n "$NAMESPACE" -o jsonpath='{range $k,$v := .spec.selector}{$k}={$v},{end}' 2>/dev/null || true)"
  trim_trailing_comma "$selector"
}

service_type() {
  local service="$1"
  kubectl get svc "$service" -n "$NAMESPACE" -o jsonpath='{.spec.type}' 2>/dev/null || true
}

service_ports() {
  local service="$1"
  local raw
  raw="$(kubectl get svc "$service" -n "$NAMESPACE" -o jsonpath='{range .spec.ports[*]}{.port}{"/"}{.targetPort}{if .nodePort}{"/np:"}{.nodePort}{end}{" "}{end}' 2>/dev/null || true)"
  raw="$(echo "$raw" | xargs)"
  if [[ -z "$raw" ]]; then
    printf '%s' "-"
    return
  fi
  printf '%s' "$raw"
}

service_endpoint_count() {
  local service="$1"
  local count
  count="$(
    kubectl get endpoints "$service" -n "$NAMESPACE" -o jsonpath='{range .subsets[*].addresses[*]}{.ip}{"\n"}{end}' 2>/dev/null \
      | sed '/^$/d' | wc -l | tr -d ' '
  )"
  [[ -n "$count" ]] || count=0
  printf '%s' "$count"
}

pod_ready_ratio() {
  local selector="$1"
  if [[ -z "$selector" ]]; then
    printf '%s' "-"
    return
  fi

  local pods
  pods="$(kubectl get pods -n "$NAMESPACE" -l "$selector" --no-headers 2>/dev/null || true)"
  if [[ -z "$pods" ]]; then
    printf '%s' "0/0"
    return
  fi

  awk '
    NF > 0 {
      split($2, a, "/")
      total++
      if (a[1] == a[2]) ready++
    }
    END {
      printf "%d/%d", ready, total
    }
  ' <<< "$pods"
}

pod_restart_sum() {
  local selector="$1"
  if [[ -z "$selector" ]]; then
    printf '%s' "-"
    return
  fi

  local pods
  pods="$(kubectl get pods -n "$NAMESPACE" -l "$selector" --no-headers 2>/dev/null || true)"
  if [[ -z "$pods" ]]; then
    printf '%s' "0"
    return
  fi

  awk '
    NF > 0 {
      sum += $4
    }
    END {
      printf "%d", sum + 0
    }
  ' <<< "$pods"
}

nodeport_http_check() {
  local service="$1"
  local type="$2"

  if ! $NODEPORT_HTTP; then
    printf '%s' "-"
    return
  fi

  if [[ "$type" != "NodePort" && "$type" != "LoadBalancer" ]]; then
    printf '%s' "-"
    return
  fi

  local node_port
  node_port="$(kubectl get svc "$service" -n "$NAMESPACE" -o jsonpath='{.spec.ports[0].nodePort}' 2>/dev/null || true)"
  if [[ -z "$node_port" ]]; then
    printf '%s' "skip"
    return
  fi

  local path="${PATH_BY_SERVICE[$service]:-/}"
  local code
  code="$(curl -sS -o /dev/null --connect-timeout 2 --max-time 4 -w '%{http_code}' "http://$NODEPORT_HOST:$node_port$path" || true)"

  if [[ "$code" =~ ^2[0-9][0-9]$ || "$code" =~ ^3[0-9][0-9]$ ]]; then
    printf 'ok:%s' "$code"
    return
  fi
  if [[ -z "$code" ]]; then
    code="ERR"
  fi
  printf 'fail:%s' "$code"
}

calc_status() {
  local ready_ratio="$1"
  local endpoints="$2"
  local http_check="$3"

  local status="degraded"

  if [[ "$ready_ratio" == "-" ]]; then
    if [[ "$endpoints" -gt 0 ]]; then
      status="ready"
    else
      status="no-endpoints"
    fi
  else
    local ready="${ready_ratio%/*}"
    local total="${ready_ratio#*/}"
    if [[ "$total" -gt 0 && "$ready" -eq "$total" && "$endpoints" -gt 0 ]]; then
      status="ready"
    else
      status="degraded"
    fi
  fi

  if [[ "$http_check" == fail:* ]]; then
    status="degraded"
  fi

  printf '%s' "$status"
}

print_snapshot() {
  local services=()
  local degraded_count=0

  if [[ -n "$SERVICE_FILTER" ]]; then
    services=("$SERVICE_FILTER")
  else
    mapfile -t services < <(kubectl get svc -n "$NAMESPACE" -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}')
  fi

  printf '%-22s %-12s %-8s %-8s %-10s %-28s %-12s %-12s\n' \
    "SERVICE" "TYPE" "READY" "RESTART" "ENDPOINTS" "PORTS" "HTTP" "STATUS"
  printf '%-22s %-12s %-8s %-8s %-10s %-28s %-12s %-12s\n' \
    "----------------------" "------------" "--------" "--------" "----------" "----------------------------" "------------" "------------"

  if [[ "${#services[@]}" -eq 0 ]]; then
    printf '%s\n' "No services found in namespace $NAMESPACE"
    return
  fi

  local service
  for service in "${services[@]}"; do
    if ! kubectl get svc "$service" -n "$NAMESPACE" >/dev/null 2>&1; then
      printf '%-22s %-12s %-8s %-8s %-10s %-28s %-12s %-12s\n' \
        "$service" "missing" "-" "-" "-" "-" "-" "missing"
      continue
    fi

    local selector
    selector="$(service_selector "$service")"
    local type
    type="$(service_type "$service")"
    local ready_ratio
    ready_ratio="$(pod_ready_ratio "$selector")"
    local restart_sum
    restart_sum="$(pod_restart_sum "$selector")"
    local endpoints
    endpoints="$(service_endpoint_count "$service")"
    local ports
    ports="$(service_ports "$service")"
    local http_check
    http_check="$(nodeport_http_check "$service" "$type")"
    local status
    status="$(calc_status "$ready_ratio" "$endpoints" "$http_check")"
    if [[ "$status" != "ready" ]]; then
      ((degraded_count += 1))
    fi

    printf '%-22s %-12s %-8s %-8s %-10s %-28s %-12s %-12s\n' \
      "$(shorten "$service" 22)" \
      "$(shorten "$type" 12)" \
      "$(shorten "$ready_ratio" 8)" \
      "$(shorten "$restart_sum" 8)" \
      "$(shorten "$endpoints" 10)" \
      "$(shorten "$ports" 28)" \
      "$(shorten "$http_check" 12)" \
      "$(shorten "$status" 12)"
  done

  SNAPSHOT_DEGRADED="$degraded_count"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -n|--namespace)
      NAMESPACE="$2"
      shift 2
      ;;
    -i|--interval)
      INTERVAL="$2"
      shift 2
      ;;
    -s|--service)
      SERVICE_FILTER="$2"
      shift 2
      ;;
    --nodeport-http)
      NODEPORT_HTTP=true
      shift
      ;;
    --paths)
      PATH_OVERRIDES="$2"
      shift 2
      ;;
    --host)
      NODEPORT_HOST="$2"
      shift 2
      ;;
    --once)
      RUN_ONCE=true
      shift
      ;;
    --fail-on-degraded)
      FAIL_ON_DEGRADED=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 1
      ;;
  esac
done

require_cmd kubectl
if $NODEPORT_HTTP; then
  require_cmd curl
fi

if ! [[ "$INTERVAL" =~ ^[1-9][0-9]*$ ]]; then
  echo "Error: --interval must be a positive integer" >&2
  exit 1
fi

parse_path_overrides "$PATH_OVERRIDES"

if [[ -z "$NODEPORT_HOST" && "$NODEPORT_HTTP" == "true" ]]; then
  if command -v minikube >/dev/null 2>&1; then
    NODEPORT_HOST="$(minikube ip 2>/dev/null || true)"
  fi
fi
if [[ -z "$NODEPORT_HOST" ]]; then
  NODEPORT_HOST="127.0.0.1"
fi

if $RUN_ONCE; then
  printf 'Time: %s | Namespace: %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$NAMESPACE"
  print_snapshot
  if $FAIL_ON_DEGRADED && [[ "$SNAPSHOT_DEGRADED" -gt 0 ]]; then
    echo
    echo "Detected degraded services: $SNAPSHOT_DEGRADED"
    exit 1
  fi
  exit 0
fi

while true; do
  clear
  printf 'Time: %s | Namespace: %s | Interval: %ss\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$NAMESPACE" "$INTERVAL"
  if $NODEPORT_HTTP; then
    printf 'NodePort host: %s\n' "$NODEPORT_HOST"
  fi
  echo
  print_snapshot
  echo
  echo "Press Ctrl+C to stop."
  sleep "$INTERVAL"
done

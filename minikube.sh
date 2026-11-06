#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
K8S_DIR="$SCRIPT_DIR/k8s/jenkins"
NAMESPACE="jenkins"

MINIKUBE_CPUS="${MINIKUBE_CPUS:-2}"
MINIKUBE_MEMORY="${MINIKUBE_MEMORY:-4096}"
MINIKUBE_DISK_SIZE="${MINIKUBE_DISK_SIZE:-10g}"
MINIKUBE_DRIVER="${MINIKUBE_DRIVER:-docker}"
MINIKUBE_PROFILE="${MINIKUBE_PROFILE:-minikube}"
START_MINIKUBE="${START_MINIKUBE:-true}"
ENABLE_INGRESS="${ENABLE_INGRESS:-false}"

required_cmds=(kubectl minikube)
for cmd in "${required_cmds[@]}"; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: command not found: $cmd" >&2
    exit 1
  fi
done

kube() {
  command kubectl --context "$MINIKUBE_PROFILE" "$@"
}

required_files=(
  "$K8S_DIR/namespace.yaml"
  "$K8S_DIR/pv-pvc.yaml"
  "$K8S_DIR/rbac.yaml"
  "$K8S_DIR/deployment.yaml"
  "$K8S_DIR/service.yaml"
)

for file in "${required_files[@]}"; do
  if [[ ! -f "$file" ]]; then
    echo "Error: manifest not found: $file" >&2
    exit 1
  fi
done

if [[ "$START_MINIKUBE" == "true" ]]; then
  echo "Starting minikube profile '$MINIKUBE_PROFILE'..."
  minikube start \
    -p "$MINIKUBE_PROFILE" \
    --keep-context \
    --cpus="$MINIKUBE_CPUS" \
    --memory="$MINIKUBE_MEMORY" \
    --disk-size="$MINIKUBE_DISK_SIZE" \
    --driver="$MINIKUBE_DRIVER"
  if [[ "$ENABLE_INGRESS" == "true" ]]; then
    minikube -p "$MINIKUBE_PROFILE" addons enable ingress
  fi
fi

echo "Preparing Jenkins PV directory in minikube..."
minikube -p "$MINIKUBE_PROFILE" ssh 'sudo mkdir -p /data/jenkins-home && sudo chown -R 1000:1000 /data/jenkins-home'

echo "Applying Kubernetes manifests from: $K8S_DIR"
kube apply -f "$K8S_DIR/namespace.yaml"
kube apply -f "$K8S_DIR/pv-pvc.yaml"
kube apply -f "$K8S_DIR/rbac.yaml"
kube apply -f "$K8S_DIR/deployment.yaml"
kube apply -f "$K8S_DIR/service.yaml"

echo "Waiting for jenkins deployment rollout..."
if ! kube -n "$NAMESPACE" rollout status deployment/jenkins --timeout=300s; then
  echo
  echo "Jenkins rollout failed. Diagnostics:"
  kube -n "$NAMESPACE" get pods -o wide || true
  kube -n "$NAMESPACE" describe deployment jenkins || true

  pod_name="$(kube -n "$NAMESPACE" get pods -l app=jenkins -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)"
  if [[ -n "$pod_name" ]]; then
    kube -n "$NAMESPACE" describe pod "$pod_name" || true
    kube -n "$NAMESPACE" logs "$pod_name" --tail=200 || true
  fi
  exit 1
fi

echo "Jenkins is ready."
echo "Service:"
kube -n "$NAMESPACE" get svc jenkins

jenkins_url="$(minikube -p "$MINIKUBE_PROFILE" service -n "$NAMESPACE" jenkins --url 2>/dev/null | head -n1 || true)"
if [[ -n "$jenkins_url" ]]; then
  echo "Open Jenkins: $jenkins_url"
else
  echo "Run manually: minikube -p $MINIKUBE_PROFILE service -n $NAMESPACE jenkins --url"
fi

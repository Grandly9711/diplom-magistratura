#!/usr/bin/env bash
# Полный прогон функций pipeline-tool на k3s (проект example-voting-app).
# Сначала подними кластер и разверни приложение:
#   sudo bash scripts/k3s-test-server-setup.sh
# Затем прогоняй по разделам (раздел = один скриншот). Запускать так же, как
# setup-скрипт (root), либо задать APP=<путь к example-voting-app>:
#   sudo bash scripts/k3s-demo-tests.sh 1     # автотесты
#   sudo bash scripts/k3s-demo-tests.sh 2     # анализ + базовая генерация
#   sudo bash scripts/k3s-demo-tests.sh 3     # генерация: k3s deploy/observability/DORA/security
#   sudo bash scripts/k3s-demo-tests.sh 4     # статические проверки + инструменты
#   sudo bash scripts/k3s-demo-tests.sh 5     # состояние кластера (все сервисы подняты)
#   sudo bash scripts/k3s-demo-tests.sh 6     # живое интеграционное тестирование
#   sudo bash scripts/k3s-demo-tests.sh 7     # resilience + HTTP smoke
#   sudo bash scripts/k3s-demo-tests.sh 8     # security: kubescape + kube-bench
#   sudo bash scripts/k3s-demo-tests.sh all
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
PT="$ROOT/pipeline-tool"
APP="${APP:-$HOME/example-voting-app}"
NS="${NS:-vote}"
RUNTIME="${RUNTIME:-k3s}"
IMG="${IMG:-registry.local/voting}"
export KUBECONFIG="${KUBECONFIG:-/etc/rancher/k3s/k3s.yaml}"
case ":$PATH:" in *:/usr/local/go/bin:*) ;; *) export PATH="$PATH:/usr/local/go/bin" ;; esac

banner() { printf '\n========================================\n  %s\n========================================\n\n' "$1"; }
run()    { printf '$ %s\n' "$*"; "$@"; printf '\n'; }
ensure_bin() { [ -x "$PT" ] || ( cd "$ROOT" && CGO_ENABLED=0 go build -o pipeline-tool . ); }

ensure_app() {
  [ -d "$APP" ] || { echo "Не найден $APP. Запусти setup-скрипт или задай APP=<путь>."; return 1; }
  [ -d "$APP/k8s" ] || { [ -d "$APP/k8s-specifications" ] && cp -r "$APP/k8s-specifications" "$APP/k8s"; }
  local ready; ready="$(kubectl -n "$NS" get deploy --no-headers 2>/dev/null | grep -c .)"
  if [ "${ready:-0}" -lt 5 ]; then
    echo "Разворачиваю example-voting-app в namespace $NS ..."
    kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
    kubectl -n "$NS" apply -f "$APP/k8s/"
    kubectl -n "$NS" wait --for=condition=available deploy --all --timeout=300s || \
      echo "Не все деплойменты готовы — живые проверки покажут, что деградировало."
  fi
}

s1() {
  banner "1. Автоматические тесты (build / vet / test)"
  cd "$ROOT"
  run go version
  run go build ./...
  run go vet ./...
  printf 'число тестовых функций: '; grep -rh '^func Test' --include='*_test.go' . | wc -l; printf '\n'
  run go test ./... -count=1
}

s2() {
  ensure_bin
  banner "2. Анализ проекта и базовая генерация"
  run "$PT" analyze "$APP" --verbose
  rm -rf /tmp/k3s-basic; mkdir -p /tmp/k3s-basic
  run "$PT" generate "$APP" --output /tmp/k3s-basic
  run cat /tmp/k3s-basic/Jenkinsfile
}

s3() {
  ensure_bin
  banner "3. Генерация: k3s deploy + observability + DORA + security"
  rm -rf /tmp/k3s-full /tmp/k3s-sec
  run "$PT" generate "$APP" --deploy --kubernetes-runtime "$RUNTIME" --image "$IMG" \
    --observability --prometheus --grafana --jenkins-metrics --benchmarks --dora --output /tmp/k3s-full
  run "$PT" generate "$APP" --deploy --kubernetes-runtime "$RUNTIME" --image "$IMG" \
    --kube-bench --kube-bench-benchmark cis-1.9 \
    --kubescape --kubescape-framework nsa,cis --kubescape-threshold 75 --output /tmp/k3s-sec
  printf '$ grep -nE "stage\\(|kube-bench|kubescape|kube-hunter|docker push|Ensure Kubernetes" /tmp/k3s-sec/Jenkinsfile\n'
  grep -nE "stage\(|kube-bench|kubescape|kube-hunter|docker push|Ensure Kubernetes" /tmp/k3s-sec/Jenkinsfile; printf '\n'
}

s4() {
  ensure_bin
  banner "4. Статические проверки пайплайна и наличие инструментов"
  run "$PT" test-pipeline "$APP"
  run "$PT" test-pipeline "$APP" --deploy --kubernetes-runtime "$RUNTIME" --image "$IMG"
  run "$PT" test-pipeline "$APP" --deploy --kubernetes-runtime "$RUNTIME" --image "$IMG" --check-tools
}

s5() {
  ensure_app || return 0
  banner "5. Состояние кластера и сервисов (все подняты)"
  run kubectl get nodes -o wide
  run kubectl get pods -n "$NS" -o wide
  run kubectl get deploy,svc,endpoints -n "$NS"
  run kubectl top nodes
  run kubectl top pods -n "$NS"
}

s6() {
  ensure_bin; ensure_app || return 0
  banner "6. Живое интеграционное тестирование (k3s, здоровый стек)"
  run "$PT" test-pipeline "$APP" \
    --run-kubernetes --kubernetes-runtime "$RUNTIME" --namespace "$NS" \
    --watch --watch-interval 15s --watch-duration 45s \
    --metrics --events --logs \
    --output-report /tmp/k3s-live.json
}

s7() {
  ensure_bin; ensure_app || return 0
  banner "7. Resilience + HTTP smoke (namespace $NS, selector app=vote)"
  local ip np url
  ip="$(kubectl get node -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}' 2>/dev/null)"
  [ -n "$ip" ] || ip="127.0.0.1"
  np="$(kubectl -n "$NS" get svc vote -o jsonpath='{.spec.ports[0].nodePort}' 2>/dev/null)"
  url="http://${ip}:${np}"
  printf 'smoke URL: %s\n\n' "$url"
  run "$PT" test-pipeline "$APP" \
    --run-kubernetes --kubernetes-runtime "$RUNTIME" --namespace "$NS" \
    --failure-tests --selector app=vote --smoke-url "$url" \
    --output-report /tmp/k3s-resilience.json
}

s8() {
  banner "8. Security: kubescape (манифесты) + kube-bench (кластер)"
  [ -d "$APP/k8s" ] || { [ -d "$APP/k8s-specifications" ] && cp -r "$APP/k8s-specifications" "$APP/k8s"; }
  if command -v kubescape >/dev/null 2>&1; then
    run kubescape scan framework nsa,cis "$APP/k8s" --format json --output /tmp/kubescape-report.json
  else
    echo "kubescape не установлен (его ставит setup-скрипт)."; echo
  fi

  banner "kube-bench (Job с hostPath; на k3s стандартный CIS — advisory)"
  kubectl delete job kube-bench --ignore-not-found=true >/dev/null 2>&1
  kubectl apply -f - <<'EOF'
apiVersion: batch/v1
kind: Job
metadata:
  name: kube-bench
spec:
  backoffLimit: 0
  template:
    spec:
      hostPID: true
      restartPolicy: Never
      containers:
        - name: kube-bench
          image: aquasec/kube-bench:latest
          command: ["kube-bench"]
          args: ["--json"]
          volumeMounts:
            - { name: var-lib-kubelet, mountPath: /var/lib/kubelet, readOnly: true }
            - { name: etc-systemd,     mountPath: /etc/systemd,     readOnly: true }
            - { name: etc-kubernetes,  mountPath: /etc/kubernetes,  readOnly: true }
      volumes:
        - { name: var-lib-kubelet, hostPath: { path: /var/lib/kubelet } }
        - { name: etc-systemd,     hostPath: { path: /etc/systemd } }
        - { name: etc-kubernetes,  hostPath: { path: /etc/kubernetes } }
EOF
  kubectl wait --for=condition=complete job/kube-bench --timeout=180s 2>&1 | tail -1 || true
  run kubectl logs job/kube-bench --tail=40
  echo "Удалить Job: kubectl delete job kube-bench"; echo
}

case "${1:-}" in
  1) s1 ;;
  2) s2 ;;
  3) s3 ;;
  4) s4 ;;
  5) s5 ;;
  6) s6 ;;
  7) s7 ;;
  8) s8 ;;
  all) s1; s2; s3; s4; s5; s6; s7; s8 ;;
  *) sed -n '2,18p' "$0" ;;
esac

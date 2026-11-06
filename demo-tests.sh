#!/usr/bin/env bash
# Демонстрация тестирования pipeline-tool для отчёта.
# Запуск по разделам (один раздел = один скриншот):
#   bash demo-tests.sh 1   # автоматические тесты
#   bash demo-tests.sh 2   # анализ + базовая генерация
#   bash demo-tests.sh 3   # генерация: деплой, observability, security
#   bash demo-tests.sh 4   # статические проверки пайплайна + инструменты
#   bash demo-tests.sh 5   # состояние кластера и подов
#   bash demo-tests.sh 6   # живое интеграционное тестирование (здоровый стек)
#   bash demo-tests.sh 7   # живое тестирование: деградация (отдельный namespace)
set -u

ROOT="${ROOT:-/home/artem/Documents/diplom-main}"
PROJ="${PROJ:-/home/artem/Documents/diplom-test/spring-petclinic-microservices}"
NS="${NS:-petclinic}"
PT="$ROOT/pipeline-tool"

banner() { printf '\n========================================\n  %s\n========================================\n\n' "$1"; }
run()    { printf '$ %s\n' "$*"; "$@"; printf '\n'; }

ensure_bin() {
  if [ ! -x "$PT" ]; then
    ( cd "$ROOT" && go build -o pipeline-tool . )
  fi
}

s1() {
  banner "1. Автоматические тесты (go build / vet / test)"
  cd "$ROOT"
  run go version
  run go build ./...
  run go vet ./...
  printf '$ grep -rh "^func Test" --include=*_test.go . | wc -l\n'
  grep -rh '^func Test' --include='*_test.go' . | wc -l; printf '\n'
  run go test ./... -count=1
}

s2() {
  ensure_bin
  banner "2. Анализ проекта и базовая генерация"
  run "$PT" analyze "$PROJ" --verbose
  rm -rf /tmp/demo-basic && mkdir -p /tmp/demo-basic
  run "$PT" generate "$PROJ" --output /tmp/demo-basic
  printf '$ cat /tmp/demo-basic/Jenkinsfile\n'
  cat /tmp/demo-basic/Jenkinsfile; printf '\n'
}

s3() {
  ensure_bin
  banner "3. Генерация: деплой + observability + DORA + security"
  rm -rf /tmp/demo-full /tmp/demo-sec && mkdir -p /tmp/demo-full /tmp/demo-sec
  run "$PT" generate "$PROJ" --deploy --image myorg/petclinic \
    --observability --prometheus --grafana --jenkins-metrics --benchmarks --dora \
    --output /tmp/demo-full
  run "$PT" generate "$PROJ" --deploy --image myorg/petclinic \
    --kube-bench --kube-bench-benchmark cis-1.9 \
    --kubescape --kubescape-framework nsa,cis --kubescape-threshold 75 \
    --output /tmp/demo-sec
  printf '$ grep -nE "stage\\(|kube-bench|kubescape|kube-hunter" /tmp/demo-sec/Jenkinsfile\n'
  grep -nE "stage\(|kube-bench|kubescape|kube-hunter" /tmp/demo-sec/Jenkinsfile; printf '\n'
}

s4() {
  ensure_bin
  banner "4. Статические проверки пайплайна и наличие инструментов"
  run "$PT" test-pipeline "$PROJ"
  run "$PT" test-pipeline "$PROJ" --deploy --image myorg/petclinic
  run "$PT" test-pipeline "$PROJ" --deploy --image myorg/petclinic --check-tools
}

s5() {
  banner "5. Состояние кластера и подов"
  run minikube status
  run kubectl get nodes -o wide
  run kubectl get pods -n "$NS" -o wide
  run kubectl get deploy,svc,endpoints -n "$NS"
  run kubectl get resourcequota -n "$NS"
  run kubectl top nodes
  run kubectl top pods -n "$NS"
  printf '$ kubectl exec -n %s deploy/discovery-server -- curl -s http://localhost:8761/eureka/apps | grep -oE "<name>[^<]*</name>" | sort -u\n' "$NS"
  kubectl exec -n "$NS" deploy/discovery-server -- curl -s http://localhost:8761/eureka/apps 2>/dev/null | grep -oE '<name>[^<]*</name>' | sort -u; printf '\n'
}

s6() {
  ensure_bin
  banner "6. Живое интеграционное тестирование (здоровый стек)"
  run "$PT" test-pipeline "$PROJ" \
    --run-kubernetes-checks --namespace "$NS" \
    --watch --watch-interval 15s --watch-duration 45s \
    --metrics --events --logs \
    --output-report /tmp/demo-live.json
}

s7() {
  ensure_bin
  local D=pc-degraded
  banner "7. Живое тестирование: деградация (namespace $D, квота 1Gi)"
  kubectl create namespace "$D" >/dev/null 2>&1
  kubectl apply -n "$D" -f - >/dev/null 2>&1 <<'EOF'
apiVersion: v1
kind: ResourceQuota
metadata:
  name: mem-cap
spec:
  hard:
    limits.memory: 1Gi
EOF
  for svc in config-server discovery-server customers-service vets-service visits-service; do
    kubectl apply -n "$D" \
      -f /tmp/petclinic-k8s/$svc-deployment.yaml \
      -f /tmp/petclinic-k8s/$svc-service.yaml >/dev/null 2>&1
  done
  kubectl rollout status deploy/config-server -n "$D" --timeout=120s 2>&1 | tail -1
  run kubectl get deploy -n "$D"
  run "$PT" test-pipeline "$PROJ" --run-kubernetes-checks --namespace "$D" --events --output-report /tmp/demo-degraded.json
  printf 'Удалить демо-namespace деградации: kubectl delete namespace %s\n\n' "$D"
}

case "${1:-}" in
  1) s1 ;;
  2) s2 ;;
  3) s3 ;;
  4) s4 ;;
  5) s5 ;;
  6) s6 ;;
  7) s7 ;;
  all) s1; s2; s3; s4; s5; s6 ;;
  *) sed -n '2,12p' "$0" ;;
esac

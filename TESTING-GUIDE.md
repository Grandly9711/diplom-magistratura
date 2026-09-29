# Полный сценарий тестирования для отчёта

Все команды запускаются из каталога инструмента. Переменные для краткости:

```bash
cd /home/artem/Documents/diplom-main
PT=./pipeline-tool
P=/home/artem/Documents/diplom-test/spring-petclinic-microservices
```

Окружение уже поднято: minikube (6 ГиБ), 7 сервисов petclinic, стек мониторинга
(Grafana/Prometheus/kube-state-metrics), генератор нагрузки, экспортёр DORA.

Если порт-форварды/нагрузка отвалятся — восстановить:

```bash
pkill -f '[k]ubectl port-forward'
kubectl port-forward -n monitoring svc/grafana 3000:3000 --address 127.0.0.1 &
kubectl port-forward -n monitoring svc/prometheus 9090:9090 --address 127.0.0.1 &
kubectl port-forward -n petclinic svc/api-gateway 18080:8080 --address 127.0.0.1 &
$PT serve-dora --input /tmp/dora-reports --listen :9091 &
kubectl get pod loadgen -n default >/dev/null 2>&1 || kubectl run loadgen -n default --image=busybox:1.36 --restart=Never -- /bin/sh -c \
  'while true; do wget -q -O /dev/null http://api-gateway.petclinic:8080/; wget -q -O /dev/null http://customers-service.petclinic:8081/owners; wget -q -O /dev/null http://vets-service.petclinic:8083/vets; done'
```

---

## 1. Автоматические тесты (юнит/интеграционные)

```bash
go version
go build ./...
go vet ./...
grep -rh '^func Test' --include='*_test.go' . | wc -l   # число тестов
go test ./... -count=1
```
Скриншот: сборка и vet чистые, 132 теста, все пакеты `ok`.

## 2. Анализ проекта

```bash
$PT analyze "$P" --verbose
```
Скриншот: язык java, фреймворк spring-boot, microservices, testing=true (JSON).

## 3. Генерация пайплайнов

```bash
# базовый
$PT generate "$P" --output /tmp/g-basic && cat /tmp/g-basic/Jenkinsfile
# деплой + observability + DORA
$PT generate "$P" --deploy --image myorg/petclinic --observability --prometheus \
  --grafana --jenkins-metrics --benchmarks --dora --output /tmp/g-full
cat /tmp/g-full/Jenkinsfile
# + security-сканеры
$PT generate "$P" --deploy --image myorg/petclinic \
  --kube-bench --kube-bench-benchmark cis-1.9 \
  --kubescape --kubescape-framework nsa,cis --kubescape-threshold 75 --output /tmp/g-sec
grep -nE "stage\(|kube-bench|kubescape|kube-hunter" /tmp/g-sec/Jenkinsfile
```
Скриншоты: сгенерированный Jenkinsfile, список observability-файлов, стадия Security Scan.

## 4. Статические проверки пайплайна + наличие инструментов

```bash
$PT test-pipeline "$P"
$PT test-pipeline "$P" --deploy --image myorg/petclinic
$PT test-pipeline "$P" --deploy --image myorg/petclinic --check-tools
```
Скриншот: проверки `[OK]`, а `--check-tools` находит отсутствие kompose.

## 5. Состояние кластера и подов

```bash
minikube status
kubectl get nodes -o wide
kubectl get pods -n petclinic -o wide
kubectl get deploy,svc,endpoints -n petclinic
kubectl get resourcequota -n petclinic
kubectl top nodes
kubectl top pods -n petclinic
kubectl exec -n petclinic deploy/discovery-server -- curl -s http://localhost:8761/eureka/apps | grep -oE '<name>[^<]*</name>' | sort -u
```
Скриншот: 7 подов Running, deploy/svc/endpoints, метрики, регистрация в Eureka.

## 6. Живое интеграционное тестирование

```bash
# здоровый стек
$PT test-pipeline "$P" --run-kubernetes-checks --namespace petclinic \
  --watch --watch-interval 15s --watch-duration 45s --metrics --events --logs
# деградация (отдельный namespace, часть подов блокируется квотой)
bash demo-tests.sh 7
```
Скриншоты: всё `[OK]` (7/7) и наоборот `failed` (X/N) с первопричиной в событиях.

## 7. Приложение открывается

```bash
# в браузере: http://localhost:18080/   (UI petclinic)
curl -s http://localhost:18080/actuator/health
# smoke через инструмент
$PT test-pipeline "$P" --run-kubernetes-checks --namespace petclinic \
  --selector io.kompose.service=api-gateway --smoke-url http://localhost:18080/actuator/health
```
Скриншоты: UI в браузере, `{"status":"UP"}`, smoke `passed 200`.

## 8. Производительность приложения

Нагрузка уже идёт (под loadgen, ~440 req/s).

```bash
# в браузере — дашборд производительности:
#   http://localhost:3000/d/petclinic-perf
# или запрос в Prometheus (http://localhost:9090):
#   sum(rate(http_server_requests_seconds_count{group="petclinic",uri!~"/actuator.*"}[1m]))
```
Скриншот: панели RPS, средняя латентность, JVM heap под нагрузкой.

## 9. Resilience / chaos-тесты

```bash
$PT test-pipeline "$P" --run-kubernetes-checks --namespace petclinic \
  --selector io.kompose.service=vets-service --failure-tests
```
Скриншот: rollout restart и pod deletion с временем восстановления.

## 10. Security-сканеры

```bash
# kube-bench (CIS-бенчмарк узла, Job с hostPath)
kubectl apply -f /tmp/kube-bench-job.yaml
kubectl wait --for=condition=complete job/kube-bench -n default --timeout=120s
kubectl logs job/kube-bench -n default

# kubescape (фреймворки NSA + CIS по манифестам)
/tmp/kubescape scan framework nsa,cis-v1.10.0 /tmp/petclinic-k8s --submit=false
```
Скриншоты: сводка kube-bench (PASS/FAIL/WARN), compliance score kubescape (NSA/CIS).

## 11. Метрики и дашборды (Grafana, http://localhost:3000)

- Petclinic App Performance — http://localhost:3000/d/petclinic-perf
- CI/CD Observability (DORA) — http://localhost:3000/d/dfnzhchyxab5sc
- Kubernetes Overview — http://localhost:3000/d/ffnzhchv6fshsf
- Prometheus targets (все `up`) — http://localhost:9090/targets
- DORA в терминале: `$PT report-dora --input /tmp/dora-reports`

Если панель пуста — диапазон времени «Last 15 minutes» вверху справа.

## 12. Очистка после отчёта

```bash
kubectl delete namespace petclinic monitoring
kubectl delete job kube-bench -n default
kubectl delete pod loadgen -n default
pkill -f '[k]ubectl port-forward'
pkill -f 'serve-dora'
# при желании вернуть minikube на 4 ГиБ:
# minikube delete && minikube start --cpus=4 --memory=4096 --driver=kvm2
```

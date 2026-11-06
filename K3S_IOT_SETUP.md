# Jenkins + k3s для IoT и edge-устройств

Инструкция для IoT, edge и одноплатных устройств, где кластер уже работает
как k3s.

В отличие от minikube, pipeline-tool не ставит и не запускает k3s. Он
генерирует пайплайны для runtime k3s и проверяет состояние кластера через
kubectl. Контекст кластера передавайте явно через `--kube-context`: без него
сгенерированный Deploy работает как legacy demo на текущем контексте, а живые
проверки отказывают.

Ссылки:

- быстрый старт k3s: https://docs.k3s.io/quick-start
- доступ к кластеру: https://docs.k3s.io/cluster-access
- приватный реестр: https://docs.k3s.io/installation/private-registry

## 1. Доступ к k3s

На сервере k3s kubeconfig лежит в:

```bash
/etc/rancher/k3s/k3s.yaml
```

Локальные проверки на этом узле:

```bash
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
kubectl cluster-info
kubectl get nodes
```

Для Jenkins или другого CI-хоста скопируйте kubeconfig и поменяйте в нём
адрес сервера с 127.0.0.1 на IP узла k3s.

```bash
mkdir -p ~/.kube
scp user@k3s-server:/etc/rancher/k3s/k3s.yaml ~/.kube/k3s.yaml
export KUBECONFIG=~/.kube/k3s.yaml
kubectl get nodes
```

## 2. Доставка образа

Для k3s пайплайны не используют `minikube docker-env`. Они собирают и пушат
образ, который кластер может скачать.

Возьмите реестр, доступный со всех узлов k3s:

```bash
export APP_IMAGE=registry.local/demo/app
```

Сгенерируйте Jenkinsfile (`k3s-edge` — пример имени context из kubeconfig
агента; без `--kube-context` Deploy работает как legacy demo на текущем
контексте):

```bash
go run . generate ./demo-app \
  --deploy \
  --kubernetes-runtime k3s \
  --kube-context k3s-edge \
  --image "$APP_IMAGE"
```

Если реестр требует аутентификации, настройте image pull secrets в Kubernetes
и доступ к реестру для агента Jenkins. Реестр для containerd в k3s задаётся в
`/etc/rancher/k3s/registries.yaml`, после правки нужен перезапуск k3s.

Важно: если вы деплоите готовые манифесты `k8s/`, `kubernetes/`, Helm или
Kustomize, они должны сами ссылаться на тот же образ, что передан в `--image`.
Режим `--image-injection workloads` сейчас отключён: генератор отказывает,
поскольку не может доказать владение изменяемой нагрузкой.

## 3. Генерация и проверка пайплайна

Генерация:

```bash
go run . generate ./demo-app \
  --deploy \
  --kubernetes-runtime k3s \
  --kube-context k3s-edge \
  --image registry.local/demo/app \
  --observability \
  --prometheus \
  --grafana \
  --jenkins-metrics \
  --benchmarks \
  --dora
```

Проверка пайплайна и сбор состояния кластера:

```bash
go run . test-pipeline ./demo-app \
  --deploy \
  --kubernetes-runtime k3s \
  --image registry.local/demo/app \
  --run-kubernetes-checks \
  --kube-context k3s-edge \
  --namespace default \
  --workload api \
  --container application \
  --watch \
  --metrics \
  --events \
  --logs \
  --output-report ./reports/k3s-integration-report.json
```

Чтобы не повторять флаг, используйте `KUBERNETES_RUNTIME`:

```bash
export KUBERNETES_RUNTIME=k3s
go run . test-pipeline ./demo-app --deploy --image registry.local/demo/app --run-kubernetes-checks \
  --kube-context k3s-edge --namespace default --workload api --container application
```

`k3s-edge`, `api` и `application` — пример имён context, Deployment и
контейнера; замените их своими. `--selector` не заменяет точную цель.

## 4. Пример Jenkinsfile

```bash
cp Jenkinsfile.k3s.example Jenkinsfile
```

Пример рассчитан на то, что:

- на Jenkins есть `go`, `docker` и `kubectl`;
- kubeconfig агента содержит context кластера k3s, его имя передаётся
  параметром `K8S_CONTEXT` (общий current-context не используется);
- для `RUN_K3S_CHECKS` заданы `K8S_WORKLOAD` и `K8S_CONTAINER`;
- `APP_IMAGE` это registry-qualified образ, например `registry.local/demo/app`;
- узлы k3s могут скачать `APP_IMAGE:latest`.

## 5. Проверки сервисов

Монитор сервисов использует текущий kubectl-контекст; убедитесь, что он
указывает на нужный кластер (в `Jenkinsfile.k3s.example` монитор запускается
через приватный kubeconfig с одним `K8S_CONTEXT`):

```bash
./scripts/realtime-service-watch.sh \
  -n default \
  --once \
  --fail-on-degraded
```

In-cluster smoke-проверка тоже работает через kubectl:

```bash
./scripts/minikube-service-integration.sh \
  -n default \
  --service my-service \
  --path /health
```

В названии скрипта осталось `minikube`, но по сути это обычная in-cluster
проверка через curl.

## 6. Заметки по IoT

- k3s для устройств с постоянным edge-кластером, minikube для локальных демо.
- Не запускайте и не останавливайте k3s из CI, если это не часть provisioning.
- Держите имена образов registry-qualified.
- Храните kubeconfig и доступы к реестру в Jenkins credentials или Secrets.
- Для multi-node k3s проверьте, что каждый узел может скачать образ.

## 7. Частые команды

Кластер:

```bash
kubectl get nodes -o wide
kubectl get pods -A
kubectl top nodes
```

Роллаут:

```bash
kubectl -n default rollout status deployment/myapp
```

События:

```bash
kubectl -n default get events --sort-by=.lastTimestamp
```

Отчёт:

```bash
cat ./reports/k3s-integration-report.json
```

## 8. Security-сканы (kube-bench + kubescape)

pipeline-tool может добавить в пайплайн опциональные сканеры в отдельной
стадии `Security Scan`. Они пишут JSON-отчёты и работают только при
включённой security (`--no-security` их выключает). kube-hunter и так
запускается на деплое.

kube-bench запускает CIS-бенчмарк. На k3s стандартный CIS шумит, поэтому без
выбранного бенчмарка стадия печатает предупреждение. Укажите профиль под k3s:

```bash
go run . generate ./demo-app \
  --deploy \
  --kubernetes-runtime k3s \
  --kube-context k3s-edge \
  --image registry.local/demo/app \
  --kube-bench \
  --kube-bench-benchmark k3s-cis-1.24
```

kubescape сканирует манифесты по выбранным фреймворкам и может уронить сборку
по порогу:

```bash
go run . generate ./demo-app \
  --kubescape \
  --kubescape-framework nsa,cis \
  --kubescape-threshold 75
```

Свои политики: kube-bench берёт каталог через `--kube-bench-config <dir>`,
kubescape берёт файл через `--kubescape-policy <file>`.

Скрипт `scripts/check-pipeline-on-project.sh` принимает эти флаги и
пробрасывает их в `generate` и `test-pipeline`:

```bash
./scripts/check-pipeline-on-project.sh \
  --project ./demo-app \
  --kubernetes-runtime k3s \
  --kube-context k3s-edge \
  --kube-bench --kube-bench-benchmark k3s-cis-1.24 \
  --kubescape --kubescape-framework nsa,cis --kubescape-threshold 75
```

Отчёты `kube-bench-report.json` и `kubescape-report.json` архивируются вместе
с остальными.

Заметка: kube-bench запускается одноразовым подом. Полные CIS-проверки узла
требуют привилегированного Job с hostPath; лёгкая форма пода здесь покрывает
проверки уровня кластера и нагрузок, а также контролы из своего образа.

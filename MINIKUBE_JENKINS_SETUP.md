# Изолированная legacy CI-сборка Jenkins

Статус реализации и квалификации — в [security handoff](handoff/HANDOFF-codex-security-2026-11-09.md).
Этот профиль отделён от A′: build artifact, Jenkins SUCCESS и Kubernetes metadata
не являются release authorization, Witness proof или доверенным outcome.

## Полномочия и границы

- Controller: ноль executors и Kubernetes resource permissions, automount=false.
- Build: отдельный одноразовый non-root Pod `jenkins-build/ci-build`, без Kubernetes,
  controller/deploy credentials, Secrets/PVC/hostPath/socket. Есть только ключ
  подключения своего одноразового Jenkins agent; он не даёт admin/API полномочий.
- Launcher: внешний доверенный процесс, отдельный `ci-launcher`, создание только
  ограниченных Pod в build namespace. В controller/job credential не монтируется.
- Deployer: внешний `ci-deployer`, get/patch только заранее созданного `ci-target/app`;
  server admission ограничивает SA, image, replicas, resources и Pod template.
- Kubernetes credentials provider и dynamic Kubernetes cloud в controller выключены.
  Namespace-wide Secret discovery не выдаётся. Прежний credentials-example.yaml
  остаётся legacy примером, он не входит в новый порядок установки.

Точная [матрица capabilities](handoff/ADR-2026-11-09-JENKINS-CAPABILITIES.md),
[RBAC](k8s/jenkins/capabilities.yaml), [admission](k8s/jenkins/admission.json)
и [network policies](k8s/jenkins/network-policy.yaml) задаются раздельно.
Одного RBAC create недостаточно для проверки тела. Нужны PSA restricted,
работающий enforcing CNI и отрицательные прямые API/сетевые probes.
Принятие NetworkPolicy YAML или Ready kindnet не доказывает enforcement.

## Установка оператором

Пользовательский кластер и реальные credentials агент автоматически не меняет.
Оператор использует свой private kubeconfig локально и точный context:
`--kubeconfig "$OPERATOR_KUBECONFIG" --context "$K8S_CONTEXT"`. Admin kubeconfig
не передаётся в Jenkins. Для k3s см. [отдельный provisioning](K3S_IOT_SETUP.md).

Сначала подготовить зарегистрированные immutable images и CNI, проверить tuple,
затем namespace, capability/admission/network prerequisites. В policy parameters
`UNENROLLED` намеренно не разрешает рабочий image. Публичные image digests
регистрирует оператор; launcher/deployer могут только читать параметры.
До успешных прямых probes операционные credentials этим процессам не выдаются.

Controller получает новый private home `jenkins-controller-v1`, отдельный от
старого legacy volume. Локальный PV требует каталога `/data/jenkins-controller-v1`
на minikube node с owner 1000:1000 и mode 0700. Это trusted operator storage;
build Pods не получают hostPath/PVC и не могут выбрать controller SA/volume.
Старый `pv-pvc.yaml` не используется новым Deployment и автоматически не удаляется.

Оператор создаёт private файл с отдельным Jenkins operator password (не короче
24 символов), затем Secret через `--from-file`, без пароля в argv/logs:

```bash
kubectl --kubeconfig "$OPERATOR_KUBECONFIG" --context "$K8S_CONTEXT" apply -f k8s/jenkins/namespace.yaml
kubectl --kubeconfig "$OPERATOR_KUBECONFIG" --context "$K8S_CONTEXT" apply -f k8s/jenkins/rbac.yaml
kubectl --kubeconfig "$OPERATOR_KUBECONFIG" --context "$K8S_CONTEXT" -n jenkins create secret generic jenkins-bootstrap --from-file=password=/trusted/private-operator-password
kubectl --kubeconfig "$OPERATOR_KUBECONFIG" --context "$K8S_CONTEXT" apply -f k8s/jenkins/controller-storage.yaml
kubectl --kubeconfig "$OPERATOR_KUBECONFIG" --context "$K8S_CONTEXT" apply -f k8s/jenkins/controller-init.yaml
kubectl --kubeconfig "$OPERATOR_KUBECONFIG" --context "$K8S_CONTEXT" apply -f k8s/jenkins/deployment.yaml
kubectl --kubeconfig "$OPERATOR_KUBECONFIG" --context "$K8S_CONTEXT" apply -f k8s/jenkins/service.yaml
```

Service — ClusterIP; операторский доступ через loopback port-forward:

```bash
kubectl --kubeconfig "$OPERATOR_KUBECONFIG" --context "$K8S_CONTEXT" -n jenkins port-forward --address 127.0.0.1 svc/jenkins 8080:8080
```

Init hook устанавливает ноль executors до допуска jobs, требует private bootstrap
и запрещает sign-up. Неизвестный существующий realm/набор пользователей требует
явной миграции; он не превращается в FullControl автоматически. Старые operator
passwords не ротируются молча. Кластерные/registry/Git/signing credentials в этот
reference controller не загружаются.

## Рабочая CI-сборка и отдельный deploy

Внешний launcher регистрирует один disposable agent с label `ci-build-isolated`,
одним executor и отдельным workspace. Job не исполняется на controller. Public
source/dependency cache готовятся заранее: в этом закрытом профиле build не имеет
произвольного Internet/registry доступа. Для другой зависимости нужен собственный
проверенный policy/qualification diff, а не выдача Docker socket/admin token.

Core Freestyle job может выполнять [изолированный shell step](scripts/ci-isolated-build.sh).
[Pipeline example](Jenkinsfile.isolated-build.example) требует отдельно подготовленных
workflow plugins; он не устанавливает плагины и не переносит credentials сам.
Прежние minikube/k3s Jenkinsfile примеры — операторские legacy demos и не являются
пресетом для недоверенных jobs. Их широкие live/deploy стадии в build не запускаются.

Разрешённый deploy выполняется отдельным внешним процессом только по точной цели
и server policy. Его kubeconfig никогда не становится Jenkins credential и не
попадает на build node. Observer для `GET ci-demo/app` — ещё один отдельный
[read-only principal](k8s/ci/observer.yaml), а не основание расширить build роль.

## Обновление прежней установки

Оператор сначала останавливает/дренирует jobs и отключает старые agents. Проверяет
все direct/group/ClusterRoleBindings, удаляет прежние broad grants, убирает старые
control/deploy credentials из CI и выполняет отдельный отзыв утёкших credentials.
Применение пустой Role не отзывает экспортированный admin certificate и не
вычитает неизвестные внешние grants. Новый controller home не восстанавливается
из старой очереди/credential store без отдельного согласованного плана миграции.

Root хоста, bootstrap/admission/CNI admin и container runtime остаются доверенными.
Разные процессы с общим credential store не считаются изоляцией. Этот одноузловой
legacy CI-профиль не подтверждает production HA, Argo CD или отдельные trust domains
A′ Witness/KMS.

## Операторские legacy-инструменты вне изолированного CI

Следующие команды предназначены для интерактивного оператора со своим явным
контекстом. Build job не получает Kubernetes credentials для их запуска.

## 9. Проверки сервисов в реальном времени

```bash
cd diplom
./scripts/realtime-service-watch.sh -n jenkins
```

Один сервис:

```bash
cd diplom
./scripts/realtime-service-watch.sh -n jenkins --service jenkins
```

С HTTP smoke для NodePort:

```bash
cd diplom
./scripts/realtime-service-watch.sh -n jenkins --nodeport-http --paths jenkins=/login
```

Один снимок (для CI):

```bash
cd diplom
./scripts/realtime-service-watch.sh -n jenkins --once
```

Уронить CI, если хоть один сервис деградировал:

```bash
cd diplom
./scripts/realtime-service-watch.sh -n jenkins --once --fail-on-degraded
```

Монитор показывает: готовность подов по каждому сервису, число рестартов,
доступность эндпоинтов, порты сервисов и (для NodePort) результат HTTP.

## 10. Интеграционные проверки сервисов в minikube

Для проверки сервиса запросами изнутри кластера есть отдельный скрипт.

Один сервис:

```bash
cd diplom
./scripts/minikube-service-integration.sh -n jenkins --service jenkins --path /login
```

Несколько сервисов:

```bash
cd diplom
./scripts/minikube-service-integration.sh -n demo --services api,auth --paths api=/health,auth=/ready
```

Как работает:

- ждёт готовые эндпоинты сервиса;
- поднимает временный под с `curl` в том же неймспейсе;
- зовёт сервис через DNS кластера, например `http://api.demo.svc.cluster.local:8080/health`;
- возвращает ненулевой код, если хоть один сервис упал.

Опции: `--port-name http`, `--port 8080`, `--scheme https`, `--keep-runner`
(оставить под для отладки).

## 11. Полная проверка через pipeline-tool

`pipeline-tool test-pipeline` сам проверяет сгенерированный Jenkinsfile и
собирает данные по Kubernetes.

Генерация с observability, benchmark и DORA:

```bash
go run . generate ./demo-app \
  --deploy \
  --observability \
  --prometheus \
  --grafana \
  --jenkins-metrics \
  --benchmarks \
  --dora
```

Живые проверки кластера:

В примерах ниже `api` и `application` — имя Deployment и контейнера в нём;
замените их точными именами из своего приложения. `--selector` не заменяет
эти параметры.

```bash
go run . test-pipeline ./demo-app \
  --deploy \
  --run-kubernetes-checks \
  --kube-context "${MINIKUBE_PROFILE:-minikube}" \
  --namespace demo \
  --workload api \
  --container application \
  --selector app=demo \
  --watch \
  --watch-interval 5s \
  --watch-duration 1m \
  --metrics \
  --events \
  --logs \
  --output-report ./reports/integration-report.json
```

HTTP smoke на уровне приложения:

```bash
go run . test-pipeline ./demo-app \
  --deploy \
  --run-kubernetes-checks \
  --kube-context "${MINIKUBE_PROFILE:-minikube}" \
  --namespace demo \
  --workload api \
  --container application \
  --selector app=demo \
  --smoke-url http://127.0.0.1:8080/health \
  --output-report ./reports/integration-report.json
```

Опциональные resilience-тесты. Они меняют выбранные нагрузки, поэтому держите
селектор узким:

```bash
go run . test-pipeline ./demo-app \
  --deploy \
  --run-kubernetes-checks \
  --kube-context "${MINIKUBE_PROFILE:-minikube}" \
  --namespace demo \
  --workload api \
  --container application \
  --selector app=demo \
  --failure-tests \
  --smoke-url http://127.0.0.1:8080/health \
  --output-report ./reports/integration-report.json
```

Деструктивный сценарий scale down/up включайте только когда осознанно
проверяете восстановление с нуля реплик:

```bash
go run . test-pipeline ./demo-app \
  --deploy \
  --run-kubernetes-checks \
  --kube-context "${MINIKUBE_PROFILE:-minikube}" \
  --namespace demo \
  --workload api \
  --container application \
  --selector app=demo \
  --failure-tests \
  --scale-failure-test \
  --output-report ./reports/integration-report.json
```

## 12. DORA-метрики

С `--dora` Jenkins архивирует `dora-report.json` за каждый прогон. Агрегация
локально:

```bash
go run . report-dora \
  --input ./pipeline-reports \
  --output-report ./reports/dora-summary.json \
  --prometheus-output ./reports/dora.prom
```

Отдать метрики для Prometheus:

```bash
go run . serve-dora --input ./pipeline-reports --listen :9091
```

Prometheus скрейпит:

```text
http://localhost:9091/metrics
```

В дашборде `observability/grafana/dashboards/pipeline-observability.json` есть
панели DORA: deployment frequency, lead time, change failure rate, MTTR.

## 13. Демо одной командой

Скрипт `scripts/check-pipeline-on-project.sh` оборачивает обычный демо-флоу.

Сгенерировать, проверить локально и записать отчёт:

```bash
./scripts/check-pipeline-on-project.sh \
  --project ./demo-app \
  --tmp-output \
  --keep-output \
  --integration-report ./reports/integration-report.json \
  --observability \
  --benchmarks \
  --dora
```

С живыми проверками Kubernetes:

```bash
./scripts/check-pipeline-on-project.sh \
  --project ./demo-app \
  --tmp-output \
  --keep-output \
  --minikube-check \
  --start-minikube \
  --kube-context "${MINIKUBE_PROFILE:-minikube}" \
  --namespace demo \
  --workload api \
  --container application \
  --run-kubernetes \
  --selector app=demo \
  --watch \
  --metrics \
  --events \
  --logs \
  --smoke-url http://127.0.0.1:8080/health \
  --integration-report ./reports/integration-report.json
```

Опциональные деструктивные resilience-тесты:

```bash
./scripts/check-pipeline-on-project.sh \
  --project ./demo-app \
  --kube-context "${MINIKUBE_PROFILE:-minikube}" \
  --run-kubernetes \
  --namespace demo \
  --workload api \
  --container application \
  --selector app=demo \
  --failure-tests \
  --scale-failure-test
```

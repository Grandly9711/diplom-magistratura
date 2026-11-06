# Jenkins + minikube + Kubernetes Secrets

Инструкция для локальной разработки и демо: Jenkins работает внутри minikube,
хранит данные на локальном PersistentVolume и читает доступы из Kubernetes
Secrets.

## 1. Запуск minikube

```bash
minikube start -p "${MINIKUBE_PROFILE:-minikube}" --keep-context --cpus=2 --memory=4096 --disk-size=10g --driver=docker
```

Запуск с `--keep-context` не переключает общий `current-context`; `kubectl`-команды для профиля адресуйте явно через `kubectl --context "${MINIKUBE_PROFILE:-minikube}"`.

Ingress нужен не всегда, включайте только если нужен роутинг:

```bash
minikube -p "${MINIKUBE_PROFILE:-minikube}" addons enable ingress
```

Можно запустить через скрипт с дефолтами:

```bash
cd diplom
./minikube.sh
```

Или переопределить ресурсы:

```bash
cd diplom
MINIKUBE_PROFILE=minikube MINIKUBE_CPUS=2 MINIKUBE_MEMORY=4096 MINIKUBE_DISK_SIZE=10g ENABLE_INGRESS=false ./minikube.sh
```

Создайте каталог для тома Jenkins и дайте права пользователю Jenkins:

```bash
minikube -p "${MINIKUBE_PROFILE:-minikube}" ssh
sudo mkdir -p /data/jenkins-home
sudo chown -R 1000:1000 /data/jenkins-home
exit
```

## 2. Развёртывание Jenkins

```bash
kubectl --context "${MINIKUBE_PROFILE:-minikube}" apply -f k8s/jenkins/namespace.yaml
kubectl --context "${MINIKUBE_PROFILE:-minikube}" apply -f k8s/jenkins/pv-pvc.yaml
kubectl --context "${MINIKUBE_PROFILE:-minikube}" apply -f k8s/jenkins/rbac.yaml
kubectl --context "${MINIKUBE_PROFILE:-minikube}" apply -f k8s/jenkins/deployment.yaml
kubectl --context "${MINIKUBE_PROFILE:-minikube}" apply -f k8s/jenkins/service.yaml
```

Дождитесь контроллера:

```bash
kubectl --context "${MINIKUBE_PROFILE:-minikube}" -n jenkins rollout status deployment/jenkins
```

Откройте Jenkins:

```bash
minikube -p "${MINIKUBE_PROFILE:-minikube}" service -n jenkins jenkins --url
```

Или через port-forward:

```bash
kubectl --context "${MINIKUBE_PROFILE:-minikube}" -n jenkins port-forward svc/jenkins 8080:8080
```

## 3. Плагины Jenkins

Поставьте в UI:

- `workflow-aggregator`
- `git`
- `credentials`
- `kubernetes`
- `kubernetes-cli`
- `kubernetes-credentials-provider`

`kubernetes` и `kubernetes-cli` дают интеграцию с кластером и шаги вроде
`withKubeConfig(...)`. `kubernetes-credentials-provider` подтягивает доступы
прямо из Kubernetes Secrets.

## 4. Secrets для Jenkins

Вариант A, применить пример после замены плейсхолдеров:

```bash
kubectl --context "${MINIKUBE_PROFILE:-minikube}" apply -f k8s/jenkins/credentials-example.yaml
```

Вариант B, создать из CLI:

```bash
kubectl --context "${MINIKUBE_PROFILE:-minikube}" -n jenkins create secret generic git-http-creds \
  --from-literal=username=your-git-username \
  --from-literal=password=your-git-token

kubectl --context "${MINIKUBE_PROFILE:-minikube}" -n jenkins create secret generic github-webhook-token \
  --from-literal=text=replace-me-with-a-random-secret
```

Для приватного реестра:

```bash
kubectl --context "${MINIKUBE_PROFILE:-minikube}" -n jenkins create secret generic registry-creds \
  --from-literal=username=your-registry-user \
  --from-literal=password=your-registry-password
```

Если стоит плагин `kubernetes-credentials-provider` и ServiceAccount `jenkins`
может `get/list/watch` Secrets, доступы появятся в Jenkins сами.

## 5. Pipeline job

Возьмите пример:

```bash
cp Jenkinsfile.minikube.example Jenkinsfile
```

В Jenkins:

1. Создайте job `Pipeline` или `Multibranch Pipeline`.
2. Укажите ваш Git-репозиторий.
3. Script path: `Jenkinsfile`.

Пример пайплайна:

- чекаутит репозиторий с credential `git-http-creds`;
- собирает `pipeline-tool`;
- анализирует проект;
- генерирует Jenkinsfile;
- архивирует сгенерированные файлы.

## 6. Автозапуск

Для локального minikube проще всего опрос SCM:

1. Откройте настройки job.
2. Включите `Poll SCM`.
3. Расписание, например `H/2 * * * *`.

Для реальных вебхуков из GitHub/GitLab в локальный minikube откройте Jenkins
через `minikube service` или Ingress и пробросьте URL наружу туннелем
(например ngrok). Для демо опрос обычно стабильнее.

## 7. Деплой в Kubernetes

Два рабочих варианта:

- запускать пайплайн в поде контроллера Jenkins и использовать его ServiceAccount;
- через плагин `kubernetes` поднимать поды-агенты с `kubectl` и/или `helm`.

Для второго варианта соберите образ агента с нужными инструментами и
используйте `podTemplate(...)` в Jenkinsfile.

## 8. Следующие шаги

- Замените плейсхолдеры в `k8s/jenkins/credentials-example.yaml`.
- Поставьте реальный URL репозитория в `Jenkinsfile.minikube.example`.
- Если нужно деплоить манифесты из `k8s/`, добавьте стадию с `kubectl --context "${MINIKUBE_PROFILE:-minikube}" apply -f k8s/`.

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

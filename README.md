# pipeline-tool

CLI, который анализирует проект и генерирует для него Jenkins-пайплайн.
Поддерживает деплой в Kubernetes (minikube, k3s, external), живые проверки
кластера, observability-ассеты, DORA-метрики и опциональные security-сканы.

## Сборка

```
go build -o pipeline-tool .
```

## Команды

```
analyze <path>        анализ проекта
generate <path>       генерация Jenkinsfile
test-pipeline <path>  генерация и проверка пайплайна
report-dora --input   агрегация файлов dora-report.json
serve-dora --input    отдаёт DORA-метрики на /metrics
```

## Использование

```
./pipeline-tool generate ./my-project --deploy --image myorg/myapp
```

Кластер выбирается через `--kubernetes-runtime minikube|k3s|external`
(по умолчанию minikube, или переменная KUBERNETES_RUNTIME). Полные
инструкции в MINIKUBE_JENKINS_SETUP.md и K3S_IOT_SETUP.md.

## Security-сканы (нужно включить вручную)

```
./pipeline-tool generate ./my-project \
  --kube-bench --kube-bench-benchmark cis-1.9 \
  --kubescape --kubescape-framework nsa,cis --kubescape-threshold 75
```

kube-bench запускает CIS-бенчмарк, kubescape сканирует манифесты по выбранным
фреймворкам. Оба пишут JSON-отчёты и требуют включённой security
(`--no-security` их отключает). kube-hunter и так запускается на деплое.

## Тесты

```
go test ./...
```

Сборка и тесты не требуют свежего toolchain — достаточно **Go ≥ 1.22**
(в `go.mod` указано `go 1.22`). Если установлен только старый Go и нет доступа
в интернет для загрузки toolchain, форсируйте локальный Go:

```
GOTOOLCHAIN=local go build ./... && GOTOOLCHAIN=local go test ./...
```

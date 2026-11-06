# Начало реализации A′ / M0.2 — 29.09.2026

Исходник: последний `diplom.zip`, SHA-256 `cf1abf0be70215c27733c5b93ca17554d07313abd2e8ebd20daf461f1f63d772`. Это новый рабочий снимок, не восстановленная Git-история. Изменённые файлы: `internal/generator/generator.go`, `internal/generator/generator_test.go`, `internal/integration/integration.go`, `internal/integration/integration_test.go`, `minikube.sh`, `scripts/check-pipeline-on-project.sh`, `scripts/test-check-pipeline-context-isolation.sh`, `scripts/test-minikube-context-isolation.sh`.

## Сделано в этой серии

- Убраны исполняемые `update-context` из генератора Jenkinsfile и `scripts/check-pipeline-on-project.sh`, а также обнаруженный при проверке третий вызов в `minikube.sh`. `minikube start` использует `--keep-context`.
- `minikube.sh` адресует каждый `kubectl` выбранному профилю. Shell helper адресует прямые команды профилю и даёт дочерним проверкам временный kubeconfig; временный файл удаляется при выходе.
- В генераторе minikube bootstrap проверяет, что текущий контекст совпадает с выбранным профилем, и проверяет API с явным `--context`; при несовпадении pipeline отказывает до Deploy. Это временный fail closed для **legacy demo**, не политика авторизации A′.
- Исправлен порядок определения каталога манифестов до подготовки hostPath; чтение списков в shell helper теперь не зависит от `/dev/fd`.

## Проверено

- `bash -n minikube.sh scripts/*.sh` — exit 0.
- `bash scripts/test-minikube-context-isolation.sh` — passed (подставные команды, не кластер).
- `bash scripts/test-check-pipeline-context-isolation.sh` — passed (подставные команды, не кластер).
- Поиск исполняемого `update-context` в названных Go/shell-файлах — нет совпадений.
- `go test -buildvcs=false -count=1 ./...` — exit 127: `/bin/bash: go: command not found`. `go vet` и `gofmt` также недоступны; красный Go-тест из сообщения владельца не был идентифицирован или воспроизведён. Живой minikube/Kubernetes не испытывался.

## Открыто перед зелёным baseline

1. Установить Go 1.22+ в окружении проверки; воспроизвести/исправить конкретный красный тест и прогнать полный `go test`, `go vet`, `gofmt` с логами. Не инициализировать Git и не ставить зелёную метку до этого.
2. Сделать явное связывание context/cluster/namespace/workload/container и authorization **до** effect. Сгенерированные legacy `kubectl apply`, Helm/Skaffold и kube-hunter пока не являются trusted A′; bootstrap проверяет контекст лишь в более ранней стадии, а изменение current context позднее остаётся риском. Контекст по имени ещё не доказывает идентичность кластера.
3. Отделить legacy demo от trusted A′ в CLI и исключить широкий apply из trusted пути; затем отрицательные тесты на чужой Deployment, соседний container, повторное создание под тем же именем и смешение кластеров.
4. Второй проверяющий воспроизводит реальные находки по diff. После зелёных Go-проверок сделать `git init` **в рабочей копии** и первый новый baseline commit.

Поздние решения по `ObservationWitness`, in-toto/DSSE, Argo CD/CRD и scope/epoch зафиксированы в отдельных ADR и в этот legacy срез ещё не реализованы.

## Срез 1 после установки Go (29.09.2026, Claude)

- Полный прогон на Go 1.26.8: до исправлений `go test` exit 1 — детерминированный красный `TestCollectKubernetesResilienceRepeatsPreflightBeforeEachFault` (устаревший счётчик чтений в fake-кластере после перехода на точное `get deployment/<name>`); `go vet`, `gofmt`, `bash -n`, оба shell-теста — exit 0. Логи: `M0.2-gate-2026-09-29/before/`.
- Исправлено: тест переведён на события; Deploy выполняется одним шагом через приватный kubeconfig с единственным выбранным context и проверками до effect; снята несовместимая с `--keep-context` проверка общего current-context; `minikube -p … docker-env`.
- После: `go test` (в т.ч. `-race -count=3`), `go vet`, `gofmt`, `bash -n`, оба shell-теста — exit 0. Логи: `M0.2-gate-2026-09-29/after/`. Diff: `M0.2-slice1-2026-09-29.patch`. Ревью Astra (Codex): `REVIEW-REQUEST-M0.2-slice1-2026-09-29.md` — **не выполнено**.
- Остаётся открытым: пункты 2–3 списка выше, кроме привязки context Deploy; живой кластер не испытывался. `MINIKUBE_JENKINS_SETUP.md:11` и `docs/code-quality-review-context.md` всё ещё описывают `update-context` (документация, не исполняемый код). Git baseline не создан до ревью.
- Инвентаризация Copilot (read-only, до среза) сверена: подтверждены C1 — `--namespace` default `default` обходит проверку exact-target gate (`internal/cli/run.go:282,413`), P0, исправляет ведущий; C2 — нет тестов scoped-аргументов live-вызовов; C3–C5 — ограничения и расхождения документации. Подробности: `REVIEW-REQUEST-M0.2-slice1-2026-09-29.md`, раздел «Дополнение».
- C1 исправлен (Claude): `--namespace` без неявного `default` (`internal/cli/run.go:282`); live-проверки без явного namespace отвергаются CLI и `validateLiveKubernetesTarget`; отчёты вне live-режима по-прежнему показывают `default`. Тест `TestLiveKubernetesChecksRequireExplicitNamespaceFlag` был красным до правки. Полный `go test`/`go vet`/`gofmt`/3 shell-теста — exit 0. Diff: `M0.2-slice2-namespace-2026-09-29.patch`. Обход на уровне shell-helper передан Astra (R4). Ревью Astra (Codex) не выполнено.
- G07 исправлен (Claude): `--kube-cluster` больше не передаётся как `kubectl --cluster` (раньше учётные данные выбранного context уходили на другой cluster). Теперь `verifyKubernetesClusterBinding` сверяет cluster выбранного context в kubeconfig с флагом и отказывает до первого обращения к API — в live-проверках (`integration.go`) и повторно в resilience перед fault. Семантика совпадает с Deploy/scanner. Тесты `kubernetes_cluster_binding_test.go`; 3 мутанта убиты. `go test ./internal/integration/` 0, `go vet` 0. Не покрыт тестом вызов проверки в `addKubernetesChecks` (использует реальный kubectl). Diff: `M0.2-slice3-cluster-binding-2026-09-29.patch`. Полный `go test ./...` в этот момент красный из-за незавершённого теста Astra `TestPodScannerChecksAPIContextBeforeCreate` (его работа в процессе, не трогал).
- Ревью Astra среза 3 (R1, TOCTOU: context переназначаем между сверкой cluster и следующим вызовом) принято и исправлено: приватный snapshot kubeconfig на одну live-операцию, все вызовы через `--kubeconfig`. `M0.2-slice3-cluster-binding-2026-09-29.v2.patch`, ответ — `REVIEW-RESPONSE-claude-cluster-binding-2026-09-29.md`. Полный gate на текущем дереве (включая работу Astra по scanner/helper): build/test -race/vet/gofmt/bash -n/3 shell-теста — exit 0. Повторная проверка Astra не выполнена.
- Ревью Astra срезов 1–2: срез 2 без замечаний; R1 (Helm/Skaffold переопределения цели через `HELM_KUBEAPISERVER`, `SKAFFOLD_KUBECONFIG` и др. переживали preflight Deploy) исправлен — `unset` переменных и явные `--kube-context/--kubeconfig`. `M0.2-slice1-fix-tool-overrides-2026-09-29.patch`, ответ — `REVIEW-RESPONSE-claude-slices1-2-2026-09-29.md`. Срез 3 v2 принят Astra. Полный gate — exit 0. Реальные Helm/Skaffold не запускались.
- Copilot выполнил задание по документации (ревью Claude: `REVIEW-COPILOT-docs-2026-09-29.md`; принято, `.gitignore` +`.copilot/` вне allowance — на решение владельца). Пропущенные Copilot live-примеры `K3S_IOT_SETUP.md` и запрещённый ему `Jenkinsfile.k3s.example` (live-проверки без точной цели, отключённый `--image-injection workloads`, watch на текущем context) исправил Claude: `M0.2-k3s-example-target-2026-09-29.patch`. Groovy/Jenkins не проверялись.
- Следующая веха ADR-G «Schema/contract review» начата (Claude): `DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md` — черновик CRD `SecureWorkload` v1alpha1 (spec/status), таблица владельцев полей, дедупликация watch → Operation, release authorization, retain/decommission + finalizer, scope/lease/epoch/CAS. TARGET, не реализовано; 6 решений-кандидатов и 8 открытых вопросов на решение владельца/ревью Astra. Задание Copilot на матрицу AS-IS/TARGET (G03): `COPILOT-TASK-as-is-target-matrix-2026-09-29.md`.
- Ревью Astra k3s-примера (K1 namespace по умолчанию, K2 generate без `--kube-context`, K3 watch без сверки cluster) — исправлено: `M0.2-k3s-example-target-fix-2026-09-29.patch`, ответ `REVIEW-RESPONSE-claude-k3s-example-2026-09-29.md`. Gate — exit 0. Повторная проверка Astra не выполнена.
- C2 (Copilot) принят Claude: `internal/integration/kubernetes_live_scope_test.go`, 6 мутантов убиты, включая ранее непокрытую сверку cluster в `addKubernetesChecks`. `REVIEW-COPILOT-live-scope-tests-2026-09-29.md`.

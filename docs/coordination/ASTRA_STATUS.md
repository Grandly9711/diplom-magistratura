# Astra — ход работы

<details>
<summary>На других языках</summary>

**Русский** · [English](ASTRA_STATUS.en.md) · [简体中文](ASTRA_STATUS.zh-CN.md)

</details>

<a id="astra--ход-работы"></a>

Обновлено: 2026-09-09. M0.1 и M0.3a завершены программно. Реализация M0.5 от Fable прошла дополнительную приёмку и исправлена; программные регрессии проходят. M0 целиком не завершён.

<a id="m01--аргументы-команд"></a>

## M0.1 — аргументы команд

- Image reference валидируется до записи файлов; существующий tag/digest сохраняется, `:latest` добавляется только при их отсутствии.
- Динамические значения проходят отдельные POSIX shell и Groovy encoders. Scanner/framework/Helm аргументы сохраняют границы и не меняют структуру команды.
- Недопустимые image references, NUL, invalid UTF-8 и option-like позиционные значения отклоняются до публикации Jenkinsfile.
- Helm chart discovery читает буквальный путь через `ReadDir`, поэтому пробелы и glob-метасимволы в имени проекта не влияют на поиск.

Основные пути: `internal/generator/{command,image,generator,security}.go`, их focused tests, `internal/projectfs/projectfs.go` и `internal/cli/command_safety_test.go`.

<a id="m03a--честные-исходы-buildtestbenchmarkscanner"></a>

## M0.3a — честные исходы build/test/benchmark/scanner

- Python test stage различает успешный pytest, отсутствие тестов с exit code 5 и настоящий сбой; ошибка больше не превращается в успех.
- C build и benchmark сохраняют исходный exit code. Benchmark сначала очищает старый artifact, записывает результат до Jenkins error и публикует текстовый отчёт.
- Scanner lifecycle очищает старые artifacts, создаёт server-generated Pod, проверяет UID, ждёт termination конкретного контейнера, сохраняет logs/status/report и удаляет только тот же UID через raw DeleteOptions.
- тайм-аут, launcher/process failure, policy findings, неполный отчёт и неизвестное coverage отражаются отдельно. Сбой одного scanner не скрывается и не мешает собрать evidence второго.
- Kube-bench использует выделенный exit code 42 для findings. Успешный scanner с неизвестным coverage делает build `UNSTABLE`, findings kube-bench — `FAILURE`.

M0.3b остаётся: текущий Kubescape exit не позволяет надёжно отличить policy denial от runtime/process failure без закреплённой и проверенной версии CLI. В отчёте это явно `failed_or_denied`, поэтому M0.3 целиком ещё не закрыт.

Основные пути: `internal/generator/{outcome,scanner}.go`, `generator.go`, `security.go` и focused tests; детектор tools в `internal/integration/integration.go` учитывает GNU `timeout`.

<a id="приёмка-m05--resilience-correctness"></a>

## Приёмка M0.5 — resilience correctness

Исходный handoff Fable добавил точное сохранение replicas, отдельный cleanup context и post-action evidence. При независимой проверке были найдены и исправлены случаи, в которых пропущенный сценарий мог оставить общий отчёт успешным, чужой Pod с теми же labels мог попасть в evidence, а проверка UID выполнялась отдельно от мутации.

- `unknown` и `not_run` — машинные статусы `ResilienceTest`; при агрегации оба делают integration report неуспешным.
- `--failure-tests` включает Kubernetes checks. Без успешно собранных `--metrics` fault-сценарии не запускаются и отчёт явно неуспешен.
- Pod выбираются по цепочке UID `Deployment → ReplicaSet → Pod`, а не только по labels; это поддерживает deployment selectors с `matchExpressions` и исключает чужие same-label Pod.
- Rollout restart требует изменившуюся post-action аннотацию `kubectl.kubernetes.io/restartedAt`. При недоступной generation fallback принимает только ready Pod с новым непустым UID и post-action `creationTimestamp`.
- Pod deletion отправляет raw `DeleteOptions` с UID-precondition; повторно созданный Pod с тем же именем не удаляется.
- Scale-down и restore используют один JSON Patch с операцией UID `test` перед `replicas replace`. Cleanup работает после отмены вызывающего context и ограничен 30 секундами.
- Перед каждым fault заново проверяются UID, положительный desired state и здоровье именно выбранного workload.

Основные пути: `internal/integration/{integration,kubernetes_resilience,kubernetes_resilience_observe}.go`, fake-cluster и focused tests, совместимые поля `Evidence`/`EvidenceLimits` в `internal/domain/kubernetes.go`; `internal/cli/run.go` документирует обязательные flags и отклоняет scale-сценарий без общего failure-test opt-in.

<a id="проверка"></a>

## Проверка

| Команда / проверка | Результат |
|---|---|
| `go test -buildvcs=false -count=1 ./...` | PASS |
| `go test -buildvcs=false -race -count=1 ./internal/generator ./internal/integration` | PASS |
| `go vet -buildvcs=false ./...` | PASS |
| `go build -buildvcs=false -o /tmp/pipeline-tool-m05 .` | PASS |
| `gofmt -l internal/cli internal/domain internal/generator internal/integration internal/projectfs` | пусто |
| Реальный Groovy/Jenkins runtime | не запускался; `groovy` отсутствует |
| Живой minikube/k3s и fault injection | не запускались |

`-buildvcs=false` нужен из-за пустой или неработоспособной `.git` метаданные в рабочем каталоге; код Git не инициализировал и не восстанавливал.

<a id="следующий-шаг-и-ограничения"></a>

## Следующий шаг и ограничения

Следующий последовательный подэтап — M0.2: явные cluster/context/namespace/workload/container и удаление пространство имён-wide image rewrite. После него остаются M0.4 lifecycle events, M0.6 безопасная публикация файлов и M0.7 demo hardening.

Поддерживаемый image reference profile в M0.1 намеренно уже полной Docker grammar. Синтаксически корректный дайджест пока не проверяет доверие к содержимому — это M2. M0.3a не доказывает выполнение scanners в реальном Jenkins. M0.5 программно подтверждён fake-кластером, но operational acceptance требует отдельного изолированного live-прогона с выбранным target и наблюдаемым cleanup.

<a id="источники-синтаксиса"></a>

## Источники синтаксиса

Кодирование Groovy согласовано с [правилами одинарных строк](https://docs.groovy-lang.org/latest/html/documentation/core-syntax.html#_single_quoted_string), pytest no-tests — с [официальными exit codes](https://docs.pytest.org/en/stable/reference/exit-codes.html), kube-bench findings — с [флагом `--exit-code`](https://github.com/aquasecurity/kube-bench/blob/main/docs/flags-and-commands.md). UID raw-delete проверен по [реализации kubectl](https://github.com/kubernetes/kubectl/blob/master/pkg/cmd/delete/delete.go), а цепочка ресурсов опирается на [Kubernetes ownerReferences](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/).

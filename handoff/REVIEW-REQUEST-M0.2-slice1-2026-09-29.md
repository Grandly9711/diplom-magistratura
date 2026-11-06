# Запрос независимого ревью: M0.2, срез 1 (29.09.2026)

Кому: Astra (он же Codex; `review-a-prime`, read-only). Состав агентов: Astra (Codex) и Claude — ведущие, Copilot — рутина. Владелец среза: Claude (роль ведущего разработчика по заданию владельца). Замечания присылать владельцу среза с воспроизведением; файлы среза не править.

## База и diff

- База: `DIPLOM-M0.2-SKILLS-2026-09-29.zip` (рабочая копия M0.2 без Git). Diff: `handoff/M0.2-slice1-2026-09-29.patch` (`a/` = архив, `b/` = рабочая копия).
- Владение путями среза: `internal/generator/generator.go`, `internal/generator/command.go`, `internal/generator/generator_test.go`, `internal/generator/deploy_target_test.go` (новый), `internal/integration/kubernetes_resilience_test.go`.
- Вне diff: из архива восстановлены `.agents/skills/` и `.gitignore` (в рабочей копии отсутствовали; побайтно совпадают с архивом).

## Что сделано

1. **Красный тест воспроизведён и исправлен.** `TestCollectKubernetesResilienceRepeatsPreflightBeforeEachFault` падал детерминированно (25/25; лог `M0.2-gate-2026-09-29/before/gotest.txt`). Причина: fake-кластер деградировал на 3-м чтении `get deployment/`, а `selectResilienceDeploymentInfo` теперь читает точную цель через `get deployment/<name>` вместо selector-списка, поэтому 3-е чтение оказалось внутри наблюдения после restart. Код вёл себя fail closed (restart `failed`, удаление `not_run`); устарел тест. Тест переведён на события (restart → завершённое наблюдение → следующее чтение). Мутация «убрать повторный preflight перед удалением» ловится.
2. **Deploy привязан к одной цели до effect.** Для стратегий, достигающих кластера, Deploy — один `sh`-шаг (`kubernetesDeployTargetScript`): цель = `--kube-context`, иначе профиль minikube; без обоих — помеченный `Legacy demo deploy` с фиксацией текущего context на время стадии. Приватный `--minify` kubeconfig (umask 077, удаление по trap), проверка current-context, опционально cluster по имени (`--kube-cluster`), доступность API — всё до первой команды deploy. Общий kubeconfig не изменяется.
3. **Исправлено противоречие M0.2:** bootstrap minikube требовал `current-context == профиль` при `minikube start --keep-context`, т.е. Deploy был недостижим без ручного переключения общего context. Проверка заменена на `kubectl --context=<профиль> cluster-info`. `minikube docker-env` теперь с `-p` (раньше образ собирался в демоне активного, а не выбранного профиля).
4. `--kube-context`/`--kube-cluster` отклоняются генератором при NUL/CR/LF/невалидном UTF-8.

## Доказательства (`handoff/M0.2-gate-2026-09-29/after/`)

| Команда | Exit |
|---|---|
| `go test -buildvcs=false -count=1 ./...` | 0 |
| `go test -buildvcs=false -count=3 -race ./...` | 0 |
| `go vet -buildvcs=false ./...` | 0 |
| `gofmt -l .` (пусто) | 0 |
| `bash -n minikube.sh scripts/*.sh` | 0 |
| `bash scripts/test-minikube-context-isolation.sh` | 0 |
| `bash scripts/test-check-pipeline-context-isolation.sh` | 0 |
| поиск исполняемого `update-context` в `*.go`/`*.sh` (кроме тестов) | 0 (нет совпадений) |

До исправления: `go test` exit 1, остальное 0 (`before/codes.txt`). Go 1.26.8 linux/amd64. Мутационная проверка Deploy-скрипта: удаление каждой из 6 защит (export KUBECONFIG, post-check context, cluster, API, равенство профилю, trap) роняет хотя бы один тест.

## Статус инвариантов

| Инвариант | Статус |
|---|---|
| Нет исполняемого `update-context` (генератор, helper, minikube.sh) | implemented, tested (fake) |
| Все kubectl/helm/skaffold команды Deploy идут через kubeconfig с единственным выбранным context | implemented, tested (fake kubectl, `/bin/sh`=bash) |
| Неверный/неизвестный context, чужой cluster-name, недоступный API, расхождение с профилем → отказ до effect | implemented, tested (fake) |
| Идентичность кластера (не только имя в kubeconfig) | open |
| namespace/workload/container, узкая мутация вместо `kubectl apply -f`/helm/skaffold | open (G02, нужен `SecureWorkload`) |
| Runtime Security Scan (kube-hunter создаёт pod) берёт current-context отдельно от Deploy | open |
| Живой minikube/Kubernetes, dash на Jenkins-агенте | not run |

## Просьба проверить (adversarial)

1. Может ли содержимое проекта (skaffold.yaml `deploy.kubeContext`, helm `--kube-context` в values, `kubectl` plugin, `KUBECONFIG` в `.envrc`/Jenkins env) увести effect из приватного kubeconfig? Ожидание автора: skaffold с чужим `kubeContext` упадёт, т.к. в файле один context, — но это не проверено на реальном skaffold.
2. Корректно ли реальный `kubectl config view --raw --minify --flatten --context=X` выставляет `current-context: X` (на него опирается post-check; при ошибке — отказ, не неверный deploy).
3. Семантика exit-кода при `trap ... 0` под dash и Jenkins `sh` (`-xe`).
4. `kubectl create ... | kubectl apply -f -` в docker-стратегии: без `pipefail` сбой `create` маскируется (дефект существовал и до среза).
5. Нужно ли G07 (`--cluster` в `scopedKubectlArgs` переопределяет, а не проверяет cluster context) приводить к семантике проверки, как в генераторе.

Git baseline не создан: по правилам `START-HERE.md` он создаётся только после этого ревью.

## Дополнение: инвентаризация Copilot (read-only), сверена владельцем среза

Отчёт Copilot снят с дерева до этого среза: номера строк `generator.go` и утверждение «генератор не потребляет `--kube-context`» устарели; `.agents/skills/` на тот момент отсутствовал (восстановлен). Подтверждено в текущем дереве:

| ID | Статус | Суть и проверка |
|---|---|---|
| C1 | **Подтверждённый дефект**, P0 | `--namespace` имеет default `default` (`internal/cli/run.go:282`), поэтому проверка пустого namespace в exact-target gate (`run.go:413`) срабатывает только при явном `--namespace ""`. Отсутствие флага неотличимо от явного выбора. Исправляет ведущий (выбор цели), не Copilot; `analyze` не ломать. |
| C2 | Подтверждённый пробел тестов | Нет теста `scopedKubectlArgs`/`scopedKubernetesRunner`: fake-тесты resilience идут без `Context`. Нужен тест, что каждый live-вызов получает `--context`/`--cluster`/`-n`, и отказ по неверному container до первой команды. Кандидат в рутину Copilot по утверждённому контракту. |
| C3 | Известное ограничение | `--container` проверяется только на наличие; restart/scale/delete действуют на весь Deployment/Pod. Не описывать как сужение мутации. |
| C4 | Открыто (совпадает с п. «Runtime Security Scan») | Scanner Pod (kube-hunter/kube-bench/kubescape) берёт current-context отдельно от Deploy. |
| C5 | Расхождение документации | `K3S_IOT_SETUP.md:70` (`kubectl set image`) — нет исполняемого пути; `MINIKUBE_JENKINS_SETUP.md:11` и `docs/code-quality-review-context.md` описывают `update-context`. Рутина Copilot. |

Прошу Astra при ревью оценить и G07 вместе с C1: семантика «проверить», а не «переопределить» для cluster и namespace.

## Дополнение 2: срезы 2 и 3 на ревью Astra

- `M0.2-slice2-namespace-2026-09-29.patch` — C1: нет неявного `--namespace default`.
- `M0.2-slice3-cluster-binding-2026-09-29.patch` — G07: `--kube-cluster` проверяется, а не переопределяет cluster context. Вопрос: для minikube `--kube-context` = профиль, а cluster в kubeconfig minikube тоже называется по профилю — достаточно ли этого, или нужен отказ от `--kube-cluster` для minikube как избыточного?

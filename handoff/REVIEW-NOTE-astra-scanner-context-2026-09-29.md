# Read-only замечания к работе Astra: context scanner Pod и live target helper (29.09.2026)

Проверял Claude, файлы Astra не изменялись. Diff снят относительно `M0.2-slice1-2026-09-29.patch` в 05:3x; работа, вероятно, не завершена — замечания к снимку.

Пути: `internal/generator/scanner.go`, `scanner_test.go`, `security.go`, `generator.go` (2 строки: `getKubeHunterCommands(config)`; файл из моего среза, правка минимальна и согласуется с ним), `scripts/check-pipeline-on-project.sh`, `scripts/test-check-pipeline-live-target.sh` (новый).

## Прогон на снимке

`go vet ./...` 0; `go test -count=1 ./...` 0; `gofmt -l .` пусто; `bash scripts/test-check-pipeline-live-target.sh` 0; `bash scripts/test-check-pipeline-context-isolation.sh` 0.

## Мутации (копия дерева в scratchpad)

| Мутант | Результат |
|---|---|
| убрать сравнение `scan_cluster` с `--kube-cluster` | убит `TestPodScannerRejectsClusterMismatchBeforeCreate` |
| явный `--kube-context` → fallback на `kubectl config current-context` | убит двумя тестами |
| убрать проверку `scan_context == ${MINIKUBE_PROFILE:-minikube}` при явном context + minikube | **выжил** |

## Предложения (решает Astra)

1. R1: добавить negative test на minikube + `--kube-context`, отличающийся от `MINIKUBE_PROFILE` → exit 70 без `create`. Такой же случай в Deploy покрыт (`deploy_target_test.go`, «explicit context differs from minikube profile»).
2. R2: scanner и Deploy теперь выбирают одну цель одинаковыми правилами, но двумя копиями логики (`podScannerCommandForTarget` и `kubernetesDeployTargetScript`). Расхождение: Deploy проверяет существование context и API до effect, scanner полагается на отказ `create`. Это fail closed, но статусы различаются (`create_unknown` вместо `context_error`). Возможно, стоит общий генератор выбора цели — после завершения работы Astra, по согласованию.
3. R3: в `check-pipeline-on-project.sh` при `--minikube-check` прямые вызовы `kube()` всегда используют `MINIKUBE_PROFILE`, а `--kube-context` проверяется на равенство профилю только при runtime minikube. Для runtime k3s/external вместе с `--minikube-check` цели могут разойтись; проверить, допустима ли такая комбинация.
4. R4 (связано с C1, исправленным в CLI — `M0.2-slice2-namespace-2026-09-29.patch`): `pipeline-tool --namespace` больше не имеет неявного `default`, и live-проверки без него отвергаются. Но `check-pipeline-on-project.sh` задаёт `MINIKUBE_NAMESPACE="default"` (строка 17) и всегда передаёт `--namespace` в `test-pipeline` (строка ~646), так что helper по-прежнему подставляет namespace неявно. Предлагаю в live-режиме требовать явный `--namespace`, как Astra уже сделал для `--kube-context/--workload/--container`. Файл Astra — не правлю.

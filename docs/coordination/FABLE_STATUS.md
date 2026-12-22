# Отчёт Fable

<details>
<summary>На других языках</summary>

**Русский** · [English](FABLE_STATUS.en.md) · [简体中文](FABLE_STATUS.zh-CN.md)

</details>

<a id="отчёт-fable"></a>

Обновлено: 2026-09-09. Область: M0.5, существующая opt-in Kubernetes resilience test utility. Границы владения: [README координации](README.md).

<a id="статус"></a>

## Статус

| Задача | Статус |
|---|---|
| F1. Корректное восстановление replicas | Реализовано Fable, усилено и принято Astra |
| F2. Подтверждение результата сценариев | Реализовано Fable, усилено и принято Astra |

M0.5 принят в программной части после дополнительной проверки и исправления граничных случаев. Живой кластер не запускался, fault injection не выполнялась, поэтому operational acceptance на реальном minikube/k3s остаётся отдельным разрешённым прогоном. Область `internal/integration/**` освобождена для совместной проверки и подготовки M0.2.

<a id="изменённые-файлы"></a>

## Изменённые файлы

- `internal/integration/kubernetes_resilience.go` — идентичность цели, сохранение replicas, cleanup с собственным контекстом, машина доказательств, три сценария с предусловиями.
- `internal/integration/kubernetes_resilience_observe.go` — новый файл: target-scoped наблюдение workload, его pod и связанных services.
- `internal/integration/kubernetes_resilience_test.go` — focused-регрессии сценариев и защитных условий.
- `internal/integration/kubernetes_fake_cluster_test.go` — новый файл: fake-кластер, отдающий kubectl JSON и применяющий мутации кооперативного кластера.
- `internal/integration/integration.go` — вызов `collectKubernetesResilience` без параметра снимок collector.
- `internal/integration/kubernetes_test.go` — в фикстуру `healthyDeploymentsJSON` добавлены `namespace` и `uid`.
- `internal/domain/kubernetes.go` — совместимое добавление в `ResilienceTest`: `Evidence` и `EvidenceLimits`, оба `omitempty`.

Вне выделенной области ничего не изменено.

<a id="f1-восстановление-replicas"></a>

## F1. Восстановление replicas

| Ситуация | Было | Стало |
|---|---|---|
| `spec.replicas: 0` | Восстановление до 1 реплики, исходное состояние молча изменено | Сценарий получает `not_run`, мутации нет |
| `spec.replicas` отсутствует | Подставлялась 1 как «исходное» значение | Сценарий не запускается: значение не наблюдалось |
| `spec.replicas: 3` | Сохранялось через клампинг `replicas < 1 → 1` | Сохраняется точное наблюдённое значение, клампинг удалён |
| Selector совпал с несколькими deployment | Молча брался `items[0]` и он же мутировался | Отказ с перечислением кандидатов, `not_run`, мутации нет |
| Отмена context после scale-down | `restore` шёл по отменённому context и всегда падал | Cleanup получает независимый лимит 30 с; попытка и её исход отражаются в отчёте |
| `kubectl scale --replicas=0` вернула ошибку | Возврат failed без cleanup | Результат помечается неизвестным, cleanup выполняется |
| Объект подменён между scale-down и restore | Восстановление применялось к объекту с тем же именем | UID проверяется атомарно в том же JSON Patch, подменённый объект не меняется |
| Ошибка restore | Часть контекста терялась | Сообщение содержит исходную ошибку, ошибку restore и предупреждение о возможном нулевом состоянии |
| Нет UID у цели | Мутация выполнялась | Сценарий не запускается |

<a id="f2-подтверждение-результата"></a>

## F2. Подтверждение результата

| Ситуация | Было | Стало |
|---|---|---|
| снимок сразу после действия | Старые здоровые pod давали success за миллисекунды | Наблюдение принимается только после действия и только вместе с доказательством самого действия |
| Перезапуск | Любой healthy снимок | Требуется новая post-action `restartedAt`, затем подтверждённая generation и готовность |
| Generation недоступен | Не рассматривалось | Fallback требует новые непустые Pod UID и post-action `creationTimestamp`; ограничение записано в `EvidenceLimits` |
| Удалить капсулу | Любой healthy снимок | UID-conditioned delete; исходный Pod исчез, появился новый ready Pod того же owned ReplicaSet |
| Выживший соседний Pod | Мог считаться подтверждением | Замена обязана отсутствовать в наборе UID, снятом до удаления |
| Восстановление масштабов | Любой healthy снимок | `spec.replicas` вернулся к записанному значению на том же UID, и та же цель снова готова |
| Чужие или same-label pods/services | Namespace-wide/label-only снимок искажал recovery | Pod разрешаются по UID-цепочке Deployment → ReplicaSet → Pod; services — по pod template labels |
| тайм-аут, отмена, неизвестный результат | Могли выглядеть как обычный failure | Отдельные формулировки: `recovery was not confirmed`, `unknown result` |
| Не выполненный сценарий | Отсутствовал в отчёте либо выглядел безобидно | Машинный статус `not_run`; общий integration report становится неуспешным |
| Второй fault после сбоя первого | Инъекция выполнялась безусловно | Перед каждым fault предусловия перечитываются: та же цель, положительный desired, workload здоров |
| `RecoverySeconds` | Заполнялось и при неудаче | Заполняется только при подтверждении |

<a id="ключевые-решения"></a>

## Ключевые решения

1. **Отказ вместо угадывания.** Preflight не запускает мутацию, если нет UID, точного исходного числа replicas, однозначной цели, живой owner chain или здорового workload.
2. **Cleanup не наследует отмену.** `restoreDeploymentReplicas` использует `context.WithTimeout(context.WithoutCancel(ctx), 30s)`. Это даёт ограниченную попытку восстановления; её ошибка остаётся в отчёте и не объявляется успехом.
3. **Проверка и effect объединены.** Scale-down/restore используют JSON Patch: операция `test /metadata/uid` предшествует `replace /spec/replicas` в одном запросе API.
4. **Доказательство связано с действием.** Rollout требует новую `restartedAt`; fallback и pod replacement требуют новый UID и post-action creation time.
5. **Область здоровья — сам workload.** Pod разрешаются через ownerReferences Deployment → ReplicaSet → Pod, в том числе при `matchExpressions`; services отбираются по pod template labels.
6. **Ограничения записываются.** Недоступные generation, pod, services или timestamps попадают в `EvidenceLimits`; `unknown`/`not_run` не превращаются в успех.

<a id="проверка"></a>

## Проверка

Итоговая совместная проверка 2026-09-09:

```text
go test -buildvcs=false -count=1 ./...                                  PASS
go test -buildvcs=false -race -count=1 ./internal/generator ./internal/integration  PASS
go vet -buildvcs=false ./...                                            PASS
go build -buildvcs=false -o /tmp/pipeline-tool-m05 .                    PASS
gofmt -l internal/cli internal/domain internal/generator internal/integration internal/projectfs  пусто
```

`-buildvcs=false` используется из-за пустой или неработоспособной `.git` метаданные.

<a id="покрытие-тестами"></a>

### Покрытие тестами

Все тесты используют fake command runner и fake-кластер, живой Kubernetes не запускается.

Цель и replicas: явный ноль против отсутствующего поля, неоднозначный selector на уровне парсинга и на уровне отчёта, цель без UID, восстановление точного значения 3 реплик.

Rollout restart: свежая action annotation, stale/concurrent generation, неполный rollout, fallback без generation, пустой UID, отсутствующий creation timestamp, same-label чужие Pod, подменённый target и отмена наблюдения.

Pod deletion: подтверждённая owned-замена, исходный Pod не исчез, другой ReplicaSet, отсутствие ownerReferences и повторное использование имени с другим UID.

Область здоровья: чужие unhealthy ресурсы не проваливают recovery, здоровые same-label Pod не маскируют сбой выбранной цели, `matchExpressions` поддерживаются через owner chain, а связанный service без endpoints проваливает проверку.

Последовательность: три сценария подряд с подтверждением каждого; отмена или деградация после первого сценария не дают выполнить следующий fault.

Scale: пропуск нулевых и неизвестных replicas, пропуск цели без UID, cleanup после отмены, атомарная UID-проверка, неизвестный результат scale-down, ошибка restore с исходной ошибкой, подменённый объект, bounded cleanup context и невосстановившийся workload без ложного success.

<a id="ограничения"></a>

## Ограничения

- Crash recovery не гарантируется. Если процесс убит между scale-down и restore, workload остаётся в нуле. Durable lifecycle — это M3, здесь он не реализован.
- Cleanup ограничен 30 с. При более медленном API server restore может не успеть; об этом сообщается, но состояние не выправляется.
- Проверка идентичности опирается на `metadata.uid` из вывода `kubectl`. Если RBAC скрывает поле, сценарий не запускается вовсе. Это осознанный выбор в пользу безопасности.
- Владение pod требует читаемых ownerReferences и отдельного списка ReplicaSet. Недостаточный RBAC даёт неуспешный preflight.
- Поддерживается только Deployment. StatefulSet, DaemonSet и Rollout не распознаются.
- Metrics являются обязательным измерительным preflight. Если они отключены или фактически не собраны, fault-сценарии не выполняются.
- Все проверки прогнаны на fake-кластере. Поведение реального `kubectl` на подтверждённом кластере не проверялось.
- Fault injector остаётся opt-in test utility. Autonomous recovery controller, SQLite journal и ML не создавались.

<a id="следующая-интеграция"></a>

## Следующая интеграция

1. **Вывод evidence в CLI.** `Evidence` и `EvidenceLimits` доступны в JSON; человекочитаемый CLI пока печатает сокращённый результат.
2. **Цель M0.2.** Явные cluster/context/workload/container должны заменить практический selector-based вход, сохранив UID owner chain.
3. **Живое принятие.** Нужен отдельный изолированный minikube/k3s прогон с metrics-server, выбранным Deployment и проверкой cleanup.

<a id="удалённый-код"></a>

## Удалённый код

- `firstDeploymentName` — вызовов не было; возвращала первый элемент списка и противоречила отказу от неоднозначной цели.
- `firstPodName`, `selectResiliencePod`, `selectResilienceDeployment` — заменены выбором цели через наблюдение workload.
- `waitForKubernetesRecovery`, `kubernetesSnapshotHealthy` и тест `TestKubernetesSnapshotHealthyRejectsDegradedSnapshot` — это и была пространство имён-wide проверка, которую требовалось убрать по M0.5. Сама сборка снимок (`collectKubernetesSnapshot`, `buildKubernetesSnapshot`) не тронута и по-прежнему используется режимом `--watch` со своими тестами.

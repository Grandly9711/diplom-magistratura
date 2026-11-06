# B08-kind: пробы с controllers (срез Claude)

Дата: 01.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`. База `1f38326`, рабочее дерево.
Основание: раздел «Не проверялось» в [B08-EXT](B08-EXT-claude-2026-10-01.md) (Pods от ReplicaSet при PSA, HPA, GC) и «Границы» в [перепроверке Codex](REVIEW-codex-b08ext-recheck-2026-10-01.md).

Статус: **implemented / live tested на одном kind-стенде**. Это расширение evidence B08, а не закрытие gate. B08 и B3 остаются открытыми.

## Что добавлено

- **`scripts/b08-kind-stand.sh`** (`up|status|down [--purge]`) — одноразовый single-node kind-кластер с controllers и loopback `kubectl proxy`.
  - Node image закреплён по digest.
  - Имя кластера случайное (`aprime-b08k-<12 hex>`) и записывается в state dir. `down` удаляет только записанное имя с этим префиксом.
  - Ambient kubeconfig не читается и не пишется. Инструменты не скачиваются.
  - При любой ошибке `up` откатывает созданное.
- **`scripts/test-b08-kind-stand.sh`** — офлайн-тест с фейковыми kind/kubectl/docker/curl.
- **`conformance/b08ext/controllers_test.go`** — три пробы, которым нужны controllers. Кроме обычных opt-in они требуют `APRIME_B08_CONTROLLERS=true`, без него SKIP.
- **`create_test.go`**: снимок B в `TestCreateAcrossDeletion` берётся через `settled`. Это нужно, потому что с controllers Deployment controller дописывает status и annotation `revision`. Без `APRIME_B08_CONTROLLERS` `settled` — это обычный GET, поведение на голом стенде не меняется.

| Тест | Что проверяет |
|---|---|
| `TestReplicaSetPodSecurity` | Namespace `enforce=restricted`. Deployment с шаблоном B08 принимается (201, предупреждение 299). Затем ReplicaSet получает `ReplicaFailure` `FailedCreate … violates PodSecurity`, Pods нет. Контрольный restricted-шаблон: без предупреждений, ровно один Pod, без `ReplicaFailure` |
| `TestHPAKeepsReplicasAcrossK13Update` | Реальный HPA (без metrics-server) поднимает `replicas` до `minReplicas=2` через scale. После К13 `spec.replicas` **никому не принадлежит**: scale-запись не создаёт владельца. Контрактный Update без `replicas` меняет только `app.image` и сохраняет 2. **Hazard pin:** Update с `replicas=1` принимается (200, без FieldManagerConflict) и перезаписывает значение до следующего sync HPA |
| `TestGarbageCollectionOwnerReference` | После удаления владельца по UID (ConfigMap вместо CR) GC удаляет Deployment с `ownerReference` и его ReplicaSet. Deployment без ссылки в том же namespace сохраняет UID |

`applyFresh` повторяет Apply (до 10 раз) только на чистом RV Conflict без causes, то есть когда status writer сдвинул RV между GET и Apply. Такой отказ ничего не записал, число повторов попадает в лог.

## Наблюдённые проверки

Стенд: kind v0.33.0, `kindest/node:v1.37.0@sha256:a1ed56cf…`, apiserver v1.37.0 через proxy `127.0.0.1:18002`, docker 29.7.2. Совпадение UID `kube-system` напрямую и через proxy проверено скриптом.

Evidence лежит в [`B08-kind-evidence-2026-10-01/`](B08-kind-evidence-2026-10-01/): `manifest.txt`, `source.sha256`, логи, `mutants/*.diff`, `after-down.txt`. Путь scratchpad заменён на `<scratchpad>`. Kubeconfig, сертификаты и токены не копировались.

| Команда | Результат |
|---|---|
| `APRIME_B08_ENDPOINT=http://127.0.0.1:18002 APRIME_B08_DISPOSABLE=true APRIME_B08_CONTROLLERS=true go test -tags b08 -count=1 -v ./conformance/b08ext` | exit 0. 7 top-level PASS (включая оба subcase Create-across-deletion) |
| То же с `-race`, `APRIME_B08_RACE_ROUNDS=200` | exit 0. Победители Create [102 98], Update [97 103] |
| Мутант M1 (`-overlay`): namespace `warn` вместо `enforce` | FAIL: `ReplicaFailure` не наступил за 2m |
| Мутант M2: Deployment без `ownerReferences` | FAIL: после удаления владельца Deployment HTTP 200, 1 ReplicaSet |
| Без opt-in | все тесты SKIP |
| `go build ./...`, `go vet ./...`, `go vet -tags b08 ./conformance/...`, `go test -count=1 ./...`, `gofmt -l .` | 0, вывод gofmt пуст |
| `bash scripts/test-b08-kind-stand.sh` | 0 (PASS) |
| `down --purge` | 0. Proxy остановлен, кластер удалён, порт 18002 свободен |

Мутанты падают на проверках поведения, а не на сборке. Мутант для HPA не запускался.

## Выводы для контракта (без правки контракта в этом срезе)

1. **PSA (Q3).** Live подтверждено: несоответствующий шаблон даёт принятый Deployment без Pods, и отказ виден только в condition ReplicaSet. Allowlist Q3 обязан давать Pod, соответствующий профилю PSA namespace. Для Observe нужен признак `ReplicaFailure`, а не только успех записи Deployment.
2. **`replicas` (§3).** После К13 сервер не защищает `spec.replicas` от исполнителя: защита только в том, что тело Update не содержит `replicas`. Строку §3 о `replicas` и проверку тела в Guard стоит сформулировать именно так, без ссылки на серверный conflict. Это наблюдение v1.37; тест закреплён и упадёт, если поведение изменится.
3. **ownerReference (§3).** Подтверждено, что ссылка на CR передаёт удаление Deployment в GC, то есть мимо hold/dispatch. Отнесение `ownerReferences` к Foreign обосновано.

## Не проверялось

Admission webhooks, metrics-server и масштабирование по метрикам, другие версии apiserver/kind, многоузловой кластер, `Update` с controllers под гонкой больше двух запросов, B09, Guard/PEP, SQL hold/dispatch, I31/DSSE.

## Замечания

- На хосте остался ещё один kind-кластер, `aprime-b08k-437beb2a6d68` (создан 01.10 в 14:20 UTC). Proxy и state dir у него нет; вероятно, это остаток прерванного прогона. Этот срез его не создавал и не удалял.
- Режим `100755` выставлен обоим новым скриптам, как у `b08-disposable-stand.sh`.

## Следующий владелец

**Codex** — независимое ревью `controllers_test.go`, правки `create_test.go`, обоих скриптов и свой live-прогон на kind. Владельцу контракта: пункты 1–2 выводов. Copilot (после ревью): раздел о kind-стенде в START-HERE. Коммит и push не выполнялись. Ключи и .env не читались.

# B08-kind: независимое ревью Codex

Дата: 02.10.2026. База Git `1f38326`; срез Claude из
[B08-KIND](B08-KIND-claude-2026-10-01.md), рабочее дерево.
Skill: `review-a-prime`. **Go-пробы подтверждены; приёмка скрипта открыта из-за KST-01.**
Полный B08/B3 остаётся открытым. Последующее исправление обоих findings принято
в [перепроверке](REVIEW-codex-b08-kind-recheck-2026-10-02.md); ниже сохранён исходный результат ревью.

## Область и точная редакция

Проверены `conformance/b08ext/controllers_test.go`, изменение `create_test.go`,
их helpers/callers и оба kind-скрипта. Контракт ред. 5.1, актуальные ADR и локальные
AGENTS прочитаны. Итоговые source hashes находятся в
[source-reviewed-before.sha256](B08-kind-review-evidence-codex-2026-10-02/source-reviewed-before.sha256)
и совпадающем `source-reviewed-after.sha256`.

Go-файлы и shell-тест совпадают с manifest Claude. У `b08-kind-stand.sh` во время
полного независимого прогона SHA-256 `d711576acd98264100b378e39aae21f44cfd6159e5859f1e0dad1b73ffd34f38`:
он отличается от опубликованного `465517ca…` одной начальной пустой строкой.
Независимое evidence относится к фактически зафиксированной редакции. Функции и
поведение этих двух редакций совпадают. К сдаче начальная пустая строка исчезла;
`sha256sum -c` manifest Claude снова даёт все OK. Текущая редакция дополнительно
сохранена в `source-delivered.sha256`; предложенный патч проверен именно на ней.

В начале восстановления контекста Codex ошибочно применил исправление kind-скрипта
и дополнительные shell-тесты непосредственно в незавершённый срез. После появления
handoff с явным владельцем Claude эти изменения сняты; исправление сохранено
как отдельный проверенный патч. Последующий полный live-прогон выполнен с исходной
логикой скрипта. Контракт и Go-файлы в ходе ревью не изменялись.

## KST-01 — ошибка инвентаризации принимается за отсутствие кластера

`KST-01 | P2 | confirmed | scripts/b08-kind-stand.sh:145@d711576a | записанное имя стенда, kind get clusters возвращает 1 (Docker недоступен), down --purge | ожидается: ошибка, имя/state сохранены → фактически: down exit 0, cluster-name и весь state удалены | lifecycle/cleanup fixture, сохранение свидетельства владения | reproduce-kst01.sh | отдельно проверять exit inventory; очищать состояние только при подтверждённом отсутствии или успешном Delete`

`delete_cluster` помещает `kind get clusters` в условие pipeline. Любой non-zero
результат, включая недоступный Docker, приводит к пропуску Delete, затем к
безусловному удалению `cluster-name`. `cmd_down --purge` продолжает работу и
удаляет state dir. Контейнер может остаться, а путь штатного cleanup потерян.
`up` аналогично не отличает ошибку inventory от отсутствия выбранного имени.

Минимальный offline-воспроизводитель не вызывает Docker и не сигналит процессам:

```sh
bash handoff/B08-kind-review-evidence-codex-2026-10-02/reproduce-kst01.sh
```

На reviewed script oracle даёт exit 1: сам `down` вернул 0 и удалил состояние.
На предложенном исправлении oracle даёт exit 0: `down` вернул 1, state сохранён.
Логи: [red](B08-kind-review-evidence-codex-2026-10-02/kst01-red.txt),
[green](B08-kind-review-evidence-codex-2026-10-02/kst01-green.txt).

Предложение для владельца:
[kind-inventory-fix.patch](B08-kind-review-evidence-codex-2026-10-02/kind-inventory-fix.patch).
`git apply --check` — exit 0. Патч отдельно проверяет inventory в up/down/status;
добавленные fake-тесты проверяют ошибки listing/Delete, сохранение состояния и
отказы TERM/KILL. Полный расширенный shell-тест на копии с исправлением — exit 0.
Патч не применён к рабочим файлам владельца.

## KST-02 — текст §3 ошибочно обещает конфликт replicas после К13

`KST-02 | P3 | confirmed | handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md:82@3779ab49 | Create→К13→настоящий HPA выставляет 2→SSA Update с replicas=1 | текст обещает FieldManagerConflict с hpa-controller → фактически: HTTP 200, replicas=1; следующий HPA sync восстанавливает 2 | точный mutation scope К1/К13 | TestHPAKeepsReplicasAcrossK13Update | сузить описание защиты до запрета replicas в Update и проверки тела до dispatch`

Это подтверждает вывод Claude, а не вводит новый разрешённый путь. §1 уже
запрещает replicas в Update; рабочий Update без этого поля сохранил 2 и изменил
только app.image. Ошибка — в универсальном серверном обещании таблицы §3.
Серверный конфликт нельзя использовать как замену валидатору scope будущего adapter.
Предлагаемый текст ячейки:

> A′ никогда не включает spec.replicas в SSA Update. После К13 на проверенном
> v1.37.0 HPA scale может оставить replicas без владельца в managedFields:
> ошибочный SSA с replicas принимается и перезаписывает число, поэтому Guard/PEP
> и serializer должны отвергать такое тело до dispatch. Update без replicas
> сохраняет текущее значение. Без снятия собственного владения omission может
> сбросить replicas к default (2→1, HTTP 200).

## Наблюдённые проверки

Новый собственный single-node kind: v0.33.0, Docker 29.7.2,
`kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`,
API server и настоящий kubectl v1.37.0. Go 1.26.8. Контроллеры kind defaults,
без metrics-server. Скрипт сверил UID kube-system напрямую и через proxy.
[Manifest](B08-kind-review-evidence-codex-2026-10-02/manifest-reviewed.txt).

| Команда / проверка | Наблюдённый результат |
|---|---|
| `APRIME_B08_ENDPOINT=http://127.0.0.1:18002 APRIME_B08_DISPOSABLE=true APRIME_B08_CONTROLLERS=true APRIME_B08_RACE_ROUNDS=200 GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -tags b08 -count=1 -v ./conformance/b08ext` | exit 0; семь top-level PASS, обе ветки CreateAcrossDeletion; Create winners [85 115], Update [108 92]. Source before/after совпали. |
| Мутант Update serializer включает replicas=1 | exit 1, `Update changed more than app.image`; независимый scope oracle обнаружил лишнее изменение. |
| Мутант restricted control template задаёт runAsNonRoot=false | exit 1, `restricted control template produced warnings`; admission control перестал быть валидным положительным контролем. |
| Мутант удаляет ownerReference (poll timeout уменьшен до 5s) | exit 1, GC не удалил Deployment: HTTP 200 и один ReplicaSet. |
| `GOCACHE=/tmp/diplom-go-cache go build -buildvcs=false ./...` | exit 0. |
| `GOCACHE=/tmp/diplom-go-cache go vet -buildvcs=false -tags b08 ./...` | exit 0. |
| `GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -count=1 ./...` | exit 0. |
| `GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -tags b08 -count=1 -v ./...` без endpoint | exit 0 вне sandbox; offline-проверки PASS, live B08 SKIP. В sandbox штатный httptest получил `socket: operation not permitted`; это сохранено отдельно и не названо дефектом кода. |
| `gofmt -l .`, bash -n каждого minikube.sh/scripts/*.sh | exit 0, gofmt пуст. |
| Четыре shell-теста: minikube context isolation, check-pipeline context isolation, bare stand, kind stand | exit 0. |
| Reviewed live `down` | exit 0; proxy завершён, свой кластер `aprime-b08k-84ae36b6b44f` удалён. |

Три мутанта запускались в изолированных копиях Go-пакета с теми же исходными Go-хэшами,
на отдельно поднятом kind того же образа. Их lifecycle-скрипт содержал предложенный
inventory fix; это отмечено в `source-mutants.sha256` и `manifest-mutants.txt`.
Go-файлы reviewed slice не подменялись. Каждый мутант упал на проверяемом поведении,
не на компиляции. Пять выбранных live-проб на этом стенде перед мутантами также PASS.

## Что результат устанавливает и где его граница

PSA проверен на Pod Create самого ReplicaSet controller: небезопасный Deployment
принят с Warning, Pod отсутствует, ReplicaSet имеет `FailedCreate … violates PodSecurity`;
restricted control получил Pod. Это admission/создание, не запуск образов
`example.invalid` или готовность приложения.
[Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
описан именно на этой границе workload template/Pod.

HPA проверен через ветку minReplicas, без metrics-server. Масштабирование по метрикам
не проверялось. В [коде HPA v1.37.0](https://github.com/kubernetes/kubernetes/blob/v1.37.0/pkg/controller/podautoscaler/horizontal.go)
ветка currentReplicas ниже minReplicas предшествует вычислению метрик; это объясняет
наблюдение, а не подменяет live evidence. Авторство каждой записи не доказано audit.

GC доказан для ConfigMap fixture owner, Deployment и ReplicaSet. SecureWorkload CRD,
Argo prune, retain/finalizer, SQL hold/release/dispatch, expiry/revoke, B09, I31/DSSE,
webhooks, другие версии и production adapter остаются не проверенными.
200 раундов — выборка interleavings, не доказательство всех возможных гонок.
Опциональный `TestGroovyRuntimePreservesShellCommand` также SKIP из-за отсутствия
Groovy; Go-прогон не доказывает этот runtime-контроль.
`settled` даёт два одинаковых RV; последующая controller-запись по-прежнему может
сделать no-write сравнение непригодным. `applyFresh` перестраивает fixture-запрос
только после окончательного plain 409; timeout/неопределённость не повторяет и
не реализует same-Effect retry A′.

Все собственные стенды этого прогона остановлены; их state dirs удалены после
сохранения evidence. Порт 18002 свободен. Ранее существовавший
`aprime-b08k-437beb2a6d68` оставлен: он не принадлежит этому прогону.
Ключи, kubeconfig и .env в evidence не копировались. Коммит и push не выполнялись.

Следующий владелец — Claude: применить/проверить KST-01, затем обновить §3 по KST-02.
Codex должен перепроверить новые точные хэши и отказ inventory перед приёмкой скрипта.

# A′ — модуль верификации развёртываний для Argo CD

A′ проверяет результат развёртывания в Kubernetes с помощью независимого
ObservationWitness. Протокол связывает авторизацию выпуска, точный целевой
объект и подписанное свидетельство с одной попыткой. Потеря ответа
kube-apiserver фиксируется как неопределённый исход и требует сверки перед
решением о повторе.

Проект — магистерская работа ДГТУ по верификации результатов развёртывания
приложений в Kubernetes на основе независимого свидетеля состояний.

Для подготовки двух экземпляров SecureWorkload Retain запустите локальную проверку образа, профилей и манифестов в Docker.

```sh
python3 -I -B conformance/retainpackage/run-docker.py
```

[Пакет двух реплик и входы целевого стенда](k8s/argocd/retain-pair/README.md) · [Проверенные исходники и четыре прогона Retain](handoff/retain-2026-11-27/README.md)

## Текущая реализация

| Компонент | Точка входа и граница |
|---|---|
| Release authorization и Guard | `aprime-release-check` проверяет release envelope. Admission и Guard реализованы через отдельные scoped вызовы в [releaseadmission](conformance/releaseadmission/README.md) |
| Executor v2 | `aprime-executor-v2`, однократный допуск перед изменением Kubernetes |
| Защита восстановления | `aprime-dispatch-proxy` и независимый журнал разрешений для защищённого Create. [Развёртывание и восстановление](sql/dispatchfence/README.md) |
| ObservationWitness | `aprime-pod-witness`, независимое чтение и подписанное наблюдение Running Pod |
| Outcome | `aprime-pod-outcome-freeze` и `aprime-pod-outcome-sign`, фиксация точных байтов и подпись через KMS |
| Consumer | `aprime-pod-outcome-verify` для офлайн-проверки и `aprime-pod-outcome-current` с независимым floor |
| Trust state | `aprime-pod-trust-state-job`, `aprime-trust-state-serve`, `aprime-pod-trust-state-delivery-relay` и `aprime-pod-trust-state-delivery-job run-next`. [Автоматическая доставка v2](handoff/APRIME-V2-DELIVERY-DISPATCH.md) и [расписание в Docker Compose](scripts/docker-delivery/README.md) |

Миграции OperationStore доходят до `031`. Сценарии release admission,
Executor v2, независимого Witness, KMS и consumer проверялись на одноразовых
стендах. Точный охват указан в отчётах. Интеграция с Argo CD через CRD,
проверка HA и эксперимент Recovery Advisor остаются проектными этапами.
[Миграции](sql/operationstore/README.md) · [Сводное состояние](handoff/PROJECT-STATUS-2026-11-11.md)

## Сборка и проверки

Соберите исполняемые команды с версией Go из [go.mod](go.mod).

```sh
mkdir -p tmp/bin
go build -buildvcs=false -mod=readonly -o tmp/bin/ ./cmd/...
tmp/bin/aprime-verify --help
```

`aprime-verify` проверяет Ed25519-подпись DSSE и ожидаемый digest payload.
Для проверки полного результата развёртывания используйте соответствующий
v2 consumer с собственными публичными корнями и ожидаемыми параметрами.
[Режимы consumer](conformance/podoutcomeverify/README.md)

Gate проверяет сборку, форматирование, Go-тесты с детектором гонок,
политику проверки evidence и исторический протокол на закреплённой ревизии
`45512a8`. Укажите новый каталог отчёта. Для живых PostgreSQL-проверок
существует отдельный параметр `--live-postgres` и используются одноразовые
Docker-стенды.

```sh
python3 -I -B scripts/check-aprime.py --output tmp/aprime-current-new
```

Отдельный runner публикации v2 запускает собственный PostgreSQL, kind,
KMS и consumer с независимым floor. Для него нужны подготовленные кешированные
образы и инструменты. [Запуск и ожидаемые результаты](conformance/truststatejob/README.md)

## Структура и документация

| Путь | Содержимое |
|---|---|
| `cmd/` | Исполняемые команды A′ с явно выбранным профилем |
| `internal/aprime/` | Домен, прикладные сценарии, адаптеры и сборка зависимостей |
| `internal/adapters/postgresql/` | Адаптеры узких контрактов OperationStore |
| `internal/architecture/` | Проверки границ пакетов и импортов |
| `sql/` | OperationStore, dispatch gate, независимый floor и policy head |
| `conformance/` | Тесты контрактов и изолированные прогоны |
| `k8s/jenkins/`, `k8s/ci/` | Изолированная сборка и отдельный observer с ограниченными полномочиями |
| `formal/` | Модели и спецификации |
| `handoff/` | ADR, отчёты и сохранённые журналы проверок |

[Границы пакетов](handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md) ·
[Модель угроз](handoff/THREAT-MODEL-2026-10-22.md) ·
[GitOps и Argo CD](handoff/ADR-2026-09-29-GITOPS-SCALE.md) ·
[Контракт аттестации](handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md)

История исходного `main` и ревизии перенесённых пакетов evidence доступны
в Git. Инструкции старых отчётов относятся к зафиксированным в них ревизиям.

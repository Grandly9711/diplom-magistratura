# NeGNU SHUE — верификация развёртываний Kubernetes

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

**Обзор** · [Сущности](docs/wiki/entities.ru.md) · [Диаграммы и алгоритмы](docs/wiki/workflows.ru.md) · [Справочник модулей](docs/wiki/modules.ru.md) · [Криптография и допуск образов](docs/wiki/cryptography.ru.md)

<a id="intro"></a>

## Что проверяет «NeGNU SHUE»

**SHUE** — Service Hosting and Unified Execution («Размещение и унифицированное исполнение сервисов»).

**Основной профиль — Kubernetes и Argo CD.** Argo CD применяет Deployment и запрос `DeploymentVerification` из Git. NeGNU SHUE независимо проверяет подписанное разрешение выпуска, состояние реплик и фактический образ целевого контейнера в каждом Pod. Запись ограничена статусом запроса.

[Руководство по запуску](cmd/negnu/OPERATIONS.md) · [Манифесты Argo CD](k8s/argocd/negnu) · [Проверка отчёта](internal/aprime/application/argoverify/report.go)

**Аудит PostgreSQL.** Журнал поддерживает четыре уровня критичности и расследование по логину и инциденту. [Панель](scripts/negnu-panel/README.md) разделяет права администратора, оператора и аудитора. Подписанные контрольные точки хранятся отдельно от базы. [Настройка и границы защиты](sql/argoverify-audit/README.md).

**Ведётся разработка** профилей Podman, FreeBSD Jails с BastilleBSD и проверки доступности сервисов в P2P-сетях.

**Самостоятельный режим.** Сценарии с `SecureWorkload`, Guard и Executor используют собственный механизм исполнения. У одного Deployment должен быть один владелец.

В предыдущих выпусках проект назывался A′. Команды `aprime-*`, идентификаторы подписанных форматов и имена клиентов в архивных отчётах сохраняют исходное написание.

**Содержание**

[Что проверяет «NeGNU SHUE»](#intro) · [Краткий словарь](#terms) · [Пример одного выпуска](#walkthrough) · [Карта модулей и владельцев данных](#modules) · [Первые команды](#quickstart) · [Сборка и проверки](#build) · [Как читать результаты опытов](#evidence) · [См. также](#resources)

| Вопрос читателя | Где искать ответ |
|---|---|
| Почему одного ответа Kubernetes мало? | [От допуска до результата](docs/wiki/workflows.ru.md#admission) |
| Где границы кластера, БД и подписантов? | [Карта модулей](#modules) и [схема компонентов](docs/wiki/workflows.ru.md#layers) |
| Что означает идентификатор из журнала? | [Справочник сущностей и полей](docs/wiki/entities.ru.md#identifiers) |
| Можно ли доверять сохранённому отчёту сегодня? | [Два режима проверки](docs/wiki/workflows.ru.md#trust) |
| Как повторить проверку и прочитать результат? | [Первые команды](#quickstart) и [опыты](#evidence) |
| Чем отличаются защищённый канал, подпись издателя и подпись отчёта? | [Проверки TLS, OCI и двух подписей](docs/wiki/cryptography.ru.md) |
| Как найти модуль, если я не знаю имени функции? | [Указатель по задачам со ссылками на код](docs/wiki/modules.ru.md) |

<a id="terms"></a>

## Краткий словарь

| Понятие | Как читать его в программе «NeGNU SHUE» |
|---|---|
| CI, GitOps, CR | CI собирает и проверяет приложение. Argo CD синхронизирует манифесты из Git. Ресурс `DeploymentVerification` запрашивает проверку, а его подресурс `/status` содержит результат. [Публикация](docs/wiki/workflows.ru.md#publication) |
| Deployment, ReplicaSet, Pod | Deployment описывает шаблон приложения. ReplicaSet поддерживает нужное количество Pod по шаблону. Pod содержит контейнер. Свидетель проверяет идентичность и связи всех трёх. [Наблюдение](docs/wiki/entities.ru.md#witness) |
| DSSE, KMS | DSSE — формат конверта, в котором подпись защищает тип и точные байты содержимого. KMS — служба управления ключами, к которой обращается уполномоченный подписант. [Подпись результата](docs/wiki/entities.ru.md#envelope) |
| mTLS, SPKI | При взаимном TLS сервер и клиент предъявляют удостоверения. SPKI — структура открытого ключа сертификата. Закреплённый хеш SPKI позволяет клиенту сверить ключ сервера. [Профиль чтения](docs/wiki/entities.ru.md#feed) |

<a id="walkthrough"></a>

## Пример одного выпуска

```mermaid
flowchart LR
  Git --> Argo[Argo CD]
  Argo --> D[Deployment]
  Argo --> Q[DeploymentVerification]
  D --> RS[ReplicaSet] --> P[Pods]
  Q --> W[NeGNU SHUE]
  D --> W
  RS --> W
  P --> W
  W --> S[DeploymentVerification.status]
  S --> Argo
  S --> V[negnu verify]
```

При успешной проверке наблюдатель публикует подписанный снимок на срок до 90 секунд. Для решения в CI проверяйте конверт командой `negnu verify` с независимо полученными UID и поколением запроса. В интерфейсе Argo CD `Synced` показывает синхронизацию, а `Healthy` отображает результат последней оценки.

**Отдельный сценарий с собственным исполнителем**

1. **До изменения.** Приёмка получает подписанный запрос и независимо заданную цель. Логическая операция отвечает на вопрос «какой запрос обслуживаем». План фиксирует конкретную работу, а попытка получает свой ID. Разрешение Guard относится к этому плану и попытке. [Запрос и план](docs/wiki/entities.ru.md#intent) · [Service.Allow](internal/aprime/application/releaseadmission/service.go#L197)
2. **Во время записи.** Исполнитель фиксирует возможность отправки до изменяющего вызова. Если ответ пропал, оператор может найти попытку и проверить, что наблюдалось после неё. Сам тайм-аут оставляет исход неопределённым. [Переходы попытки](docs/wiki/workflows.ru.md#states) · [executor.Service.Execute](internal/aprime/application/executor/service.go#L283)
3. **После наблюдения.** Свидетель отдельной учётной записью читает цепочку ресурсов и подписывает наблюдение. Проверенные данные выбранной попытки проходят финализацию. Затем отдельный подписант подписывает зафиксированные байты результата. [Цепочка свидетельства](docs/wiki/workflows.ru.md#proof) · [podobservation.Service.Collect](internal/aprime/application/podobservation/service.go#L270) · [outcomesign.PodService.Sign](internal/aprime/application/outcomesign/pod.go#L73)
4. **У читателя.** Сопоставьте `ImageID`, `EvidenceReceivedAt` и `AsOf`. Первое значение сообщает, какой образ указала среда исполнения, второе — когда приняли свидетельство, третье — на какой момент дана оценка. Исторический результат допускает `CISuccess=true` при `CurrentTrust=false`. Для действия, которому требуется текущее доверие, применяют текущую проверку и её квитанцию. [Поля результата](docs/wiki/entities.ru.md#verdict) · [podoutcomeverify.Result](internal/aprime/application/podoutcomeverify/types.go#L118)

<a id="текущая-реализация"></a>
<a id="modules"></a>

## Карта модулей и владельцев данных

В основном профиле [наблюдатель](cmd/negnu/observe.go) читает Kubernetes, [проверяющий](cmd/negnu/main.go) работает автономно. Ниже показан самостоятельный режим с журналом операций.

```mermaid
flowchart TD
  Req["Подписанный запрос"] --> Gate["Допуск к плану"]
  Gate --> Api["Попытка изменения Kubernetes"]
  Api --> Wit["Независимое чтение ресурсов"]
  Wit --> Doc["Подписанный результат"]
  Doc --> Past["Проверка на заданное время"]
  Doc --> Now["Текущая проверка с контрольной точкой"]
```

Стрелки показывают путь одного успешного результата. При неопределённой отправке дальнейшие шаги зависят от доступного свидетельства. [Ветви отказа и восстановления](docs/wiki/workflows.ru.md#states)

| Задача | Кто принимает решение и что передаёт дальше |
|---|---|
| Модель предметной области | Цель, план, эффект и автомат попытки проверяют допустимость значений и переходов в памяти. [Цель](internal/aprime/target) · [План](internal/aprime/plan) · [Эффект](internal/aprime/effect) · [Попытка](internal/aprime/attempt) |
| CI и выпуск | Jenkins выполняет сборку с выделенными ролями. Допуск сверяет подпись выпуска и ожидаемый контекст. Квалификация платформы связывает окружение с подписанными ограничениями. [Jenkins](k8s/jenkins) · [Роль наблюдателя CI](k8s/ci/observer.yaml) · [releaseauth.Service.Verify](internal/aprime/application/releaseauth/service.go#L193) · [platformqualification.Service.Verify](internal/aprime/application/platformqualification/service.go#L226) |
| Исполнение и журнал | Guard проверяет допуск. Executor сверяет команду и полномочия, адаптер выполняет запрос. OperationStore хранит принятые решения и версии. Независимые службы ограничивают повтор отправки после восстановления. [Исполнитель](cmd/aprime-executor-v2) · [Прокси](cmd/aprime-dispatch-proxy) · [Миграции](sql/operationstore/README.md) · [Защита отправки](sql/dispatchfence/README.md) |
| Наблюдение и доказательство | Ветвь v1 описывает наблюдаемое отсутствие. Ветвь Pod v2 проверяет наличие требуемого Pod, выбирает свидетельство и завершает попытку по правилам этого вердикта. [Отсутствие](internal/aprime/application/absencefinalization) · [Pod](internal/aprime/application/podobservation) · [Выбор](internal/aprime/application/podselection) · [Финализация](internal/aprime/application/podfinalization) |
| Подпись и чтение | Подготовка фиксирует содержимое, адаптер KMS обращается к ключу, потребитель проверяет DSSE, ожидания и свидетельство. [KMS](internal/aprime/adapters/outcomekms) · [Исторический CLI](cmd/aprime-pod-outcome-verify) · [Текущий CLI](cmd/aprime-pod-outcome-current) |
| Доставка и восстановление | Публикатор открывает подписанное состояние для чтения. Ретранслятор ставит ссылку на ревизию в очередь. Работник доставляет данные потребителю, который ведёт независимую границу принятых состояний. [Расписание](cmd/aprime-v2-delivery-schedule) · [Доставка](docs/wiki/workflows.ru.md#delivery) · [Восстановление](cmd/aprime-floor-recovery) |
| GitOps и интерфейсы | Издатель проецирует результат в `SecureWorkload/status`. Retain ведёт жизненный цикл своего финализатора. Argo CD отображает здоровье ресурса, а терминальный журнал читает сохранённые результаты. [Издатель](cmd/aprime-secureworkload-status) · [Retain](cmd/aprime-secureworkload-retain) · [Argo CD](k8s/argocd/secureworkload-health.lua) · [TUI](aprime-tui-cicada/README.md) |

Точки запуска находятся в `cmd/`. Прикладной сервис описывает нужные ему интерфейсы. Адаптер реализует интерфейс средствами PostgreSQL, Kubernetes, TLS или KMS. При запуске слой `bootstrap` соединяет конкретные реализации и передаёт им профили, учётные данные и часы. [Команды](cmd) · [Сервисы](internal/aprime/application) · [Адаптеры](internal/aprime/adapters) · [Сборка зависимостей](internal/aprime/bootstrap) · [Проверка границ импорта](internal/architecture)

<a id="терминальный-журнал-a"></a>
<a id="quickstart"></a>

## Первые команды

```sh
mkdir -p tmp/bin
go -C cmd/negnu build -buildvcs=false -mod=readonly -o ../../tmp/bin/negnu .
tmp/bin/negnu --help
```

Из корня проекта прочитайте журнал одного опыта обычным текстом. Нужен Python 3.12 или новее. Сравните названия клиентов и счётчики запросов у сервера. В сохранённом журнале у `enrolled` один GET и 132 байта HTTP, у `other_key` — ноль GET и ноль байтов. Без параметров открывается интерактивное демо. [Формат ввода и клавиши](aprime-tui-cicada/README.md)

```sh
python3 -I -B scripts/negnu.py --plain --input aprime-tui-cicada/transport.jsonl
python3 -I -B conformance/podoutcomeverify/check-cluster-reports.py
```

Для второй команды нужны Go, OpenSSL и Git с историей проекта. Она собирает проверяющий и сверяет сохранённые отчёты двух учебных кластеров. Для исторической проверки собственных данных передайте `aprime-pod-outcome-verify` конфигурацию доверия, файл независимых ожиданий и DSSE-конверт в этом порядке. В оболочке Bash `set -o pipefail` сохраняет код ошибки проверяющего при передаче его stdout в TUI. [Формат входов и коды выхода](conformance/podoutcomeverify/README.md)

<a id="сборка-и-проверки"></a>
<a id="build"></a>

## Сборка и проверки

В среде сборки Linux используйте версию Go из манифеста. Первая сборка охватывает команды корневого модуля. Издатель статуса и Retain собираются каждый из собственного модуля. [Корневой модуль](go.mod) · [Модуль издателя](cmd/aprime-secureworkload-status/go.mod) · [Модуль Retain](cmd/aprime-secureworkload-retain/go.mod)

```sh
mkdir -p tmp/bin
go build -buildvcs=false -mod=readonly -o tmp/bin/ ./cmd/...
go -C cmd/aprime-secureworkload-status build -buildvcs=false -mod=readonly -o ../../tmp/bin/aprime-secureworkload-status .
go -C cmd/aprime-secureworkload-retain build -buildvcs=false -mod=readonly -o ../../tmp/bin/aprime-secureworkload-retain .
```

Для проверки исходников укажите новый каталог отчёта. Параметр `--live-postgres` добавляет пять одноразовых проверок PostgreSQL. Проверка `--demo` ниже работает с локальными документами Tor. [Условия полной проверки](docs/testing.md) · [Локальные проверки безопасности](docs/security-local.md)

```sh
python3 -I -B scripts/check-wiki.py
python3 -I -B scripts/check-aprime.py --output tmp/aprime-security-01
python3 -I -B scripts/security/tor_consensus_diff.py --demo
```

<a id="локальные-проверки-безопасности"></a>
<a id="evidence"></a>

## Как читать результаты опытов

| Источник | Какой вывод он поддерживает |
|---|---|
| [Журнал отзыва](docs/trust-revocation.md) | В зафиксированном опыте с окном 20 с проверка текущего доверия отказала через 15 с после публикации. Отдельный контрольный GET получил отзыв через 18 с. Разные события отвечают на вопросы «когда перестали доверять» и «когда прочитали отзыв». |
| [Retain и две реплики](k8s/argocd/retain-pair/README.md) | Сверяют первое закрытие плана и сохранность чужого финализатора. Доступность приложения измеряется отдельными запросами к приложению. Целевой кластер требует собственной регистрации UID, плана и удостоверений. |
| [Tor, mTLS и сканеры](docs/security-local.md) | Профиль читает один закреплённый HTTPS-сервис. Клиент считает попытки подключения, прокси — TCP и SOCKS CONNECT, сервер — HTTP-запросы. Совпадение сохранённых консенсусов характеризует содержимое. Для оценки изоляции P2P нужны наблюдения независимых прикладных соединений. |
| [Модель отправки](formal/dispatchgate/README.md) · [Программа исследований](docs/AS-IS-TARGET-MATRIX-2026-09-29.md) | TLA+ проверяет инварианты в заданных конечных конфигурациях. Recovery Advisor относится к исследовательским целям. Свойства доступности и восстановления конкретного развёртывания требуют измерений на нём. |

<a id="структура-и-документация"></a>
<a id="resources"></a>

## См. также

- [Справочник сущностей](docs/wiki/entities.ru.md) · [UML и алгоритмы](docs/wiki/workflows.ru.md) · [Справочник команд стенда](RUNBOOK.ru.md)
- [Решение о структуре пакетов](docs/wiki/records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.ru.md) · [Модель угроз](docs/wiki/records/handoff/THREAT-MODEL-2026-10-22.ru.md) · [Каталог исторических материалов](handoff/ARCHIVE.md)
- [Опыты для публикации](docs/experiments-for-publication.md) · [Локальный мониторинг и отчёты](docs/security-monitoring.md) · [Подготовка двух реплик](conformance/retainpackage)

[Архитектурные решения и история испытаний](docs/wiki/records.ru.md)

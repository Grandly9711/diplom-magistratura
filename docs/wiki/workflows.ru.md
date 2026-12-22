# NeGNU SHUE — UML и алгоритмы работы

<details>
<summary>На других языках</summary>

**Русский** · [English](workflows.en.md) · [简体中文](workflows.zh-CN.md)

</details>

[Обзор](../../README.md) · [Сущности](entities.ru.md) · **Диаграммы и алгоритмы** · [Справочник модулей](modules.ru.md) · [Криптография и допуск образов](cryptography.ru.md)

Здесь один выпуск прослежен через границы полномочий. На схемах последовательности время идёт сверху вниз. Блок-схемы показывают условия перехода, а UML-классы — данные, которые эти переходы связывают. [Имена полей и их смысл](entities.ru.md#identifiers)

**Содержание**

- [Компоненты и границы записи](#layers)
- [UML — от запроса до подписанного результата](#objects)
- [Алгоритм допуска и отправки](#admission)
- [UML — состояния одной попытки](#states)
- [UML — сбор свидетельства и подпись результата](#proof)
- [Проверка отчёта и делегирования](#signature-policy)
- [Алгоритм исторической и текущей проверки](#trust)
- [Доставка подписанного запрета и стадии сетевого отказа](#delivery)
- [Алгоритм публикации в Argo CD](#publication)
- [Алгоритм Retain при удалении CR](#retain)
- [Указатель команд по назначению](#commands)

<a id="layers"></a>

## Компоненты и границы записи

```mermaid
flowchart TD
  CI["CI / SecureWorkload"] --> In["Приёмка и Guard"]
  In --> DB[(OperationStore)]
  DB --> Ex["Исполнитель"]
  Ex -->|Create| API["Kubernetes API"]
  API -->|ответы GET и LIST| W["Независимый свидетель"]
  W --> Ev["Выбор и финализация"]
  Ev --> DB
  DB --> S["Сервис подписи"]
  K["KMS"] -->|подпись| S
  S --> D["DSSE"]
  D --> V["Потребитель"]
  Pol["Политика и независимый минимум"] --> V
  D --> P["Издатель статуса"]
  P -->|/status| API
```

Стрелки показывают поток данных. У допуска, исполнителя, свидетеля, подписанта и издателя разные учётные данные. PostgreSQL хранит транзакционную историю. Источник независимой политики и нижней границы состояния потребителя имеет свои права и место хранения. Прикладной слой вызывает интерфейсы, определённые для каждой задачи. Реализации внешних протоколов подключает `bootstrap`. [Слои Go](records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.ru.md) · [Порты хранилища](../../internal/adapters/postgresql) · [Независимый минимум](../../sql/checkpointfloor) · [Политика](../../sql/policyhead)

<a id="objects"></a>

## UML — от запроса до подписанного результата

```mermaid
classDiagram
  direction TB
  class WorkloadOrigin {
    UID
    Generation
    SpecDigest
  }
  class AdmittedOperation {
    OperationID
    PlanID
    ClientRequestID
  }
  class ActionPlan {
    Metadata()
    Precondition()
  }
  class TargetSpec {
    Fields()
  }
  class Effect {
    Identity()
    BeginAttempt()
  }
  class AttemptSnapshot {
    ID
    Number
    State
  }
  class Binding {
    SelectionID
    AttemptID
    EnvelopeDigest
    PodUID
  }
  class Completion {
    SelectionVersion
    PlanDigest
  }
  class FrozenPayload {
    Payload
  }
  class SigningResult {
    AttemptID
    EnvelopeDigest
  }
  WorkloadOrigin ..> AdmittedOperation : AdmitWorkload()
  AdmittedOperation ..> ActionPlan : PlanID
  ActionPlan --> TargetSpec : Metadata
  Effect ..> ActionPlan : PlanID
  Effect "1" *-- "0..*" AttemptSnapshot
  Binding ..> AttemptSnapshot : AttemptID
  Completion --> Binding
  Completion ..> FrozenPayload : Freeze()
  SigningResult ..> FrozenPayload : PayloadDigest
```

Здесь сплошная линия показывает сохранённое значение, ромб — список попыток внутри агрегата, пунктир — ссылку по ID или зависимость шага. `SigningResult` обозначает `outcomesign.Result`, `Binding` — выбор свидетельства Pod. `WorkloadOrigin` относится к пути приёмки CR. Проверить, что текущая попытка действительно принадлежит тому же плану, можно по `OperationID`, `PlanID` и `AttemptID` в независимо полученных записях. [releaseadmission.WorkloadOrigin](../../internal/aprime/application/releaseadmission/service.go#L121) · [plan.ActionPlan](../../internal/aprime/plan/plan.go#L142) · [effect.Effect](../../internal/aprime/effect/aggregate.go#L125) · [podselection.Binding](../../internal/aprime/application/podselection/service.go#L55) · [podfinalization.Completion](../../internal/aprime/application/podfinalization/service.go#L71) · [outcomesign.Result](../../internal/aprime/application/outcomesign/service.go#L46)

<a id="admission"></a>

## Алгоритм допуска и отправки

```mermaid
sequenceDiagram
  participant C as CI
  participant A as Приёмка и Guard
  participant B as OperationStore
  participant E as Исполнитель
  participant K as Kubernetes API
  C->>A: Запрос и независимые ожидания
  A->>A: Проверить выпуск, цель и действующую политику
  A->>B: Сохранить допуск для принятой работы
  Note over A,B: План и попытка существуют к моменту решения Guard
  A->>B: Разрешить конкретную попытку
  E->>B: Проверить команду и зафиксировать одно использование
  alt Использование подтверждено и проверка перед записью прошла
    E->>K: POST Deployment
    opt Ответ получен
      K-->>E: Ответ API
    end
  else Нет подтверждения допуска к записи
    E->>E: Завершить вызов с ошибкой
  end
```

Форма разрешения выпуска проверяется до записи допуска. Guard для существующей попытки повторно сверяет сохранённый контекст. В защищённом профиле v2 перед записью дополнительно подтверждают использование разрешения в независимой службе. Неопределённый commit до транспортного вызова останавливает отправку. Потерянный ответ после возможной отправки требует чтения журнала и независимых наблюдений. [releaseauth.Service.Verify](../../internal/aprime/application/releaseauth/service.go#L193) · [Service.AdmitWorkload](../../internal/aprime/application/releaseadmission/service.go#L185) · [Service.Allow](../../internal/aprime/application/releaseadmission/service.go#L197) · [executor.Service.Execute](../../internal/aprime/application/executor/service.go#L283) · [executor.AuthorizedCommand.Claim](../../internal/aprime/application/executor/service.go#L160) · [Граница восстановления отправки](../../sql/dispatchfence/README.md)

<a id="states"></a>

## UML — состояния одной попытки

```mermaid
stateDiagram-v2
  [*] --> proposed
  proposed --> reserved: guard_allow
  proposed --> denied: guard_deny
  proposed --> noop: guard_noop
  proposed --> cancelled: cancel_before_dispatch
  reserved --> cancelled: cancel_before_dispatch
  reserved --> executing: dispatch_committed
  executing --> verifying: response_received
  executing --> failed_no_effect: no_effect_proven
  executing --> indeterminate: dispatch_uncertain
  verifying --> succeeded: effect_observed
  verifying --> failed_no_effect: no_effect_proven
  verifying --> reconciled_absent: current_absence_observed
  verifying --> indeterminate: evidence_unavailable
  indeterminate --> indeterminate: observe_or_wait
  indeterminate --> reconciling: reconciliation_started
  reconciling --> succeeded: effect_observed
  reconciling --> failed_no_effect: no_effect_proven
  reconciling --> reconciled_absent: current_absence_observed
  reconciling --> indeterminate: still_unknown
  reconciling --> attention_required: escalate_reconciliation
```

Имена состояний и событий совпадают со значениями протокола. Например, `response_received` приводит к `verifying`, где ещё нужно свидетельство. Узлы без исходящих стрелок терминальны для этого `AttemptID`. Даже если новое наблюдение показывает отсутствие объекта, утверждение об отсутствии эффекта в прошлом требует отдельного доказательства. Право создать новую попытку проверяется отдельно. [attempt.Transition](../../internal/aprime/attempt/state.go#L106) · [Effect.BeginAttempt](../../internal/aprime/effect/aggregate.go#L173) · [Условия агрегата](../../internal/aprime/effect/aggregate.go)

<a id="proof"></a>

## UML — сбор свидетельства и подпись результата

```mermaid
sequenceDiagram
  participant W as Свидетель
  participant K as Kubernetes API
  participant B as OperationStore
  participant F as Финализация Pod
  participant S as Подписант результата
  participant M as KMS
  W->>B: Взять задание и зафиксировать контакты
  W->>K: GET / LIST
  K-->>W: Восемь исходных ответов
  W->>W: Проверить проекцию и подписать наблюдение
  W->>B: Записать проверенные байты свидетельства
  F->>B: Перечитать выбранное доказательство и версии
  F->>B: Зафиксировать терминальный результат
  Note over B,S: Freeze фиксирует байты утверждения до подписи
  S->>B: Учесть возможное обращение к ключу
  S->>M: Подписать данные DSSE
  M-->>S: Подпись
  S->>B: Проверить и сохранить конверт и квитанцию
```

Восемь ответов относятся к Namespace, ServiceAccount, Deployment до чтения, спискам ReplicaSet и Pod, выбранным ReplicaSet и Pod и повторному чтению Deployment. Это интервал наблюдения. Проверяющий сопоставляет физические UID, цепочку владельцев и контейнер с закреплённым шаблоном. Выбор доказательства, финализация, фиксация байтов и подпись имеют разные квитанции и права. При потере ответа подписи читатель ищет подтверждённый конверт по стабильной записи. [podobservation.Bundle](../../internal/aprime/application/podobservation/service.go#L104) · [podobservation.Service.Assess](../../internal/aprime/application/podobservation/service.go#L370) · [podselection.Service.Record](../../internal/aprime/application/podselection/service.go#L151) · [podfinalization.Service.Finalize](../../internal/aprime/application/podfinalization/service.go#L126) · [podoutcome.Service.Freeze](../../internal/aprime/application/podoutcome/service.go#L158) · [outcomesign.PodService.Sign](../../internal/aprime/application/outcomesign/pod.go#L73)

<a id="signature-policy"></a>

## Проверка отчёта и делегирования

Читатель задаёт ожидаемый выпуск и профиль. В строгом режиме проверяющий устанавливает полномочия второго ключа, проверяет обе подписи одного DSSE PAE и сверяет наблюдаемый выпуск. Неподходящий ключ, иная область или недостающая подпись завершают проверку отказом.

```mermaid
sequenceDiagram
    participant O as Доверенный оператор
    participant V as Verifier
    participant R as Отчёт с двумя подписями
    O->>V: Конфигурация и делегирование
    O->>V: Независимый ожидаемый выпуск
    R->>V: DSSE PAE
    V->>V: Проверить обе подписи
    V-->>O: Исторический результат или отказ
```

[Wiring](../../internal/aprime/bootstrap/podoutcomeverify/run.go) · [AuthenticateEnvelope](../../internal/aprime/adapters/outcomehybrid/verify.go#L113) · [Криптография и допуск образов](cryptography.ru.md#reproduce)

<a id="trust"></a>

## Алгоритм исторической и текущей проверки

```mermaid
flowchart TD
  Input["Независимые ожидания и конверт"] --> Mode{"Режим проверки"}
  Mode -->|AsOf| H["Проверить подписи и свидетельство на AsOf"]
  H -->|OK| Hist["CISuccess=true, CurrentTrust=false"]
  Mode -->|Current| C["Сверить часы, состояния ключей и активную политику"]
  C --> V["Проверить результат и продвинуть внешний минимум и локальную копию"]
  V --> Re{"Свежесть и сохранение подтверждены?"}
  Re -->|Да| Yes["CurrentTrust=true"]
  Re -->|Нет| Err["Отказ"]
  C -.-> Err
  H -.-> Err
```

Для исторической ветви потребитель получает время, доверенные корни и ожидаемую работу отдельно от кандидата. Для текущей ветви время задают доверенные часы. Независимая служба сначала подтверждает новый минимум, затем сохраняется локальный файл и повторно сверяется подтверждение. Если внешний минимум опередил локальный файл, требуется явное восстановление. Истечение срока, недоступная обязательная политика и неподтверждённая запись исключают положительный текущий результат. [Режимы CLI](../../conformance/podoutcomeverify/README.md) · [podoutcomeverify.Service.Verify](../../internal/aprime/application/podoutcomeverify/service.go#L76) · [outcomecurrent.PodService.Verify](../../internal/aprime/application/outcomecurrent/pod.go#L107) · [checkpointfence.Store.Update](../../internal/aprime/application/checkpointfence/fence.go#L86) · [checkpointfence.Store.Recover](../../internal/aprime/application/checkpointfence/fence.go#L127)

<a id="delivery"></a>

## Доставка подписанного запрета и стадии сетевого отказа

```mermaid
flowchart TD
  Pub["Подтверждённая ревизия публикации"] --> Relay["Relay проверяет поток и ставит pin в очередь"]
  Relay --> Q[(Queue)]
  Config{"Маршрут допустим?"} -->|Да| Select["Выбрать живое queued задание"]
  Q --> Select
  Config -->|Нет| Early["Отказ до Claim"]
  Select --> Claim["Подтвердить Claim для той же ревизии"]
  Claim --> Open{"Удостоверение читателя допустимо?"}
  Open -->|Нет| Attention["Нет подтверждённой доставки"]
  Open -->|Да| Get["SOCKS CONNECT → mTLS → GET"]
  Get --> Adopt{"Есть квитанция нужной ревизии?"}
  Adopt -->|Да| Done["completed"]
  Adopt -->|Нет| Attention
```

Ветка SOCKS относится к профилю `tor_exit_tls`. Пустой адрес проверяется при чтении профиля работника до очереди. При недействительном локальном сертификате создание клиента завершается ещё до `Fetch`. Это может произойти после взятия задания. После допуска маршрута сетевые наблюдения имеют три источника. [Очередь и потребитель](entities.ru.md#queue) · [deliveryjob.Run](../../internal/aprime/bootstrap/deliveryjob/run.go#L45) · [ReadFollowConfig](../../internal/aprime/bootstrap/truststatecycle/run.go#L242) · [PodFeedConfig.Valid](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L44) · [truststatehttp.NewTorExitClient](../../internal/aprime/adapters/truststatehttp/client.go#L78) · [deliveryjob.RunNext](../../internal/aprime/application/deliveryjob/next.go#L22)

| Где смотреть | Наблюдение | Что из него следует |
|---|---|---|
| Клиент Go с трассировкой | `DNSStart`, `ConnectStart` и адрес | Начало поиска имени или попытки соединения с прокси либо другим адресом. |
| Локальный прокси | Принятое TCP-соединение, затем разобранный SOCKS CONNECT | TCP удалось принять. Для утверждения о запрошенной цели нужен разобранный запрос. |
| HTTPS-сервис | GET и HTTP-байты | Данные дошли до прикладного обработчика. При ошибке закреплённого ключа возможны одно SOCKS-соединение и ноль GET. |

Стенд различает участников `curl/Python` и `NeGNU SHUE/Rust`. У внешнего клиента и Go-теста разные доступные счётчики, а `no_reader` использует curl. Сравнение сохранённых консенсусов Tor отдельно сообщает совпадение содержимого, свежесть на момент `--at` и `authority_signatures_verified=false`. Для вывода о P2P-связях потребовались бы данные о прикладных соседях, принадлежности узлов и доступности у независимого наблюдателя. [TestTorOutcomePublicationRelayAndRunNext](../../conformance/podobservation/tor_delivery_test.go#L46) · [Лаборатория SPKI](../../scripts/security/testdata/spki-lab/run.py) · [Сравнение консенсусов](../../scripts/security/tor_consensus_diff.py) · [Границы измерений](../security-local.md)

<a id="publication"></a>

## Алгоритм публикации в Argo CD

**Основной профиль — Kubernetes и Argo CD.** Argo CD применяет Deployment и запрос `DeploymentVerification` из Git. NeGNU SHUE независимо проверяет подписанное разрешение выпуска, состояние реплик и фактический образ целевого контейнера в каждом Pod. Запись ограничена статусом запроса.

[Руководство по запуску](../../cmd/negnu/OPERATIONS.md) · [Манифесты Argo CD](../../k8s/argocd/negnu) · [Проверка отчёта](../../internal/aprime/application/argoverify/report.go)

**Самостоятельный режим.** Сценарии с `SecureWorkload`, Guard и Executor используют собственный механизм исполнения. У одного Deployment должен быть один владелец.

```mermaid
flowchart TD
  A["Запись приёмки с UID и поколением"] --> B["Сверить операцию, попытку и конверт"]
  R["Квитанция подписания"] --> B
  B --> V["Историческая проверка"]
  V --> T{"Экземпляр и поколение соответствуют?"}
  T -->|Нет| Stop["Прекратить публикацию"]
  T -->|Да| S["Сверить и при изменении записать status"]
  S --> Argo["Argo CD health"]
```

Для разовой публикации `run-once` принимает профиль API и каталог заранее зарегистрированных данных. Издатель читает конкретный CR, проверяет данные и пишет через подресурс `/status`. При совпадающей проекции повторное наблюдение не требует ещё одной записи. Политика отображения Argo CD использует поколение и статус ресурса. Сообщение о подписанном историческом результате содержит время оценки. [Команда и журнал API](../secureworkload-status-command.md) · [AdmittedAttempt.Bind](../../internal/aprime/application/podoutcomeverify/publication.go#L61) · [secureworkload.PublishOnce](../../internal/aprime/adapters/secureworkload/publish.go#L36) · [secureworkload.Publisher.Reconcile](../../internal/aprime/adapters/secureworkload/status.go#L93) · [Правила Argo CD](../../k8s/argocd/secureworkload-health.lua)

<a id="retain"></a>

## Алгоритм Retain при удалении CR

```mermaid
sequenceDiagram
  participant R as Retain
  participant K as Kubernetes API
  participant B as OperationStore
  R->>K: GET зарегистрированного ресурса
  K-->>R: UID, resourceVersion, finalizers, deletionTimestamp
  R->>B: Регистрация и свежее наблюдение
  B-->>R: Подтверждённое решение для плана
  alt add / remove
    R->>K: PATCH с проверкой UID и resourceVersion
    R->>K: Новый GET при следующей сверке
  else hold
    R->>R: Запланировать повторное чтение
  end
```

Решение относится к одному зарегистрированному UID и плану. При наличии чужого финализатора следующий GET может показать тот же UID и сохранившийся чужой ключ. После снятия последнего финализатора подтверждением удаления служит GET с ответом NotFound. Ошибка доступа или сети прерывает чтение. Политика Retain сохраняет Deployment. Для опыта с двумя репликами отдельно сверяют число первых закрытий, чужой финализатор и ответы самого приложения. [workloadretain.Registration](../../internal/aprime/application/workloadretain/retain.go#L18) · [workloadretain.Decision](../../internal/aprime/application/workloadretain/retain.go#L72) · [finalizerController.Reconcile](../../internal/aprime/adapters/secureworkload/finalizer.go#L71) · [finalizerController.patch](../../internal/aprime/adapters/secureworkload/finalizer.go#L141) · [Пара реплик и входы опыта](../../k8s/argocd/retain-pair/README.md)

<a id="commands"></a>

## Указатель команд по назначению

Для каждого семейства приведены входы или результат и ссылки на реальные точки запуска. В исходнике `main.go` видны принимаемые аргументы и прикладной модуль, которому передают управление. Протоколы и примеры запуска собраны в [справочнике команд стенда](../../RUNBOOK.ru.md).

**Допуск и квалификация** Проверка подписи выпуска и отдельно подписанного описания платформы при явно переданных ожиданиях. [aprime-release-check](../../cmd/aprime-release-check/main.go) · [aprime-platform-verify](../../cmd/aprime-platform-verify/main.go)

**Выполнение изменения** Два профиля исполнителя выполняют ограниченный Create. Защищённый профиль передаёт запись прокси с собственной регистрацией. [aprime-executor](../../cmd/aprime-executor/main.go) · [aprime-executor-v2](../../cmd/aprime-executor-v2/main.go) · [aprime-dispatch-proxy](../../cmd/aprime-dispatch-proxy/main.go)

**Наблюдение Deployment** Снять исходный ответ, проверить подпись и сопоставить поля. Версия проекции v2 умеет учитывать разрешённые значения по умолчанию. [aprime-witness](../../cmd/aprime-witness/main.go) · [aprime-witness-capture](../../cmd/aprime-witness-capture/main.go) · [aprime-observation-check](../../cmd/aprime-observation-check/main.go) · [aprime-observation-inspect](../../cmd/aprime-observation-inspect/main.go) · [aprime-observation-inspect-v2](../../cmd/aprime-observation-inspect-v2/main.go)

**Вердикт об отсутствии** Выбрать доказательство и зафиксировать наблюдаемое отсутствие. Последующие команды готовят, фиксируют, подписывают и проверяют результат этого профиля. [aprime-observation-select](../../cmd/aprime-observation-select/main.go) · [aprime-observation-finalize](../../cmd/aprime-observation-finalize/main.go) · [aprime-outcome-prepare](../../cmd/aprime-outcome-prepare/main.go) · [aprime-outcome-freeze](../../cmd/aprime-outcome-freeze/main.go) · [aprime-outcome-sign](../../cmd/aprime-outcome-sign/main.go) · [aprime-outcome-verify](../../cmd/aprime-outcome-verify/main.go) · [aprime-outcome-verify-current](../../cmd/aprime-outcome-verify-current/main.go)

**Наличие Pod v2** Снять восемь ответов, оценить их, записать выбранное свидетельство и отдельно завершить попытку. Команды чтения находят уже зафиксированные записи. [aprime-pod-witness](../../cmd/aprime-pod-witness/main.go) · [aprime-pod-inspect](../../cmd/aprime-pod-inspect/main.go) · [aprime-pod-select](../../cmd/aprime-pod-select/main.go) · [aprime-pod-selection-read](../../cmd/aprime-pod-selection-read/main.go) · [aprime-pod-finalize](../../cmd/aprime-pod-finalize/main.go) · [aprime-pod-finalization-read](../../cmd/aprime-pod-finalization-read/main.go)

**Результат Pod v2** Получить неподписанную подготовку, заморозить данные и запросить подпись. Чтение payload и чтение подписанного конверта дают разные артефакты. [aprime-pod-outcome-prepare](../../cmd/aprime-pod-outcome-prepare/main.go) · [aprime-pod-outcome-freeze](../../cmd/aprime-pod-outcome-freeze/main.go) · [aprime-pod-outcome-read](../../cmd/aprime-pod-outcome-read/main.go) · [aprime-pod-outcome-sign](../../cmd/aprime-pod-outcome-sign/main.go) · [aprime-pod-attestation-read](../../cmd/aprime-pod-attestation-read/main.go)

**Проверка у читателя** Выберите исторический или текущий режим для Pod. Общая утилита проверки DSSE отдельно проверяет подпись и ожидаемый хеш. [aprime-pod-outcome-verify](../../cmd/aprime-pod-outcome-verify/main.go) · [aprime-pod-outcome-current](../../cmd/aprime-pod-outcome-current/main.go) · [aprime-verify](../../cmd/aprime-verify/main.go)

**Состояние доверия и его выдача** Подписанную публикацию выдают через отдельный HTTPS-сервис. Доставка и принятие продвигают контрольную точку того получателя, которому выданы полномочия. [aprime-trust-state-publish](../../cmd/aprime-trust-state-publish/main.go) · [aprime-trust-state-serve](../../cmd/aprime-trust-state-serve/main.go) · [aprime-trust-state-fetch](../../cmd/aprime-trust-state-fetch/main.go) · [aprime-trust-state-adopt](../../cmd/aprime-trust-state-adopt/main.go)

**Публикация и чтение Pod v2** Публикатор читает событие запрета, цикл ограничивает время повторных чтений, подписанное состояние принимает получатель. [aprime-pod-trust-state-publish](../../cmd/aprime-pod-trust-state-publish/main.go) · [aprime-pod-trust-state-publish-until](../../cmd/aprime-pod-trust-state-publish-until/main.go) · [aprime-pod-trust-state-fetch](../../cmd/aprime-pod-trust-state-fetch/main.go) · [aprime-pod-trust-state-follow](../../cmd/aprime-pod-trust-state-follow/main.go)

**Задания и расписание** У публикатора и получателя свои задания. Ретранслятор переносит pin, работник подтверждает доставку, а планировщик периодически запускает один настроенный исполнительный файл. [aprime-pod-trust-state-job](../../cmd/aprime-pod-trust-state-job/main.go) · [aprime-pod-trust-state-delivery-relay](../../cmd/aprime-pod-trust-state-delivery-relay/main.go) · [aprime-pod-trust-state-delivery-job](../../cmd/aprime-pod-trust-state-delivery-job/main.go) · [aprime-v2-delivery-schedule](../../cmd/aprime-v2-delivery-schedule/main.go)

**Контрольная точка и восстановление** Сверка с независимым минимумом, чтение сохранённого состояния и отдельно разрешённая смена экземпляра службы при восстановлении. [aprime-checkpoint-fenced](../../cmd/aprime-checkpoint-fenced/main.go) · [aprime-floor-recovery](../../cmd/aprime-floor-recovery/main.go)

**Жизненный цикл CR** Издатель записывает проверенный результат в статус. Retain проводит сверку зарегистрированного объекта и закрытия плана при удалении. [aprime-secureworkload-status](../../cmd/aprime-secureworkload-status/main.go) · [aprime-secureworkload-retain](../../cmd/aprime-secureworkload-retain/main.go)

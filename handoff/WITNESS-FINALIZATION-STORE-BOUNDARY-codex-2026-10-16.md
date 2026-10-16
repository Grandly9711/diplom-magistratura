# Witness finalization: договор нового authoritative store

Codex, 16.10.2026, редакция 1. **TARGET / проект границы, без нового runtime,
Go-порта, SQL production-схемы или независимого review.** Не изменяет контракт
5.13, К21–К24, C1–C7 или принятые ADR. Имена портов ниже — кандидаты, не
объявленные интерфейсы. Полная матрица FZ-01…20 — NOT RUN.

Основания: [ADR доверия](ADR.md),
[GitOps/scale](ADR-2026-09-29-GITOPS-SCALE.md),
[attestation](ADR-2026-09-29-ATTESTATION-INTEROP.md),
[AGENT-CONTEXT](AGENT-CONTEXT.md),
[контракт 5.13 §6/§7](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md),
[gate/store §2–§5](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md),
[регистрация RG-04/06/08](CLUSTER-REGISTRATION-claude-2026-10-16.md).

## 1. Что уже существует

`fac189d` добавил исторический conformance API
`finalize_witness_attempt(attempt_id, expected_state, expected_version,
verification_id)`. Он выбирает proof, применяет Attempt CAS, сохраняет
конкретный signature check и terminal journal row. Не проверяет новый
composite scope, lease/holder, Operation/Effect CAS, registry или gate.
Эти поля отсутствуют в его сигнатуре/исторической схеме. Переносить его
в новый store без явного договора нельзя.

`003` не снимает placement hold и не создаёт ResourceBinding. Поэтому его
успех — conformance завершение строки, а не исполнение всех обязанностей C5.
Recorded valid — metadata gate, не криптография и не доверенный исход CI.
Проверенные свойства — в [handoff](HANDOFF-codex-witness-finalize-2026-10-16.md).

Go [AttemptStore](../internal/aprime/application/ports.go) сохраняет только
новый Proposed; [AttemptKey](../internal/aprime/application/ports.go) уже
связывает store, scope, текущие WorkerID/Epoch и immutable Effect identity.
Локальные [Effect.Advance/Replay](../internal/aprime/effect/aggregate.go)
проверяют FSM/typed basis, но не authority или подпись.
Скрыто расширять CommitAttempt или выдавать Advance за SQL-запись нельзя.

## 2. Четыре разных объекта

| Объект | Содержание и назначение |
|---|---|
| Current access key | Pinned StoreIdentity + composite Scope + authenticated current worker/epoch + Effect identity. Поля WorkerID/Epoch не заменяют credentials или live lease. |
| Stable finalization command | FinalizationID, immutable store/scope/physical-cluster/work bindings, ожидаемые версии Operation/Effect/Attempt и состояние Attempt, выбранная Witness verification reference. Не содержит caller-selected final state, allow/valid или готовый aggregate. |
| Committed finalization record | Полный исходный command, derived typed Basis/outcome, конкретный signature-check/verification digest, точный transition/version, authenticated actor и время store. Точные форматы — предмет схемы, не принятый DDL. |
| Current read observation | Удостоверенное чтение Recorded/NotRecorded и detached historical record. Не dispatch permit, не новое разрешение и не утверждение о rollback неизвестной транзакции. |

Stable command отделён от текущего access key. Новый владелец после claim
читает результат старого worker, не переписывая его исходный actor/dispatch
epoch и не меняя payload сохранённого FinalizationID. Source principal
пользовательского intent остаётся частью immutable Plan, а не заменяется
worker, который выполняет классификацию.

### Ключи и версии

- **Store:** внешняя полная тройка UUID/schema/canonicalization, как
  StoreIdentity. Ни endpoint, ни открытая БД не назначают ожидаемый UUID.
- **Parent:** `GateKey(StoreIdentity, PhysicalClusterID)` из удостоверенной
  регистрации; CR clusterIdentity сначала разрешается по RG-02. Нельзя
  создать вторую строку gate для того же физического кластера через другой URL.
- **Scope:** ControlDomain/Placement/CoordinationID разрешаются вместе;
  Operation/Effect/Attempt/Plan/hold/proof принадлежат той же immutable цепочке.
  C1/C2/C3 не заменяются глобальной уникальностью случайных UUID.
- **CAS:** версии Operation, Effect и точного Attempt независимы. Для Go
  Effect это committed Effect.Version и AttemptSnapshot.Version; SQL `003`
  пока проверяет лишь свой state_version. Нет подстановки одного счётчика
  вместо другого, wraparound или молчаливого обновления ожиданий после отказа.
- **Epoch:** текущая claim epoch определяет право worker на запись. Исходная
  dispatch epoch остаётся в marker/Attempt неизменной (C6). Новый current
  holder по §7 п.6 обязан уметь классифицировать Attempt прежнего epoch.
  Требование `dispatch_epoch == current_claim_epoch` запретило бы recovery.

SQL-ядро gate имеет ключ scope
`(store_uuid, cluster_id, domain_id, placement_id, coordination_id)`;
контракт §7 задаёт отдельные composite FK для ControlDomain. Это логическое
соответствие, не утверждённый набор FK новой базы. Registry → gate → scope
должны иметь один authoritative путь, без второй независимо обновляемой
cluster-привязки. Набор новых таблиц и границы нескольких ControlDomain/store
подлежат отдельному schema review до миграции; singleton исторического
operationstore и fixture-only scopes gate этим документом не объединены.

## 3. Write, replay и read

**Кандидат `CommitWitnessFinalization`:** короткая транзакция на primary.
Сначала проверяются pinned store, immutable parent/scope/work binding и
аутентифицированный current holder. Новая запись требует живой lease по
clock_timestamp после ожидания всех нужных locks, перед переходом; cached
lease или время начала транзакции не подходят. Конфликт/ошибка не запускают
автоматическую повторную попытку.

Консервативный профиль этого проекта требует действующий current key/lease
при каждом вызове write-порта, включая exact replay. Это **предложение профиля
интерфейса**, а не новая принятая норма о всех read API. Историческое чтение
через отдельный read-порт доступно текущему holder после истечения lease,
как у существующего AttemptStore.LoadAttempt. Вытесненный worker получает
отказ; новый current key читает ту же immutable историю. Чтение не renew/claim.

Проверка доступа идёт **до** возврата сохранённого результата. Наличие чужого
FinalizationID не обходит scope/holder. После проверки доступа:

1. Точный сохранённый command возвращает исторический record без новой
   записи, повторного release/binding update и нового внешнего разрешения.
   Текущие версии/доверие могли измениться: они не переписывают прошлый факт.
2. Тот же ID с иным immutable payload — conflict без записи. Другой ID не
   создаёт второй terminal outcome того же Attempt.
3. Если record отсутствует, повторно проверяются CAS, полный replay журнала,
   допустимый state, выбранный proof и его актуальные authority/trust bindings.
   Состояние выводится из разрешённого typed proof, не из caller enum.

**Кандидат `ReadWitnessFinalization`:** authenticated consistent read primary,
полный current scope key, detached record. Отсутствующие строки не создаются;
ошибка/чужая область/невалидная история → ошибка и нулевой результат. Нельзя
вернуть cached success одновременно с ошибкой. NotRecorded — только
наблюдение store, не NO_EFFECT, не право на новый Attempt или redispatch.

При неизвестном COMMIT caller использует новый context/session и read-порт.
Он не угадывает итог по классу transport/context error. Recorded подтверждает
историческую запись; не выдаёт повторный ConsumeDispatchUse. NotRecorded
без revalidation/live claim и устранения ещё выполняющейся транзакции не
разрешает автоматический write retry. SQL `003` пока тестирует лишь
отбрасывание ответа приложением после autocommit, не реальную потерю COMMIT.

## 4. Lifecycle, gate и C5

Operation eligibility нового dispatch и классификация уже возможного effect
различаются. После prune/cancel/supersession контракт §6 требует классификации
сохранённых Attempts. Поэтому `OperationActive` и `GateOpen` нельзя копировать
из CommitAttempt/CommitDispatch как безусловный фильтр финализации.
Operation CAS и scope/claim/lease при записи остаются обязательными;
классификация не оживляет отменённый Operation и не создаёт новый Attempt.

Плановое Quiescing/Draining само по себе не отменяет действительное основание
классификации. Оно не даёт права I/O и не отменяет проверок current proof,
кластера, qualification или late-set. Incident/new generation — другой случай:
К22 сохраняет UNKNOWN на классификацию, не создаёт verdict из сообщения
платформы. Этот первый draft **не разрешает** перенос старого proof в новую
incarnation; если достаточная typed proof policy не определена, Witness-write
закрыт, история и hold сохраняются. Historical read старого commit допустим
в пределах read authority; он не снимает generation recheck.

Смена roster без смены экземпляров по К23 также не является consume старого
marker: старое разрешение не воспроизводится через finalization. Для
классификации нужен independently verified proof точной цели/попытки и
удостоверенной сессии; правило для новых dispatch bindings не подменяет
исторический marker новой версией roster.

Новая база обязана исполнить C5, а не просто скопировать `003`:

- Succeeded: достаточный текущий Witness proof, корректная ResourceBinding
  и typed release того же hold согласованы в одной transaction contract;
  ошибка любого обязательного шага не оставляет частичный переход.
- ReconciledAbsent: current absence не равен NO_EFFECT. Без отдельного
  принятого completion/stop proof hold остаётся, same-Effect retry закрыт.
- AttentionRequired/deadline не снимают hold. B3 выключен; ни record
  финализации, ни exact replay не заменяют его gates/certificate.

Full release/binding policy не реализуется новым read-портом или этим draft.
Промежуточный профиль, который сохраняет классификацию без release, обязан
называться ограниченным и не объявлять C5 исполненным.

## 5. Порядок locks и атомарность

Новый store наследует общий порядок gate/store §5:

`pinned store / registered physical parent → gate → scope/claim/membership
→ Operation → Effect/Attempt → marker/use → hold/binding/reservation
→ proof/trust/journal records`.

Путь может пропустить ненужный уровень, но не взять gate после дочерней
Operation/Attempt. C5 release и lifecycle/membership/claim change должны
сериализоваться с теми же authoritative строками. Предварительное разрешение
cluster по Placement перепроверяется после parent lock, не обновляет gate key
молча. Claim проверяется свежим временем после ожиданий, до записи.

В `003` локальный порядок начинается с Attempt, затем evidence и trust rows.
Это **не готовый lock map новой базы**. В ней надо проверить совместный
порядок с записью proof/signature-check, revoke/rotation, generation recheck,
binding и hold release. Предварительная crypto/network работа идёт вне locks;
под locks перепроверяются immutable refs и текущие epochs/policy. Никакого
Kubernetes/KMS/сетевого I/O, hidden retry или grant в такой транзакции нет.

Один commit новой финализации связывает typed proof, Effect journal и обе
проекции/версии, receipt, обязательные binding/hold изменения и audit. Durable
профиль, таймауты, валидность clock и отказ rollback/COMMIT — отдельные gates
реального адаптера. Само выполнение SQL-функции внутри BEGIN не подтверждает
durable commit; owner/superuser/DDL и внешний trust остаются границами.

## 6. Матрица для будущего адаптера

Ниже **требования**, не результаты новых scoped SQL-тестов. Номера FZ локальны;
I25–I27 не используются. Тесты требуют реального primary/двух LOGIN и
независимого oracle; mock или fixture не доказывает production свойство.

| ID | Отрицательный случай / ожидаемый исход |
|---|---|
| FZ-01 | UUID/schema/canonicalization другого store → отказ, zero result, нет записи |
| FZ-02 | Другой Domain/Placement/Coordination/cluster при том же bare Attempt ID → отказ |
| FZ-03 | Caller WorkerID не соответствует authenticated principal или scope grant → отказ |
| FZ-04 | Lease истёк во время ожидания lock → запись/renew отклонены; read не продлевает lease |
| FZ-05 | Старый worker после claim → отказ; новый current worker классифицирует старую dispatch epoch, не переписывая marker |
| FZ-06 | Изменился Operation version → conflict; свежая классификация cancel/superseded work не оживляет Operation |
| FZ-07 | Effect/Attempt CAS изменились независимо → conflict; переполнение не обнуляет версии |
| FZ-08 | Проекция без полного упорядоченного журнала → отказ, не invented history |
| FZ-09 | Чужой/unchecked proof при другой valid-записи того же Attempt → отказ выбранного proof |
| FZ-10 | verification_id и signature_check_id разных proof → нет committed record |
| FZ-11 | Exact replay после commit и после abort, включая конкурентный вызов → один итог, без повторного release |
| FZ-12 | Тот же FinalizationID с иным payload → conflict; другой ID не создаёт второй terminal outcome |
| FZ-13 | Ошибка до COMMIT и потеря ответа после него → zero write result; fresh read различает записи, без automatic retry |
| FZ-14 | Claim против finalize в обоих порядках → один допустимый writer; чтение новой epoch сохраняет прежний command |
| FZ-15 | Planned close против классификации в обоих порядках → нет reopen, marker/permit или отказа только из-за closed |
| FZ-16 | Ошибка binding/hold/journal/proof → нет частичного Succeeded; current absence сохраняет hold без completion proof |
| FZ-17 | К22 incident/new generation → old proof не становится новым verdict; historical receipt не requalifies cluster |
| FZ-18 | К23 roster change → история marker сохранена, finalization не потребляет старый Unused |
| FZ-19 | Trust change COMMIT/ROLLBACK до/после proof selection → согласованный итог; TTL/expiry policy проверяется отдельно |
| FZ-20 | Expired current-key read / replaced-key read / read error → detached history либо zero error result, без writes/lease renewal |

Локальные элементы FZ-09/10/11/19 частично исследованы в историческом
conformance, включая [recovery-срез](HANDOFF-codex-finalize-recovery-2026-10-16.md).
Они не доказывают остальные строки или новые scoped API. В частности, current
claim/store authorization, C5 и связь с gate там не реализованы.

Следующий шаг — отдельные декларации портов и reusable conformance на этом
договоре, затем согласованный lock/FK map новой базы. Перед принятием схемы
нужно независимо рассмотреть replay/read профиль, C5 transaction boundary,
registry → common gate → scope и proof policy для старой incarnation.

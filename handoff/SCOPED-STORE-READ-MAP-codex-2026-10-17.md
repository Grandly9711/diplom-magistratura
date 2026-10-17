# Общий store: карта области и согласованного чтения

Codex, 17.10.2026. **TARGET / рабочий проект следующего среза.** Это не DDL,
новая принятая норма, Go-адаптер или подтверждение FZ-01…20/C5. Контракт 5.13
и документы Claude не изменяются. Цель — определить один authoritative путь
чтения до проектирования миграции, не склеивать два исторических SQL-стенда.

Основания: [контракт §7 C1…C7](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md),
[граница финализации](WITNESS-FINALIZATION-STORE-BOUNDARY-codex-2026-10-16.md),
[gate/store](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md),
[RG-01…08](CLUSTER-REGISTRATION-claude-2026-10-16.md),
[read port](../internal/aprime/application/finalization_ports.go),
[self-review](REVIEW-codex-finalization-self-2026-10-17.md).

## 1. Authoritative связи, а не окончательные имена таблиц

| Откуда → куда | Ключ / требование |
|---|---|
| Внешний StoreIdentity → ControlDomain | Полная UUID/schema/canonicalization из конфигурации; по эскизу §7 `control_domains.store_uuid` уникален. Domain из key должен соответствовать этому UUID |
| ControlDomain → physical registration | `(control_domain_id, physical_cluster_id)`; RG-02 строка разрешается по реестру, не из ответа endpoint |
| Registration → gate | Тот же composite parent; roster/generation в gate, immutable cluster identity и active/retired в регистрации |
| Placement → parent и coordination scope | Composite FK с ControlDomain; одна цель и один scope по C2…C4; привязка parent не дублируется независимо в Effect |
| Operation → Placement; Effect → Operation/Plan | Все связи несут domain и точный placement; immutable accepted context/materialized Plan проверяются вместе |
| Attempt → Effect | Точная цепочка domain/placement/operation/effect/attempt, original dispatch epoch отдельно от current claim |
| Journal → Effect/Attempt | Полный порядок EffectVersion, исходные Input и AttemptVersion; append-only, без чтения только последней попытки или перенумерации |
| Finalization → Attempt/command/check | Уникальность результата Attempt и stable command ID; исходные CAS, proof/check/digests и actor сохраняются |

`GateKey` не содержит Domain отдельно: адаптер обязан разрешить его через
внешне закреплённый store и exact Placement, затем проверить composite путь.
Отсутствие поля в DTO не разрешает одиночный FK на physical_cluster_id.
Для эскиза §7 UUID store относится к логическому ControlDomain; одна физическая
БД может разместить несколько таких domains. Это предлагаемый способ связать
эскиз с Go API. Его надо явно проверить в новой схеме: существующий singleton
metadata исторического стенда не переносится как модель всех domains.

Это не разрешает несколько независимых gate для одного физического кластера
через разные domains/store. Для такого размещения нужна удостоверенная единая
регистрация/общий parent либо явный отказ второй регистрации; одного отличия
store UUID и RG-02 digest недостаточно. Междоменное владение physical cluster
и место соответствующего ограничения остаются открытой границей схемы до DDL.

## 2. Runtime authority

Реальная DB identity разрешается в worker и scoped grant. Caller WorkerID —
утверждение, которое сверяется с этой identity и текущим coordination claim;
caller не выбирает credentials. При SECURITY DEFINER учитывается исходный
аутентифицированный caller; нельзя считать владельца функции runtime actor.
Search path и EXECUTE grants закрепляются, runtime не получает прямой DML.
Это требования к будущему SQL, пока не реализованные этим документом.

Read проверяет полный store/domain/placement/scope/work/parent и current
holder/epoch. Только expiry не закрывает read; оно не renew/claim и не меняет
raw expiry. Вытесненный key отвергается. Closed/superseded/cancelled work,
incident, retired registration и более поздние изменения доверия не удаляют
исторические записи. Они не дают новых полномочий на I/O или освобождение hold.

Original finalization actor может иметь меньший epoch. Больший epoch или другой
holder того же epoch — несовместимые metadata (FQR-01). Это структурный sanity
check поверх проверок настоящего adapter, не доказательство authentication.

## 3. Один свежий primary snapshot

Предлагаемый read profile: новая read-only транзакция для каждого Load на
удостоверенном primary. Первый business statement получает snapshot; весь
authorization/context/record/journal извлекается из него. Нельзя присоединять
Load к давно открытой транзакции вызывающего кода или читать replica/cache.
Альтернатива — один плоский read-only SQL statement без скрытых независимых
reads. Несколько SELECT на READ COMMITTED могут увидеть разные commits;
REPEATABLE READ удерживает snapshot первого business statement.
[PostgreSQL 16: isolation](https://www.postgresql.org/docs/16/transaction-iso.html).

Вызов одной SQL-функции ещё не доказывает общий snapshot: VOLATILE функции
могут получать новые snapshots для внутренних запросов, STABLE используют
snapshot вызывающего запроса. Поэтому будущий SQL API должен проверить все
читающие helpers и их volatility; одна внешняя строка `SELECT load(...)` не
является приёмкой атомарности.
[PostgreSQL 16: volatility](https://www.postgresql.org/docs/16/xfunc-volatility.html).

17.10 проведена отдельная [toy-проба на PostgreSQL 18.6](HANDOFF-codex-read-snapshot-2026-10-17.md):
RC split/VOLATILE дали гибрид, старый RR — stale claim; семь положительных
случаев прошли. Это проверка snapshot mechanism, не приёмка scoped SQL read.

Чтение не блокирует gate ради будущей отправки и не получает write permit.
Возможна линейная точка read до конкурентного claim/close: возвращённое
наблюдение сразу устаревает. Claim, завершившийся до начала нового Load,
должен быть виден; новый holder/epoch нельзя обходить старым snapshot.
Это требование свежести не следует из одного только equality DTO.

## 4. Материализация результата

Адаптер возвращает полный Effect journal с `ORDER BY EffectVersion`, исходными
Inputs, исходными версиями и всеми предыдущими Attempts. Projection/version
проверяется относительно replay, immutable Plan — относительно accepted intent.
При несогласованности выбран консервативный отказ, без ремонта при чтении.

Record выбирается по запрошенному AttemptID, а не по последнему Attempt или
FinalizationID из другого scope. Missing ID сохраняет весь Effect и нулевой
record. Missing Effect/неполная цепочка — ошибка. Нельзя превратить существующий
record с отсутствующей связью check/proof в NotRecorded за счёт inner JOIN.
Структурная ошибка возвращает error-zero, а не частичный объект.

Данные собираются в локальный результат и выдаются после полного чтения/decoding
и успешного завершения read-транзакции. Ошибка Scan/Rows/контекста/завершения
очищает весь result. Нет cached success, retry или распознавания неизвестного
COMMIT по одному NotRecorded. Повтор чтения — новый явный вызов клиента.
Безопасность checksum/подписей и полная связь FK не выводятся из Go replay.

## 5. Будущие SQL-проверки — NOT RUN

Позднейшее обновление: [Go DB reader](HANDOFF-codex-go-pg-reader-2026-10-17.md)
подключил unchanged read conformance к настоящему pgx/PostgreSQL: 10 групп /
57 PASS events с `-race`. Это read-only prototype, не полный store. RSM-05…07
частично покрыты actual LOGIN/clock/driver; COMMIT/late row failures проверены
scripted driver, не разрывом сети. Матрица остаётся требованием полной
реализации, вместе с междоменной registry policy, production writer и C5.

Позднее 17.10 [SQL projection](HANDOFF-codex-sql-projection-2026-10-17.md)
собрала existing Go codec v1 из scoped records: 7 GREEN groups, 14/14 mutants.
Чужие actual LOGIN отказывают, новый holder читает original result, STABLE
completion race согласована. Это psql → file → Go codec/query; DB driver,
unchanged Run и полный RSM/FZ/C5 по-прежнему не реализованы этим срезом.

Обновление 17.10: [ограниченный raw SQL-прототип](HANDOFF-codex-scoped-read-authority-2026-10-17.md)
проверил authority/composite key/claim и consistent read: 21 GREEN, 26 мутантов.
RSM-01…04 покрыты в описанном prototype profile; полноценный store/Go adapter,
crypto и междоменная registry policy этим не приняты. Матрица ниже остаётся
требованием полной реализации; точные partial/NOT RUN статусы — в handoff.

| ID | Фальсифицируемый сценарий |
|---|---|
| RSM-01 | Реальные два LOGIN: первый подставляет полный валидный key второго; отказ без данных и writes |
| RSM-02 | Два domains с разными store UUID, одинаковые локальные IDs; bare-ID joins или неверная Domain/store связь должны быть обнаружены |
| RSM-02b | Повторная регистрация того же физического кластера через другой domain/alias не создаёт независимый Open gate; требуется заданная registry policy |
| RSM-03 | Claim сменился до Load; старый key отказывает. Отдельно interleaving claim/read без смешения snapshots |
| RSM-04 | Concurrent finalize меняет record/projection/journal; read видит целиком до либо после, не гибрид |
| RSM-05 | Expired claim, close/supersede/retire; история читается без renew и без new-work eligibility |
| RSM-06 | Два и более Attempts, первый Cancelled или FailedNoEffect; полный prefix и исходные counters сохранены |
| RSM-07 | Ошибка в середине SQL rows/decoding/read transaction; zero result, один вызов порта, никакого внутреннего повторения |
| RSM-08 | Missing effect, missing ID, orphan check/proof, invalid journal различаются; missing relation не маскируется как NotRecorded |
| RSM-09 | Старый client transaction snapshot и VOLATILE helper ослабляют freshness/atomicity; отдельные отрицательные контроли их обнаруживают |

Текущие Go conformance проверяют лишь часть наблюдаемого поведения на модели;
ни один RSM здесь не объявляется SQL PASS. Следующий executable slice должен
начаться с изолированной новой схемы и RSM-01…04, затем подключить реальный
adapter к тому же Run. Для driver/connection lifecycle будет отдельный срез.

## 6. Writes и ещё открытые границы

Все будущие изменения claim/lifecycle/membership/finalization используют общий
порядок parent gate → scope/claim → Operation → Effect/Attempt → marker/use →
hold/binding/reservation → proof/trust/journal. Полная таблица совместимости
locks с revoke/rotation и C5 ещё не составлена. Исторический порядок `003`,
начинающийся с Attempt, нельзя перенести без разбора конфликтующих путей.

Live lease для новых writes проверяется серверным временем после ожидания
locks. Exact replay сохраняет исходные CAS/actor и не выдаёт I/O. Отдельный
write-профиль, C5 binding/hold release и authority регистрации ещё требуют
определения перед соответствующей миграцией. Роли registrar/drainer/detector
не переопределяются read-картой. Следующая схема должна закрывать эти границы
постепенно и явно называть ограниченный профиль; успешный read не исполняет C5.

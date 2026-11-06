# PostgreSQL AttemptReader и scoped recovery query

Codex, 17.10.2026. По слову владельца предыдущий Go initial-writer закоммичен:
**3564c7b** `feat(aprime): record initial attempts through database/sql`.
Новый reader-срез **пока без коммита**. Push не выполнялся. WIP Claude и qodana.yaml
не менялись; ревью здесь авторское, независимая приёмка не заявлялась.

## Что реализовано

`internal/adapters/postgresql/attemptreader` реализует `application.AttemptReader`
через database/sql: одна свежая RO/RC transaction, один parameterized business
SELECT с 11 bindings, strict Decode/Replay и существующая проверка context,
COMMIT. Error/cancellation возвращают zero snapshot; adapter не повторяет call.
Pool/credentials/store pin/deadline принадлежат composition root.

`conformance/attemptpg/reader.sql` добавляет read API над прежним prototype.
Он разрешает parent через domain/placement/scope и делегирует actual LOGIN/OID,
grant, полный key/current claim прежнему kernel. STABLE wrapper сохраняет один
statement snapshot для parent и вложенной projection. Record очищается до null;
Go получает весь Work/journal без знания GateKey или запрашиваемого AttemptID.

Повторно используется прежний codec envelope с настоящим Gate, без selected
completion. Zero UUID — внутренний selector, не reserved ID: отдельный case
создаёт настоящий zero-UUID Attempt с malformed completion и успешно читает
metadata. Adapter возвращает Work и не верифицирует finalization/signature.

Core, прежний SQL/codec/reader/writer и root go.mod не менялись. Новый отдельный
Go module закрепляет pgx5.11.0. Новый fixture tool получает предыдущие typed
fixtures без credentials и строит expected histories через реальные aggregate
Begin/Advance до SQL. Raw rows собираются оператором; документа целиком в БД нет.

## Принятая проверка

**Run2:** PG18.6, Go1.27.1, race binary. **21 cases / 22 PASS receipts**,
19.463830594s, без suspend/SKIP; cleanup true. Все 16 tables сверяются для
обычных reads. One-connection pool проверяет освобождение transaction и reset
профиля. Actual query видит RO/RC и свой LOGIN; default pool profile RW/serializable
не подменяет проверку SQL. Epoch/lease/context не обновляются read API.

Проверены empty/proposed/create/update, multi-attempt UNKNOWN с cancelled prefix,
terminal succeeded как metadata, closed/completed/retired/expired history, old
claim refusal/new claim read, foreign LOGIN/store collision, wrong scope/Plan,
missing Effect, corrupt genesis, private table/SET ROLE refusal и COMMIT errors.

**AmbiguousWrite:** runtime initialwriter через actual writer LOGIN коммитит
первую Attempt; driver wrapper после настоящего COMMIT возвращает error.
Writer даёт ErrUnconfirmed; новый AttemptReader + существующий QueryService
через другой actual read LOGIN восстанавливают exact Proposed. TCP не обрывался.

**Snapshot:** pg_blocking_pids подтверждает ожидание после parent resolution.
Operator одной transaction меняет registration membership в placement, target
Plan/accepted Intent и Operation version. Старый statement получает целый прежний
Work; следующий read получает целый новый. Это модель operator change для MVCC,
не реализация production registration/immutability protocol.

**Runs3–8: 6/6 controls.** RO→RW и RC→RR дают PRA02; ignored commit error
ошибочно раскрывает metadata; wrong parent даёт PRA03 на чужом logical store;
selected completion даёт codec refusal на zero UUID; VOLATILE wrapper теряет
старый parent после подтверждённой race и даёт PRA03. В последних controls
контрпример — отказ корректному read, не unsafe successful write.

Семь PG runs сохранили **147 server function receipts**: body hash, owner,
SECURITY DEFINER, search_path, actual execute ACL и volatility. Два подтверждённых
barriers: baseline и VOLATILE. Все containers удалены с volumes, host не засыпал.
Setup/build/crash/timeout/SKIP не засчитываются в mutant kill.

Root unit suite reader: **21 PASS receipts**, 3 top-level. Общие проверки:
**14/14**, включая build/vet/gofmt/race, nested module vet и 9 предыдущих packet
auditors. Root:19 тестируемых packages, один старый optional Groovy SKIP.

## Author review

Просмотрены SQL ACL/search_path/SESSION_USER propagation, full parent tuple,
NULL/missing key behavior, statement snapshot, profile/lifecycle transaction,
exact bindings, journal replay/projection equality и zero-on-error boundaries.
Read-only interface не приобретает writer через embedding. No AttemptID из
публичного query не отправляется в SQL; его отсутствие не стирает Effect history.

**AR-01 | P3 | confirmed/fixed | fixture/main.go@run1.** При построении второй
Attempt повторно использованы Guard basis ref и reservation первой. Ядро вернуло
ErrBasis до запуска PG, run1 rejected. Ref и reservation теперь включают AttemptID.
Run2 проходит; rejected source/stack сохранены. Это дефект operator fixture.

До live runner два setup commands запускались из неверного Go module/cwd и не
нашли root-relative package/read paths. Исправлено использование nested module
для helper build; эти команды не запускали SQL и не выдаются за принятую проверку.

Семантика STABLE сверена с
[официальной документацией PG18](https://www.postgresql.org/docs/18/xfunc-volatility.html)
и воспроизведена в baseline/volatile interleaving. Новый wrapper сознательно
зависит от старой full projection: та внутренне читает selected completion,
после чего wrapper его очищает. Отдельный metadata codec/projection пока не нужен
для этой приёмки; API не считается finalization reader.

## Открытые границы и следующий шаг

Native UUID profile касается key, без aliases и изменения opaque core. Произвольный
missing Attempt selector разрешён существующим QueryService, поскольку выбирается
из готовой истории в памяти. Это не решение общей production identity policy.

Полный AttemptStore, retry/Advance writer и unchanged AttemptStore/QueryRecovery
conformance на SQL по-прежнему NOT RUN. Runtime composition root, trust/signature
verification, Guard/C5, immutable acceptance/enrollment, production schema,
processes/Argo не реализованы этим срезом. Stored succeeded не доказывает Deployment.

Local Unix socket trust не испытывает TLS/password; реальный TCP loss, crash,
WAL/HA/restore не проверялись. Driver и composition root доверены, deadline задаёт
caller. Evidence auditor проверяет bytes/results, не запускает PostgreSQL и не
заменяет независимое review.

Следующий безопасный срез — контракт и один атомарный Advance/journal transition
с полным CAS и проверкой authority, отдельно от общего retry writer. Этот read
adapter уже пригоден для узкой проверки metadata, но не даёт отправлять I/O.

[README и команды](../conformance/attemptpg/README.md).

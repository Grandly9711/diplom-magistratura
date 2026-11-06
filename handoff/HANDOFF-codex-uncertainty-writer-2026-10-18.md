# Go writer: запись неопределённого исхода и чтение после COMMIT error

Codex. Работа начата 17.10.2026, закончена 18.10 после продолжения владельцем.
Исходный evidence directory сохраняет дату начала; timestamps конкретных
прогонов находятся в test2json/command receipts.

По слову владельца SQL-срез сохранён в **5735b4f**:
`feat(aprime): atomically record first-attempt uncertainty`.
До commit проверены packet audit, все **321 staged blob** против выбранных
SHA-256 и текущих files, `git diff --cached --check`. Push не выполнялся.

Новый Go-срез **пока без коммита**. Изменены только новые пути:

- `internal/adapters/postgresql/uncertaintywriter/` — adapter + unit checks;
- `conformance/uncertainpg/` — отдельный pgx module, live runner/controls/README;
- `handoff/GO-UNCERTAINTY-WRITER-codex-2026-10-17-evidence/` и этот handoff/message.

Прежний SQL/core/кодек/read adapters, root go.mod, чужой WIP Claude и qodana.yaml
не менялись. Ревью авторское; независимая приёмка не заявлена.

## Что реализовано

`uncertaintywriter.New(pool, expectedStore)` не выполняет I/O.
`RecordDispatchUncertainty(ctx, Command) error` владеет свежей транзакцией
RW/RC, явно ставит synchronous_commit=on, lock_timeout=4s и idle timeout=10s,
выполняет один parameterized SELECT с 16 bindings, проверяет command tag и
делает COMMIT. Error до COMMIT приводит к rollback; error попытки COMMIT или
замеченный post-commit cancellation возвращает `ErrUnconfirmed` с причиной.
Автоматического повтора business call нет, включая ErrBadConn.

Поддержан только SQL prefix **первая Attempt Executing/v2, Effect/v3**. Запрос
не принимает state/Input/aggregate/proof. `Command` пока локальный DTO адаптера,
не новый application port; general Advance и AttemptStore им не реализованы.
Полномочия и переход повторно проверяет закреплённый SQL под actual LOGIN и
parent/claim/CAS locks. Adapter сохраняет профиль до конца своей transaction;
caller не получает её handle.

Для восстановления результата использованы прежний `AttemptReader` и
`AttemptQueryService`, через отдельные **read-only LOGIN capabilities**, fresh
transaction и новый context после отмены writer. Код reader не менялся.
И Executing, и Indeterminate сохраняют MayHaveBeenSent и запрет same-Effect retry.
Чтение metadata не является разрешением I/O или доказательством NO_EFFECT.

## Проверки, наблюдавшиеся результаты

Все команды/exit codes/source snapshots — в evidence. PostgreSQL **18.6 Debian**,
Go **1.27.1**, pgx **5.11.0**, pinned image afc7e2d…; local Unix socket trust.

**Run4 baseline:** `run.py --output …/run4-baseline`, exit 0,
**21 case / 22 PASS receipts**, 6.903976364s, cleanup=true, host_suspended=false.
Проверены Create/Update/foreign store, closed, cancelled, superseded, explicit
replay, чужой LOGIN/no-write ACL, stale CAS, expired/replaced/new claim, journal
failure, wrong parent/retired и пять ветвей завершения transaction.

**COMMIT uncertainty:** wrapper настоящего pgx driver отдельно делает rollback
вместо commit с error, error после настоящего commit, cancel после commit и
sync-off перед commit. Последний получает реальный deferred SQL PIA04. Reader
видит именно сохранённое Executing или Indeterminate, без подставленных rows.
Это контролируемые driver faults; TCP/network loss не испытывался.

**Cancellation:** ожидание parent lock подтверждено сервером через
`pg_blocking_pids`. Operator lock имеет независимый context и сохраняется до
возврата отменённого writer. COMMIT не вызван, state остаётся Executing.
Pool с одним соединением остаётся доступен; LOGIN defaults после каждого case
возвращаются к RO/serializable/sync-off, lock/idle=0. Реальный бизнес-вызов видел
RW/RC/on, 4s/10s и ожидаемый SESSION_USER. Counts исключают скрытый повтор.

**Runs5–9:** все **5 live controls** обнаружены; test binary exit 1 с точным
ожидаемым case/reason, runner exit 0. Убраны RW/sync profile, искажён Attempt CAS
binding, скрыт commit error либо post-commit cancellation. Первые три типа
проверяют корректность отказа/успеха, не успешную несанкционированную SQL-запись.

**Rollback control:** `review.py --output …/rollback-control`, runner exit 0,
Go exit 1: overlay без `defer tx.Rollback()` оставляет transaction после error
business call; scripted driver фиксирует `rollbacks=0 want=1`. Подмена не меняет
source. Всего **6/6 окончательных отрицательных контролей: 5 live + 1 unit**.

Run4–9 закрепляют одну окончательную версию runtime/tests и сохраняют
**18 server function receipts**: два SQL write functions и Attempt read API на
каждый template. Source bytes и журналы установки остальных dependencies тоже
сохранены. Положительный footprint сравнивается по всем 16 tables: точные три
изменения, старый prefix/neighbor context/grants не тронуты. Actor OID отдельно
сопоставляется реальному LOGIN, worker/epoch и интервалу server clock.

**Common:** `verify.py --output …/common`, exit 0, **16/16**: build, vet,
gofmt, root race, nested driver module vet, **11 прежних auditors**. Root:
**20 tested packages**, новый adapter — **26 PASS receipts / 4 top-level tests**.
Единственный test SKIP — прежний optional Groovy. Live SKIP нет.

## Авторское ревью и исправление теста

Проверены точные bindings/UUID/store versions, отсутствие caller transaction,
отделение adapter DTO от application port, фиксированный профиль, error chain,
SQLSTATE, zero-retry и cleanup. Сверен локальный исходник pgx5.11.0:
ReadOnly:false не устанавливает explicit access mode, а Commit/Rollback используют
context исходного BeginTx. Поэтому явный RW и отдельный recovery context нужны.
Прежние SQL authority/ACL/transition checks не дублируются как доверенный Go proof.

**UW-01 | P3 | confirmed/fixed | conformance/uncertainpg/writer_test.go,
checkFootprint@run2/run3.** Тест ожидал JSON number для actor_role_oid. PG
jsonb_build_object сохраняет OID как JSON string. В diagnostic run3 actual
`"actor_role_oid":"16797"`, expected `"actor_role_oid":16797`; worker/epoch
и время совпали. Expected строится теперь как строка из независимо queried
LOGIN OID. Runtime writer и SQL **не менялись**. Run4 проходит, 16-table и actor
проверки не удалены/не ослаблены. Это ошибка fixture oracle, не потеря actor.

Run2 (12.013278311s) и run3 (31.935416s) отвергнуты; оба cleanup=true, без suspend.
По десять successful-write cases упали на сравнении actor; другие ветви не
выдаются за полную принятую приёмку. Run1 ещё до них обнаружил ignored-commit
control на прежней версии теста; окончательно он повторён в Run7 и не считается
дополнительным уникальным control. Во всех девяти PG runs контейнеры удалены.

Перед live был один ошибочный setup command: root-relative gofmt path из nested
module cwd. Он завершился до компиляции/SQL; исправлен cwd-relative путь. Это не
принятая проверка и не дефект adapter.

Других подтверждённых runtime-дефектов в этом авторском review не найдено;
это не независимый обзор и не доказательство отсутствия ошибок. Audit.py
проверяет сохранённые bytes/results, не воспроизводит PostgreSQL и не проверяет
происхождение журнала независимым подписантом.

## Открыто

Full AttemptStore/generic Advance, production Command consumer/port/composition,
Guard/Dispatch writers исходного prefix, C5/holds, криптография, Witness,
процессы/Argo, настоящий TCP COMMIT loss, TLS/password, crash/WAL/HA не входят.
Driver/composition root/DB owner доверены. Deferred SQL sync guard остаётся
защитой от ошибки с известным IMMEDIATE bypass; этот adapter не делает такого
переключения, но скомпрометированный driver вне обещаний.

Следующий безопасный срез — application-сценарий классификации с consumer-owned
портом и read/error contract, без автоматического retry и без расширения
поддержанного SQL prefix. General Advance требует отдельной приёмки.

[API и команды](../conformance/uncertainpg/README.md).

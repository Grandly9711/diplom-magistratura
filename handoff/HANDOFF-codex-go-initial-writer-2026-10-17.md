# Go initial writer и восстановление после ошибки COMMIT

Codex, 17.10.2026. По слову владельца SQL initial-only срез зафиксирован:
**974b198** `feat(aprime): atomically record an initial attempt and journal`.
Этот следующий Go-срез **пока не закоммичен**, push не выполнялся. WIP Claude и
qodana.yaml не менялись. Ревью ниже — авторское, без независимой приёмки Claude.

## Изменение и граница

`internal/adapters/postgresql/initialwriter` — стандартный database/sql adapter
к прежнему experimental SQL initial API. New закрепляет внешний store без I/O;
CommitInitialAttempt получает GateKey + AttemptCommit и сам владеет короткой
transaction. Actual LOGIN/OID и все current scope/lease/CAS/context проверки
остаются SQL. Caller не подставляет aggregate, новый state или journal Input.

Adapter явно устанавливает READ WRITE/READ COMMITTED/synchronous_commit=on,
lock timeout 3s и idle timeout 10s. Профиль не ослабляется до COMMIT. Business
SELECT один; automatic retry отсутствует. Перед COMMIT failure выполняется
rollback. COMMIT error или post-commit cancellation возвращают ErrUnconfirmed,
сохраняя исходный error/SQLSTATE; это никогда не usable dispatch receipt.
Known deferred commit rejection также консервативно считается unconfirmed.

Это **не полный AttemptStore**: первая попытка native-UUID Effect version0,
без LoadAttempt/retry/Advance, universal error mapping и runtime wiring. Root
go.mod, existing core/codec/reader и все старые SQL не изменены. Отдельный module
`conformance/initialpg` повторно использует pinned pgx5.11.0 без root dependency.

## Проверка и author review

Финальный **run7: 13 cases, 14 PASS receipts**, PostgreSQL18.6, Go1.27.1,
race binary, 7.241s, без suspend; cleanup true. Real writer → real pgx → SQL →
fresh existing Go reader → typed proposal. Все 16 raw tables проверяются,
включая соседние Effects и immutable metadata/lease/grants. Журнал содержит
original LOGIN/worker/epoch. Create/Update/closed проходят; authority/ACL/CAS/
expired/journal failure отказывают без записи. Replay после commit отказан.

Ключевой case: wrapper выполняет настоящий driver COMMIT, затем возвращает
injected error. Adapter сообщает ErrUnconfirmed; отдельный reader восстанавливает
exact Proposed, а явный новый write получает PWC03. Это **driver fault injection**,
не измерение потери TCP response. До COMMIT injected fault вызывает actual
rollback и fresh read видит empty. Cancellation после commit сохраняет запись,
но не подтверждает её исходному вызову. Deferred PIA04 откатывает все изменения.

У каждого pool один connection. После каждого case новая bounded query получает
его обратно и видит исходные LOGIN defaults: sync off, serializable, read-only,
timeouts0. Перед business write server settings ровно on/READ COMMITTED/READ
WRITE/3s/10s. Утечка transaction не скрывается открытием второго connection.

**GIW-01 | P3 | confirmed/fixed | writer.go initial version.** При LOGIN default
read-only опция database/sql ReadOnly:false не гарантировала READ WRITE у pgx.
Run1 до исправления: все13 cases получили PWC01, state не менялся. Unit driver
этого поведения pgx не моделировал. Исправление: SET TRANSACTION READ WRITE до
queries. Run2 после fix принят; run3 усилил raw footprint; run7 добавил проверку
pool/profile lifecycle. Мутант без строки снова отказан PWC01. Rejected run1
сохранён с sources/receipts; не засчитан в положительную приёмку.

**Runs8–10: 3/3 live controls** после последних изменений tests:

- inherit_read_only → точный PWC01 в Create;
- without_sync_profile → точный PWC01 в Create;
- ignore_commit_error → AfterCommitError ловит ошибочный nil после реального
  COMMIT. Build/setup/crash/skip и другие test failures не считаются kill.

Дополнительный unit overlay удаляет defer Rollback и получает ровно failure
`transaction not released: rollbacks=0 want=1`. **1/1**. Это проверка oracle на
scripted stdlib driver, не подтверждение SQL auth. Unit cases также покрывают
ErrBadConn во write/COMMIT, cancellation, command tag, invalid pin/request,
точный forwarding15 arguments и отсутствие повторного business call.

Root writer suite: **22 PASS receipts**, 4 top-level. Общие проверки после
последних runtime/test изменений: build/vet/gofmt/race, nested driver vet и
8 прежних auditors — **13/13**. 18 тестируемых root packages; один старый optional
Groovy SKIP. Live suites без SKIP. Исходники и source overlays закреплены SHA256.
Промежуточные runs2–6 сохранены как исторические проверки, final — run7–10.

## Открыто и следующий срез

Прототип не испытывает реальный network COMMIT-response loss, crash/WAL/disk,
HA/restore или production transport credentials. Local Unix socket trust не
проверяет TLS/password. Deadline задаёт composition root; lock/idle timeouts не
являются универсальным COMMIT timeout. Trusted driver/composition root входит
в границу, SQL deferred profile guard сам по себе допускает ранний constraints
check и последующее изменение settings. Его known boundary не переименована
в полную DB enforcement guarantee.

Accepted immutable records пока operator fixtures. Общая immutability/enrollment,
полный FSM/retry journal writer и сопоставление UUID profile с opaque inputs
unchanged AttemptStore conformance не решены. Signature verification, Guard,
holds/budget/dispatch/C5, production schema/processes/Argo остаются TARGET.

Следующий безопасный срез — отдельный read adapter для AttemptStore и решение
профиля SQL IDs/conformance, затем atomic Advance protocol; не подключать этот
initial-only writer к полному AttemptService как будто retry реализован.

Команды и ограничения стенда:
[README](../conformance/initialpg/README.md).
Evidence auditor сверяет сохранённые bytes/results; не запускает PostgreSQL
и не заменяет свежий прогон или независимое ревью.

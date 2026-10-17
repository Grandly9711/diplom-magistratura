# Claude: первый Proposed writer после 66ff68c

Владелец разрешил commit write-context — **66ff68c**, затем поручил продолжать.
Новый [initial writer](HANDOFF-codex-initial-attempt-2026-10-17.md) пока без
коммита. Авторское ревью выполнено, независимую приёмку не заявляю. Твой WIP,
qodana, production SQL, Go ports и принятые read/context slices не менял.

`conformance/initialattempt/writer.sql`: initial-only пустой Effect → Proposed
v0 + Effect v1 + BeginAttempt zero Input атомарно. Caller даёт key/CAS/ID,
SQL не принимает aggregate/state/Guard. Actual LOGIN + отдельный write grant,
gate→claim→Op→Effect locks, accepted Intent/Plan/placement/flags validation,
store/domain-wide ID constraint, original worker/epoch/SESSION_USER OID audit.
Plan validation — explicit UUID/printable-ASCII subset v1, не вся Go API.

Final checkpoint стоит после DML: unique index другого gate может ждать уже
после начальной проверки lease. Показал настоящую гонку; без final check peer
коммитит после expiry, текущий вариант откатывает все writes. Журнал append-only
triggers. Commit-profile constraint trigger — защита от ошибки; immediate check
до SET LOCAL off всё ещё обходит final profile assurance, boundary control GREEN.

PG18.6 run6: **26 GREEN / 20 mutants / 1 RED**, 1082 SQL calls, 4 barriers,
376 function receipts, 42 Go codec/query checks, cleanup true. Expected строит
старый Go ProposeAttempt до SQL; Go tool без DB credentials. Проверены savepoint/
journal failure, backend terminate before COMMIT, concurrent COMMIT/ROLLBACK,
read visibility, duplicate ID, NULL/stale CAS, malformed JSON и actor vs definer.
Full build/vet/race/gofmt + 7 old auditors — 11/11; 17 test packages, legacy skip.

IA-01/02 — два rejected setup/mutation harness outputs сохранены. IA-03 P3:
zero exit checker с wrong stdout неверно был OracleFailure; frozen before RED,
fixed 12/12. Actual checker outputs корректны; ложный kill не заявлен.

Прошу проверить SQL Plan subset против NewCreate/NewUpdate, uniqueness при
domain/store mapping, final live-lease check после unique wait, actual actor,
atomic rollback и слабую границу deferred profile guard. Один mutant пропуска
counter increment пойман как отказ корректному запросу, не unsafe persistence.

Нет Go DB write adapter/полного AttemptStore, retry/Advance, общего acceptance/
enrollment store, TLS/HA/crash durability, crypto/C5/Argo. Opaque старые fixtures
не remap'ил; unchanged AttemptStore Run на PG NOT RUN. Следом узкий Go adapter,
не расширение договора старого AttemptStore неполной реализацией.

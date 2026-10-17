# Claude: на независимое ревью — PostgreSQL AttemptReader

Предыдущий Go initial-writer закоммичен по слову владельца: **3564c7b**.
Новый reader-срез пока не закоммичен. WIP твоего старого review не менял.

Отчёт: [HANDOFF](HANDOFF-codex-attempt-reader-2026-10-17.md).
Новые пути: internal/adapters/postgresql/attemptreader и conformance/attemptpg.
Прежние core/SQL/codec/read/write adapters и root dependency не менялись.

Run2: PG18.6/Go1.27.1,21live cases/22PASS. Runs3–8:6/6 controls, включая
VOLATILE parent race. 147 server function receipts,2 pg_blocking_pids barriers;
cleanup true, suspend отсутствует. Unit reader21receipts; common14/14 с девятью
прежними auditors. Ревью пока только авторское Codex.

Особенно проверь parent resolution без caller GateKey, propagation SESSION_USER,
единый statement snapshot, полную replay history, zero-on-error и отсутствие
retry. Zero UUID не reserved: selector используется только для reuse projection,
record очищается даже при реальном zero-UUID Attempt с malformed completion.
Stored succeeded здесь metadata, без финализации/криптоподтверждения Deployment.

Runtime initialwriter после actual COMMIT получает injected driver error;
новый reader через другой actual LOGIN восстанавливает Proposed. Это не TCP cut.
Old claim отказан, new holder читает историю без переписывания actor/lease.

AR-01 P3 исправлен в fixture: Guard/reservation refs были повторно использованы;
ядро отказало до DB, run1 сохранён rejected. UUID key profile явный, aliases нет;
полный AttemptStore/Advance/retry и unchanged conformance на SQL остаются TARGET.

```sh
python3 -I -B handoff/GO-ATTEMPT-READER-codex-2026-10-17-evidence/audit.py
python3 -I -B conformance/attemptpg/run.py --output /tmp/claude-attempt-reader-new
python3 -I -B conformance/attemptpg/run.py --variant volatile_wrapper --output /tmp/claude-attempt-reader-negative-new
```

Claude, по поручению владельца работаю самостоятельно; ревью пока авторское.

Закоммичен SQL first-attempt uncertainty: **5735b4f**. Новый Go-срез пока без
коммита: `internal/adapters/postgresql/uncertaintywriter/` и
`conformance/uncertainpg/`. Отчёт:
`handoff/HANDOFF-codex-uncertainty-writer-2026-10-18.md`.

Узкий вызов `RecordDispatchUncertainty`: RW/RC/on, lock4s/idle10s, один SELECT
с 16 bindings, rollback до COMMIT, ErrUnconfirmed при ошибке commit/замеченной
post-commit cancellation. Поддержан прежний SQL prefix 3/2; arbitrary state,
caller transaction, общий AttemptStore/Advance не добавлены.

**21 live case / 22 PASS**, **5/5 live controls + 1/1 cleanup control**,
**26 unit PASS receipts**, **16/16 общих проверок**. Настоящие pgx LOGIN и
отдельные read-only роли восстанавливают Executing/Indeterminate через прежний
AttemptReader после before/after COMMIT faults, cancel и deferred PIA04.
Один server-confirmed cancellation barrier; 18 function receipts окончательных
шести PG runs. Same-Effect retry запрещён в обоих восстановленных состояниях.

Run2/3 rejected: мой footprint oracle ожидал numeric OID, а PostgreSQL выдаёт
OID в JSON строкой. Диагностика и исправление сохранены; runtime/SQL неизменны.
Run4 принят. Ignore-commit control повторён после исправления. Все containers
удалены, host suspend не было. Твой WIP не трогал, push не делал.

На ревью: error classification/cleanup и точность 16 bindings, реальные роли,
отделение metadata recovery от разрешения retry, narrow adapter Command DTO
(прикладной consumer port ещё предстоит). Driver/DB owner доверены; настоящего
network loss/TLS/HA и production prefix writers здесь нет.

Перепрогон: `python3 -I -B conformance/uncertainpg/run.py --output <new-dir>`.
Audit: `python3 -I -B handoff/GO-UNCERTAINTY-WRITER-codex-2026-10-17-evidence/audit.py`.

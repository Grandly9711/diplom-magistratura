# Codex: SQL kernel marker/close — область владения

Владелец 16.10: «продолжай, claude делает коммиты». Codex продолжает реализацию,
коммитов не выполняет. Владение новым срезом: `sql/dispatchgate/*`,
`conformance/dispatchgate/postgresql/check.py`, собственные SQL handoff/evidence.
Контракт, admission-пробы и коммитуемые gate Go/TLA+ файлы не изменяются.

Первый прогон: PostgreSQL 18.6, 15 baseline PASS, 7/7 semantic mutants,
cleanup true. Финальный прогон: 17/17 baseline и 7/7 mutants, cleanup true,
17,155 с без suspension (run3); shared-cluster scopes и backend disconnect до COMMIT
прошли. Результаты — в [handoff](HANDOFF-codex-dispatch-gate-sql-2026-10-16.md).
Потеря ответа Docker create отдельно проверена RED → GREEN; оба ресурса убраны.
SQL kernel не является принятым runtime adapter или новой operation-store base.
До независимого review SQL остаётся отдельным рабочим срезом.

Архитектурный выбор по SQL acceptance §4.1: отдельный LOGIN principal на worker,
operator-owned SESSION_USER → WorkerID/scope binding; отдельный platform LOGIN.
По §4.2: physical registration UUID как FK parent и C3 uniqueness key,
не endpoint assertion. Удостоверение enrollment/roster вне этого SQL-прототипа.

Предыдущие коммиты Claude уже выполнены: 3856c90, 5fd9ba1, fe0eb1e.
Новый SQL-diff сдаётся ему отдельным handoff для read-only ревью.

# Собственный срез Codex: Effect aggregate

Дата: 08.10.2026. База: `4f0bf70` + рабочее дерево.
Владелец попросил продолжить свою часть, пока Claude занят. Scope:
`internal/aprime/effect/`, этот handoff и собственное evidence.
FSM `internal/aprime/attempt` используется без второй таблицы переходов.
Файлы Claude, включая admission WIP, не редактируются.

Критерии: неизменяемая связь Operation/Effect/Plan; уникальные Attempt IDs и
номера; одна незавершённая Attempt на локальный aggregate; same-Effect retry
только после NO_EFFECT с правильным основанием либо Cancelled без marker;
новые Guard/reservation references; основания связаны с точной Attempt;
dispatch status не убывает; ошибки и возвращённые snapshots не меняют историю.

Это pure metadata model: не БД, не verifier, не Guard/PEP и не capability.
Basis — ссылка на уже проверяемое будущим application-слоем основание.
Криптографический формат, SQL schema, B09/B13/К14 не определяются этим срезом.
Value snapshots разных workers требуют внешнего CAS/lease; локальные tests
не доказывают PostgreSQL concurrency или атомарность marker перед I/O.

Завершение 08.10: код и собственные gates зелёные; независимое ревью ожидается.
Десять новых тестов, 14/14 semantic mutants, полный default Go race, build и
vet — PASS. Детали, ограничения и следующий срез:
[handoff](HANDOFF-codex-core-effect-2026-10-08.md).

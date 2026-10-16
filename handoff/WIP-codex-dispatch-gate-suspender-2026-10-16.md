# Завершённый срез Codex: К24, право runtime только приостановить gate

16.10.2026, база `0e9b83d` + сохранённый SQL SR-02…05 42/26.
Skill `implement-a-prime`. Основание: К24 контракта 5.13, RG-07 ред. 4,
поручение владельца продолжать. SQL/TLA+ прежних срезов не редактируются.

Scope: additive `sql/dispatchgate/roles_suspender.sql`, `002_suspender.sql`,
отдельный README/runner и уточнение собственной спецификации gate/store.
Не затрагивает срез Claude `sql/operationstore` и не подключает runtime.

Приёмка: отдельный authenticated LOGIN с одним EXECUTE suspend, exact cluster
authority, обязательное типизированное observation, no CAS по gate_version,
parent-lock сериализация с consume в обеих очередностях; история, hold,
квалификация/recheck и receipt сохраняют прежние правила. Нет прав на
marker/consume/close/refuse/roster/generation/DML или reopening.

Сначала живой RED на bare mismatch flag прежнего SQL, затем semantic mutants
новых правил, GREEN и регрессия совместимых прежних сценариев на новой миграции.
Образ PG 18.6 закреплён digest, стенд одноразовый без сети/портов, cleanup
обязателен. Полный detector/PEP/pending queue, registration и B3 не реализуются.
Позднее владелец явно разрешил саморевью Codex и общий локальный коммит;
push в main выполняет владелец. Независимое review этим не заявляется.

Завершено: run4 принят после исправления timestamp в саморевью,
13 новых/14 мутантов/35 регрессий, 22 lock barriers, 53.497 с,
cleanup=true, сна нет. Два отклонённых прогона сохранены с причинами
ошибок фикстуры/runner. [Итог и передача](HANDOFF-codex-dispatch-gate-suspender-2026-10-16.md).

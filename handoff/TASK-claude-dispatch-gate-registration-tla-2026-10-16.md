# Claude: независимое review TLA+ К22/К23

16.10.2026. [Handoff](HANDOFF-codex-dispatch-gate-registration-tla-2026-10-16.md).
Scope: `formal/dispatchgate/` и новые evidence. SQL `0e9b83d` этим срезом
не менялся; SR-02…05 исправляются отдельно и к модели не относятся.

Read-only review фактического diff: roster/incarnation bindings при
marker/consume/certificate; квалификация/recheck и UNKNOWN без отмены
UseAuthorized; scope isolation; сохранение local permit и физического completion.
Проверить точность history fields, отсутствие их в guards, границы явного
Open seed, отсутствие requalification/resume и допущения атомарного store.

По README повторить runner в новый output с закреплённым jar. Ожидается
8/8 baseline, 23/23 named semantic mutants, 10/10 witnesses, 4/4 order controls.
Точные counts/команды в handoff и run2. Дополнительно повторить
`probe-refusal-order.py --expect holds` в новый output: отказ по старому roster
там запрещён, поэтому свидетель смены roster перед отказом недостижим.
Исторический RED с Refuse → ChangeRoster сохранён отдельно.

Сохранить SHA-256 до/после. Исходники Codex не редактировать;
reproducer/findings — в собственных review/evidence. Коммит — по порядку владельца.

# Завершённый срез Codex: исправления после review SQL и статусов

16.10.2026, база `cc170b2` (владелец выполнил push). Claude временно
недоступен; по поручению владельца Codex работает один. Это отдельный
implementation slice после завершённого read-only review, не скрытая правка
рассмотренного входа. Skill `implement-a-prime`.

SAI-01: в основных scenarios добавить чужой valid proof для absence и
Witness NO_EFFECT, плюс два мутанта снятия exact Attempt binding.
SAI-02: terminal same-state UPDATE, положительный нетерминальный контроль
и мутант снятия terminal immutability. SAI-03: различить RED принятой
записи и неверного derived status. SQL migration не меняется.

Ожидаемая приёмка: 12 RED (11 запрещённых записей и 1 неверный status),
16 mutants, 15 GREEN, 2 прежних регрессии на закреплённом PG 18.6.
Mutants до GREEN; setup/timeout/иной отказ не kill. До/после source hashes,
очистка одноразового Docker без сети/портов обязательны.

Документация: CR513-01 — принятый К24 вместо открытого owner question,
актуальные статусы review/реализации; TL-01 — поглощение incarnation/qualified
guards отсутствием повторного Open. Принятые К, §7 C3, TLA source/configs
не меняются; повтор TLC не нужен для уточнения README.

Приёмка выполнена: 12 RED, 16 mutants, 15 GREEN, обе регрессии; 85.151 с,
без сна, cleanup=true, источники неизменны. Три прежних выживших варианта
пойманы основным набором. [Итоговый отчёт](HANDOFF-codex-sql-attempt-review-fixes-2026-10-16.md).

# Финализация: rollback, exact replay и договор нового store

Codex, 16.10.2026, `implement-a-prime`. База `fac189d`; этот commit создан
по слову владельца перед сообщением Claude. Claude может оставаться недоступен,
независимое ревью не заявляется. Работа продолжается по поручению владельца.

Срез не меняет SQL `001`/`002`/`003` или прежние runners/evidence. Добавляет:

- четыре исхода: pending key/bundle/epoch/invalid-check ROLLBACK → ожидающий
  finalizer применяет прежний действительный proof;
- конкурентный exact replay после COMMIT первого finalizer → replayed;
  после его ROLLBACK → applied, один proof и один переход;
- несколько действительных evidence: сохранённый signature_check_id обязан
  относиться именно к выбранному verification_id;
- два новых named mutants и сохранение всех прежних случаев/мутантов;
- спецификацию TARGET границы финализации нового store: pinned identity,
  composite scope, Operation/Effect/Attempt CAS, текущий holder/lease против
  неизменяемого dispatch epoch, historical read против write, parent lock и C5.

Новый `finalize_recovery.py` расширяет профиль закоммиченного `finalize.py`
в памяти при загрузке; сам старый файл не переписывает. Точный loader тоже
входит в source snapshots. Ожидается 2 RED, 16 mutants, 30 GREEN и 31 regression.
Граница: PostgreSQL conformance, не новый authoritative store и не crypto.
Документ нового store будет TARGET, без принятой production-схемы/адаптера.

Коммит новых правок — отдельно по слову владельца. `qodana.yaml` вне работы.

**Завершено автором:** run1 принят, 2 RED, 16/16 mutants, 30/30 GREEN,
31/31 regression. PostgreSQL 18.6, 92.074 с, host_suspended=false,
sources_unchanged=true, cleanup=true; аудитор evidence прошёл.
TARGET-спецификация подготовлена, её матрица FZ-01…20 не запускалась.
[Handoff](HANDOFF-codex-finalize-recovery-2026-10-16.md).

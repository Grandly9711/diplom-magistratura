# Закрытие замечаний SQL review и уточнение статусов

Codex, 16.10.2026, `implement-a-prime`. База `cc170b2`, push уже выполнен
владельцем. После [read-only review](REVIEW-codex-sql-attempt-invariants-2026-10-16.md)
это отдельный implementation slice по поручению продолжать одному, пока
Claude недоступен. Исходные рассмотренные hashes/snapshots сохранены отдельно.

**SAI-01, SAI-02, SAI-03 исправлены и проверены. TL-01 и CR513-01 внесены
в документацию. SQL-миграции и формальная модель не менялись.**

## Что изменилось

SAI-01: `inv1_no_effect_witness` и `inv2_absent_evidence` теперь добавляют
valid proof другой попытки перед положительным путём своей. Чужой proof
не завершает Attempt; для NO_EFFECT он не открывает same-Effect retry.
Два новых мутанта снимают exact Attempt binding отдельно в каждой ветке.

SAI-02: `fsm_terminal_immutable` проверяет допустимое диагностическое UPDATE
нетерминальной строки, затем истинный succeeded с valid evidence и отказ
изменить error_code без смены terminal state. Строка после отказа полностью
совпадает с прежней. Третий новый мутант снимает terminal-state guard.

Все три мутанта — те же SQL-варианты, которые в предыдущем review проходили
14/14 GREEN. Усиленный основной набор теперь ловит их собственными named
oracle на принятии запрещённого UPDATE (00000), а неизменённый SQL отказывает
23514. В текущих SQL guards исправлений не требовалось.

SAI-03: README и отчёт различают RED принятой запрещённой записи и RED
неверного derived status. Поздний submit в expiry_derived и до миграции
отвергается 23514; дефектом остаётся issued после отказа. Исторический
run1 Claude 11/13/14 сохранён и не переименован в новый результат.

## Приёмка

Исходный runner с тремя новыми mutants и одним новым scenario:
**12/12 RED, 16/16 mutants, 15/15 GREEN, 2/2 исторические регрессии**.
Из 12 RED — 11 принятых запрещённых записей и 1 неверный read-model status.
Все прежние 13 mutants и 14 scenarios сохранены. Stronger mutant
no_effect_witness_ignored по-прежнему пойман положительным control.

PostgreSQL 18.6 по прежнему закреплённому digest, **85.151 с**, wall/monotonic
согласованы, host_suspended=false, cleanup=true, input hashes до/после совпали.
Одноразовый Docker без сети/портов. Setup/timeout/другая причина не kill.
[run1/run.json](SQL-ATTEMPT-REVIEW-FIXES-codex-2026-10-16-evidence/run1/run.json),
[audit.py](SQL-ATTEMPT-REVIEW-FIXES-codex-2026-10-16-evidence/audit.py),
[audit.json](SQL-ATTEMPT-REVIEW-FIXES-codex-2026-10-16-evidence/audit.json).

```sh
python3 -I -B conformance/operationstore/postgresql/check.py --output <новый каталог>
python3 -I -B handoff/SQL-ATTEMPT-REVIEW-FIXES-codex-2026-10-16-evidence/audit.py
```

## Документальные уточнения

CR513-01: в контракте 5.13 больше нет открытого вопроса владельцу по уже
принятому К24. Различены базовый 0e9b83d и additive 002 в cc170b2; указаны
выполненное review контракта/регистрации и саморевью К24. Полная регистрация,
detector/PEP/durable pending не объявлены реализованными. §7/C3, каноническая
identity, принятые К и требования RG-01…06/08 сохранены.

TL-01: README модели явно говорит, что qualified guards в
Prepare/CommitMarker/Consume и incarnation guards в CommitMarker/Consume/
Refuse поглощены отсутствием повторного Open после AnnounceGeneration/Incident.
Внесён факт из независимого review Claude: три копии Registration без этих
guards дают те же 519 192 состояния. Это граница чувствительности, не
доказательство их отдельной необходимости. При requalification нужны новые
mutants. Source/configs/TLC runner неизменны; TLC в этом срезе **не запускался**.
Сверены сохранённые logs/hashes review; прежние прогоны не выдаются за новые.

## Ограничения и следующий шаг

SQL остаётся conformance-миграцией поверх исторических 12.09/28.09 inputs.
Recorded signature check не является криптографией в БД; malicious writer
с собственным receipt и открытые CAS/races/journal projection правила этим
срезом не закрываются. Production registry, qualification и B3 не добавлены.

Срез проверен Codex; независимая перепроверка этих исправлений другим агентом
не заявляется. Следующая безопасная реализация — связь проекции Attempt
с append-only attempt_transitions, отдельными fault/mutant сценариями и
явным transaction contract; её пока нет. Нового коммита в этом срезе не создавал.

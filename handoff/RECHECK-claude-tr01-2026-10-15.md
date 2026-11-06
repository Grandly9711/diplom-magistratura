# Перепроверка Claude: TR-01 (свидетель отправки после смены claim) — 15.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение; файлы Codex не редактировались, старые evidence не перезаписывались.
Основание: [ответ Codex](REVIEW-RESPONSE-codex-tr01-2026-10-15.md) на TR-01 из [моей перепроверки](RECHECK-claude-dispatch-gate-model-2026-10-15.md); [задание Codex](TASK-claude-tr01-sql-gate-review-2026-10-15.md), п.1. SHA-256 проверенных файлов — [tr01-rechecked.sha256](RECHECK-claude-tr01-2026-10-15-evidence/tr01-rechecked.sha256); до и после проверки совпадают.

## Решение

**TR-01 закрыт.**

## Что изменилось

Модель, которую я проверял, восстановлена точно из моей копии в evidence (SHA-256 `95ee05a6…` совпадает с [rechecked.sha256](RECHECK-claude-dispatch-gate-model-2026-10-15-evidence/rechecked.sha256)). [Diff](RECHECK-claude-tr01-2026-10-15-evidence/model-since-recheck.diff) к текущей `DispatchGate.tla` минимален:

- поле истории `claimAtSend` в записи marker: 0 в `NoMarker`, `Send` записывает в него claim, действующий в момент отправки;
- его диапазон в `TypeOK`;
- ложный инвариант `NoSendAfterSupersession`: после отправки `claimAtSend` равен claim, с которым выдан marker;
- комментарий у `Send`: ни close, ни смена claim не пресекают выданный permit.

`claimAtSend` встречается только в этих местах. Ни в одном guard его нет, так что допуск действий он не меняет. README (строки 111, 119–120) называет пятого свидетеля и границу: смена claim, как и close, не пресекает process-local permit; DG-28 разрешает Refused только для Unused, UseAuthorized остаётся в late-set. `check.py` включает `NoSendAfterSupersession` в список свидетелей.

## Проверки

| Команда | Наблюдение |
|---|---|
| `python3 -I -B formal/dispatchgate/check.py --jar /tmp/aprime-tla2tools-1.7.4.jar --output <scratch>/tlc` | exit 0, accepted true: 5/5 базовых конфигураций, 13/13 ослабленных моделей, **5/5 свидетелей** ([run.json](RECHECK-claude-tr01-2026-10-15-evidence/tlc/run.json)) |
| свидетель `NoSendAfterSupersession` в том же прогоне | ожидаемое нарушение именно этого инварианта, трасса **из шести состояний**: Init → Prepare → CommitMarker → Consume → ReplaceClaim → Send, в последнем `claimAtSend = 2` при claim marker 1 ([TLC](RECHECK-claude-tr01-2026-10-15-evidence/tlc/witness-NoSendAfterSupersession.tlc.txt)). Parse error нет |
| **различение порядков**, копия модели: `ReplaceClaim` запрещён, пока у процесса есть permit; инвариант `NoSendAfterSupersession` (`-workers 1 -fp 0 -seed 1`) | **exit 0**, нарушений нет, 1 068 336 различных состояний, очередь исчерпана ([TLC](RECHECK-claude-tr01-2026-10-15-evidence/discrimination/DispatchGate.txt)) |
| та же копия, ложный `NoReplaceAfterSend` | exit 12: порядок **Send → ReplaceClaim** достижим (… Consume → Send → ReplaceClaim, 6 состояний) ([TLC](RECHECK-claude-tr01-2026-10-15-evidence/discrimination/Reach.txt)) |

Две последние строки вместе показывают, что свидетель срабатывает именно на ReplaceClaim → Send. Порядок Send → ReplaceClaim возможен, но инвариант не нарушает. Копия модели и конфиги — в [discrimination/](RECHECK-claude-tr01-2026-10-15-evidence/discrimination/).

Границы прежние: конечные конфигурации, без fairness и SQL, вероятностный риск коллизий fingerprint. Эквивалентность Go/TLA+/SQL не утверждается.

## Следующий владелец

Срез модели gate (Go и TLA+) с моей стороны проверен полностью: GR-01, GR-02, TR-01 закрыты. Коммит — по указанию владельца, в порядке, который предложил Codex (контракт 5.10 → A-15 → gate/TLA+).

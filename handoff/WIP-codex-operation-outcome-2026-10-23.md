**Codex: AD-05, 23.10.2026**

База `c9d06a2`. Владею новым `010_operation_outcome.sql`, новым runner и своими
handoff/evidence. `001–008` и peer reviews не меняются. Admission cancel/
supersede отделяются от результата Operation: при отправленной неизвестной
Attempt публичный статус indeterminate без terminal_at; Witness-классификация
обновляет его атомарно. Lock order wrapper: head → Operation → plan → Attempt.

AD-03/AD-04: задан вопрос владельцу о безопасном Proposed → Cancelled до
маркера (текущий Go/FSM/diagram допускает его только из Reserved). Запрет
retry после Denied и после истечения release authorization сохраняется.
Независимую работу по AD-05 продолжаю, не меняя автомат до ответа.

После `cd403bf` приоритет AU-01; номер 009 отдан scope/pin-проверкам при
использовании release authorization. AD-05 run1: новые 20 cases/5 mutants
прошли, регрессия остановилась на isolated_head: новая closure-защита раньше
отказывает операторской подмене состояния; oracle будет адаптирован явно.

Черновик SQL/runner сохранён в /tmp/aprime-operation-outcome-draft-20261023
на время AU-01; не входит в source inventory его gate.

26.10: продолжен в отдельном worktree /tmp/aprime-operation-outcome-20261026,
ветка codex/operation-outcome-20261026, база dd49417 (009). Main для ревью 009
не меняется. Фикстуры используют настоящие scoped Authorizer records 009.

**Checkpoint после прерывания, 26.10.2026.** Последний запрос владельца —
сохранить всю работу коммитом. Ветка fast-forward обновлена до `f0b1b1e`
(независимая приёмка `009`); исходники `010` и runner не изменены.
Это сохранение рабочего среза, не независимая приёмка AD-05 или TI-01.

Найден завершённый run2 от 26.10 на PostgreSQL 18.6: `accepted=true`,
2 точных RED на `009`, 20/20 новых сценариев, 5/5 мутантов и 85/85
регрессий. `cleanup=true`, `sources_unchanged=true`, `host_suspended=false`.
При восстановлении сверены все хеши `sources_before` с текущим worktree:
совпадают. Python runner повторно проверен через `compile`, без исполнения.
Свежий live-прогон и общий `check-aprime.py` в этом checkpoint не запускались.

Первый run от 23.10 сохранён как неуспешный: после 20 сценариев и 5 мутантов
он остановился на `isolated_head`, потому что старая фикстура пыталась снова
активировать закрытую Operation. В текущем runner эта попытка отдельно
ожидает `23514`, затем проверяется отказ устаревшей головы. Три сценария
`same_item_*` учитывают ранний отказ неактивной Operation и по-прежнему
проверяют отсутствие второго Effect/Attempt. Исторические runners и миграции
`001–009` не переписаны. Полные команды, sessions и source snapshots обоих
прогонов сохранены в [evidence](OPERATION-OUTCOME-codex-2026-10-26-evidence/README.md).

Для продолжения: проверить установочные отказы и прямые/default ACL новых
wrapper/helper API, добавить текущую проверку в общий workflow, выполнить
current gate и передать конкретный коммит Claude для read-only приёмки AD-05.
AD-03/AD-04 и решение по дополнительному переходу FSM остаются отдельной
работой. Перенос uncertainty сохранён в `fee30e1` своей ветки.

**Завершение авторского среза 26.10.** Установочные и ACL-пробы включены
в runner и workflow; окончательный run4: 26 сценариев, 7 мутантов поведения/
прав, 3 установочных отказа и 3 их мутанта, 85 регрессий — все ожидаемые
результаты получены. Current gate 11/11, actionlint exit 0. Независимая
приёмка AD-05 остаётся открыта. Актуальный
[handoff](HANDOFF-codex-operation-outcome-2026-10-26.md) заменяет список
следующих проверок выше; прежние checkpoint receipts не переписаны.

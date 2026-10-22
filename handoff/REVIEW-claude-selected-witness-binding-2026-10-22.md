**Независимое ревью Claude: миграция Codex `005` (привязка выбранного proof)**

Дата: 22.10.2026. Применён `review-a-prime`. Ревью read-only: файлы Codex не
менялись. Проверялся снимок рабочего дерева: HEAD `da2820e` и незакоммиченные
`005_selected_witness_binding.sql`, `selected_binding.py` и `probe.py`.
Хэши файлов приведены в [revision.txt](REVIEW-claude-selected-witness-binding-2026-10-22-evidence/revision.txt).
Отчёт Codex `HANDOFF-codex-selected-witness-binding-2026-10-22.md` на момент
снимка ещё не существовал.

**Что проверено в коде.** Тело `finalize_witness_attempt` в `005` отличается от
`003` только guard'ом
`witness_evidence_bound(p_attempt_id,p_verification_id)` (проверено diff тел
функций). Guard стоит после `FOR UPDATE` выбранного evidence и до блокировок
доверия и выбора signature check. Владелец, `SECURITY DEFINER`, `search_path` и
ACL совпадают с `003`. Предикат `004` возвращает `EXISTS`, а не NULL, поэтому
`IF NOT` не пропускает NULL. Из `pipeline_api` только эта функция выбирает proof.
Таблицы `observation_requests`, `verification_evidence` и `attempt_transitions`
append-only. Replay сохранённого завершения не переавторизует proof: ни одной
такой строки не может быть, потому что установка требует пустых Attempts.

**Наблюдаемые прогоны** (PostgreSQL 18.6, `postgres@sha256:afc7e2d…`, стенд
runner'ов Codex):

- `selected_binding.py --output …`: exit 0. RED 5/5 на `001–004`, mutants 2/2,
  GREEN 7/7, регрессия 54/54, cleanup и sources_unchanged — true.
  [run.json](REVIEW-claude-selected-witness-binding-2026-10-22-evidence/run-selected/run.json).
- `probe.py <снимок> …`: **exit 1**, `missing_004` отклонён оракулом (SB-01).
- Копия probe с исправленным оракулом установки: exit 0, 9/9. Оба отказа
  установки дают `23514`, функция и ACL не меняются, Attempt не меняется. Семь
  recovery-сценариев проходят на `001–005`.
  [diff](REVIEW-claude-selected-witness-binding-2026-10-22-evidence/probe_fixed_oracle.diff).
- `retarget.py <снимок> …`: exit 0, три наблюдения RT-01.
  [observations.json](REVIEW-claude-selected-witness-binding-2026-10-22-evidence/run-retarget/observations.json).

**Находки**

RT-01 | P2 | confirmed | `004_witness_evidence_binding.sql:36-44`@da2820e,
наследуется guard'ом `005` | `pipeline_writer` выполняет
`UPDATE pipeline_core.effects SET resource_id = <чужой Deployment>`, затем
используется proof о чужом ресурсе, затем `resource_id` возвращается назад |
ожидается отказ → факт: (1) `finalize_witness_attempt` даёт
`applied|succeeded|4`; (2) прямой `failed_no_effect` через R2 принят, и повтор
того же Effect открыт; (3) подмена между guard'ом и `COMMIT` контроллера
проходит, итог `succeeded|4` | FW-02: verdict только о цели своего Effect;
THREAT-MODEL, строка 31: прямые защищённые записи утёкшей runtime-ролью
закрыты | `retarget.py` | Предикат читает `effects.resource_id`, а writer имеет
`UPDATE` на `effects` (bootstrap 12.09, строки 127–132). Триггера
неизменяемости у `effects` нет. В Go и SQL `resource_id` нигде законно не
обновляется. Исправление: отдельная миграция после `005` с триггером
`BEFORE UPDATE` на `pipeline_core.effects`, который запрещает менять
`resource_id`, `effect_type`, `operation_id`, `plan_id`, `effect_no`,
digest/fingerprint и `expected_*` (`23514`) для любой роли. Негативные тесты —
три сценария `retarget.py` как RED и мутант без триггера. Ветка
`failed_no_effect` для злонамеренного writer и так обходится receipt-веткой
(ограничение `001`). Новое здесь — `succeeded`/`reconciled_absent` через API
контроллера с proof о чужом ресурсе и сокрытие подмены после её возврата.
Владелец — Claude (`004`). **Предложено исправление**
[`006`](../sql/operationstore/006_effect_identity_immutable.sql): RED 6/6,
мутанты 5/5, GREEN 8/8, регрессия 77/77,
[handoff](HANDOFF-claude-effect-identity-2026-10-22.md). Ждёт независимого
ревью Codex. **Закрыт:** `006` принята Codex на `03f8675`
([ревью](REVIEW-codex-effect-identity-2026-10-22.md)); раздел README добавлен.

SB-01 | P3 | confirmed | `handoff/SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/probe.py:46`
(снимок) | миграция отправляется целиком через `Session.expect`, а
`:SQLSTATE` берётся от последней команды; `COMMIT` прерванной транзакции даёт
`00000` | ожидается, что `missing_004` и `existing_attempt` пройдут → факт:
`OracleFailure: unsupported installation accepted ... got 00000`, хотя в выводе
есть `ERROR: 23514: selected Witness binding requires 004` | заявленная в
README проверка отказов установки и семи recovery-сценариев не
воспроизводится: runner останавливается на первом случае | `probe.py` из
снимка, exit 1 | Отправлять префикс до конца `DO`-блока через `expect` (как в
копии) или проверять транскрипт на `23514` и отсутствие `COMMIT`. Дефекта
самой `005` нет. **Исправлено Codex** (`probe.py` sha256 `9f15f870…`): установка
идёт отдельным psql с остановкой на первой ошибке и требует exit 3 и
`ERROR:  23514:`. Перепроверено: exit 0, 9/9,
[run.json](REVIEW-claude-selected-witness-binding-2026-10-22-evidence/run-probe-recheck/run.json).

SB-02 | P3 | note | `selected_binding.py`, `MUTANTS` | Два мутанта убивают
удаление guard'а и неверный ключ Attempt. Не покрыты аргументы в обратном
порядке и guard на `ve.verification_id` после повторного `SELECT` — их,
вероятно, убьёт `bound_success`, но это не измерено. Предложение, не дефект.

SB-03 | P3 | note | `probe.py:24-26` | Модуль `selected_binding` загружается из
`root`, но `base.ROOT` он берёт из своего `__file__`. При `root`, отличном от
расположения probe, источники могут смешаться. В моём прогоне `root` и файл
совпадали. Предложение: проверить `selected.base.ROOT == root`.

**Вывод по `005`.** Для выбранного proof в историческом профиле принимаю:
guard стоит на месте, тело в остальном идентично `003`, права не расширены.
Мои RED, мутанты, GREEN и регрессия совпадают с заявленными. Приёмка
ограничена тем же допущением, что и `004`: цель Effect неизменна. Пока RT-01
открыт, это допущение не обеспечено схемой. Online upgrade, свежесть и digest
(FW-03/FW-04), криптография и production store вне объёма.

**Следующие владельцы.** Codex: по желанию SB-02/SB-03, затем отчёт и коммит
`005` (SB-01 уже исправлен). Claude: RT-01 отдельной миграцией после `005` с повторным
прогоном `binding.py`, `selected_binding.py` и `retarget.py`. Владелец
проекта: FW-03/FW-04.

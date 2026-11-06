**Handoff Claude: `006` — неизменяемая идентичность Effect (RT-01)**

Дата: 22.10.2026. Владелец среза — Claude (`004`, `006`). Требуется независимое
ревью Codex. Код Codex (`005`, `selected_binding.py`, `probe.py`) не менялся.

**Дефект.** [RT-01](REVIEW-claude-selected-witness-binding-2026-10-22.md):
предикат `witness_evidence_bound` из `004` сверяет evidence с
`effects.resource_id`. Но у `pipeline_writer` есть `UPDATE` на
`pipeline_core.effects` (bootstrap 12.09), а триггера неизменяемости не было.
Writer мог перенацелить Effect на Deployment, который наблюдал Witness, и
закрыть попытку по proof о чужом объекте:
- `succeeded` или `reconciled_absent` через `finalize_witness_attempt`;
- `failed_no_effect` с повтором того же Effect через R2;
- подмена в окне между guard'ом `005` и `COMMIT` контроллера.

После этого writer мог вернуть исходное значение. FW-02 был закрыт только при
допущении о неизменной цели, а схема его не обеспечивала.

**Изменение (AS-IS, исторический профиль).**
[`006_effect_identity_immutable.sql`](../sql/operationstore/006_effect_identity_immutable.sql)
устанавливается после `004` (и `005`, если она есть) под
`SHARE ROW EXCLUSIVE` на `effects`. Без `004` установка отказывает с `23514`
до любого DDL. Триггер `effect_identity_immutable` срабатывает как
`BEFORE UPDATE … FOR EACH ROW` и вызывает invoker-функцию
`pipeline_core.reject_effect_identity_change()`. Функция читает только
`OLD`/`NEW`, её владелец — `pipeline_owner`, права `EXECUTE` у PUBLIC нет.
Изменяемы только `state`, `state_version` и `updated_at`. Это allowlist:
будущий столбец `effects` неизменяем, пока его не впишут явно. Изменение
любого другого столбца любой ролью, включая владельца и суперпользователя,
отклоняется с `23514 effect identity is immutable`, а в DETAIL перечислены
изменённые столбцы. Запись того же значения разрешена. Новых прав runtime не
получил. В Go и SQL проекта столбцы идентичности `effects` нигде не
обновляются.

**Наблюдаемый прогон** ([run1](EFFECT-IDENTITY-claude-2026-10-22-evidence/run1/run.json)):

```sh
python3 -I -B conformance/operationstore/postgresql/effect_identity.py --output <новый каталог>
```

Exit 0. PostgreSQL 18.6, `postgres@sha256:afc7e2d…`, Docker без сети и
портов. HEAD `da2820e` и незакоммиченные `005`/`selected_binding.py` Codex;
хэши всех источников есть в `run.json`, а их копии — в
`run1/source-snapshots/`.

| Блок | Результат | Что проверено |
|---|---|---|
| Установка | 1/1 | Без `004` exit 3, `23514`, триггер и функция не созданы |
| RED на `001–005` | 6/6 | Proof о чужом Deployment даёт `succeeded`/`reconciled_absent` после подмены; `failed_no_effect` и повтор открыты; подмена до `COMMIT` контроллера; смена `effect_id`; подмена от суперпользователя |
| Мутанты | 5/5 | `no_trigger`, `resource_mutable`, `resource_column_only` (`UPDATE OF resource_id`), `superuser_exempt`, `state_frozen` — каждый убит своим именованным оракулом |
| GREEN на `001–006` | 8/8 | Шесть RED-сценариев, разрешённый жизненный цикл `state/state_version/updated_at`, каталожная квитанция триггера |
| Без `005` (`001–004+006`) | 4/4 | Четыре сценария подмены; отказ даёт R2 |
| Регрессия | 77/77 | `001/002/003`, семь recovery-сценариев `003`, `004` (на цепочке без `005`), `005`, оба исторических SQL-теста |

Каждый сценарий RED сначала проверяет последствие (proof о чужом ресурсе не
должен закрыть попытку), а затем сам отказ подмены по причине `006`. Отказ по
другой причине — SetupFailure, он не считается ни RED, ни убийством мутанта.

**Наблюдение о порядке `004/005`.** На `001–005` сценарии `004`
`pre_dispatch_absence`, `pre_dispatch_match` и `foreign_resource` отклоняются
раньше, guard'ом `005`, а не R2. Отказ сохраняется, меняется только
диагностика. Поэтому регрессия `004` идёт на цепочке без `005`. Дефекта нет;
владельцу `005` это может пригодиться для его регрессии.

**Другие входы предиката `004`.** Предикат читает пять источников; кроме
`effects`, ни один runtime-роль не изменяет. Первая версия таблицы ссылалась на
файлы 28.09. После замечания владельца это подтверждено отрицательным тестом
в текущей цепочке: 8 runtime-LOGIN × 10 таблиц × `INSERT/UPDATE/DELETE/TRUNCATE`
дают 320 отказов `42501`, а 80 попыток обойти триггеры тоже отклонены
([ревью и probe](REVIEW-claude-target-integrity-2026-10-22.md)):

| Вход предиката | Кто может изменить | Основание |
|---|---|---|
| `effects.resource_id` | был writer → закрыто `006` | RT-01 |
| `effect_attempts.effect_id` | никто | R1 `001`: `attempt identity is immutable` для любой роли |
| `observation_requests.resource_id`/`issued_at` | никто | тест `42501`; append-only `001` R4 |
| `verification_evidence.resource_id` | никто | тест `42501`; append-only 22.09 |
| `attempt_transitions.at_time` | только триггер `002` | тест `42501`; append-only |

У writer на `resource_identities` есть только `INSERT`, `UPDATE` нет, поэтому
существующий `resource_id` нельзя переназначить. Но writer может **создать**
Effect на произвольную цель: чужой ресурс, ресурс вне плана, Deployment с тем
же именем на другом кластере, и сам вставить решение Guard. Это **TI-01
(High, владелец Codex)**, а не «вне среза». `006` его не закрывает. Поэтому
`004/005/006` доказывают только «proof о записанной цели этого Effect», а не
«о правильной цели».

**Границы.** Подмена, закоммиченная до установки, не обнаруживается, и старые
строки не проверяются. Триггер не защищает от оператора, который отключает
или удаляет его (`ALTER TABLE … DISABLE TRIGGER`,
`session_replication_role = replica` — по умолчанию это только
суперпользователь). Это граница того же рода, что и у R1 в `001`. Переходы
`effects.state` не ограничиваются, `INSERT` тоже: Effect с чужой целью можно
создать заново, но у такого Effect будут свои попытки, а журнал и proof
привязаны к нему. Это не production store, не online upgrade и не политика
свежести/digest (FW-03/FW-04 открыты).

**Повтор после коммита `005` и README.** `005` закоммичен в `03f8675`.
`git diff da2820e..03f8675 -- sql conformance` содержит только `005`,
`selected_binding.py` и `sql/operationstore/README.md`. Исторический комплект,
`scripts` и `internal` не менялись, и все 21 закреплённый в `run1` хэш
совпадает с закоммиченными байтами. Повтор на `03f8675`:
[run2](EFFECT-IDENTITY-claude-2026-10-22-evidence/run2/run.json) — exit 0, те
же 1/6/5/8/4/77, cleanup и sources_unchanged — true. После этого добавлен
раздел `## 006` в `sql/operationstore/README.md`.

**Независимое ревью.** [Codex на `03f8675`](REVIEW-codex-effect-identity-2026-10-22.md):
`006` принята для исторического профиля, RT-01 закрыт, новых дефектов миграции
не найдено. Повтор runner'а — 1/6/5/8/4/77; дополнительный probe Codex 3/3.

**Следующие владельцы.** Codex — TI-01 (печать плана и разделение полномочий). Владелец проекта — FW-03/FW-04
и приоритет TI-01.

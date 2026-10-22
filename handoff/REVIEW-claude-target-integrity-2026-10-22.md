**Ревью Claude: права, обход триггеров и подлинность цели Effect**

Дата: 22.10.2026. Применён `review-a-prime`. Перепроверены три вывода из
[handoff `006`](HANDOFF-claude-effect-identity-2026-10-22.md) по замечаниям
владельца проекта. Код Codex не менялся.

Стенд — одноразовая PostgreSQL 18.6 (`postgres@sha256:afc7e2d…`, контейнер
`aprime-opstore-*` без сети и портов, база `case_*`). Цепочка та же, что
поднимают runner'ы operationstore: `check.py` грузит исторический комплект
(`BASE_FILES`: схема 12.09, роли, research, Witness 22.09 и 28.09) и поверх
него ставит `001–006`. Это HEAD `da2820e` плюс незакоммиченные `005` и `006`;
хэши всех прочитанных источников есть в `run1/run.json` (`sources_before`
равно `sources_after`).

```sh
python3 -I -B handoff/REVIEW-claude-target-integrity-2026-10-22-evidence/probe.py . <новый каталог>
```

Exit 0, cleanup — true, пустых `not_refused` нет.
[run.json](REVIEW-claude-target-integrity-2026-10-22-evidence/run1/run.json),
[SQL-транскрипт](REVIEW-claude-target-integrity-2026-10-22-evidence/run1/sessions.json).

**1. Права на записи Witness в текущей цепочке.** Замечание верное:
`START-HERE.md` говорит, что комплект 28.09 не слит в новую базовую схему A′,
поэтому ссылка на файл сама по себе ничего не доказывает. Стенд operationstore
сознательно стоит на этом историческом комплекте (заголовок `001`). Где
определены таблицы цепочки:

| Таблица | Определена в | Владелец |
|---|---|---|
| `observation_requests`, `witness_keys` | Witness 22.09 | `pipeline_owner` |
| `evidence_signature_checks`, `witness_trust_events` | Witness 28.09 | `pipeline_owner` |
| `verification_evidence`, `attempt_transitions`, `trust_state`, `store_metadata` | схема 12.09 | `pipeline_owner` |
| `observation_request_answers` | `001` | `pipeline_owner` |
| `witness_finalizations` | `003` | `pipeline_owner` |

В `001–006` эти таблицы заново не создаются. Отрицательный тест:

- 8 runtime-LOGIN (writer, controller, witness, executor, reader, auditor,
  backup, incident_responder);
- 10 таблиц выше;
- `INSERT … DEFAULT VALUES`, `UPDATE … SET … = DEFAULT WHERE false`,
  `DELETE … WHERE false`, `TRUNCATE`, каждая в `BEGIN/ROLLBACK`.

Все 320 попыток получили `42501`: 128 — по ACL таблицы, 192 — по отсутствию
`USAGE` на схему. Полная матрица `INSERT/UPDATE/DELETE/TRUNCATE` по всем
таблицам `pipeline_*` сохранена в `write_privilege_matrix`. Вывод «runtime не
пишет в Witness-таблицы» теперь опирается на этот тест в текущей цепочке.
Вложенные PG-модули (`attemptpg`, `initialpg` и другие) и будущая схема A′
не проверялись.

**2. TI-01 — подмена цели при создании Effect.** Отдельная находка, владелец
Codex.

TI-01 | High (P1) | confirmed | схема 12.09 `effects`/`plan_resources`/
`resource_identities`, bootstrap 12.09 (`GRANT INSERT ON ALL TABLES IN SCHEMA
pipeline_audit`, `INSERT` на `pipeline_core.*`)@da2820e+`001–006` | три трассы
ниже, каждую ведёт только `pipeline_writer`, а контроллер и Witness честные |
ожидается отказ → факт `00000` и `applied|succeeded|4` | цель Effect — ресурс
принятого плана в кластере сессии этого плана; решение Guard исходит не от
writer | `probe.py`, `target_integrity` | ниже.

Трассы на `001–006`:

1. **Effect вне плана.** Writer вставляет `resource_identities` (тот же
   кластер, Deployment `victim-app`), затем `effects` с `plan_id` принятого
   плана `…403`, где этого ресурса нет. Дальше он же вставляет Attempt и
   **решение Guard `allow`** (`INSERT` в `pipeline_audit.guard_decisions`
   разрешён). Попытка проходит `reserved → executing → verifying`, Witness
   честно наблюдает `victim-app`, `finalize_witness_attempt` возвращает
   `applied|succeeded|4`. Привязка `004/005/006` формально выполнена, но цель
   произвольная.
2. **Дописывание в принятый план.** `INSERT INTO plan_resources` в
   существующий план `…403` принят. `UPDATE` запрещён (`42501`), но для
   расширения списка ресурсов хватает `INSERT`.
3. **Тот же Deployment на другом кластере.** Writer вставляет
   `cluster_identities` с другим identity digest, затем `resource_identities`
   `deployments/test-ns/test-app` в этом кластере (уникальность есть только
   внутри кластера). Effect на этот ресурс внутри плана, чья `kube_session`
   относится к кластеру `…301`, тоже проходит до `applied|succeeded|4`.
   Ничто не связывает кластер ресурса с кластером сессии плана.

Почему одного составного FK мало: у writer есть `INSERT` на `accepted_intents`,
`deployment_plans`, `plan_resources`, `kube_sessions`, `cluster_identities` и
`guard_decisions`. FK `effects(plan_id, resource_id) → plan_resources` writer
обойдёт, создав новое намерение и план с чужим ресурсом. В историческом
профиле `pipeline_writer` и есть рабочая роль Controller, поэтому утечка writer
равна компрометации Controller. THREAT-MODEL (строка 31) требует проверять
каждую capability отдельно, поэтому High.

Предлагаемое исправление (TARGET, по шагам):

- составной FK `effects(plan_id, resource_id) → plan_resources(plan_id,
  resource_id)`;
- запечатывание плана: `deployment_plans` и `plan_resources` вставляются
  только через API владельца, `inventory_digest` вычисляется в БД по строкам
  `plan_resources`, после запечатывания вставки и изменения отклоняются для
  всех ролей;
- принятие намерения и плана — полномочие вне writer (отдельная роль или
  проверенная подпись), иначе печать ставит тот же writer;
- кластер ресурса равен кластеру `kube_session` плана (FK или триггер через
  `kube_sessions`); `cluster_identities` регистрирует не writer;
- `guard_decisions` пишет только Guard-роль или API, решение привязано к
  `plan_digest`/`action_digest` конкретного Effect.

Отрицательные тесты: Effect с ресурсом вне плана; `INSERT` в `plan_resources`
после печати; новое намерение или план от writer; ресурс с тем же именем на
другом кластере; решение Guard от writer. Для каждого — RED на текущей цепочке
(трассы `probe.py`) и мутант без соответствующего ограничения.

Следствие для формулировок: `004/005/006` доказывают «proof о записанной цели
этого Effect», а не «о правильной цели». Заявление о FW-02/RT-01 сужено
соответственно, см. исправленный handoff `006`.

**3. Обход триггеров.** Для тех же 8 LOGIN выполнены 10 команд, всего 80
попыток, все получили `42501`:

- `SET session_replication_role = replica`, `set_config(…)` и
  `ALTER ROLE CURRENT_USER SET …` → «permission denied to set parameter»;
- `ALTER TABLE … DISABLE TRIGGER` на `effects` (именно
  `effect_identity_immutable`), `effect_attempts` (`USER` и `ALL`),
  `attempt_transitions` и `verification_evidence` → «must be owner of table»
  или отказ по схеме;
- `CREATE TRIGGER` на `effects`, то есть попытка поставить свой BEFORE-триггер
  после `006` → «permission denied»;
- `SET ROLE pipeline_owner` → «permission denied to set role».

Каталог по каждой LOGIN:
- атрибуты `rolsuper/rolbypassrls/rolcreaterole/rolcreatedb/rolreplication` —
  все `f`;
- членство только в своей группе;
- нет объектов в `pipeline_*` во владении самой LOGIN или её ролей;
- нет `TRIGGER` ни на одной таблице `pipeline_*`;
- нет `CREATE` ни на одной схеме;
- `has_parameter_privilege(…, 'session_replication_role', 'SET')` — `f`;
- `pg_parameter_acl` пуст.

Граница: суперпользователь-оператор и владелец `pipeline_owner` (через
migrator) могут отключить триггеры. Это та же операторская граница, что и у
`001`.

**Прогон `006`.** Хэшей мало, согласен. Порядок после коммита `005`:

1. `git diff da2820e <новый HEAD> -- sql conformance`. Ожидаются только
   `005`, `selected_binding.py`, `006`, `effect_identity.py` и
   `sql/operationstore/README.md`, причём байты первых четырёх должны
   совпадать с закреплёнными в `run1`. Любой другой файл, например роли или
   иная миграция цепочки, означает, что прогон устарел.
2. Независимо от результата сравнения — повторный прогон `effect_identity.py`
   и этого `probe.py` на новом HEAD на одноразовой PostgreSQL (около 80 с).
3. Только после этого — раздел `## 006` в README.

**Выполнено на `03f8675`.** Diff `sql conformance` — только `005`,
`selected_binding.py` и README; исторический комплект, `scripts` и `internal`
не менялись; 21 закреплённый хэш совпал. Повторы на этом HEAD:
- `effect_identity.py` — exit 0, 1/6/5/8/4/77;
- этот probe — exit 0, 320 и 80 отказов `42501`, трассы TI-01 снова дают
  `applied|succeeded|4`
  ([run2](REVIEW-claude-target-integrity-2026-10-22-evidence/run2/run.json)).

Раздел `## 006` в README добавлен.

**Следующие владельцы.** Codex — TI-01: проектирование печати плана и
разделение полномочий, затем RED, мутанты и регрессия. Владелец проекта — приоритет
TI-01 относительно переноса uncertainty.

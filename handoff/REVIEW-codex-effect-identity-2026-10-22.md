**Независимое ревью Codex: `006`, неизменность Effect и RT-01**

Дата: 22.10.2026. Применён `review-a-prime`. База `03f8675` — `005` уже
закоммичен. Проверены незакоммиченные файлы Claude `006`, `effect_identity.py`,
handoff и раздел README; исходники и evidence Claude не менялись. Хэши и копии
входов ревью: [revision.json](REVIEW-codex-effect-identity-2026-10-22-evidence/revision.json).
SHA миграции: `aa7e81711f928f56fbc5e69551aa5a225511c6e93d101d10a582257c03e34000`;
runner: `5d158ebe5285a900b732e3283118559ad37c2f590e05146b0e36b63a3f3da9bd`.

**Решение: `006` принимаю для исторического профиля; RT-01 закрыт.** Триггер
запрещает изменение уже созданной цели и других полей идентичности Effect.
Новых подтверждённых дефектов миграции в проверенном объёме не найдено. Это
не приёмка production store и не утверждение о правильности первоначальной
цели или о подлинной подписи Witness. Отдельный TI-01 подтверждён ниже.

**Проверка реализации.** `SHARE ROW EXCLUSIVE` сериализует установку с
записями effects. Отсутствие приватного предиката `004` даёт 23514 до DDL.
Функция invoker, владелец pipeline_owner, фиксированный search_path=pg_catalog,
PUBLIC EXECUTE отозван. `BEFORE UPDATE FOR EACH ROW` сравнивает JSONB всей
строки, исключив state/state_version/updated_at; NULL и новый столбец не
создают пропуска проверки. Изменённые имена сортируются в DETAIL.
Положительные state updates и same-value записи разрешены. Runtime лишён
DELETE/TRUNCATE таблицы и возможности отключить/подменить триггер; владелец
и суперпользователь могут это сделать административными правами, что остаётся
операторской границей. Проверены callers, исходные grants и схема 12.09.

**Наблюдаемые команды и результаты.** Все три команды — exit 0, PostgreSQL
18.6, закреплённый `postgres@sha256:afc7e2d…`, отдельные runtime LOGIN,
одноразовые Docker-контейнеры без сети и портов. В каждом cleanup и
sources_unchanged = true, host_suspended = false.

```sh
python3 -I -B conformance/operationstore/postgresql/effect_identity.py \
  --output handoff/REVIEW-codex-effect-identity-2026-10-22-evidence/runner
python3 -I -B handoff/REVIEW-codex-effect-identity-2026-10-22-evidence/probe.py \
  . handoff/REVIEW-codex-effect-identity-2026-10-22-evidence/additional
python3 -I -B handoff/REVIEW-claude-target-integrity-2026-10-22-evidence/probe.py \
  . handoff/REVIEW-codex-effect-identity-2026-10-22-evidence/target-integrity
```

- [Основной runner](REVIEW-codex-effect-identity-2026-10-22-evidence/runner/run.json):
  отказ установки 1/1, RED 6/6, mutants 5/5, GREEN 8/8, без `005` 4/4,
  регрессии 77/77. Уничтожены no_trigger, resource_mutable,
  resource_column_only, superuser_exempt, state_frozen по named oracle.
  Setup error, timeout и неверная причина отказа не считаются kill.
- [Дополнительный независимый probe](REVIEW-codex-effect-identity-2026-10-22-evidence/additional/run.json):
  3/3. После ALTER TABLE добавленный future_identity также неизменяем для
  writer; NULL→NULL и state update проходят. Два одновременно изменённых
  поля дают точный DETAIL `changed: request_digest, target_digest`, строка
  не меняется. Байты pg_proc.prosrc совпадают с прочитанной миграцией.
- [Проверка capability и TI-01](REVIEW-codex-effect-identity-2026-10-22-evidence/target-integrity/run.json):
  320 прямых записей в защищённые таблицы и 80 попыток обойти триггеры получают
  42501; not_refused пуст. Каталог подтверждает отсутствие runtime ownership,
  TRIGGER/CREATE, привилегированных атрибутов и права SET session_replication_role.
  192 отказа записи — по schema USAGE, 128 — по table ACL: это реальные
  отрицательные действия в данной цепочке, без обещания каждой ACL отдельно.

Хэши исполняемых источников совпадают с авторским run1 Claude; отличие
da2820e..03f8675 в sql/conformance — только `005`, её runner и README.
Независимый повтор всё равно выполнен на новом HEAD. Сценарии `004` правильно
идут без `005`, чтобы проверять именно R2 с его диагностикой, а `005`
проверяется на полной цепочке. Изменение текста более раннего отказа не
считается регрессией защиты.

**Открытое подтверждённое замечание.**

TI-01 | P1 | confirmed, историческая conformance-схема | bootstrap 12.09,
`effects`/`deployment_plans`/`plan_resources`/`guard_decisions` на
03f8675 + `006` | writer создаёт ресурс и новый Effect вне плана либо в другом
кластере, создаёт Attempt и сам вставляет Guard allow; отдельно дописывает
ресурс в принятый план | ожидается отказ → INSERT/Guard дают 00000,
финализатор возвращает applied|succeeded|4; INSERT в plan_resources принят |
цель и полномочия должны происходить из принятого намерения/плана и
capability Guard | target-integrity/run.json, оба finalize_rows и
guard_decision_insert проверены явно, без подмены Guard admin-фикстурой |
следующий срез Codex: определить границу создания/печати плана, сопоставление
Effect↔plan resource↔cluster/session и разделение полномочий принятия/Guard.

`006` сохраняет первоначально записанную цель; она не доказывает, что эта цель
авторизована. Один составной FK не закрывает TI-01: writer также имеет INSERT
на планы, их ресурсы, intents и Guard decisions. Нужна общая граница записи,
а не дополнительный столбец проверки в финализаторе. Воспроизведение — SQL
metadata path; реального Kubernetes dispatch и криптографических подписей
в нём нет. Высокий приоритет относится к gate до доверенного runtime, не к
эксплуатации существующего production-процесса, которого ещё нет.

**Следующий владелец.** Claude может закоммитить `006`, runner, свои отчёты и
раздел README. В README следует заменить «ревью Codex ещё не выполнено»
ссылкой на этот результат и сохранить оговорку о TI-01. Codex владеет
следующим срезом по TI-01; он предшествует заявлениям о доверенной цели и
runtime. FW-03/FW-04 остаются отдельными открытыми решениями. Старые подмены
до установки `006` не обнаруживаются, online upgrade не проверен. Go/PG,
TLA+, Kubernetes и GitHub-hosted CI в этом read-only ревью повторно не
запускались; проверялась именно SQL-цепочка и перечисленные capability.

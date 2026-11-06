# SQL-срез Codex: общий барьер marker/close

Дата: 16.10.2026. Skill: `implement-a-prime`. Основание — принятое решение о
PostgreSQL gate, спецификация ред. 4 и
[SQL acceptance map Claude](SQL-GATE-ACCEPTANCE-claude-2026-10-15.md).
Владелец: «продолжай, claude делает коммиты». Codex ничего не коммитил.
Работа начата при HEAD `9129ace`; во время среза Claude зафиксировал предыдущую
приёмку: `3856c90` контракт 5.10, `5fd9ba1` A-15, `fe0eb1e` gate Go/TLA+.
Новый SQL-пакет не входит в эти коммиты и ожидает независимого ревью.

История ниже описывает исходный срез 17/7. Он рассмотрен Claude без blockers;
[SG-01/02](REVIEW-RESPONSE-codex-sql-sg01-sg02-2026-10-16.md) воспроизведены и
исправлены (21/10). По следующему поручению владельца добавлены К22/К23:
**текущий срез — [отдельный handoff](HANDOFF-codex-dispatch-gate-roster-2026-10-16.md),
38/38 baseline и 20/20 мутантов, ожидает независимого review.** Исторические
evidence 17/7 и 21/10 не перезаписаны.

## Результат

**Реализовано и TESTED:** изолированное SQL-ядро с двумя функциями marker/close,
общим PostgreSQL row lock до COMMIT, scope/claim/SESSION_USER проверками,
атомарным marker/initial Unused/hold/проекцией и closure checkpoint.

**Финальный прогон PostgreSQL 18.6: 17/17 baseline PASS, 7/7 ослабленных SQL
вариантов пойманы своими oracle, exit 0, cleanup true.** 17,155 с wall и
monotonic, suspension не обнаружен. Прогон 1 принят (15/15 и 7/7);
прогон 2 добавил два scope, backend disconnect и owner update/truncate history
(17/17, 7/7). Финальный прогон 3 повторён после исправления cleanup runner;
все три evidence сохранены отдельно.

**Это conformance kernel с synthetic preparation, не готовый production
OperationStore и не Go adapter.** Runtime/CLI не подключён. Полная DG/AC/CT/B3
приёмка остаётся открытой; B3 выключен. Новых admission-проб здесь нет.

## Файлы и договор

- [roles.sql](../sql/dispatchgate/roles.sql): NOLOGIN owner и раздельные
  capability группы executor/platform, без runtime credentials.
- [001_gate.sql](../sql/dispatchgate/001_gate.sql): state/API schemas,
  FK scope → registered physical cluster, identity/authority/claim/preparation
  fixtures, marker/use/hold/closure history, две SECURITY DEFINER функции.
- [README / SQL-контракт](../sql/dispatchgate/README.md): аргументы, роли,
  порядок locks, SQLSTATE, transaction profile, ограничения и воспроизведение.
- [check.py](../conformance/dispatchgate/postgresql/check.py): Python stdlib,
  новый изолированный Docker PostgreSQL, реальные LOGIN-сессии,
  наблюдаемые lock barriers, RED mutants → GREEN baseline и обязательная очистка.

Gate при первичном создании default closed. Ни runtime enrollment, ни функции
Open нет. Qualified Open(P0), claims, immutable synthetic preparation и
reservation ставит привилегированный fixture. API не принимает новое body или
allow flag, но реальных Guard/trust/release verifiers здесь ещё нет.

`commit_marker` блокирует store SHARE → cluster gate UPDATE → claim → prepared
Attempt → reservation. Номер marker и use-ledger назначаются транзакционно,
без sequence/MAX старого snapshot. Начальный use event, hold, dispatch
projection и counter updates находятся в одной транзакции. При error/rollback
или backend disconnect до COMMIT не остаётся их частичной записи.

`close_for_change` имеет отдельную platform authority; блокирует тот же parent,
проверяет P0/generations и записывает Quiescing с checkpoint после ожидания.
Marker первым входит в cutoff; close первым исключает новый marker. Stage CAS
не меняется при marker, поэтому close видит ожидаемую stage version и новый tail.

Возврат функции внутри BEGIN **ещё не подтверждает COMMIT**. Будущий adapter
должен дождаться успешного COMMIT до application receipt. Exact replay —
исторические metadata, не grant. Consume/Refused и I/O этим API не выдаются.

## Решения по открытым вопросам acceptance map

**§4.1, worker authority:** отдельный DB LOGIN на worker principal; защищённый
`SESSION_USER → WorkerID/purpose/scope` binding. Общий executor group EXECUTE
не аутентифицирует holder. Подстановка WorkerID или GUC, чужой scope и
непровиженный LOGIN отвергаются. Production certificate enrollment и mTLS
не реализованы: test stand использует local trust в контейнере без сети.

**§4.2, физический кластер:** fixture-installed UUID регистрации — FK parent
gate и C3 uniqueness `(store, domain, physical cluster UUID, namespace, deployment)`.
Endpoint assertions не ключуют scope/gate. Это структура ключей,
не доказанный roster/TLS resolver. Claude может после ревью синхронизировать
свой эскиз §7 контракта; Codex его не редактировал.

**§4.3/4.4:** exclusive parent row lock сохранён, COMMIT контролирует caller.
Throughput/оптимизация locks не измерялись и не являются результатом среза.

SQLSTATE: `PGA01` conflict, `PGA02` history, `PGA03` authority, `42501` PostgreSQL
grants. Остальные ошибки не скрываются. READ COMMITTED/primary/read-write,
`synchronous_commit=on`, `fsync=on`; lease проверяется clock_timestamp после
ожидания locks. Это не приёмка B13 или durability/failover topology.

## Наблюдённая приёмка

| Сценарий | Наблюдение |
|---|---|
| SQL-01 marker → close | После возврата marker-функции close ждёт до COMMIT; новый marker/use входят в cutoff |
| SQL-02 close → marker | Marker ждёт close COMMIT, затем PGA01; marker/use/hold/projection/counters не меняются |
| Rollback marker | Close после ожидания получает cutoff 0; номер не расходуется |
| Hold INSERT fault | CHECK violation 23514 откатывает всю marker-транзакцию |
| SQL-06 grants | Прямые DML/DDL/history mutation, чужой EXECUTE, owner/SESSION AUTHORIZATION недоступны runtime |
| SQL-06 identity | Worker A не может выдавать себя за текущий worker B, даже при правильном новом epoch и caller GUC |
| Immutable inputs | Отвергнуты чужие store/gate, schema/canonical versions, claim/gate/admission/Operation/Effect versions, command/Guard/reservation refs и NULL |
| Historical replay | Те же receipt, без новых событий/hold; изменённый payload и второй change отвергнуты |
| Lease после ожидания | Lease истёк, хотя transaction start раньше expiry; marker PGA01 |
| SQL-07 parent → claim | Marker держит gate и ждёт claim, close ждёт marker: наблюдён граф двух lock edges |
| SQL-07 cancellation | Наблюдён blocked marker; pg_cancel_backend даёт 57014; частичного состояния нет |
| Два cluster parent | Uncommitted marker A не мешает commit B |
| Transaction profile | synchronous_commit=off и REPEATABLE READ отвергнуты |
| Два scope одного кластера | Второй marker ждёт первый, получает номер 2; close включает оба |
| Backend disconnect до COMMIT | pg_terminate_backend откатывает provisional marker; close получает cutoff 0 |
| History/search_path | Даже owner DML update/delete/truncate history отказан; temp shadow не открывает закрытый gate |
| Reconnect | Подтверждённый close и exact receipt сохраняются после смены соединения |

Ожидание подтверждал observer: pg_blocking_pids содержит PID blocker,
wait_event_type=Lock. Sleep не задаёт порядок транзакций. Runtime-сессии
работают под настоящими LOGIN, не через SET ROLE из superuser fixture.
Observer/admin не считается runtime-клиентом.

Семь RED вариантов: marker читает parent без FOR UPDATE; close пишет cutoff 0;
marker игнорирует closed/generation; caller WorkerID считается identity;
lease берётся на transaction start; runtime получает прямой DML; отсутствует
initial Unused journal. Каждый прошёл SQL migration и нарушил конкретный
oracle. Syntax/setup failure и timeout не выдаются за semantic kill.

Команда, exit 0:

```sh
python3 -I -B conformance/dispatchgate/postgresql/check.py \
  --output handoff/DISPATCH-GATE-SQL-codex-2026-10-16-evidence/run3
```

Среда: PostgreSQL `18.6 (Debian 18.6-1.pgdg12+2)` x86_64, образ
`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`.
Сначала отдельно загружен официальный postgres:18-bookworm, затем runner
использовал digest без implicit pull. Docker runner запускался с разрешением
вне sandbox. Контейнеры: network none, без ports и host mounts; удалены со
своими volumes. Пользовательская БД не использовалась.

Доказательства: [run3/run.json](DISPATCH-GATE-SQL-codex-2026-10-16-evidence/run3/run.json),
[командный протокол](DISPATCH-GATE-SQL-codex-2026-10-16-evidence/run3/commands.json),
[inputs](DISPATCH-GATE-SQL-codex-2026-10-16-evidence/inputs.json),
[audit](DISPATCH-GATE-SQL-codex-2026-10-16-evidence/audit.json).
По case сохранены SQL/SQLSTATE/ответы/PID/lock edges, по mutant — точный SQL и
diff. Python syntax, hashes, ссылки и whitespace проверены auditor.
Codex не менял Go-код этим срезом; новый общий Go/race прогон ему не приписывается.

Отдельно проверена потеря ответа Docker CLI после настоящего создания
контейнера: [fault-probe](DISPATCH-GATE-SQL-codex-2026-10-16-evidence/start-reply-loss/result.json).
Старый runner ошибочно сообщал cleanup=true и пропускал ресурс; проба
воспроизвела это, сама удалила оставшийся контейнер, затем показала автоматическую
очистку исправленным runner. Оба контейнера отсутствуют. Это fault injection
именно launcher, не потеря PostgreSQL COMMIT response.

## Что остаётся открытым

| Приёмка | Статус этого среза |
|---|---|
| SQL-01/02 | Покрыты реальные marker/close interleavings в fixture kernel |
| SQL-06 | Покрыты две реализованные routines/roles и подмена worker; остальной API и production mTLS открыты |
| SQL-07a / DG-24 | Частично: parent/claim order, cancellation и rollback; полный lock map/deadlock/serialization paths открыты |
| DG-09/10 | Частично: rollback, backend terminate до COMMIT, reconnect после подтверждённого close; неоднозначный COMMIT/WAL/crash открыты |

SQL-03…05 (consume/refusal/failover), SQL-08 (Changing/abort/history) и полная
DG/AC/B3 приёмка не закрыты. SQL-07 покрывает только объявленную часть порядка
gate/claim/preparation/reservation и cancellation, не все Operation/Effect/
budget/membership пути, deadlock или serialization recovery. Reconnect после
подтверждённого COMMIT и terminate до него **не заменяют** потерю ответа именно
на COMMIT, host crash, WAL fault или failover.

Нет полноценного Operation/Effect/Guard/authorization/budget store, trusted
clock B13, proof verifier, transport/PEP, roster enrollment, mTLS/credential
revocation, deployment/backup/restore миграции или независимого WORM export.
Эквивалентность Go/TLA+/SQL не доказана. Доверенные fixture/operator/DB host
остаются предпосылками kernel.

## Следующий владелец

Claude — read-only ревью SQL, ролей и сценариев по
[заданию](TASK-claude-dispatch-gate-sql-review-2026-10-16.md), findings и
reproducer/evidence отдельно; файлы Codex не менять. Codex применит принятые
исправления. Затем — полные preparation/claim/lifecycle transactions и Go
adapter/consume/refusal отдельными срезами. Этот SQL до review не включён
в принятый runtime или прошлые коммиты.

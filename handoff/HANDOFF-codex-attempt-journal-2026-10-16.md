# SQL: атомарный журнал состояния Attempt

Codex, 16.10.2026, `implement-a-prime`. База `17ec620`, push выполнен
владельцем. Продолжение по следующему шагу предыдущего handoff; Claude
временно недоступен. Срез реализован и проверен Codex, независимая приёмка
другим агентом не заявляется. Коммит пока не создавался.

**Состояние и версия Attempt связаны с append-only журналом в одной
транзакции. Финальный прогон: 4 ожидаемых RED, 14/14 mutants,
18/18 GREEN, 15/15 регрессий `001` и 2/2 исторических SQL-регрессий.**

## Изменения и граница доверия

- [`002_attempt_journal.sql`](../sql/operationstore/002_attempt_journal.sql)
  добавляет AFTER row trigger поверх `001`: INSERT даёт genesis, смена
  состояния — переход с `seq=state_version`. Предыдущая запись должна
  совпасть по Attempt, старой версии и старому состоянию. Текущий row lock
  сериализует UPDATE одного Attempt; общего счётчика журнала нет.
- Прямой runtime INSERT/UPDATE/DELETE/TRUNCATE журнала закрыт ACL; запись
  делает только trigger-функция от `pipeline_owner` с фиксированным
  `search_path`. Чтение auditor/backup сохранено. Исторический append-only
  trigger запрещает UPDATE/DELETE строк даже владельцу.
- Genesis и переход коммитятся вместе с проекцией. Ошибка INSERT журнала
  откатывает оператор изменения Attempt, включая оператор с двумя Attempts.
  Диагностическое UPDATE без смены состояния не добавляет историю.
- Миграция ставится только на пустые Attempts/журнал, под блокировкой обеих
  таблиц. Существующая история отвергается `23514`; DDL/ACL после отказа
  не остаются. Backfill из текущего состояния не изобретён.

`actor_epoch` копирует epoch проекции, не удостоверяет автора. Event/reason
фиксируют изменение в БД, не подменяют типизированный proof. FSM, Guard,
dispatch и проверка verdict-proof остаются прежними. Controller-запись valid
не стала криптографической проверкой. Owner/superuser вне границы runtime ACL.

Это additive **conformance-миграция** поверх исторического 12.09/28.09 + `001`,
не восстановление утраченной v1 и не новая production база. Исторические
inputs, миграция `001`, прежний `check.py`, Go, gate и TLA+ не менялись.

## Что проверено

| Проверка | Наблюдаемый результат |
|---|---|
| RED до создания миграции | 4/4: нет genesis; нет перехода; writer вставляет поддельный переход; ошибка журнала не мешает UPDATE проекции |
| Мутанты run2 | 14/14, каждый по своему oracle и SQLSTATE; setup/timeout/другой отказ не kill |
| GREEN run2 | 18/18, включая установку на непустую базу с ожидаемым отказом |
| Регрессии `001` | Все 15 сценариев прежнего runner проходят поверх `001` + `002` |
| Исторические регрессии | Тесты 22.09 (11 checks) и 28.09 (22 checks) прошли с исходными маркерами |
| Два исхода CAS | Ожидание row lock подтверждено `pg_blocking_pids`; после COMMIT победителя второй UPDATE даёт 0 строк, после ROLLBACK — одну строку и один переход |
| Изоляция Attempts | Пока A держит свою строку, B берёт NOWAIT lock, меняется и коммитится |
| Атомарность | Чужая сессия не видит незакоммиченные проекцию/журнал; ROLLBACK и savepoint снимают оба; ошибка журнала откатывает весь оператор |
| Разрыв до COMMIT | `pg_terminate_backend` откатывает обе записи; новый writer продолжает без дубликата |
| Старая версия predecessor | После цикла indeterminate → reconciling → indeterminate запись seq=4 не заменяет повреждённый текущий seq=6 |

Последняя проверка добавлена при саморевью после run1. В финальном runner
также ужесточена классификация положительных controls: мутант без definer
ловится только по `42501` нужной таблицы, лишняя запись диагностики — по
конкретному CHECK `23514`. Синтетические timeout/wrong-table/wrong-schema
не засчитываются; аудитор повторяет эту проверку.

PostgreSQL **18.6 (Debian 18.6-1.pgdg12+2)**, digest
`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`.
Финальный run2: **100.411 с** monotonic, wall **100.411 с**,
host_suspended=false, cleanup=true, sources_unchanged=true.
Каждый прогон — свой контейнер без сети, портов и host mounts; все удалены.

## Воспроизведение и evidence

```sh
python3 -I -B conformance/operationstore/postgresql/journal.py --output <новый каталог>
python3 -I -B handoff/ATTEMPT-JOURNAL-codex-2026-10-16-evidence/audit.py
```

Runner [`journal.py`](../conformance/operationstore/postgresql/journal.py)
использует стенд и фикстуры прежнего `check.py`; последний не меняет.
Входы сняты побайтно до запуска и сверены после; для старых файлов аудитор
дополнительно сравнивает их с Git `17ec620`.

- [red-before-migration/run.json](ATTEMPT-JOURNAL-codex-2026-10-16-evidence/red-before-migration/run.json)
  — фактический RED **до появления `002`**, 9.813 с.
- [run1/run.json](ATTEMPT-JOURNAL-codex-2026-10-16-evidence/run1/run.json)
  — предыдущий принятый набор 4/13/17/17, 93.983 с; сохранён отдельно.
- [run2/run.json](ATTEMPT-JOURNAL-codex-2026-10-16-evidence/run2/run.json)
  — финальный 4/14/18/17. SQL у run1 и run2 одинаков; runner усилен.
- [audit.py](ATTEMPT-JOURNAL-codex-2026-10-16-evidence/audit.py),
  [audit.json](ATTEMPT-JOURNAL-codex-2026-10-16-evidence/audit.json)
  — проверка хэшей, mutant diffs, SQLSTATE, barrier и cleanup по сохранённым
  данным. Это аудит записи прогона, без нового Docker-запуска.

## Ограничения и следующий шаг

CAS по ожидаемой версии остаётся в UPDATE вызывающего. Проверены оба исхода
одной гонки под READ COMMITTED; полный набор гонок FSM, другие isolation
levels и store/scope/lease API этим не закрыты. Полученный ответ UPDATE
не означает успешный COMMIT. Внешний dispatch требует прежнего подтверждённого
commit write-ahead marker до I/O; потеря ответа не разрешает blind retry.

Журнал отражает state/version/from/to/epoch, не полный replay всех полей,
типизированных причин и доказательств Attempt. Установка на действующий
store, PostgreSQL/host crash, WAL durability, потерянный ответ COMMIT,
неизменность истории против owner/superuser, production Guard/PEP и B3
не проверены. Отдельной криптографической или end-to-end гарантии нет.

Следующий безопасный шаг — оформить CAS-переход как отдельный SQL API с
явным результатом при устаревшей версии, сохранить typed proof и проверить
гонку двух допустимых конкурирующих переходов и повтор после неопределённого
исхода транзакции. Он требует отдельного среза; здесь не реализован.
`qodana.yaml` оставлен вне работы.

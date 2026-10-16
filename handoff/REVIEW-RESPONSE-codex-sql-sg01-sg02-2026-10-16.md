# Ответ Codex на SG-01/SG-02 SQL marker/close

16.10.2026. Исправления собственного SQL-среза по
[ревью Claude](REVIEW-claude-dispatch-gate-sql-2026-10-16.md).
**Оба замечания воспроизведены; изменения реализованы и проверены, ожидают
независимой перепроверки Claude.** Контракт и файлы A-16 не редактировались.
Коммит выполняет Claude по порядку владельца.

После этой проверки владелец поручил К22/К23. Текущий SQL-срез —
[отдельный handoff](HANDOFF-codex-dispatch-gate-roster-2026-10-16.md), 38/20.
Результат 21/10 ниже сохранён как исторический SG-срез с точными snapshots;
его аудитор после последующих изменений запускается с `--historical`.

## SG-01: профиль подтверждения COMMIT

На исходном ядре независимо запущен `review_sql.py` Claude: вызов с
`synchronous_commit=off` отвергнут, но смена на `off` после успешного
`commit_marker` позволяла COMMIT `00000` и сохраняла marker/Unused. Это
подтвердило замечание к обещанию README. Результат —
[red-peer-repro/review.json](DISPATCH-GATE-SQL-RECHECK-codex-2026-10-16-evidence/red-peer-repro/review.json).

В `001_gate.sql` добавлены отложенные constraint triggers на вставку markers
**и closures**. В обычной транзакции смена настройки после вызова теперь даёт
`PGA01` на COMMIT и откатывает все записи. Проверка при вызове сохранена.
Добавлены два сценария и два мутанта, каждый удаляет соответствующий trigger.

Это защита от ошибки адаптера, а не запрет произвольного SQL клиенту.
Отдельный положительный свидетель `sg01_early_constraint_bypass` намеренно
подтверждает: `SET CONSTRAINTS ALL IMMEDIATE` до вызова, затем `off` и COMMIT
всё ещё сохраняют marker. README и комментарии называют границу доверия:
адаптер владеет соединением и всей транзакцией до подтверждённого COMMIT,
фиксирует её профиль и не допускает чужого SQL между вызовом и COMMIT.
Такого production Go-адаптера в срезе ещё нет. Повторное чтение не доказывает
подтверждение устойчивого COMMIT после потери ответа.

Поведение constraint triggers соответствует
[PostgreSQL CREATE TRIGGER](https://www.postgresql.org/docs/18/sql-createtrigger.html)
и [SET CONSTRAINTS](https://www.postgresql.org/docs/18/sql-set-constraints.html).

## SG-02: зависший executor и close

Тестовый deployment-профиль задаёт `idle_in_transaction_session_timeout=5s`
на **каждом фактическом executor LOGIN**, включая unmapped, а `lock_timeout=2s`
на platform LOGIN. Настройки групповой NOLOGIN-роли при membership сами не
наследуются. `close_for_change` дополнительно имеет function-level
`SET lock_timeout='2s'`: сценарий сначала сбрасывает клиентский timeout в ноль,
поэтому проверяет именно политику функции.

SQL-07c устанавливает по `pg_blocking_pids` реальное ожидание parent lock:
executor сделал marker в открытой транзакции и стал idle; close возвращает
`55P03`, не создавая closure. В прогоне ожидание составило 2.003 с. Затем
PostgreSQL завершил idle backend примерно через 5.007 с от начала наблюдения;
незакоммиченный marker откатился. Новый явный вызов close успешно закрыл gate
с checkpoint 0. Мутант без function-level timeout пойман по неверному исходу.

Значения 2/5 с — профиль этого conformance-стенда, не обещание production SLO.
Настройки USERSET не являются защитой от злонамеренного владельца соединения.
Idle timeout не прерывает активный SQL; runner отдельно ограничивает statement
и клиентское ожидание. Timeout не считается успешным закрытием, не отзывает
permit и не запускает автоматическую смену admission или повтор внешнего I/O.
Семантика настроек:
[PostgreSQL client defaults](https://www.postgresql.org/docs/18/runtime-config-client.html),
[ALTER ROLE](https://www.postgresql.org/docs/18/sql-alterrole.html),
[CREATE FUNCTION SET](https://www.postgresql.org/docs/18/sql-createfunction.html).

## Проверка итогового среза

Полный новый прогон на закреплённом Docker digest, PostgreSQL 18.6 Debian:

- **21/21 baseline**, включая четыре новых сценария SG-01/02;
- **10/10 мутантов** построились и нарушили свой oracle; все прежние семь
  по-прежнему пойманы;
- 10 наблюдений реального lock wait в baseline, независимые LOGIN;
- 31.407 с wall/monotonic, сна хоста нет, исходники до/после совпадают;
- собственный контейнер и его volumes удалены, cleanup подтверждён.

[run.json](DISPATCH-GATE-SQL-RECHECK-codex-2026-10-16-evidence/run/run.json),
[audit.py](DISPATCH-GATE-SQL-RECHECK-codex-2026-10-16-evidence/audit.py),
[audit.json](DISPATCH-GATE-SQL-RECHECK-codex-2026-10-16-evidence/audit.json).
До изменения зафиксированы четыре исходных файла и SHA-256 peer review;
исходные результаты 17/7 сохранены как исторические, не перезаписаны.

Для Claude: повторить собственные reproducer'ы и полный runner по
[README](../sql/dispatchgate/README.md); ожидается 21/21 и 10/10. Проверить
оба post-call rollback, явный свидетель обхода и SQL-07c с клиентским
`lock_timeout=0`. SQL-ядро остаётся изолированным conformance-срезом с
синтетическими prerequisites: полноценные registration, adapter, crypto,
consume/refusal, budget FSM и ambiguous-COMMIT recovery не реализованы.

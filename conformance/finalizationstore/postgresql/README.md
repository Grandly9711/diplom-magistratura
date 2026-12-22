# Согласованность чтения в PostgreSQL

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../../README.md) · [Справочник модулей](../../../docs/wiki/modules.ru.md)

Упрощённый эксперимент разделяет транзакции читателя и писателя и проверяет, какие комбинации версий видны при заданной изоляции.

**Что проверить**

Регистрируйте ожидаемое расхождение на ослабленном контроле и успешное согласованное чтение. Для реального Go-адаптера предусмотрен отдельный стенд.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Запрос и свидетельство | Цель и вызов связывают прочитанный объект с работой, для которой был запрошен снимок. Сопоставляйте их с независимо сохранённым ожиданием. |
| Байты и идентификатор | Хеш идентифицирует точное содержимое. Подпись и регистрация открытого ключа устанавливают, кто вправе подтверждать такое содержимое для данного назначения. |

Реализация · [authority.sql · read_api.inspect_effect](authority.sql#L160)

Проверка или материалы · [authority.py · main](authority.py#L463)

[Определения](../../../docs/wiki/entities.ru.md#witness) · [Алгоритм](../../../docs/wiki/workflows.ru.md#proof) · [Криптография и допуск образов](../../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/finalizationstore/postgresql/snapshot.py --help
```

<a id="record"></a>

<a id="проба-snapshot-postgresql-перед-реализацией-read-адаптера"></a>

## Проба снимок PostgreSQL перед реализацией read-адаптера

**TESTED:** PostgreSQL 18.6, 3 ожидаемых semantic RED ослабленных профилей и 7 GREEN. Это toy MVCC experiment, не SQL factory для Go Run и не новая production-схема. Полная матрица RSM/FZ не запускалась.

```sh
python3 -I -B conformance/finalizationstore/postgresql/snapshot.py --output /tmp/aprime-read-snapshot-new
python3 -I -B scripts/check-historical-evidence.py --original-audit READ-SNAPSHOT
```

Нужны Python 3, Docker и уже загруженный pinned image из `conformance/operationstore/postgresql/check.py`. Runner требует новый output, не принимает DB/container конечная точка, не скачивает образ. Создаёт собственный контейнер без сети, published ports и host mounts; удаляет только его и volumes. Stand/psql transport переиспользован без правок, исторические схемы не загружаются.

тестовые данные writer одним commit меняет тройку `projection revision | history count | completion revision` с `1|1|0` в `2|2|2`. Это toy rows, не реальные Effect counters. Два runtime LOGIN имеют SELECT либо тестовые данные write grants. Подключения внутри контейнера используют trust: TLS/password и scoped authentication не проверяются.

| Профиль | Наблюдено | выносить приговор |
|---|---|---|
| Два statement READ COMMITTED | `1\|2\|2` после commit между чтениями | RED: гибрид |
| Один VOLATILE call на READ COMMITTED | `1\|2\|2` после server barrier | RED: гибрид |
| Старый REPEATABLE READ снимок после claim | `old-worker\|7`, primary уже `new-worker\|8` | RED: устаревшее требование |
| Новый REPEATABLE READ, два statement | `1\|1\|0`; читать далее `2\|2\|2` | GREEN |
| Новый REPEATABLE READ, VOLATILE helper | `1\|1\|0`; читать далее `2\|2\|2` | GREEN |
| READ COMMITTED, помощник STABLE | `1\|1\|0`; читать далее `2\|2\|2` | GREEN |
| READ COMMITTED, один плоский statement | `1\|1\|0`; читать далее `2\|2\|2` | GREEN |
| REPEATABLE READ открыт заново после claim | `new-worker\|8` | GREEN |
| Следующий READ COMMITTED statement после claim | `new-worker\|8` | GREEN |
| Reader пытается UPDATE | 42501; тестовые данные без изменений | GREEN |

Advisory lock — операторский barrier после первой части read. pg_blocking_pids подтверждает ожидание на сервере перед writer commit. Poll sleep ожидает это подтверждение и не задаёт порядок. Замедление STABLE helper намеренно тестовое; это не образец production function или gate lock. Read может линеаризоваться до concurrent commit и сразу устареть; разрешения на write/dispatch он не даёт.

RED — named OracleFailure после успешных SQL, не setup/timeout/SQL error. Все семь положительный контроль обязаны пройти. Auditor проверяет закреплённый run1: 125 SQL calls, единственный ожидаемый 42501, четыре barriers, три input SHA и снимок, Docker lifecycle/cleanup. Он не запускает Docker; для другого output нужна отдельная сверка его transcript, без перезаписи run1.

[Отчёт](../../../handoff/ARCHIVE.md#handoff-implementation-read-snapshot-2026-10-17.md) описывает границы. Go driver/adapter, scoped FK/locks, proof/check, lease/clock и C5 по-прежнему TARGET. Поведение всей схемы «NeGNU SHUE» из toy снимок не следует.

Продолжение: [сфера действия полномочий читать](AUTHORITY.md) — отдельный исполнимый raw SQL-прототип с реальными LOGIN/OID grants и composite FK. Run3: 21 GREEN, 26/26 мутантов; это ещё не SQL factory к Go Run и не полный authoritative store.

Следующий отдельный [Эксперимент Go с кодеком](../../../handoff/ARCHIVE.md#handoff-implementation-materialization-2026-10-17.md): 16 typed documents прошли JSONB → domain materialization, 14/14 mutants. Скрипт `materialization.py` запускает его на таком же disposable image. Документы хранятся целиком как privileged тестовые данные; joins из scoped rows и Go DB reader к reusable Run пока отсутствуют.

Продолжение — [Проекция SQL](../../readprojection/README.md): projection.sql и projection.py собирают тот же v1 из отдельных records. Run3: 7 GREEN groups, 1 expected RED, 14/14 mutants; actual LOGIN, 22 server API квитанция, Go codec/query. Сам этот эксперимент ещё не Go database/sql adapter или factory к reusable Run. Позднее реализован отдельный [Go Reader / Фабрика PostgreSQL](../../finalizationpg/README.md): 10 групп / 57 PASS events через pgx и реальные LOGIN с `-race`.

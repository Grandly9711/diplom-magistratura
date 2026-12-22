# Проверка финальных записей в PostgreSQL

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Factory предоставляет тестовому контракту реальное соединение с PostgreSQL. Читатель восстанавливает финальную запись и данные свидетельства из согласованного снимка.

**Что проверить**

Сверяйте версии и точные поля с эталоном. Ошибка чтения не даёт частичного результата для CI.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Запрос и свидетельство | Цель и вызов связывают прочитанный объект с работой, для которой был запрошен снимок. Сопоставляйте их с независимо сохранённым ожиданием. |
| Байты и идентификатор | Хеш идентифицирует точное содержимое. Подпись и регистрация открытого ключа устанавливают, кто вправе подтверждать такое содержимое для данного назначения. |

Реализация · [reader.go · New](../../internal/adapters/postgresql/finalizationreader/reader.go#L34)

Проверка или материалы · [run.py · main](run.py#L59)

[Определения](../../docs/wiki/entities.ru.md#witness) · [Алгоритм](../../docs/wiki/workflows.ru.md#proof) · [Криптография и допуск образов](../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/finalizationpg/run.py --help
```

<a id="record"></a>

<a id="реальная-postgresql-factory-для-read-conformance"></a>

## Реальная PostgreSQL factory для read conformance

**Прототип TESTED, 17.10.2026:** Go 1.27.1, PostgreSQL 18.6, pgx v5.11.0. Run4: неизменённый `finalizationstore.Run`, **10 групп / 57 PASS events** с `-race`, без SKIP; контейнер удалён. Родители и подслучаи входят в 57, это не 57 независимых инвариантов. Два live profile mutants дают ожидаемый `PRA02`; четыре unit mutants обнаружены. Независимого ревью Reviewer ещё нет.

Это отдельный Go-модуль с `replace pipeline-tool => ../..`: root module сохраняет стандартную библиотеку без pgx dependency. Обычный root `go test ./...` этот каталог не запускает. [pgx Stdlib](https://pkg.go.dev/github.com/jackc/pgx/v5@v5.11.0/stdlib) используется через настоящий connector; в runtime reader нет wrapper, который разрешает WorkerID вместо БД.

```sh
python3 -I -B conformance/finalizationpg/run.py --output /tmp/aprime-fz-new
python3 -I -B conformance/finalizationpg/run.py --variant without_read_only --output /tmp/aprime-fz-rw-new
python3 -I -B conformance/finalizationpg/run.py --variant repeatable_read --output /tmp/aprime-fz-rr-new
python3 -I -B conformance/finalizationpg/review.py --output /tmp/aprime-fz-unit-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-PG-READER
```

Нужны Python 3, Go с race/cgo, Docker и уже установленный pinned image `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`. Runner не скачивает образ и не принимает конечная точка пользователя. Output должен отсутствовать. Бинарник `go test -c -race` собирается на host и копируется в собственный контейнер без сети, портов или host mounts; ABI host libc должен подходить образу. Ошибка запуска не засчитывается как пройденный тест.

В пустую template DB последовательно загружаются прежние authority.sql, projection.sql и локальный schema.sql. Последний разделяет persisted journal ordinal и исходный EffectVersion: damage hook сохраняет перестановку, не чинит counter и не меняет отдельную Attempts projection. Wire format v1 прежний. Исторические production SQL/002/003/К24 не загружаются и не меняются.

Factory клонирует новую БД на каждый случай, создаёт реальный LOGIN на работник, регистрирует OID и grants оператором. Defaults LOGIN намеренно неправильные: read-write + SERIALIZABLE. Только явный профиль адаптера позволяет читать. Пул pgx использует Unix socket внутри контейнера, local trust; TLS, пароли и удалённая аутентификация не испытаны. Disposable token сверяется до DDL.

Операторские hooks — единственное место тестовые данные writes и инъекции ошибок. Transport error в suite вводится один раз на уровне driver BeginTx, не путём подмены query, результатов или SQL authorization. Это не сетевой fault test. Claims/lease/Operation/gate/journal изменяются SQL-записями; новый работник читает через другой реальный LOGIN. Для same работник остаётся тот же LOGIN.

`Inspect` читает все строки всех 15 таблиц независимо от runtime API, включая аренда expiry, scope grants и proof/check метаданные. Перед каждым разрешённым hook и при инспекции сравнивается полный raw inventory с предыдущим baseline: runtime writes, добавленные и удалённые строки не скрываются. Private Plan и Effect берутся из typed setup anchors **после** точного сравнения raw Plan content и scalar Attempts projection; journal возвращается из raw rows без Replay. Непредставимые/неожиданные данные дают ошибку, не пропускаются.

Проверены reopen pending/recorded, expiry без renewal, смена holder/epoch, поддельный полный key под чужим LOGIN, closed/cancelled/superseded work, exact scoped keys, fault/cancellation, полный journal, его порча, detached снимок, 12 concurrent reads и несколько Attempts. снимок race с atomic тестовые данные completion отдельно проверен в [Проекция SQL](../readprojection/README.md); одновременного production writer в этой factory нет.

Unit self-review: обход метаданные validation, игнорирование COMMIT error, последней cancellation и cardinality должны ломать конкретные assertions. `runner_review.py` отдельно проверяет классификацию настоящих сохранённых transcripts: wrong SQLSTATE, panic/race/setup/timeout/SKIP/missing test не считаются mutant kill. Эта проверка transcripts не является новым SQL-прогоном.

Нет production schema/writer, C5/release, crypto, registration lifecycle или runtime точка сборки. UUID-native profile не обещает совместимость со всеми opaque тестовые данные старого AttemptStore. JSONB не хранит signed bytes. Run1 отклонён до Docker из-за недоступного module inventory; run2/первые negative outputs — из-за неверного счётчика runner. Они сохранены отдельно.

[Отчёт, self-review и границы](../../handoff/ARCHIVE.md#handoff-implementation-go-pg-reader-2026-10-17.md).

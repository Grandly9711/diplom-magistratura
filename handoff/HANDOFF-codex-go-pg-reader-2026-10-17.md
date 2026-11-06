# Go → PostgreSQL: чтение Witness-финализации

17.10.2026, Codex. База Git: **7b43290**. Срез и предшествующая SQL projection
пока в рабочем дереве, коммит не создавался. Это авторская проверка; независимое
ревью Claude не подменялось. Его WIP, qodana.yaml и production SQL/002/003/К24
оставлены без правок.

## Полученный результат

Новый `internal/adapters/postgresql/finalizationreader.Reader` реализует
`WitnessFinalizationReader` через `database/sql`. Отдельный Go module
`conformance/finalizationpg` подключает pgx и **неизменённый** reusable
`finalizationstore.Run` к настоящему PostgreSQL. Root go.mod не менялся.

Run4 принят: **10 групп / 57 PASS events с `-race`, 0 FAIL, 0 SKIP**;
PostgreSQL 18.6 Debian, Go 1.27.1, pgx v5.11.0. Родительские тесты входят в 57.
Контейнер удалён вместе с volumes; 13.516 с, расхождения wall/monotonic нет.
Два финальных live negative controls приняты как ожидаемые отказы, не GREEN:
без read-only и с REPEATABLE READ каждый из восьми вариантов ReopenOutcomes
получает SQLSTATE **PRA02**. Четыре unit mutants пойманы конкретными assertions.

## Путь чтения и полномочия

Composition root передаёт `*sql.DB` и expected store. `New` не делает I/O,
не выбирает LOGIN/endpoint, не владеет pool lifecycle. Каждый Load проверяет
pins/UUID-native profile, начинает **свежую READ COMMITTED READ ONLY**
транзакцию, выполняет один fixed parameterized SELECT, требует одну строку,
декодирует codec v1 и применяет существующий QueryService к локальному значению.
Возврат возможен после успешного read-only COMMIT. Ошибка даёт zero snapshot.
Проверка QueryService не делает второго SQL-запроса; policy не продублирована.

SQL авторизует SESSION_USER OID → worker → scoped grant → full current key.
В factory реальный LOGIN создаётся на worker, default profile специально
read-write + SERIALIZABLE. Authority не заменена проверкой WorkerID в Go.
Старый LOGIN с полным новым key отказывает, новый LOGIN читает исходный actor.
После expiry/close read сохраняется без renewal/dispatch eligibility.

Инъекция read errors в conformance — **однократная ошибка driver BeginTx**.
Query/LOGIN/SQL results не подменяются. Это проверяет возврат ошибки и reopen,
но не моделирует разрыв TCP. Пул соединяется через Unix socket, local trust;
TLS/пароли/сетевой auth не испытаны. Драйвер закреплён go.mod/go.sum отдельного
модуля; его module inventory сохранён в run4/modules.jsonl.

## Независимая инспекция fixture

Factory читает все raw rows всех 15 таблиц, а не runtime SELECT/готовый документ.
Полный inventory сверяется перед каждым разрешённым operator hook и при Inspect;
runtime writes и неожиданные rows приводят к ошибке. Baseline обновляется только
после разрешённого operator write. Raw expiry не заменяется derived LeaseLive.

Plan/Effect имеют private representation. Typed setup anchors используются
только после exact comparison raw immutable Plan content и scalar Attempts
projection. Mutable context/record и journal восстанавливаются из raw columns;
Inspect **не делает Replay**, не чинит повреждённый журнал и не пропускает
непредставимые строки. Это ограниченная fixture-specific инспекция, не общий
reader произвольной production БД.

В template-only schema.sql сохранён отдельный journal ordinal `seq` и исходный
`entry_effect_version`. Перестановка committed entries сохраняется без
сортировки обратно по counter, projection не меняется. SQL wire format v1
не изменён. Старые authority.sql/projection.sql остаются побайтно прежними.
Привилегированный setup создаёт факты; runtime writer в срез не входит.

## Авторская проверка

Проверены reopen pending/recorded для success/absence и verifying/reconciling,
смена holder/epoch, истёкший claim, closed/cancelled/superseded work, exact scoped
authority, fault/cancellation, полный журнал нескольких Attempts, повреждение
журнала, detached values и 12 concurrent reads. Suite исходно общий с моделью.
Конкурирующий atomic completion отдельно испытан в предыдущей SQL projection;
в новой factory нет production writer, который мог бы параллельно завершать.

Unit baseline: **22 PASS events**, включая позднюю ошибку rows и
`driver.ErrBadConn` на query/COMMIT. Четыре overlays убирают metadata check,
обработку ошибки COMMIT, последнюю cancellation или проверку cardinality;
все четыре ломают нужный assertion, не компиляцию/setup.

Проверка runner classification: **10/10** — настоящие GREEN и PRA02 transcripts
принимаются; missing case, чужой SQLSTATE, panic, race, setup failure, timeout,
SKIP и пустой набор отвергаются. Это проверка классификации сохранённых событий,
не новый SQL-прогон. Исходники runtime и snapshots закреплены SHA-256.

**Уточнение DR-01 (P3, документация, исправлено).** Фраза «ошибка не повторяется»
была шире поведения `database/sql`: pool может повторять получение плохого
соединения до business SELECT. Комментарий уточнён; ошибок query/COMMIT внутри
транзакции это не скрывает. Отдельные ErrBadConn cases подтверждают один business
SELECT и zero result. Новой гарантии отсутствия всех connection attempts нет.

Во время разработки runner дважды ошибся в подсчёте событий: package fail event
не является test fail event, внешний contract parent уже входил в 57. Теперь
negative inventory сверяется по полному набору имён. Сырые прогоны сохранены:

| Output | Результат |
|---|---|
| run1 | отклонён до Docker: module inventory не получен; ошибка сбора метаданных не считается тестом |
| run2 | все 57 тестов PASS, но runner ошибочно ожидал 58; отклонён |
| run3 | принят на промежуточном source snapshot; заменён финальным run4 |
| mutant-readonly / mutant-isolation | ожидаемые PRA02 получены, но runner ошибся в fail inventory; отклонены |
| run4 | финальный GREEN, 57 PASS, cleanup true |
| mutant-readonly-final / mutant-isolation-final | финальные ожидаемые PRA02, cleanup true |
| self-review | baseline + 4/4 semantic mutants |
| runner-review | 10/10 классификаций transcripts |

## Общие проверки и воспроизведение

`verify.py` сохранил 10/10 успешных шагов: root build/vet/gofmt/race, nested
module vet и пять предыдущих evidence auditors. Root race: **17 тестируемых
пакетов**, один прежний optional legacy Groovy SKIP. Packages без test files
не считаются пропущенными сценариями. Live contract не имеет SKIP.

```sh
python3 -I -B conformance/finalizationpg/run.py --output <новый каталог>
python3 -I -B conformance/finalizationpg/run.py --variant without_read_only --output <новый каталог>
python3 -I -B conformance/finalizationpg/run.py --variant repeatable_read --output <новый каталог>
python3 -I -B conformance/finalizationpg/review.py --output <новый каталог>
python3 -I -B handoff/GO-PG-READER-codex-2026-10-17-evidence/audit.py
```

Обычный root `go test ./...` **не включает nested driver module**. Live runner
обязателен для его проверки; без disposable marker test завершается ошибкой,
не SKIP. Docker image заранее установлен и закреплён digest; runner не принимает
пользовательский endpoint, не открывает ports/network/host mounts.

## Границы и следующий срез

Доказано чтение metadata на отдельной экспериментальной схеме, не полный store.
Не реализованы production bootstrap/migrations, AttemptStore/gate writers и
Go adapters к ним, криптографическая проверка Ed25519/nonce/trust, Controller,
Executor, Witness, C5/release или Argo CD. Stored proof/check metadata не подпись.
JSONB не сохраняет исходные signed bytes. SQL UUID profile не подменяет opaque
refs старых suites. Precision time здесь PostgreSQL microseconds.

Следующий безопасный срез — production-oriented scoped schema/read API и первый
write adapter, с явным решением совместимости идентификаторов и неизменёнными
conformance-наборами. До объединения writer схем нельзя объявлять полные RSM,
FZ или C5 принятыми. После возвращения Claude нужен read-only разбор adapter,
raw inspector и model/real-driver эквивалентности.

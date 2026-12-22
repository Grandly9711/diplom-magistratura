# Контракт чтения финализации

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Один набор сценариев читает сохранённую финализацию через порт приложения. Разные factory позволяют проверить модель в памяти и PostgreSQL по одним и тем же ожиданиям.

**Что проверить**

Проверяются целостность привязки и согласованность снимка с квитанцией. Чтение не выдаёт разрешения изменить ресурс.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Запрос и свидетельство | Цель и вызов связывают прочитанный объект с работой, для которой был запрошен снимок. Сопоставляйте их с независимо сохранённым ожиданием. |
| Байты и идентификатор | Хеш идентифицирует точное содержимое. Подпись и регистрация открытого ключа устанавливают, кто вправе подтверждать такое содержимое для данного назначения. |

Реализация · [finalization_queries.go · NewWitnessFinalizationQueryService](../../internal/aprime/application/finalization_queries.go#L25)

Проверка или материалы · [suite.go · Run](suite.go#L20)

[Определения](../../docs/wiki/entities.ru.md#witness) · [Алгоритм](../../docs/wiki/workflows.ru.md#proof) · [Криптография и допуск образов](../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Команда запускает локальную проверку. Сверьте набор выполненных случаев и сообщения о пропусках, прежде чем ссылаться на результат.

```sh
go test -count=1 ./conformance/finalizationstore
```

<a id="record"></a>

<a id="чтение-сохранённого-результата-witness-финализации"></a>

## Чтение сохранённого результата Witness-финализации

**AS-IS:** reusable `Run(t, Factory)` для `application.WitnessFinalizationReader`. Подключены mutex-модель в `model_test.go` и отдельная [Фабрика PostgreSQL](../finalizationpg/README.md): 10 групп / 57 PASS events через реальные pgx LOGIN с `-race`. Пакет не добавляет writer, runtime wiring, криптографию, регистрацию кластера или освобождение удержаний по C5.

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/finalizationstore
```

Импорт пакета не запускает проверки и не создаёт данные. Каждый adapter test должен явно вызвать `Run(t, realFactory)`. Factory создаёт изолированные записи и cleanup через `testing.T`, получает точные входы журнала и ссылки на исходные proof/check. Синтетические ссылки не являются проверенными подписями: реальная factory должна установить все необходимые backing records своим setup-доступом.

`OpenReader(ctx, workerID)` — полномочие оператора тестовой фикстуры открыть клиента нужной учётной записи; это не runtime authentication по строке WorkerID. При проверке настоящего адаптера нужны его реальные credentials. Обёртка, которая сама проверяет WorkerID вместо адаптера, не проверяет авторизацию БД. Старый клиент не получает полномочия нового работник от передачи его полного ключа.

`Inspect` независимо возвращает все тестовые данные-owned строки, в том числе неожиданно созданные, raw projection, ordered journal, completion record и исходный аренда expiry. Оно не вызывает runtime read, не делает replay и не чинит историю. Так тест видит renewal даже у ещё живого аренда. Все восемь hooks обязательны; невозможность их предоставить означает ошибку setup, а не SKIP. `SetJournal` меняет только raw journal; projection сохраняется для проверки расхождений.

| Группа | Проверяемое поведение |
|---|---|
| ReopenOutcomes | Pending или completed seed, success/absence, Verifying/Reconciling; ошибка чтения, новый клиент и отсутствующий AttemptID сохраняют точный контекст |
| CurrentClaim | Expiry не закрывает read и не продлевается; прежний epoch отвергается, новый текущий holder читает прежний record с исходным actor |
| ClosedWork | Cancelled/Superseded и Closed/Quiescing/Suspended gate не скрывают историю; текущий Operation version не подменяет исторический CAS |
| ExactAuthority | Полный store/scope/work/current key и зарегистрированный parent; principal клиента отличается от WorkerID аргумента |
| ReadErrors | Ошибка порта, Canceled и DeadlineExceeded дают нулевые raw/query results; query вызывает порт один раз |
| Аннулирование | Отменённый context не открывает read; query отказывает до вызова порта; следующий свежий read работает |
| AuthoritativeJournal | Truncation/order error дают отказ; coherent replacement либо отвергается, либо возвращается целиком после replay, без stale projection |
| DetachedSnapshots | Правка возвращённого raw journal не меняет backing data; value-поля record/context также сохраняются |
| ConcurrentReads | 12 параллельных вызовов одного query/client получают точный результат и независимые journals |
| MultipleAttempts | Предыдущий Cancelled/FailedNoEffect и второй pending/success/absence; оба ID и missing ID сохраняют полный prefix и исходные counters |

Все успешные чтения и отказы сравниваются с независимым состоянием. Проверки по raw port нужны отдельно: сервис приложения способен скрыть ошибку адаптера, например populated снимок вместе с error или чужой record для missing ID.

**TESTED после self-review:** 10 групп, 57 PASS events с родительскими subtests, 17/17 обнаруженных overlay-вариантов модели. Это 10 групп сценариев, не 57 независимых инвариантов. [Исправления и текущая проверка](../../handoff/ARCHIVE.md#recheck-implementation-finalization-self-2026-10-17.md) содержат команды, evidence и границы результата. Первоначальные 9 групп не замечали потерю целых предыдущих Attempts: mutant проходил 50 PASS events. Это подтверждённый и исправленный пробел FQR-02, а не дефект PostgreSQL-адаптера.

Семантика `NotRecorded` не разрешает retry. Pending/completed states установлены seeds как возможные наблюдения после неизвестного завершения. Здесь нет вызова финализация writer, COMMIT fault injection или проверки crash durability. Счётчик видит application → port call, а не внутренние SQL/network calls.

Синтетические principals и LeaseLive/LeaseExpiresAt модели проверяют сценарии, не credentials, серверные часы или реальную аренда policy. Mutex и параллельные reads не доказывают transaction isolation PostgreSQL. Согласованно подделанный валидный journal требует внешних authenticity/integrity controls. FZ-01…20, общая production-схема, lock/FK map и реальное согласованное чтение остаются TARGET.

Отдельная [проба PostgreSQL снимок](postgresql/README.md) проверена на toy схеме PG 18.6: 3 ожидаемых semantic RED и 7 GREEN. Она исследует common снимок и freshness, не подключает SQL factory к этому Run и не реализует read-адаптер.

[SQL Сфера действия полномочий](postgresql/AUTHORITY.md) проверена отдельно: 21 GREEN и 26/26 мутантов на raw метаданные. Продолжение с настоящим Go driver описано ниже.

[Go читать кодек](../../internal/adapters/postgresql/finalizationcodec/README.md) проверен отдельно: 16 документов через PostgreSQL JSONB и 14/14 мутантов. Он восстанавливает private Plan/Effect и exact journal, но ещё не подключён к scoped relational API или этому Run. Это следующий шаг к настоящему read adapter.

[Проекция SQL](../readprojection/README.md) теперь отдельно собирает codec v1 из scoped records: run3 — 7 GREEN groups, 14/14 mutants и реальный LOGIN. Go codec/query проверяют полученные файлы. Следующий [Go DB считыватель](../../internal/adapters/postgresql/finalizationreader/README.md) уже подключает unchanged Run к PostgreSQL через отдельный driver module; полные FZ/C5 этим не принимаются.

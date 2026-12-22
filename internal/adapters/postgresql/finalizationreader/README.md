# Читатель PostgreSQL для финализации

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../../../README.md) · [Справочник модулей](../../../../docs/wiki/modules.ru.md)

Фабрика передаёт читателю пул и ожидаемую идентичность хранилища. Один запрос загружает полный документ для ключа работы и передаёт его декодеру.

**Что проверить**

Сверяйте полномочия LOGIN и фактическую БД. Успешное чтение не подтверждает завершение попытки.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Запрос и свидетельство | Цель и вызов связывают прочитанный объект с работой, для которой был запрошен снимок. Сопоставляйте их с независимо сохранённым ожиданием. |
| Байты и идентификатор | Хеш идентифицирует точное содержимое. Подпись и регистрация открытого ключа устанавливают, кто вправе подтверждать такое содержимое для данного назначения. |

Реализация · [reader.go · New](reader.go#L34)

Проверка или материалы · [reader_test.go · TestReadTransactionAndDetachedMetadata](reader_test.go#L139)

[Определения](../../../../docs/wiki/entities.ru.md#witness) · [Алгоритм](../../../../docs/wiki/workflows.ru.md#proof) · [Криптография и допуск образов](../../../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Команда запускает локальную проверку. Сверьте набор выполненных случаев и сообщения о пропусках, прежде чем ссылаться на результат.

```sh
go test -count=1 ./internal/adapters/postgresql/finalizationreader
```

<a id="record"></a>

<a id="чтение-witness-финализации-через-databasesql"></a>

## Чтение Witness-финализации через database/sql

**AS-IS:** `Reader` реализует только `application.WitnessFinalizationReader`. **Прототип TESTED** неизменённый `conformance/finalizationstore.Run` прошёл через pgx и реальные PostgreSQL LOGIN: 10 групп, 57 PASS events с `-race`. Фабрика и отдельный driver module — [окончательное утверждение pg](../../../../conformance/finalizationpg/README.md).

`New(db, expectedStore)` не делает I/O. точка сборки владеет пулом, credentials, primary конечная точка, TLS и закрытием. Порт не принимает соединение или транзакцию вызывающего. Этот UUID-native SQL profile требует канонические UUID в нижнем регистре и положительные PostgreSQL integer версии store. Opaque refs старых тестовые данные не переводятся в UUID и не получают aliases.

Каждый `LoadWitnessFinalization` начинает свежую только для чтения READ COMMITTED транзакцию, выполняет один параметризованный SELECT из `read_api.load_finalization_document`, проверяет единственность результата, декодирует документ и применяет существующий `WitnessFinalizationQueryService` к материализованному значению. Второго SQL-чтения для проверки нет. Только после успешного COMMIT возвращает detached снимок. Наблюдаемая ошибка, включая Scan/Rows/Decode/контекст/COMMIT, возвращает нулевой снимок.

Цикла retry в адаптере нет. `database/sql` может повторять получение плохого соединения до business SELECT. Ошибки `driver.ErrBadConn` на запросе внутри транзакции и на COMMIT отдельно проверены: полезного результата и повторного business SELECT нет. Injected COMMIT failure — проверка scripted driver; потеря TCP-ответа COMMIT этим не воспроизводилась.

SQL самостоятельно авторизует исходный LOGIN OID, scoped grant и полный текущий claim/key. Read допускает истёкший аренда и закрытый gate, не продлевает аренда, не даёт разрешение на отправку. Настоящая подпись/nonce/trust не проверяется: возвращаются только проверенные на согласованность метаданные.

Внешней зависимости в корневом Go-модуле нет; конкретный pgx driver закреплён только в отдельном conformance module. Это первый read adapter к отдельной экспериментальной SQL-проекции. Production bootstrap/migrations, writer, `AttemptStore`, gate adapter, Controller/Executor/Witness и Argo CD остаются TARGET. Полная FZ/C5-приёмка не заявляется.

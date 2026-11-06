# Чтение Witness-финализации через database/sql

**AS-IS:** `Reader` реализует только `application.WitnessFinalizationReader`.
**TESTED prototype:** неизменённый `conformance/finalizationstore.Run` прошёл
через pgx и реальные PostgreSQL LOGIN: 10 групп, 57 PASS events с `-race`.
Фабрика и отдельный driver module — [finalizationpg](../../../../conformance/finalizationpg/README.md).

`New(db, expectedStore)` не делает I/O. Composition root владеет пулом,
credentials, primary endpoint, TLS и закрытием. Порт не принимает соединение
или транзакцию вызывающего. Этот UUID-native SQL profile требует канонические
UUID в нижнем регистре и положительные PostgreSQL integer версии store.
Opaque refs старых fixtures не переводятся в UUID и не получают aliases.

Каждый `LoadWitnessFinalization` начинает свежую read-only READ COMMITTED
транзакцию, выполняет один параметризованный SELECT из
`read_api.load_finalization_document`, проверяет единственность результата,
декодирует документ и применяет существующий `WitnessFinalizationQueryService`
к материализованному значению. Второго SQL-чтения для проверки нет. Только
после успешного COMMIT возвращает detached snapshot. Наблюдаемая ошибка,
включая Scan/Rows/Decode/контекст/COMMIT, возвращает нулевой snapshot.

Цикла retry в адаптере нет. `database/sql` может повторять получение плохого
соединения до business SELECT. Ошибки `driver.ErrBadConn` на запросе внутри
транзакции и на COMMIT отдельно проверены: полезного результата и повторного
business SELECT нет. Injected COMMIT failure — проверка scripted driver;
потеря TCP-ответа COMMIT этим не воспроизводилась.

SQL самостоятельно авторизует исходный LOGIN OID, scoped grant и полный
текущий claim/key. Read допускает истёкший lease и закрытый gate, не продлевает
lease, не даёт разрешение на отправку. Настоящая подпись/nonce/trust не
проверяется: возвращаются только проверенные на согласованность metadata.

Внешней зависимости в корневом Go-модуле нет; конкретный pgx driver закреплён
только в отдельном conformance module. Это первый read adapter к отдельной
экспериментальной SQL-проекции. Production bootstrap/migrations, writer,
`AttemptStore`, gate adapter, Controller/Executor/Witness и Argo CD остаются
TARGET. Полная FZ/C5-приёмка не заявляется.

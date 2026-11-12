# Автоматическая доставка v2 после подтверждённой публикации

Примените [031](../sql/operationstore/031_pod_trust_state_dispatch.sql) после
[030](../sql/operationstore/030_pod_trust_state_jobs.sql) в OperationStore и
[004](../sql/checkpointfloor/004_v2_delivery_dispatch.sql) после
[003](../sql/checkpointfloor/003_v2_delivery_jobs.sql) на независимом floor.
Настройте [публикацию v2](../conformance/truststatejob/README.md) и
[поток доставки](../conformance/deliveryjob/README.md) с исходным snapshot ID.

## Полномочия

Владелец OperationStore назначает отдельный клиентский mTLS LOGIN на чтение
подтверждённой публикации для уже зарегистрированного потока заданий.

~~~sql
GRANT pipeline_pod_trust_state_relay_reader TO relay_reader;
INSERT INTO pipeline_admission.pod_trust_state_relay_readers (snapshot_id, login, role_oid)
SELECT :'snapshot_id', rolname, oid FROM pg_roles WHERE rolname = 'relay_reader';
~~~

Владелец floor назначает другой LOGIN на постановку для уже зарегистрированного
checkpoint, enrollment, инкарнации и purpose. Consumer использует существующий
LOGIN с `aprime_floor_delivery_worker` и `aprime_floor_writer`.

~~~sql
GRANT aprime_floor_delivery_enqueuer TO relay_enqueuer;
INSERT INTO floor_core.delivery_enqueuers
    (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose, login, role_oid)
SELECT :'service_id', :'incarnation_id', :'checkpoint_id', :'enrollment_id', :'purpose', rolname, oid
FROM pg_roles WHERE rolname = 'relay_enqueuer';
~~~

Relay получает только два выделенных сертификата и конфигурацию подключений.
Consumer получает доступ к независимому floor, HTTPS-feed, публичным корням и
своему локальному checkpoint. Publisher хранит свой сертификат OperationStore
и приватный корень отдельно. Инкарнация, созданная при восстановлении floor,
требует отдельной регистрации потока и LOGIN/OID.

## Запуск

Для регулярного запуска доступен [профиль Docker Compose](../scripts/docker-delivery/README.md).

Supervisor может запускать relay и consumer параллельно до публикации.
Для каждого потока и получателя используйте собственные конфигурации.

~~~sh
aprime-pod-trust-state-delivery-relay RELAY_CONFIG
aprime-pod-trust-state-delivery-job run-next FOLLOW_CONFIG outcome_attestation
~~~

Для Witness передайте `observation_witness` и конфигурации его потока. В relay
конфигурации задайте следующие поля точными именами.

| Поле | Значение |
|---|---|
| `Version` | `aprime-pod-trust-state-delivery-relay/v2` |
| `Scope` | `ServiceID`, `IncarnationID`, `CheckpointID`, `EnrollmentID`, `Purpose`, `SnapshotID` |
| `Source`, `Floor` | По одному `Address` (IP), `Port`, `Name` (БД), `User` и `TLS` с `CAFile`, `CertificateFile`, `KeyFile`, `ServerName` и `LeafSPKIDigest` |
| `Policy` | `MaxAttempts` (1–16), `DelayMilliseconds` (1–5000), `MaxElapsedMilliseconds` (1–30000), `AttemptMilliseconds` (1–15000, в пределах общего бюджета) |

`run-next` использует существующую конфигурацию
`aprime-pod-trust-state-follow/v2`. Её `Policy` задаёт ожидание очереди и
существующее ограничение на получение envelope. Процессы ограничены по времени,
завершаются после одной постановки или доставки и запускаются supervisor по
его расписанию. Номер ревизии и ручной INSERT для каждого события не требуются.

## Подтверждение и отказ

- Relay читает текущую незаблокированную ревизию после подтверждённого COMMIT
  чтения. Дайджест принятой публикации должен совпасть с дайджестом в
  завершённом отчёте publisher. Ожидание прекращается по бюджету или при
  ошибке SQL. Неподтверждённая либо истёкшая публикация даёт пустой результат
  чтения.
- Enqueue сохраняет исходный pin, включая 30-секундное окно. Параллельные
  одинаковые постановки возвращают одну запись. Конфликтующий pin отклоняется.
  Потеря ответа на COMMIT завершает текущий relay без результата. Следующий
  запуск может сверить точный повтор в пределах исходного окна.
- `run-next` ждёт последнее задание, выбирает живое `queued` и подтверждает
  единственный claim. Consumer сверяет действительную подпись, исходный корень,
  дайджест и подписанные метаданные до записи floor и локального checkpoint.
  Ошибка claim, adoption или отчёта завершает запуск. Для сверки используйте
  `status` и предусмотренный [read-only recovery](../conformance/deliveryjob/README.md).
- Чтение источника и enqueue происходят в разных БД. Источник может продвинуться
  между ними. Если feed уже отдаёт другую ревизию, consumer отвергнет её для
  заявленного pin. Постановка и отчёт доставки служат административными
  записями. Актуальное решение для CI выдаёт отдельный outcome verifier.

## Доставка снимка доверия v2 через I2P

Для I2P outcome зарегистрируйте обычный v2 поток `outcome_attestation`.
В baseline и v2 authority используйте `Scope.EndpointDigest` из
квалифицированной цели Executor и Witness. Publisher подписывает отзыв
в том же scope. `relay` использует этот `SnapshotID` и ставит в очередь
точную ревизию, дайджест подписанного снимка и исходное окно. Для relay
действуют существующие два независимых mTLS подключения к БД.

Для получения feed через SAM укажите в конфигурации `run-next` следующие
поля в `Fetch.Feed`. Тот же набор принимает одноразовый v2 fetch.

| Поле | Значение |
| --- | --- |
| `Profile` | `i2p_destination_tls` |
| `I2P.SAMAddress` | Закреплённый числовой IP и порт SAM |
| `I2P.Destination` | Полный публичный Destination feed в каноническом I2P Base64 |
| `I2P.RouteDigest` | [Дайджест SAM/TLS маршрута](TRANSPORT-LAB-2026-11-12/A-PRIME.md#транспорт-i2p_destination_tls) для Destination **feed** |
| `I2P.CADigest`, `I2P.CredentialDigest` | SHA-256 точных байтов CA-файла и DER клиентского сертификата feed |
| `I2P.TLS` | `CAFile`, `CertificateFile`, `KeyFile`, `ServerName` (вычисленное имя feed `.b32.i2p`), `LeafSPKIDigest` |

Опустите прямые поля `Address`, `Port` и `TLS` внутри `Fetch.Feed`.
Сертификат клиента feed выдаётся отдельно от Executor и Witness.
Используйте `AuthorityPort = 443` в конфигурации HTTPS-feed. `Address` и
`Port` задают фактический listener туннеля, например `127.0.0.1:8444`.
`ServerName` совпадает с именем TLS feed. `StreamID` и закреплённый mTLS
читатель соответствуют исходной регистрации consumer.

После claim `run-next` открывает SAM STREAM к полному Destination feed,
проверяет TLS 1.3 и читает точный путь снимка. Ошибка SAM/TLS или
чужой путь приводят к отказу без перехода на прямое подключение.
Дайджест маршрута feed защищает получение. V2 outcome фиксирует профиль
и дайджест маршрута **workload**. Подписанный scope доверия закрепляет
тот же дайджест workload. Consumer подтверждает подпись, исходный stream
и scope до записи независимого floor и локального checkpoint.
Успешный отчёт доставки относится к снимку доверия. Для решения CI
передавайте outcome envelope отдельно в current verifier.

Офлайн проверены SAM/TLS на loopback и цепочка publisher → relay →
`run-next` с синтетическими ключами, моделью БД и файловым checkpoint.
Подписанная подмена маршрута отклоняется до продвижения floor. Живой
прогон с PostgreSQL, KMS и `i2pd` имеет статус `NOT RUN`.

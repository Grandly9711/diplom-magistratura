# Автоматическая доставка v2 после подтверждённой публикации

<details>
<summary>На других языках</summary>

**Русский** · [English](APRIME-V2-DELIVERY-DISPATCH.en.md) · [简体中文](APRIME-V2-DELIVERY-DISPATCH.zh-CN.md)

</details>

<a id="автоматическая-доставка-v2-после-подтверждённой-публикации"></a>

Примените [031](../sql/operationstore/031_pod_trust_state_dispatch.sql) после [030](../sql/operationstore/030_pod_trust_state_jobs.sql) в OperationStore и [004](../sql/checkpointfloor/004_v2_delivery_dispatch.sql) после [003](../sql/checkpointfloor/003_v2_delivery_jobs.sql) на независимом floor. Настройте [публикацию v2](../conformance/truststatejob/README.md) и [поток доставки](../conformance/deliveryjob/README.md) с исходным снимок ID.

<a id="полномочия"></a>

## Полномочия

Владелец OperationStore назначает отдельный клиентский mTLS LOGIN на чтение подтверждённой публикации для уже зарегистрированного потока заданий.

~~~sql
GRANT pipeline_pod_trust_state_relay_reader TO relay_reader;
INSERT INTO pipeline_admission.pod_trust_state_relay_readers (snapshot_id, login, role_oid)
SELECT :'snapshot_id', rolname, oid FROM pg_roles WHERE rolname = 'relay_reader';
~~~

Владелец floor назначает другой LOGIN на постановку для уже зарегистрированного контрольная точка, регистрация, инкарнации и purpose. Consumer использует существующий LOGIN с `aprime_floor_delivery_worker` и `aprime_floor_writer`.

~~~sql
GRANT aprime_floor_delivery_enqueuer TO relay_enqueuer;
INSERT INTO floor_core.delivery_enqueuers
    (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose, login, role_oid)
SELECT :'service_id', :'incarnation_id', :'checkpoint_id', :'enrollment_id', :'purpose', rolname, oid
FROM pg_roles WHERE rolname = 'relay_enqueuer';
~~~

Relay получает только два выделенных сертификата и конфигурацию подключений. Consumer получает доступ к независимому floor, HTTPS-feed, публичным корням и своему локальному контрольная точка. Publisher хранит свой сертификат OperationStore и приватный корень отдельно. Инкарнация, созданная при восстановлении floor, требует отдельной регистрации потока и LOGIN/OID.

<a id="запуск"></a>

## Запуск

Для регулярного запуска доступен [профиль Docker Compose](../scripts/docker-delivery/README.md).

Supervisor может запускать relay и consumer параллельно до публикации. Для каждого потока и получателя используйте собственные конфигурации.

~~~sh
aprime-pod-trust-state-delivery-relay RELAY_CONFIG
aprime-pod-trust-state-delivery-job run-next FOLLOW_CONFIG outcome_attestation
~~~

Для Witness передайте `observation_witness` и конфигурации его потока. В relay конфигурации задайте следующие поля точными именами.

| Поле | Значение |
|---|---|
| `Version` | `aprime-pod-trust-state-delivery-relay/v2` |
| `Scope` | `ServiceID`, `IncarnationID`, `CheckpointID`, `EnrollmentID`, `Purpose`, `SnapshotID` |
| `Source`, `Floor` | По одному `Address` (IP), `Port`, `Name` (БД), `User` и `TLS` с `CAFile`, `CertificateFile`, `KeyFile`, `ServerName` и `LeafSPKIDigest` |
| `Policy` | `MaxAttempts` (1–16), `DelayMilliseconds` (1–5000), `MaxElapsedMilliseconds` (1–30000), `AttemptMilliseconds` (1–15000, в пределах общего бюджета) |

`run-next` использует существующую конфигурацию `aprime-pod-trust-state-follow/v2`. Её `Policy` задаёт ожидание очереди и существующее ограничение на получение envelope. Процессы ограничены по времени, завершаются после одной постановки или доставки и запускаются supervisor по его расписанию. Номер ревизии и ручной INSERT для каждого события не требуются.

<a id="подтверждение-и-отказ"></a>

## Подтверждение и отказ

- Relay читает текущую незаблокированную ревизию после подтверждённого COMMIT чтения. Дайджест принятой публикации должен совпасть с дайджестом в завершённом отчёте publisher. Ожидание прекращается по бюджету или при ошибке SQL. Неподтверждённая либо истёкшая публикация даёт пустой результат чтения.
- Enqueue сохраняет исходный pin, включая 30-секундное окно. Параллельные одинаковые постановки возвращают одну запись. Конфликтующий pin отклоняется. Потеря ответа на COMMIT завершает текущий relay без результата. Следующий запуск может сверить точный повтор в пределах исходного окна.
- `run-next` ждёт последнее задание, выбирает живое `queued` и подтверждает единственный claim. Consumer сверяет действительную подпись, исходный корень, дайджест и подписанные метаданные до записи floor и локального контрольная точка. Ошибка claim, adoption или отчёта завершает запуск. Для сверки используйте `status` и предусмотренный [Восстановление только для чтения](../conformance/deliveryjob/README.md).
- Чтение источника и enqueue происходят в разных БД. Источник может продвинуться между ними. Если feed уже отдаёт другую ревизию, consumer отвергнет её для заявленного pin. Постановка и отчёт доставки служат административными записями. Актуальное решение для CI выдаёт отдельный outcome verifier.

<a id="доставка-снимка-доверия-v2-через-i2p"></a>

## Доставка снимка доверия v2 через I2P

Для I2P outcome зарегистрируйте обычный v2 поток `outcome_attestation`. В baseline и v2 authority используйте `Scope.EndpointDigest` из квалифицированной цели Executor и Witness. Publisher подписывает отзыв в том же scope. `relay` использует этот `SnapshotID` и ставит в очередь точную ревизию, дайджест подписанного снимка и исходное окно. Для relay действуют существующие два независимых mTLS подключения к БД.

Для получения feed через SAM укажите в конфигурации `run-next` следующие поля в `Fetch.Feed`. Тот же набор принимает одноразовый v2 fetch.

| Поле | Значение |
| --- | --- |
| `Profile` | `i2p_destination_tls` |
| `I2P.SAMAddress` | Закреплённый числовой IP и порт SAM |
| `I2P.Destination` | Полный публичный Destination feed в каноническом I2P Base64 |
| `I2P.RouteDigest` | [Дайджест SAM/TLS маршрута](../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.ru.md#транспорт-i2p_destination_tls) для Destination **кормить** |
| `I2P.CADigest`, `I2P.CredentialDigest` | SHA-256 точных байтов CA-файла и DER клиентского сертификата feed |
| `I2P.TLS` | `CAFile`, `CertificateFile`, `KeyFile`, `ServerName` (вычисленное имя feed `.b32.i2p`), `LeafSPKIDigest` |

Опустите прямые поля `Address`, `Port` и `TLS` внутри `Fetch.Feed`. Сертификат клиента feed выдаётся отдельно от Executor и Witness. Используйте `AuthorityPort = 443` в конфигурации HTTPS-feed. `Address` и `Port` задают фактический listener туннеля, например `127.0.0.1:8444`. `ServerName` совпадает с именем TLS feed. `StreamID` и закреплённый mTLS читатель соответствуют исходной регистрации consumer.

До чтения очереди `run-next` проверяет числовой адрес и порт прямого профиля либо закреплённый маршрут выбранного транспорта. Для I2P проверка охватывает адрес SAM, Destination, имя TLS и дайджест маршрута. После claim клиент загружает ключи и сверяет срок переданной цепочки сертификата читателя при открытии профиля и перед первым подключением к SAM при каждой попытке. Затем он открывает SAM STREAM к полному Destination feed, проверяет TLS 1.3 и читает точный путь снимка. Ошибка SAM/TLS или чужой путь приводят к отказу без перехода на прямое подключение. Дайджест маршрута feed защищает получение. V2 outcome фиксирует профиль и дайджест маршрута **рабочая нагрузка**. Подписанный scope доверия закрепляет тот же дайджест workload. Consumer подтверждает подпись, исходный stream и scope до записи независимого floor и локального контрольная точка. Успешный отчёт доставки относится к снимку доверия. Для решения CI передавайте outcome envelope отдельно в current verifier.

Офлайн проверены SAM/TLS на loopback и цепочка publisher → relay → `run-next` с синтетическими ключами, моделью БД и файловым контрольная точка. Подписанная подмена маршрута отклоняется до продвижения floor. Живой прогон с PostgreSQL, KMS и `i2pd` имеет статус `NOT RUN`.

<a id="доставка-снимка-доверия-v2-через-tor"></a>

## Доставка снимка доверия v2 через Tor

Для расписания используйте [профиль Docker Compose для Tor Lab](../scripts/docker-delivery/README.md#пара-для-tor-lab).

Для `run-next` и одноразового v2 fetch задайте в `Fetch.Feed` `Profile: tor_exit_tls` и вложенный объект `Tor`.

| Поле | Значение |
| --- | --- |
| `Tor.Endpoint` | Точный HTTPS origin feed, например `https://feed.example.test`. Используйте DNS-имя и явный порт, если требуется порт, отличный от 443. |
| `Tor.SOCKSAddress` | Числовой IP и порт выделенного SOCKS5 listener |
| `Tor.RouteDigest` | SHA-256 от UTF-8 строки `"aprime/tor-exit-route/v1\n" + Endpoint + "\n" + SOCKSAddress` |
| `Tor.CADigest`, `Tor.CredentialDigest` | SHA-256 точных байтов CA-файла и DER листового сертификата читателя |
| `Tor.TLS` | `CAFile`, `CertificateFile`, `KeyFile`, точное `ServerName` feed и `LeafSPKIDigest` |

Дайджесты задаются в формате `sha256:<hex>`. Используйте отдельный mTLS-сертификат читателя feed с `clientAuth`. В `Fetch.Feed` опустите `Address`, `Port`, `TLS` и `I2P`. На HTTPS feed укажите публичное имя и `AuthorityPort` из origin, а адрес и порт listener задайте по фактической топологии. `StreamID` совпадает с регистрацией consumer. Дайджест Tor-маршрута feed закрепляется отдельно от дайджеста Kubernetes-маршрута в подписанном outcome и снимке доверия.

До взятия задания из очереди обработчик проверяет HTTPS-адрес feed, имя TLS-сервера, числовой адрес SOCKS и дайджест этого маршрута. Ошибка в маршруте оставляет задание в очереди. После взятия задания читатель загружает сертификат и проверяет срок его действия. Эту проверку он повторяет перед каждым соединением с SOCKS, в том числе при повторной попытке доставки. Затем он отправляет точное имя feed в SOCKS5 CONNECT и проверяет TLS 1.3 на том же потоке. Отказ SOCKS или TLS завершает попытку без прямого соединения. Независимый consumer применяет подписанный снимок по pin задания и фиксирует новую голову floor и контрольная точка.

~~~sh
GOPROXY=off GOSUMDB=off go test -mod=readonly -race \
  -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation
~~~

Тест использует синтетический SOCKS на loopback, штатный mTLS feed, модели очереди и floor и файловый контрольная точка. Живой прогон через Tor имеет статус `NOT RUN`.

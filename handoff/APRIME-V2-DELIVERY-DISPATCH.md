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

# PostgreSQL как защищённый operation store

<details>
<summary>На других языках</summary>

**Русский** · [English](POSTGRES-SECURITY.en.md) · [简体中文](POSTGRES-SECURITY.zh-CN.md)

</details>

<a id="postgresql-как-защищённый-operation-store"></a>

Статус: обязательное решение TARGET-A′. SQLite исключается из целевой архитектуры. PostgreSQL хранит operation/effect/attempt state, budgets, trust state, evidence метаданные и audit trail.

<a id="1-почему-postgresql-теперь-оправдан"></a>

## 1. Почему PostgreSQL теперь оправдан

PostgreSQL выбран не только ради объёма данных. Он создаёт отдельную границу доверия между controller и журналом решений, позволяет выдавать разные DB-роли, централизованно отзывать доступ, применять mTLS, вести резервное копирование/PITR и подключать только для чтения аудит без предоставления доступа к controller host.

При этом PostgreSQL не превращает запрос к Kubernetes в exactly-once effect. Потерянный ответ после dispatch по-прежнему требует `INDETERMINATE → Reconcile`.

<a id="2-размещение-и-сетевая-изоляция"></a>

## 2. Размещение и сетевая изоляция

Предпочтительная топология:

- PostgreSQL находится в отдельном management security zone, а не в target Kubernetes cluster;
- private конечная точка, отсутствует public IP и публичный ingress;
- отдельная subnet/VLAN или отдельный namespace/management cluster;
- firewall/security group разрешает TCP только от controller workload identity/IP и резервная копия job;
- default-deny для остальных ingress и egress;
- административный доступ возможен только через отдельный bastion/VPN и break-glass процедуру;
- DNS-имя БД фиксировано в сертификат сервера, клиент использует `sslmode=verify-full`;
- доступ приложений к replication, резервная копия и administration endpoints разделён.

Если PostgreSQL развёрнут в Kubernetes, NetworkPolicy должна одновременно изолировать ingress и egress, а используемый CNI обязан фактически поддерживать NetworkPolicy. Kubernetes подчёркивает, что policy действует только при поддержке network plugin: [Сетевая политика Kubernetes](https://kubernetes.io/docs/concepts/services-networking/network-policies/).

Нельзя размещать PostgreSQL в том же failure domain, отказ которого является предметом эксперимента, иначе потеря сети к target cluster одновременно уничтожит доступ к operation store и исказит результаты восстановления.

<a id="3-защита-соединения"></a>

## 3. Защита соединения

Обязательная конфигурация:

- только `hostssl`, plaintext `host` rules отсутствуют;
- TLS с проверкой server hostname и CA (`sslmode=verify-full`);
- обязательный client certificate (`clientcert=verify-full` или `cert` authentication);
- отдельный короткоживущий сертификат для controller writer;
- CRL/ротация для скомпрометированных client certificates;
- точные database/user/CIDR в `pg_hba.conf`, после них явный `reject`;
- `listen_addresses` ограничен private interface;
- connection pool имеет небольшой фиксированный предел и тайм-аут.

PostgreSQL поддерживает TLS и проверку клиентских сертификатов, включая `verify-full` и CRL: [Безопасные соединения TCP/IP с SSL](https://www.postgresql.org/docs/current/ssl-tcp.html). Правила `pg_hba.conf` применяются по принципу первого совпадения; если ни одно правило не совпало, доступ запрещается: [Файл pg_hba.conf](https://www.postgresql.org/docs/current/auth-pg-hba-conf.html).

Пароль не является основным credential. Если аварийно используется пароль, только SCRAM-SHA-256, отдельный secret manager и короткая ротация; MD5 запрещён.

<a id="4-db-роли-и-минимальные-привилегии"></a>

## 4. DB-роли и минимальные привилегии

| Роль | LOGIN | Назначение | Запреты |
|---|---:|---|---|
| `pipeline_owner` | нет | Владелец schemas/functions/tables | Не используется runtime |
| `pipeline_migrator` | временно | Подписанные миграции | Выключена между миграциями |
| `pipeline_writer` | нет, group role | Контроллер Runtime | Не owner, не superuser, без DDL/TRUNCATE |
| `pipeline_reader` | нет, group role | Status/reporting | Только разрешённые views |
| `pipeline_auditor` | нет, group role | Проверка audit/evidence | только для чтения, отдельная сеть |
| `pipeline_backup` | нет, group role | Backup/PITR | Нет runtime mutation |
| `break_glass_admin` | обычно disabled | Аварийное восстановление | MFA, approval и полный аудит |

Краткоживущие certificate-mapped LOGIN principals получают членство только в нужной group role. Все роли: `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`. Приложение не владеет таблицами. `PUBLIC` лишается `CREATE` в database/schema и всех прав на таблицы/functions по умолчанию.

Предпочтительный режим writer — вызов ограниченных stored procedures с фиксированным `search_path`; прямой `UPDATE` audit/security tables не выдаётся. Миграции не запускаются автоматически runtime-процессом.

Порядок инициализации: создать отдельную database → выполнить core DDL доверенным администратором → выполнить `postgres-role-bootstrap.sql`, который передаёт ownership объектов роли `pipeline_owner` и выдаёт точечные grants → при необходимости применить research extension. `pipeline_writer` может обновлять только mutable core projections/lease/budget rows и `pipeline_audit.audit_streams`; immutable intents, sessions, plans, квитанция, evidence и decisions доступны ему только на чтение/добавление согласно назначению таблицы.

<a id="5-разделение-schemas"></a>

## 5. Разделение schemas

- `pipeline_core` — intents, plans, operations, effects, attempts, budgets и projections;
- `pipeline_audit` — append-only transitions, квитанция и evidence метаданные;
- `pipeline_security` — trust epochs, signer identities, compromise events и authorizations;
- `pipeline_research` — optional экспериментальный журнал;
- `pipeline_api` — views и security-definer procedures для runtime/read-only ролей.

Такое разделение не является самостоятельной защитой от superuser, но уменьшает случайное нарушение границ и позволяет выдавать точные права.

<a id="6-шифрование-данных"></a>

## 6. Шифрование данных

<a id="в-канале"></a>

### В канале

Весь трафик controller↔PostgreSQL шифруется mTLS. PostgreSQL указывает, что TLS защищает password, queries и returned data: [Варианты шифрования PostgreSQL](https://www.postgresql.org/docs/current/encryption-options.html).

<a id="на-носителе"></a>

### На носителе

- data volume шифруется на block/filesystem level с отдельным KMS-managed key;
- WAL, снимок, base резервная копия и object-storage archives шифруются отдельными ключами;
- резервная копия key не хранится на DB node;
- restore выполняется только в изолированный recovery environment;
- ротация ключей и регулярный restore-test обязательны.

Шифрование диска защищает украденный/отключённый носитель, но не защищает данные от атакующего, который уже контролирует работающий DB host с mounted filesystem. Эта граница явно отмечается в threat model.

<a id="в-таблицах"></a>

### В таблицах

Private закрытый ключ, Kubernetes credentials, DB passwords и расшифрованные secret values в PostgreSQL не сохраняются. База содержит только `credential_ref`, public-key/certificate дайджест, key ID, evidence дайджест и status метаданные.

Client-side envelope encryption применяется только если появятся действительно чувствительные payloads. Ключ расшифрования остаётся в KMS/клиенте. `pgcrypto` не защищает от полностью скомпрометированного DB host, поскольку plaintext и key могут присутствовать на сервере во время операции; это прямо оговорено документацией PostgreSQL.

<a id="7-транзакции-и-конкурентный-доступ"></a>

## 7. Транзакции и конкурентный доступ

Критические процедуры `admit_intent`, `reserve_attempt`, `commit_dispatch_marker`, `record_receipt`, `finalize_verification`, `advance_trust_epoch` выполняются транзакционно.

Для contested aggregate используется:

- `SELECT ... FOR UPDATE` для конкретного operation/effect/budget/trust-state;
- version columns и compare-and-set в `UPDATE ... WHERE state_version = $expected`;
- partial unique indexes для одного unresolved attempt и одного active binding;
- append-only history в той же transaction, что и смена projection;
- database constraints/triggers как последний локальный барьер;
- idempotency key с уникальным индексом.

`SERIALIZABLE` можно применять к редким trust/lease операциям. Делать все запросы `SERIALIZABLE` без retry-протокола нельзя: PostgreSQL законно возвращает serialization failure, который приложение обязано обработать.

<a id="8-writer-coordination"></a>

## 8. Координация писателей

PostgreSQL позволяет нескольким process подключаться к store, но thesis controller сохраняет модель одного active mutation coordinator. В БД хранится lease/fence token с монотонной generation; новый controller получает его под row lock.

Ограничение гарантии остаётся прежним:

> Lease/fence token ограничивает writer к доступному PostgreSQL, но не является fencing token,
> который Kubernetes API server проверяет в каждом mutation request.

Поэтому старый процесс после сетевой паузы всё равно обязан повторно проверить аренда, epoch, эпоха доверия, session identity и срок GuardDecision непосредственно перед dispatch. Даже эта проверка не даёт exactly-once внешнего effect.

<a id="9-аудит-и-защита-от-удаления-следов"></a>

## 9. Аудит и защита от удаления следов

Внутри PostgreSQL:

- transition/decision/receipt/evidence/compromise строки только в приложении;
- runtime role не имеет UPDATE/DELETE/TRUNCATE;
- audit chain связывает события `previous_hash → event_hash`;
- изменение projection и добавление audit event происходят в одной transaction;
- все security changes содержат actor identity, reason, ticket/evidence и эпоха доверия.

От DB superuser/скомпрометированного host внутренние triggers не защищают. Для максимальной изоляции audit events асинхронно экспортируются в независимый append-only/WORM sink. Потеря экспорта не должна блокировать уже начатую локальную transaction, но должна переводить систему в degraded/attention state согласно заданному lag budget.

<a id="10-backup-recovery-и-наблюдаемость"></a>

## 10. резервная копия, recovery и наблюдаемость

- зашифрованная база резервная копия + непрерывный архив WAL;
- фиксированные RPO/RTO;
- автоматическая проверка резервная копия checksum;
- регулярный restore drill;
- отдельные alert для authentication failures, privilege changes, replication lag, disk/WAL pressure, резервная копия age и audit-export lag;
- логи не содержат SQL parameters с секретами;
- monitoring role получает только системные views, необходимые для метрик.

<a id="11-что-должно-быть-доказано-тестами"></a>

## 11. Что должно быть доказано тестами

1. Из любой сети, кроме controller/backup/audit paths, TCP connection невозможен.
2. Без client certificate или с неверным CN/SAN доступ запрещён.
3. Controller не может CREATE/ALTER/DROP/TRUNCATE и не может читать credential material.
4. Reader не может выполнить mutation.
5. Writer не может изменить или удалить append-only audit row.
6. Скомпрометированный client certificate отзывается без переиздания server identity.
7. Crash между reserve, dispatch marker и квитанция восстанавливается без слепой повтор.
8. Две конкурентные попытки не превышают budget и не создают два unresolved Attempt.
9. Старый эпоха доверия отклоняется перед dispatch.
10. резервная копия реально восстанавливается, а restored store_uuid проверяется fail closed.
11. Истёкший executor аренда либо сменившийся current epoch не позволяют записать dispatch marker.

<a id="12-научная-формулировка-выбора"></a>

## 12. Научная формулировка выбора

> PostgreSQL используется как изолированное транзакционное хранилище состояния и аудита
> recovery-протокола. Сетевая, ролевая и криптографическая изоляция БД снижает вероятность
> подмены knowledge state, однако не устраняет неопределённость внешнего Kubernetes effect.

# Независимое чтение Deployment

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Свидетель получает запрос с challenge, читает Deployment через mTLS и подписывает снимок. Отдельный процесс проверяет точные сохранённые байты под своим LOGIN.

**Что проверить**

Сверьте идентификатор запроса, время и ключ свидетеля перед использованием результата. Независимое наблюдение фиксирует состояние в момент чтения.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Запрос и свидетельство | Цель и вызов связывают прочитанный объект с работой, для которой был запрошен снимок. Сопоставляйте их с независимо сохранённым ожиданием. |
| Байты и идентификатор | Хеш идентифицирует точное содержимое. Подпись и регистрация открытого ключа устанавливают, кто вправе подтверждать такое содержимое для данного назначения. |

Реализация · [service.go · NewCollector](../../internal/aprime/application/observation/service.go#L205)

Проверка или материалы · [check.py · main](check.py#L179)

[Определения](../../docs/wiki/entities.ru.md#witness) · [Алгоритм](../../docs/wiki/workflows.ru.md#proof) · [Криптография и допуск образов](../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Команда запускает локальную проверку. Сверьте набор выполненных случаев и сообщения о пропусках, прежде чем ссылаться на результат.

```sh
go test -count=1 ./conformance/observation
```

<a id="record"></a>

<a id="observationwitness-профиль-сбора-v1"></a>

## ObservationWitness: профиль сбора v1

`aprime-witness` обрабатывает один request: читает точный Deployment через mTLS, подписывает challenge и фактический снимок Ed25519/DSSE и атомарно сохраняет payload/envelope в PostgreSQL. `aprime-observation-check` — отдельный процесс Controller с собственной DB identity; он читает сохранённые bytes, проверяет их принятым DSSE backend и внешним ключом Witness, затем записывает результат. Это часть Controller, не полный Controller/Executor или цикл развёртывания.

Профиль не утверждает совпадение с намерением. `declaredTargetDigest` из Effect не приравнивается к SHA-256 HTTP-ответа: FW-03 открыт. Присутствие даёт `unavailable`, точный Kubernetes `404 Status/NotFound` — `currently_absent`. Ошибка TLS, тайм-аут, redirect, `403` или `5xx` не даёт снимок. UID, creationTimestamp, resourceVersion и managers подписываются как факты; они не доказывают причинность или принадлежность объекта отправке Executor.

FW-04 открыт. Сигнатура проверяется для явно указанного proof; proof не выбирается автоматически. `013_observation_bytes.sql` блокирует терминальную финализацию **всего профиля**, включая legacy-shaped proof без byte-строки. Публичный старый `submit_evidence` не принимает новый профиль; исторические профили сохраняют свой API. Привилегированный оператор остаётся вне этой границы.

<a id="запуск-и-конфигурация"></a>

### Запуск и конфигурация

```sh
aprime-witness --config /run/witness/config.json --request REQUEST_UUID
aprime-observation-check --config /run/controller/config.json --verification VERIFICATION_UUID
```

Все файлы и полномочия задаёт оператор. Witness получает только свой закрытый ключ, Observe client certificate и свой DB certificate. Checker получает публичный trust bundle/root и другой DB certificate. Его конфигурация отказывает при наличии WitnessPrivateKey или Kubernetes credentials. KUBECONFIG, SA token, системные CA и proxy не используются. Непустые `PG*` переменные отвергаются **до** парсера pgx, чтобы libpq service/pass files не стали дополнительным каналом конфигурации. Один процесс — одно соединение, один запрос, deadline 30 s, без retry. Потеря ответа на submit требует чтения request; это не разрешение повторить Effect.

Имена полей конфигурации регистрозависимы и должны точно совпадать с примером. Повторные ключи на любом уровне, Unicode/case aliases, `null` и неверный UTF-8 отвергаются до открытия ключей и соединений. Необязательные поля пропускаются; порядок полей, пробелы и JSON escapes точного имени не ограничены. Конфигурация остаётся доверенным вводом оператора: строгий разбор не проверяет её происхождение.

Форма конфигурации Witness (значения заменяет оператор; секреты здесь не приведены):

```json
{
  "Purpose": "witness",
  "Scope": {
    "StoreID": "00000000-0000-0000-0000-000000000001",
    "ClusterID": "00000000-0000-0000-0000-000000000002",
    "Namespace": "test-ns",
    "Deployment": "test-app",
    "Container": "app",
    "EndpointDigest": "sha256:<SHA256 канонического HTTPS origin без / в конце>",
    "LeafSPKIDigest": "sha256:<SHA256 DER SPKI leaf API server>"
  },
  "TrustFile": "/run/witness/trust.json",
  "TrustDigest": "sha256:<SHA256 всего DSSE bundle>",
  "RootPublicKey": "/run/witness/operator.pem",
  "WitnessPrivateKey": "/run/witness/signing.key",
  "Database": {
    "Address": "127.0.0.1", "Port": 5432, "Name": "owned", "User": "witness_login",
    "TLS": {
      "CAFile": "/run/witness/db-ca.pem", "CertificateFile": "/run/witness/db.pem",
      "KeyFile": "/run/witness/db.key", "ServerName": "db.example.test",
      "LeafSPKIDigest": "sha256:<SHA256 DER SPKI leaf PostgreSQL>"
    }
  },
  "Kubernetes": {
    "Endpoint": "https://127.0.0.1:6443",
    "TLS": {
      "CAFile": "/run/witness/api-ca.pem", "CertificateFile": "/run/witness/kube.pem",
      "KeyFile": "/run/witness/kube.key", "ServerName": "api.example.test",
      "LeafSPKIDigest": "sha256:<тот же pin, что Scope.LeafSPKIDigest>"
    }
  }
}
```

Checker использует `Purpose: controller`, те же внешние Scope/Trust pins и свой Database, без полей Kubernetes/WitnessPrivateKey. конечная точка задаётся явно; БД возвращает дайджест и идентификаторы, не URL или credential. Поддержан один IP PostgreSQL без DNS/fallback. Оба соединения требуют TLS 1.3, нормальную проверку цепочки/имени/срока и дополнительно leaf SPKI pin. Ротация — новая конфигурация.

Trust bundle — DSSE с `payloadType=application/vnd.aprime.witness-trust.v1+json`, подписанный отдельным операторским Ed25519 key. Внешне закрепляются root открытый ключ и SHA-256 **всего** bundle. Payload — каноническое struct-JSON из `observationcrypto.TrustDocument`: версия `aprime-witness-trust/v1`, UUID KeyID, `purpose=observation_witness`, base64 raw открытый ключ, epoch, NotBefore/NotAfter. Это offline профиль одного ключа; KMS/HSM, online distribution и отзыв root не реализованы. Key file не защищает от root узла.

Signed observation использует иной payloadType: `application/vnd.aprime.observation.v1+json`. Каноническое кодирование v1 — конкретный JSON Message/Challenge/Snapshot с UTC RFC3339Nano, определённым порядком полей и Go escaping; проверка требует byte-for-byte повторной сериализации. Это не JCS дайджест desired spec. Общие DSSE правила реализует принятый backend.

<a id="повторение-проверок"></a>

### Повторение проверок

Нужны **заранее подготовленные владельцем** Go >=1.26, Docker, OpenSSL, Python, кэш модулей, образы PostgreSQL 18 и golang:1.26. Runner ничего не устанавливает: `GOPROXY=off`, `GOSUMDB=off`, `GOTOOLCHAIN=local`, Docker `--pull=never` с уже имеющимся image ID. Текущий локальный кэш: `/tmp/aprime-pg-modcache`, Go: `/usr/local/go/bin/go`. Новые output directories обязательны.

```sh
python3 -I -B conformance/observation/check.py --unit --postgres --output /absolute/new-output
```

По решению владельца от 06.11.2026 разрешена подготовка актуальных обычных официальных Docker-образов; Alpine не используется. Выбор образов задаётся явно:

```sh
docker pull postgres:latest
docker pull golang:latest
python3 -I -B conformance/observation/check.py --unit --postgres \
  --postgres-image postgres:latest --process-image golang:latest \
  --output /absolute/new-latest-output
```

До создания стенда runner проверяет **оба** локальных образа, фиксирует image ID и RepoDigests в отчёте, затем запускает контейнеры по ID с `--pull=never`. Отсутствующий process image отказывает до создания PostgreSQL. Подготовка/pull выполняется отдельно оператором; повторное перемещение тега не меняет уже выбранный image ID. PostgreSQL пока ограничен major 18. Старые значения `postgres:18` / `golang:1.26` остаются defaults для повторения прежнего профиля. Образ процесса должен содержать `go`, `sh` и `cat`; проверенный executable profile использует официальный Go image. Версия Go внутри контейнера записывается отдельно от host compiler. Это новое окружение проверки; прежние evidence не переписываются.

`python3 -I -B conformance/observation/test_images.py` проверяет подготовку без настоящего Docker: отказ при недостающем образе и запуск по сохранённому ID после разрешения mutable tag. Эти проверки также входят в `--unit`.

`--unit` запускает race/TLS/parser/crypto/application проверки и шесть Go-мутантов на отдельных копиях. `--postgres` создаёт owned PostgreSQL 18, устанавливает исторические входы и 001–013, проверяет SQL admission и мутант eligibility, затем запускает настоящие Go binaries в **раздельных контейнерах** над mTLS PG и явно тестовым HTTPS API. Положительные подписи перепроверяет OpenSSL. Controller-key, чужой payloadType и изменённая подпись дают `invalid` в БД. SQL-only тестовые данные `valid` с нарочно неверными bytes используется отдельно только для SQL guard oracle; она не считается криптографическим результатом.

Режим kind проверен 06.11.2026 на обычных Docker-образах PostgreSQL 18.6 и Go 1.27.3, kind v0.33.0 / node v1.37.0 и kubectl v1.37.1. Использован явный Linux-профиль внутреннего IP node:

```sh
python3 -I -B conformance/observation/check.py --kind \
  --kind-bin /absolute/kind --kubectl-bin /absolute/kubectl \
  --kind-subnet 172.30.221.0/24 --kind-internal-endpoint \
  --postgres-image postgres:latest --process-image golang:latest \
  --output /absolute/new-kind-output
```

Preflight требует kind v0.33.0 и уже имеющийся образ `kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`. Если образа нет, exit 2 **до создания** PG/cluster, без скачивания. При наличии используется локальный image ID и отдельная internal Docker network. `--kind-subnet` обязателен: оператор выбирает незанятый private IPv4 /24; указанный пример был свободен на машине прогона. Меняется только сеть этого стенда. Её gateway закрепляется через только для чтения `/etc/hosts` собственного node: это устраняет пустой DNS IP в entrypoint kind при отсутствии default route у internal bridge. Настройки Docker daemon, host DNS и существующие сети не изменяются.

Docker 26 не публикует API-порт из этой internal-сети. В явном профиле `--kind-internal-endpoint` единственная распознаваемая ошибка kind — финальный export внешнего kubeconfig после готовности control-plane. Её exit 1 и причина сохраняются в отчёте. Другие ошибки по-прежнему останавливают прогон. Для работы экспортируется собственный internal kubeconfig; адрес берётся только из exact live Docker node нужного image/cluster label/сети, затем независимо проверяются TLS, `/readyz`, server version, RBAC и apiserver audit. конечная точка фиксируется до выдачи challenge и остаётся единственным в Witness config. Это отдельный проверенный профиль; успешный stock `kind create` с loopback-export здесь не заявлен.

Если в node image не хватает встроенных Kubernetes images, запуск должен упасть, а не докачать их. Kubeconfig/CSR/namespace/кластер принадлежат только стенду; рабочий kubeconfig владельца не читается. Реальные пять RBAC 403, exact GET URI, подписи/проверка двух наблюдений и cleanup прошли в указанном internal-профиле. Реплики workload равны нулю; запуска Pod/эффекта это не доказывает. Результаты и оставшиеся границы — в [отчёте 06.11](../../handoff/ARCHIVE.md#handoff-implementation-observation-docker-2026-11-06.md).

Операторские credentials, закрытый ключ и TLS keys удаляются в cleanup, binary artifacts и приватные state directories не входят в handoff. Отчёты и точная область проверенного — в [передача](../../handoff/ARCHIVE.md#handoff-implementation-witness-runtime-2026-10-28.md).

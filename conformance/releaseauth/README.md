# Проверка разрешения до приёмки

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Проверяющий получает замороженный DSSE-конверт и ожидаемый контекст выпуска. Он связывает цель и образ с ключом, зарегистрированным доверенной стороной.

**Что проверить**

Подмена цели или ключа исключает принятие. Самостоятельно запустить Pod этот публичный проверяющий не может.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Заранее заданные параметры | Цель, digest разрешённого образа, план и полномочия участника задают область решения. Сравнивайте с запрошенной операцией до исполнения. |
| Запись допуска | Идентификатор попытки или маркера связывает решение с журналом отправки. Фактическое состояние ресурса устанавливается последующим наблюдением. |

Реализация · [service.go · Valid](../../internal/aprime/application/releaseauth/service.go#L156)

Проверка или материалы · [check.py · main](check.py#L235)

[Определения](../../docs/wiki/entities.ru.md#plan) · [Алгоритм](../../docs/wiki/workflows.ru.md#admission) · [Криптография и допуск образов](../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/releaseauth/check.py --help
```

<a id="record"></a>

<a id="release-authorization-checker-prototype-profile-v1"></a>

## Проверка авторизации Release: профиль прототипа v1

`cmd/aprime-release-check` проверяет замороженные bytes release authorization до передачи их будущему Authorizer. Компонент реализован отдельно от Jenkins CLI, не обращается в сеть, Kubernetes или PostgreSQL. Успешный результат — локальная проверка, а не admission, GuardDecision, AuthorizedCommand или исход развёртывания.

Это узкий deploy-only профиль для дальнейшей реализации. Поля опираются на [контракт §5](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.ru.md) и [уточнение binding](../../handoff/ARCHIVE.md#draft-adr-implementation-secureworkload-2026-10-01.md). Он не означает принятие владельцем всего проекта К4/К12, CRD или канонизации. Predicate URI и версия spec projection задаются внешней политикой; домен проекта не выдумывается. `example.invalid` и `example-spec/v1` в тестах — только фикстуры.

<a id="входы-и-граница-доверия"></a>

### Входы и граница доверия

```bash
go build -o /tmp/aprime-release-check ./cmd/aprime-release-check
/tmp/aprime-release-check \
  --envelope /trusted/frozen/envelope.json \
  --payload /trusted/frozen/payload.json \
  --payload-sha256 sha256:PAYLOAD_HEX \
  --expected /trusted/intake/expected.json \
  --authority /trusted/policy/authority.json \
  --public-key /trusted/policy/release-public.pem
```

Все пути явные, regular files с ограничением размера. Envelope ограничен 128 KiB, payload/expected — 64 KiB, authority/PEM — 16 KiB. Код выхода: `0` — проверено (либо `--help`), `1` — отказ проверки, `2` — ошибка аргументов, файлов или формата operator configuration. При отказе до вывода результата stdout пуст.

`expected.json` поступает от доверенного intake/policy provider независимо от подписи. Его пример есть в [фикстуре](../../handoff/ARCHIVE.md#release-verifier-implementation-2026-11-06-evidence). `controlDomainID` берётся из проверенной регистрации ControlDomain/store; `canonicalizationVersion` и `specDigest` — от закреплённого upstream codec. Этот checker их не вычисляет, не проверяет CR UID/generation и не удостоверяет регистрацию store. `artifactDigest` должен уже быть проверен отдельной политикой ArtifactAuthorization; release signature её не заменяет.

`authority.json` — отдельная текущая запись внешнего реестра: `controlDomainID`, `keyID`, `principal`, `purpose=release_authority`, `status=active`, `trustEpoch`, `notBefore`, `notAfter`, `publicKeyDigest`. PEM содержит только PKIX Ed25519 `PUBLIC KEY`; дайджест относится к его **байты 32**, не PEM/DER. Caller отвечает за подлинность, актуальность и допустимость этой записи для данного контекста. CLI читает локальный снимок; загрузчик подписанного trust bundle, online отзыв и доказательство актуальности registry здесь не реализованы. Envelope `keyid`, principal из CR, Git author и Argo status не выбирают ключ.

<a id="подписанный-профиль"></a>

### Подписанный профиль

DSSE проверяется существующим Ed25519 backend над точными исходными bytes, без JSON canonicalization или пересборки payload. `payloadType` равен `application/vnd.in-toto+json`. Требуются один signature и `_type=https://in-toto.io/Statement/v1`. Единственный subject содержит один lowercase `sha256` дайджест; его `name` информационный. Стандартные расширения Statement/ResourceDescriptor разрешены, включая `null` у неинтерпретируемого поля. См. [заявление in-toto](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md) и [DSSE конверт](https://github.com/secure-systems-lab/dsse/blob/master/envelope.md).

| Поле predicate | Проверка и независимый источник ожидания |
|---|---|
| `controlDomainID`, `canonicalizationVersion` | Exact equality с trusted intake/store policy; authority принадлежит тому же домену |
| `principal`, `releaseAuthorityKeyID` | Exact equality с внешним key→principal registry |
| `specDigest`, `clusterIdentity`, `namespace`, `resourceName`, `deploymentName`, `container` | Exact equality с ожидаемым spec/CR/target; cluster identity — `sha256:HEX`, не context name |
| `clientRequestID`, `sourceRevision`, `authorizationLocator`, `transportProfile` | Exact equality с intake; поддержаны только три существующих transport profiles |
| `intentRevision`, `configRepository` | Ревизия — lowercase Git hex40/hex64; repository identity — точный allowlist из policy |
| `notAfter` | Не истёк по Clock; не позже key validity; часы повторно читаются после crypto |
| `action` | Только `deploy`; `decommission` отвергается |
| `expectedDeploymentUID` | Необязательный непустой UID; exact equality с независимым ожиданием; отсутствие и значение различаются |

Все перечисленные поля, кроме optional UID, обязательны. Predicate schema и operator JSON закрыты: unknown fields, null, duplicate members и case/Unicode aliases отвергаются. Невалидные UTF-8/UTF-16, глубина JSON >64 и trailing values отвергаются. `predicateType` — exact externally pinned absolute URI; checker не загружает его содержимое. `sourceRevision` и `intentRevision` могут различаться: конфигурационный commit подписывается после создания и не берётся из аннотации Argo. Проверка подписи не доказывает, из какого commit выполнился Argo sync.

`Verified` хранит detached bytes и claims, а не экспортируемый mutable approval. Каждый вызов заново проверяет crypto, эпоха доверия и время. CLI использует UTC wall clock хоста и сообщает `checkedAt`; это не доказательство доверенных DB часов. Срок не обрезается искусственными 10 минутами. Для future admission/PEP нужны согласованные часы и свежая политика непосредственно в месте использования.

<a id="воспроизведение"></a>

### Воспроизведение

Нужны Python 3 и Docker с уже загруженным обычным `golang:latest` (Go + OpenSSL). Образ разрешается в неизменяемый image ID один раз за run. Pull, Go module fetch, Alpine и доступ контейнеров к сети не используются.

```bash
python3 -I -B conformance/releaseauth/check.py \
  --image golang:latest --output /tmp/release-check-new-run
python3 -I -B conformance/releaseauth/mutate.py \
  --image golang:latest --output /tmp/release-check-new-mutants
```

Каждый output должен быть новым каталогом. `check.py` собирает binary в Docker, самостоятельно формирует DSSE PAE в Python и подписывает через OpenSSL. Проверка Go получает только публичные inputs в отдельном только для чтения mount, без сети и закрытый ключ, от non-root UID. 28 именованных случаев включают 2 положительных, валидные чужие подписи, expiry/revocation/purpose/epoch и неоднозначный JSON. В evidence остаются public тестовые данные, хеши, команды, exit codes и stdout/stderr в JSON. Binary, build cache и закрытый ключ удаляются из disposable directory. `mutate.py` отключает 10 правил только в копиях исходников; named semantic test должен действительно выполниться и упасть. Compile error не считается успехом.

<a id="следующий-срез"></a>

### Следующий срез

Связать checker с context-preserving admission adapter: атомарно сохранять проверенные bytes и весь ожидаемый контекст и повторно проверять их у Authorizer, Guard и PEP с актуальными policy/time. SQL `008–009` пока принимает метаданные внешней проверки; этот CLI не меняет её и не выдаёт grants автоматически. Fetch остаётся отдельным Guarded contact Effect. FW-03/FW-04 observation matching и selection этим срезом не решаются.

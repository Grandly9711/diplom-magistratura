# Release authorization checker: prototype profile v1

`cmd/aprime-release-check` проверяет замороженные bytes release authorization
до передачи их будущему Authorizer. Компонент реализован отдельно от Jenkins CLI,
не обращается в сеть, Kubernetes или PostgreSQL. Успешный результат — локальная
проверка, а не admission, GuardDecision, AuthorizedCommand или исход развёртывания.

Это узкий deploy-only профиль для дальнейшей реализации. Поля опираются на
[контракт §5](../../handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md) и
[уточнение binding](../../handoff/DRAFT-ADR-codex-SecureWorkload-2026-10-01.md).
Он не означает принятие владельцем всего проекта К4/К12, CRD или канонизации.
Predicate URI и версия spec projection задаются внешней политикой; домен проекта
не выдумывается. `example.invalid` и `example-spec/v1` в тестах — только фикстуры.

## Входы и граница доверия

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

Все пути явные, regular files с ограничением размера. Envelope ограничен 128 KiB,
payload/expected — 64 KiB, authority/PEM — 16 KiB. Код выхода: `0` — проверено
(либо `--help`), `1` — отказ проверки, `2` — ошибка аргументов, файлов или формата
operator configuration. При отказе до вывода результата stdout пуст.

`expected.json` поступает от доверенного intake/policy provider независимо от
подписи. Его пример есть в
[фикстуре](../../handoff/RELEASE-VERIFIER-codex-2026-11-06-evidence/docker-run1/inputs/valid-pretty/expected.json).
`controlDomainID` берётся из проверенной регистрации ControlDomain/store;
`canonicalizationVersion` и `specDigest` — от закреплённого upstream codec.
Этот checker их не вычисляет, не проверяет CR UID/generation и не удостоверяет
регистрацию store. `artifactDigest` должен уже быть проверен отдельной политикой
ArtifactAuthorization; release signature её не заменяет.

`authority.json` — отдельная текущая запись внешнего реестра: `controlDomainID`,
`keyID`, `principal`, `purpose=release_authority`, `status=active`, `trustEpoch`,
`notBefore`, `notAfter`, `publicKeyDigest`. PEM содержит только PKIX Ed25519
`PUBLIC KEY`; digest относится к его **raw 32 bytes**, не PEM/DER. Caller отвечает
за подлинность, актуальность и допустимость этой записи для данного контекста.
CLI читает локальный snapshot; загрузчик подписанного trust bundle, online
revocation и доказательство актуальности registry здесь не реализованы.
Envelope `keyid`, principal из CR, Git author и Argo status не выбирают ключ.

## Подписанный профиль

DSSE проверяется существующим Ed25519 backend над точными исходными bytes,
без JSON canonicalization или пересборки payload. `payloadType` равен
`application/vnd.in-toto+json`. Требуются один signature и
`_type=https://in-toto.io/Statement/v1`. Единственный subject содержит один
lowercase `sha256` digest; его `name` информационный. Стандартные расширения
Statement/ResourceDescriptor разрешены, включая `null` у неинтерпретируемого поля.
См. [in-toto Statement](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)
и [DSSE envelope](https://github.com/secure-systems-lab/dsse/blob/master/envelope.md).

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

Все перечисленные поля, кроме optional UID, обязательны. Predicate schema и
operator JSON закрыты: unknown fields, null, duplicate members и case/Unicode
aliases отвергаются. Невалидные UTF-8/UTF-16, глубина JSON >64 и trailing values
отвергаются. `predicateType` — exact externally pinned absolute URI; checker не
загружает его содержимое. `sourceRevision` и `intentRevision` могут различаться:
конфигурационный commit подписывается после создания и не берётся из аннотации
Argo. Проверка подписи не доказывает, из какого commit выполнился Argo sync.

`Verified` хранит detached bytes и claims, а не экспортируемый mutable approval.
Каждый вызов заново проверяет crypto, trust epoch и время. CLI использует UTC
wall clock хоста и сообщает `checkedAt`; это не доказательство доверенных DB
часов. Срок не обрезается искусственными 10 минутами. Для future admission/PEP
нужны согласованные часы и свежая политика непосредственно в месте использования.

## Воспроизведение

Нужны Python 3 и Docker с уже загруженным обычным `golang:latest` (Go + OpenSSL).
Образ разрешается в неизменяемый image ID один раз за run. Pull, Go module fetch,
Alpine и доступ контейнеров к сети не используются.

```bash
python3 -I -B conformance/releaseauth/check.py \
  --image golang:latest --output /tmp/release-check-new-run
python3 -I -B conformance/releaseauth/mutate.py \
  --image golang:latest --output /tmp/release-check-new-mutants
```

Каждый output должен быть новым каталогом. `check.py` собирает binary в Docker,
самостоятельно формирует DSSE PAE в Python и подписывает через OpenSSL. Проверка
Go получает только публичные inputs в отдельном read-only mount, без сети и
private key, от non-root UID. 28 именованных случаев включают 2 положительных,
валидные чужие подписи, expiry/revocation/purpose/epoch и неоднозначный JSON.
В evidence остаются public fixtures, hashes, команды, exit codes и stdout/stderr
в JSON. Binary, build cache и signing keys удаляются из disposable directory.
`mutate.py` отключает 10 правил только в копиях исходников; named semantic test
должен действительно выполниться и упасть. Compile error не считается успехом.

## Следующий срез

Связать checker с context-preserving admission adapter: атомарно сохранять
проверенные bytes и весь ожидаемый контекст и повторно проверять их у Authorizer,
Guard и PEP с актуальными policy/time. SQL `008–009` пока принимает metadata
внешней проверки; этот CLI не меняет её и не выдаёт grants автоматически.
Fetch остаётся отдельным Guarded contact Effect. FW-03/FW-04 observation matching
и selection этим срезом не решаются.

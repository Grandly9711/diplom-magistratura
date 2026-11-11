# Release authorization → admission → Guard

Реализован application-сценарий `internal/aprime/application/releaseadmission`
и driven adapter `internal/aprime/adapters/releasestore` поверх нового SQL-профиля
`014_release_context.sql`. Это интеграция с существующим disposable admission
kernel `001–013`, не production upgrade, Controller или SecureWorkload CRD.
Старые SQL-файлы и historical evidence не меняются.

## Три действия

| Go API / отдельный LOGIN | Действие и SQL gateway |
|---|---|
| `Service.Authorize` / Authorizer | Проверяет frozen DSSE bytes и независимый Context; `record_contextual_release` атомарно сохраняет полный document, Expected, policy provenance и exact envelope/payload |
| `Service.Admit` / intake | Сверяет сохранённый Context с независимо удержанным оригиналом, заново проверяет подпись/current policy; `admit_released_intent` принимает **сохранённый** document, без replacement-document параметра |
| `Service.Allow` / Guard | Сверяет Attempt с полным принятым контекстом, заново проверяет подпись/current policy; `record_released_guard` повторяет прежние Plan/session/observation/binding gates и записывает Allow |

`Store.Transact` выполняет каждый вызов один раз в READ COMMITTED на отдельной
mTLS connection. Verifier получает DB Clock и повторно читает `clock_timestamp`
после crypto. SQL заново проверяет store/domain/scope, release pin, signer
material/status/validity, epoch и signed expiry, включая stable-ID replay.
Смена pin между crypto и записью откатывает всю транзакцию. Потеря ответа COMMIT
возвращает ошибку и нулевой Receipt, без автоматического resend. Caller должен
сверить состояние по стабильным IDs до явного повтора.

`Context` содержит весь исходный admission Intent, включая exact template bytes,
principal, request, stream/revision, target, digest и Guard policy, а также все
поля `releaseauth.Expected`. Это **независимый** результат authenticated intake:
его нельзя восстанавливать из только что прочитанного DB record или Statement.
`SpecDigest` и соответствующая версия должны быть уже вычислены/проверены
upstream codec; здесь нет алгоритма SecureWorkload canonicalization. Guard
получает оригинальный Context снова и не принимает DB snapshot за ожидание.

`Policies.Current` — внешняя, аутентифицированная и актуальная policy source.
Она вызывается на каждом действии. DB возвращает только mirror, без key bytes;
Go сравнивает его с внешним pin и проверяет подпись внешним Ed25519 key. Новый
adapter не загружает signed trust bundle и не обеспечивает online revocation
самостоятельно. Authenticity/currentness внешней policy остаётся обязанностью
composition provider. Сравнение store UUID не доказывает integrity или отсутствие
одновременно работающих восстановленных копий.

## SQL и полномочия

`release_domains` регистрирует operator-only store/domain/spec policy на scope;
`release_contexts` — append-only provenance Authorizer. Регистрация не создаётся
автоматически из CR, envelope или пустой БД. `014` требует отсутствия admitted
intents; существующие строки не получают новую квалификацию задним числом.

Старые raw Authorizer/intake implementations перенесены в owner-only helpers.
ACL cleanup снимает также direct LOGIN и DEFAULT PRIVILEGES. Старый
`record_admitted_guard` оставляет только typed Deny/NoOp: истечение авторизации
не должно мешать честно сохранить отказ. Allow требует нового gateway.
Проверка полного принятого контекста и текущего pin повторяется на SQL
reserve/marker. Чтение Guard-проекции проверяет структуру, не захватывая заранее
trust/key locks; финальный Allow сохраняет прежний binding → trust/key порядок.

SQL **не** проверяет Ed25519. Украденный Authorizer DB credential по-прежнему
может записать ложное assertion; Go intake/Guard отвергают его после своей
проверки bytes. Возможность вызвать новый SQL gateway напрямую не заменяет Go
verification или будущий Executor PEP. Сохранённый Allow/Receipt не является
AuthorizedCommand и не доказывает результат Kubernetes mutation.

Retained-object adoption (`expectedDeploymentUID`) этим профилем отвергается
до транзакции: без отдельного binding-протокола оно не превращается в Create.
ArtifactAuthorization/provenance, полноценный CR codec, signed policy loader,
Executor PEP/dispatch, FW-03/FW-04 matching/selection остаются отдельной работой.
Существующий глобальный SQL trust/worker fence не стал scoped lease.

## Воспроизведение

Нужны Python 3, Docker, cached обычные Debian `golang:latest` и `postgres:latest`
и уже подготовленный module cache `/tmp/aprime-pg-modcache` с pinned root
dependencies. Pull, module fetch, Alpine, существующая БД или кластер не используются.

```bash
python3 -I -B conformance/releaseadmission/check.py \
  --process-image golang:latest --postgres-image postgres:latest \
  --subnet 172.30.222.0/24 --output /tmp/release-admission-new-run
python3 -I -B conformance/releaseadmission/mutate.py \
  --image golang:latest --postgres-image postgres:latest \
  --subnet 172.30.223.0/24 --output /tmp/release-admission-new-mutants
```

Output должен отсутствовать. Subnet — выбранная оператором свободная private
Docker /24; при конфликте runner отказывает, без fallback на host networking.
Образы разрешаются в локальные image IDs до использования. Runner создаёт
internal Docker network и один собственный PostgreSQL. Go executable запускает
каждую роль отдельным non-root/read-only контейнером, с отдельным mTLS mount;
release signing key остаётся в другом OpenSSL mount без сети.

`fixture/main.go` — только тестовый composition executable с generated config,
не production parser. Подписи настоящие: Python независимо формирует DSSE PAE,
OpenSSL подписывает, Go проверяет. Intake/spec/Plan/session/observation inputs
синтетические; Kubernetes не запускается и deployment success не утверждается.
Пакет сохраняет public requests/key и журналы; private keys, клиентские TLS
credentials и binary удаляются вместе с disposable directory/контейнерами.

18 live scenarios охватывают три действия, replay, context substitution,
поддельные DB assertions, purpose/scope ACLs, expiry с Deny/NoOp, key material
у marker, изменение actual admitted template, три детерминированные
verify→commit гонки и rollback при сбое context journal. Barrier в fixture
останавливает **после настоящего crypto**, затем оператор меняет DB pin.
Mutation runner требует именованный semantic failure: 7 Go и 2 SQL mutations;
ошибка компиляции или установки не считается обнаружением. Общий исторический
аудит этим runner не запускается.

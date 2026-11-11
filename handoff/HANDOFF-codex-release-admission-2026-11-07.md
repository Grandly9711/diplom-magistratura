# Release authorization → admission/Guard — 07.11.2026

Codex, один исполнитель и автор саморевью, по прямому указанию владельца.
Реализация закоммичена в `5c767b22`; общий аудит и независимая приёмка отложены.
Новый SQL-профиль `014`; `001–013`, прежние evidence и dependency versions
не изменены. Новый пакет хранится под датой начала работы:
[RELEASE-ADMISSION-codex-2026-11-06-evidence](RELEASE-ADMISSION-codex-2026-11-06-evidence/README.md).

## Что работает

`application/releaseadmission` и `adapters/releasestore` связывают настоящий
`releaseauth` verifier с существующим disposable admission kernel. Каждый вызов
проходит одну явную READ COMMITTED transaction на отдельной mTLS connection.

1. **Authorizer:** проверяет подпись frozen envelope/payload, независимые Expected
   и полный Intent; атомарно сохраняет exact bytes, document, Expected и policy
   provenance. Signed expiry берётся из verified claims.
2. **Intake:** получает тот же независимо удержанный Context, сравнивает его
   целиком с сохранённым и заново проверяет bytes/current policy. SQL принимает
   только замороженный document, без replacement-document параметра.
3. **Go Guard:** заново проверяет bytes против независимого Context и внешней
   текущей политики, затем записывает Allow через старые exact Plan/session/
   observation/binding gates и новые context/pin barriers.

DB Clock повторно читается после crypto. Current store/domain/scope, signer
material/status/window, release bundle pin и epoch проверяются также при записи,
включая replay; смена pin между проверкой и записью откатывает транзакцию.
Сравнение full admitted context и pin повторяется на SQL reserve/marker.
Receipt описывает локальную запись; при любом ошибочном/неопределённом COMMIT
service возвращает нулевой Receipt и не повторяет запрос автоматически.

`014` требует отсутствия admitted intents и operator-регистрации
`release_domains`; она не квалифицирует прежние строки. Старые raw Authorizer/
intake bodies стали owner-only, включая direct LOGIN/default ACL cleanup.
Legacy Guard entry принимает только Deny/NoOp: expiry не блокирует честный отказ.
Retained adoption с `expectedDeploymentUID` отвергается до транзакции, чтобы
не превратиться в Create без отдельного binding-протокола.

Саморевью сохранило binding → trust/key lock order: read-проекция Guard проверяет
структуру без преждевременных policy locks, финальная запись берёт locks и
повторяет current pins. Эквивалентные timezone offsets policy нормализуются
перед сохранением, чтобы не менять provenance на stable-ID retry.

API, полная граница доверия и команды:
[conformance README](../conformance/releaseadmission/README.md).

## Наблюдавшиеся проверки

Все результаты авторские. OpenSSL — отдельная реализация подписи для protocol
oracle, не независимый рецензент.

| Проверка | Результат |
|---|---|
| RED до full context comparison | 30 подмен полей приняты; named tests реально падают |
| Root `go build -buildvcs=false ./...` | exit 0 |
| Root `go vet -buildvcs=false ./...` | exit 0 |
| Root `go test -buildvcs=false -race -count=1 -json ./...` | 35 packages PASS, exit 0 |
| gofmt новых/изменённых Go packages | пустой вывод |
| Actual Docker PostgreSQL + mTLS Go processes | 18/18 сценариев, cleanup=true |
| Go semantic mutants в source copies | 7/7 обнаружены named tests |
| SQL semantic mutants на owned PG | 2/2 обнаружены, unmodified baseline PASS |

Единственный named root SKIP — legacy
`TestGroovyRuntimePreservesShellCommand`: Groovy runtime отсутствует. Package-level
skip у пакетов без test files не считается live evidence. Потеря ответа COMMIT
проверена fake-port unit test; реальная сетевая потеря COMMIT здесь **NOT RUN**.

Live-профиль: PostgreSQL 18.6 Debian, Go 1.27.3/OpenSSL 3.5.7 в Debian 13.7.
Использованы cached `postgres:latest`/`golang:latest`, разрешённые в image IDs
перед запуском. Internal Docker network, явная private /24, отдельные non-root/
read-only runtime mounts для трёх LOGIN. Signer key находится вне runtime mounts.
После прерывания исчезнувший `/tmp` module cache восстановлен по тем же
`go.mod`/`go.sum`; dependency files не менялись.

18 сценариев включают real signature, idempotent Authorizer/intake/Guard,
подмену Context/template, scoped read/ACL, неверную и корректную чужую подпись,
**подложный DB `valid`** с отказом Go intake и Go Guard, expiry с работающими
Deny/NoOp, смену material у ключа перед marker, проверку actual admitted template,
три детерминированные verify→write гонки и rollback всей авторизации при сбое
context journal. В гонках barrier достигается только после real crypto; затем
меняется DB pin. Частичных check/acceptance/Guard rows не остаётся.

7 Go-мутантов отключают context comparison, store pin, principal binding,
внешний policy source, нулевой Receipt при COMMIT error, повторное DB time и
adoption preflight. Два SQL-мутанта снимают template comparison и current pin
comparison. Compile/setup error не считается обнаружением; ранний invalid
Go-мутант сохранён как NOT ACCEPTED, не входит в 7/7.

Ранние неуспешные прогоны сохранены отдельно. В `live-run3` cleanup ошибочно
вызвал отсутствующий метод Case; только его собственные контейнер/сеть удалены
отдельной командой из журнала. Это исправлено; поздние accepted runs имеют
наблюдённый cleanup=true. Ни один такой сбой не объявлен зелёным.

## Реализовано и открыто

- **IMPLEMENTED/TESTED:** Go verification на каждом Authorizer/intake/Guard use;
  полный неизменяемый контекст, independent expected data/key source, current
  metadata/time barriers и атомарность отказов в `001–014` conformance profile.
- **OPEN:** upstream SecureWorkload codec/canonicalization и проверка Template ↔
  SpecDigest. Context уже должен быть проверен authenticated intake и policy;
  synthetic fixture SpecDigest не доказывает реальную канонизацию CR.
- **OPEN:** signed trust-bundle loader и online/current revocation provider.
  `Policies.Current` — обязательный внешний порт; DB mirror не root of trust.
  DB time здесь фактически используется, но здоровье часов/NTP не аттестовано.
- **OPEN:** полноценный Controller/CRD/Argo path, ArtifactAuthorization/provenance,
  Executor PEP/AuthorizedCommand и Kubernetes I/O. SQL не проверяет Ed25519;
  прямой вызов gateway с DB credential не заменяет Go или PEP. Наличие Allow и
  marker не доказывает mutation или deployment success.
- **OPEN:** per-scope leases, restore/clone fencing, FW-03/FW-04. Здесь остаётся
  прежний global SQL trust/worker fence. Kubernetes/kind, production upgrade,
  historical gate, govulncheck и общий аудит этим срезом не запускались.

## Следующая безопасная задача

Продолжить use-site интеграцию: Executor должен независимо проверить frozen
release и текущую внешнюю политику вместе с exact AuthorizedCommand/session/
scope и требуемым Witness proof непосредственно перед I/O. Не считать новую
SQL-проверку marker или сохранённый Allow заменой этой проверки. До запуска
настоящего Controller нужен отдельный проверенный upstream intake codec.

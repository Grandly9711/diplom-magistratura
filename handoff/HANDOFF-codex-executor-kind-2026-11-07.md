# Executor Create на настоящем Kubernetes — 07.11.2026

Codex один, реализация и саморевью по указанию владельца; общий аудит и
независимая приёмка отложены. Срез: `ff89a0cf`, база `4a5b5a79`.
Runtime Go, SQL 001–015 / dispatchgate 001–003 и зависимости **не менялись**.
Добавлен opt-in kind-профиль с явными client credentials, RBAC, static admission
scope policy и проверкой реальных apiserver audit events.

**TESTED:** существующий joined admission/Guard → Executor PEP создал настоящий
Deployment через один подтверждённый marker/consume и mTLS POST. Другой credential
выполнил exact GET и увидел реальный UID/owner/image. **Это replicas=0**, без Pod,
workload image pull и rollout claim. Operation остаётся `indeterminate`; receipt
и fixture GET не создают ResourceBinding или signed outcome.

[Контракт и запуск](../conformance/executorkind/README.md),
[новый evidence packet](EXECUTOR-KIND-codex-2026-11-07-evidence/README.md).

## Что подключено

Новый runner использует те же отдельные Go Authorizer/intake/Guard/Executor,
реальные Ed25519 release/artifact checks и PostgreSQL transactions из `015`.
Вспомогательный fake API останавливается до workload flows. Его enrollment
заменяется явно захваченными endpoint/CA digest/leaf SPKI/kube-system UID и
настоящим Kubernetes client certificate. Это operator enrollment для тестового
профиля, не production registrar или автоматическое доверие первому endpoint.

`kind v0.33.0` поднимает новый owned cluster с Kubernetes v1.37.0 из pinned
cached node image. Только новая internal Docker bridge с explicit private /24;
фактические Internal/IPAM/node image/labels/network/state проверяются. Никакой
ambient kubeconfig, чужой cluster URL, image pull или Alpine. Квалифицированный
internal-IP профиль сохраняет известный внешний kubeconfig-export exit 1 и
подтверждает API независимо через CA/name, readiness и actual node identity.

CA key остаётся в node. Operator утверждает отдельные 600-second CSR без
привилегированных групп:

- Observe CN получает только GET exact Deployment, без list/write/Secret доступа.
- Executor CN получает только Create Deployment в test-ns, без GET/update/patch/
  delete/Pod/Secret прав. Observe/operator ключи не монтируются в Executor.
- DB credentials Authorizer/intake/Guard/Executor и signing keys различны;
  signer keys не попадают ни в один runtime mount.

RBAC не ограничивает top-level Create по resourceNames. Поэтому explicit lab
qualification включает ValidatingAdmissionPolicy + Deny binding: exact target,
owner annotation, container/image digest и replicas=0. Это статический тестовый
scope guard, не production release admission и не полный pod security policy.
Независимые Go PEP checks остаются обязательными; серверная policy не читает
Guard/DB и не заменяет подписи. Источники решения:
[Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/#referring-to-resources),
[ValidatingAdmissionPolicy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/).

Реальный TLS-authenticated Observe 404 используется тестовым producer для
missing-preflight assertion через прежний SQL API. Это не подписанный challenge
ObservationWitness protocol. После ответа другой exact GET подтверждает объект,
но не финализирует его исход. Audit requestObject уже decoded/defaulted;
его нельзя называть exact HTTP byte stream или сравнивать побайтно с подписанным
template. Проверены method/URI/user/projected fields и настоящий объект.

## Наблюдавшиеся проверки

Финальный `live-run2`: **9/9**, cleanup=true. Первый run также прошёл 9/9;
во втором усилены actual network/OS checks и именованный отрицательный oracle.

1. Настоящие CSR/mTLS, отдельные роли и admission profile.
2. Один реальный Create 201, exact GET, actual UID/owner/image/replicas=0 и
   managedFields manager `a-prime-executor`.
3. Replay marker/consume с тем же и новым Invocation ID: нет второго HTTP/debit.
4. Настоящая гонка absent read → operator создаёт foreign object → PEP Create
   получает 409. UID/foreign owner/image сохраняются, SSA fallback отсутствует.
5. После удаления Mutate RoleBinding — настоящий 403, retained use/charges/hold,
   нет retry; transport metadata не превращается в успешный deployment verdict.
6. Подложный Controller DB `valid` с неправильной release signature не достигает
   Kubernetes; use остаётся Unused после conservative marker spend.
7. Foreign retained command не достигает HTTP.
8. Заведомо неправильный operator leaf pin отказывает на настоящем TLS до HTTP,
   сохраняя расход и hold. Это privileged bad-enrollment fixture, не доказательство
   разрешённого runtime UPDATE cluster identity.
9. Audit содержит ровно три runtime requests: Create 201/409/403; нет runtime
   GET/update/patch/fallback. Pod в test namespace нет.

Отдельно проверены **15 реальных RBAC 403** с причиной `cannot ...` и **четыре
admission 403** с точными policy/validation messages для target/owner/image/
replicas. Положительные контроли: valid dry-run Create 201 и exact Observe 404.
До установки scope policy foreign-name dry-run возвращает 201 и **реально
проваливает тот же именованный ScopeViolation oracle**, который проходит после
установки policy. Это один semantic RED с отсутствующей policy, не compile/setup
ошибка; dry-run объект не сохраняется. В run1 был записан только raw discrepancy,
run2 дополнительно вызывает и фиксирует сам named oracle.

Runtime events отделяются от raw fixture probes по фиксированному Go User-Agent
и actual mTLS user; все user events также сохранены. Это атрибуция controlled
test traffic, не криптографическая связь PostgreSQL Attempt с apiserver auditID.
Полный ledger и SQL transcripts показывают conservative marker/spend и
`indeterminate` после ответа. Никакой NO_EFFECT или retry permission не выведены
из текущего отсутствия/HTTP status.

Go binaries реально собраны в ordinary Docker с GOTOOLCHAIN=local,
GOPROXY/GOSUMDB=off и прежними go.mod/go.sum. **Root build/vet/race не повторялся**
для Python-only среза; предыдущие 38 packages PASS принадлежат срезу `679c74c1`,
не этому live run. Общий historical gate/govulncheck не запускался.

Версии: kind 0.33.0, Kube API 1.37.0 (server Go 1.26.6), runtime Go 1.27.3,
PostgreSQL 18.6, OpenSSL 3.5.7. Node Debian 13.6, Go image Debian 13.7;
конкретные image/tool/binary hashes сохранены. `/tmp/aprime-tools` восстановлен
из официальных kind/kubectl downloads с проверкой опубликованных SHA-256;
это checksum consistency по HTTPS, не независимая provenance-проверка бинарников.

## Границы и следующий шаг

Авторское саморевью подтверждает только данный qualified Create-профиль.
Production signed/current policy loader, enrollment/qualification lifecycle,
clock health, Controller/CRD/Argo intake, полный budget/recovery/classification,
связь signed Witness evidence с desired-state projection и outcome attestation
ещё OPEN. Full JSON input hash — lab profile, не SecureWorkload/JCS; artifact
permission — не OCI provenance/transparency. Owned Update/adoption и FW-03/FW-04
по-прежнему закрыты. Exactly-once, remote fencing и защита от полного захвата
credential-bearing процессов не заявляются.

Следующий безопасный срез — строгая runtime-сборка с проверяемым текущим policy /
session source, чтобы production Executor не зависел от generated operator
fixture file. После неё — signed Witness matching/selection и verdict-specific
classification, сохраняя запрет выдавать успех по одному API receipt.

# Captured ObservationWitness matching/selection — 08.11.2026

Codex один, реализация и саморевью по указанию владельца. Общий аудит и
независимая приёмка отложены. База `223b616d`, реализация `b8c2f745`.
Исторические evidence, миграции 001–015 и зависимости не менялись.

**TESTED:** actual signed Executor Create → отдельный Observe GET → сохранение
точного ответа и прежней v1 DSSE → independent Controller inspection последнего
issued challenge → сравнение явно заданных desired fields. Новая `016` сохраняет
response bytes атомарно с signed answer и упорядочивает запросы per Attempt.
Это ограниченный prerequisite FW-03/FW-04, **не terminal proof/finalization**.

[Implementation profile](ADR-2026-11-08-OBSERVATION-MATCHING.md),
[запуск и контракт](../conformance/observationmatch/README.md),
[новый evidence packet](OBSERVATION-MATCH-codex-2026-11-08-evidence/README.md).

## Что реализовано

`aprime-witness-capture` использует отдельные Observe/signing/Witness DB
credentials и сохраняет actual response <=1 MiB через новый SQL gateway.
`ResponseDigest` уже подписан в v1; body хранится отдельно, wire payloadType и
canonical Message не менялись. Ordinary v1 collector/check API сохранились.
Новый режим не откатывается к body-less API при ошибке или отсутствующей схеме.

`aprime-observation-inspect` получает Controller DB certificate и внешне pinned
Witness trust, без Witness signing/Kube keys. Заново проверяет настоящую подпись,
полный signed challenge/summary, body hash/metadata, trust status/epoch и DB receipt
freshness. Дополнительно требует unexpired challenge. Подложный DB `valid` не
влияет на решение. Retained Expected/template подаются отдельно от ответа;
opaque Effect target_digest не подменяет raw template SHA-256.

`aprime/deployment-owned-fields/v1` сравнивает exact target/owner annotation,
replicas (default 1), selector/template labels и один exact container name/image.
API-added поля вне этого predicate. Это не full-spec/JCS, Pod/imageID или rollout
проверка. Ambiguous JSON, подмена byte/digest и signed metadata отказывают.

Выбор — только последний **issued** round. Pending, body-less, invalid или stale
последний ответ блокирует старые благоприятные наблюдения. Immutable ordinal
назначается под Attempt NO KEY UPDATE; чтение держит SHARE. Witness timestamp,
receipt timestamp и opaque RV не задают порядок. Result.AsOf — DB time этого
snapshot; после чтения новый round может немедленно сделать его неактуальным.
Никакой portable permission или durable selected terminal proof не выдаётся.

Результаты: `fields_match`, `differs`, `currently_absent`; EffectHistory всегда
`unknown`. Без независимо ожидаемого UID matching object остаётся `unbound`,
включая реальный delete/recreate с теми же fields. При ожидаемом другом UID —
`foreign/differs`. Manager, timestamp и receipt не создают ownership/causality.
Запрет 013 на финализацию всего collection profile сохранён.

## Наблюдавшиеся проверки

Ordinary cached Debian Docker, без Alpine/downloads. Go 1.27.3, PG 18.6,
OpenSSL 3.5.7, kind 0.33.0, Kubernetes/kubectl 1.37.0; process Debian 13.7,
node Debian 13.6. Actual image IDs / pinned node digest / tool hashes в reports.

- `live-final`: **15/15**, cleanup=true. Actual joined Create 201, отдельный
  signed GET/body и fields match с unbound incarnation. Новый pending round
  блокирует старый match; неверная Witness signature после настоящего allowed
  Controller `record_evidence_signature_check(...valid...)` также не даёт fallback.
- Новое настоящее signed наблюдение восстанавливает inspection; actual operator
  image drift даёт differs. Actual exact 404 даёт только currently_absent/unknown.
  Отдельный старый Go checker записывает настоящий valid по этой absence, но
  finalizer всё равно получает **collection-only** отказ с rollback Attempt.
- Actual delete/recreate даёт новый UID и fields_match/unbound/unknown.
  Два одновременно issued запроса получают ordinal 7 и 8; latest pending
  блокирует старые evidence. Прямые ACL на новые tables отсутствуют у runtime.
- Forced late INSERT failure body table подтверждён actual PG `ERROR`, после
  допуска signed answer внутри той же транзакции. Answer, signed bytes, object
  и body counts не меняются; Witness не получает success acknowledgement.
- Actual apiserver audit содержит **шесть** Go Witness GET с exact URI без
  resourceVersion=0 и кодами 200/200/200/404/200/200. Один runtime Create 201;
  его UID совпал с first captured body. Observe/Mutate пользователи различны.
  Отдельно сохранены 15 RBAC refusals и scope-policy controls. Pod отсутствуют.
- `mutations-final`: **10/10** named Go failures: signature, response/template
  digests, signed UID metadata, Effect scope, incarnation, image, replicas,
  duplicate JSON и challenge expiry. Compile/setup errors не считаются RED.
- SQL selection mutant меняет только ordinal DESC → ASC. Тот же named refusal
  oracle реально падает `latest-round-refusal-missing`; функция восстановлена,
  реальный latest pending снова отказывает. Это отдельный semantic RED.
- `root-checks`: build/vet/race — exit 0, **41 packages PASS**, 1784 test pass
  events; gofmt — пустой вывод. Один SKIP: Groovy runtime недоступен в image.
  General historical gate / govulncheck / независимый аудит не запускались.

Все 191 final live source inputs совпали с implementation commit. Сохранены 196
revision-pinned snapshots, public config/retained intent, actual captured byte
pairs, SQL transcripts, mutation sources/logs, audit и отдельные cleanup checks.
Проверено отсутствие пяти owned runtime/PG label sets, пяти kind nodes, десяти
networks и семи temporary paths. Private keys/kubeconfig/binaries не включены.

## Саморевью и RED

`live-run1` остановился до workload flow: runner затёр clients registry родителя.
Исправлено отдельным именем. `live-run2` дошёл до genuine valid absence, но
неверно проверял finalizer из indeterminate; его ранний state refusal не принят
за collection proof gate. Сценарий исправлен на verifying.

`live-run3` воспроизвёл **реальный SQL deadlock 40P01** concurrent issuance:
оба INSERT держат FK KEY SHARE на Attempt и затем повышают до FOR UPDATE.
Исправление — FOR NO KEY UPDATE, совместимый с FK locks и сериализующий ordinals.
Исходная дефектная `016` и actual PG deadlock log сохранены. После исправления
те же два concurrent clients проходят. Это semantic RED, не ошибка подготовки.
`live-run4` прошёл 14/14; final добавляет actual audit и точный PG fault oracle.
Неуспешные прогоны сохранены отдельно и не объявляются accepted.

## Открытые границы / следующий шаг

FW-03/FW-04 в целом не закрыты. Новый predicate — только заявленные fields;
результат inspection не вызывает finalization, ResourceBinding или attestation.
Create incarnation establishment/causality и post-read supersession требуют
отдельного протокола. Следующий безопасный срез — typed finalization proposal и
транзакционный selection/CAS barrier с повторной проверкой текущего proof; до
утверждённого основания Create success/ownership не выводятся из fields_match.

Root/cluster/session enrollment, current trust distribution/clock health,
observation/recovery budget integration, Controller/CRD/Argo и production HA /
restore fence остаются OPEN. Scoped ordering не выявляет полный rollback БД.
Update/adoption, исторический NO_EFFECT по 404 и success по receipt запрещены.

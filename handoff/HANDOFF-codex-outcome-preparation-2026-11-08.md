# Unsigned observed-absence outcome preparation — 08.11.2026

Codex один, реализация и саморевью по указанию владельца. Общий аудит и
независимая приёмка отложены. База `8b2c5f98`, реализация `98482985`.
SQL sources 001–018, исторические evidence и зависимости не менялись.

**TESTED:** qualified reconciled_absent proof → новая actual Witness signature /
body / freshness проверка + independently retained CI/plan/work context →
детерминированный **unsigned** in-toto Statement/v1 и digest. Это подготовка
данных, не VerifiedOutcomeAttestation, KMS Sign, публикация или успех CI.

[Author profile](ADR-2026-11-08-OUTCOME-PREPARATION.md),
[контракт/запуск/schema](../conformance/outcomepreparation/README.md),
[evidence](OUTCOME-PREPARATION-codex-2026-11-08-evidence/README.md).

## Реализация и границы

Новый `application/outcomepreparation` потребляет read-only Reader, actual
Witness verifier, existing body projection и deterministic codec. Retained
Expected содержит finalization command ID, terminal versions, exact plan/work
и полный authenticated intake context. Нельзя устанавливать его авторитетность
копированием полей из проверяемого DB proof. Неподходящие terminal state/code,
версии, selection/binding/round, CI principal/client/revision/transport, template,
plan, target, trust, подпись или окно свежести возвращают zero material.

Новая `019_absence_outcome_read.sql` разрешает только scoped Controller read по
актуальным LOGIN/OID. RC snapshot под parent/Attempt/evidence/key/trust locks
связывает qualified completion, terminal journal, legacy selected proof,
selection head/latest round и exact body с frozen admitted request. Старые
phase guards в 013/016 и terminal writer 018 не переписываются. Coordinator lease
после terminal completion не требуется. Locks завершаются с read transaction;
результат не является будущей signing capability.

`outcomecodec` отдельно проверяет exact Create template против immutable OCI
digest перед записью subject. Witness payload/envelope/response включаются как
точные base64 bytes; DB received_at и challenge window сохраняются. Target явно
absent, UID отсутствует, history unknown. Текущий verification time не входит
в payload; времена terminal/receipt фиксированы. Schema и golden Statement/SHA
поставляются вместе. Новый adapter bridge разрешён только к existing Create
validator, package boundary guard остаётся в root suite.

`aprime-outcome-prepare` использует Controller-only mTLS bootstrap и externally
pinned root-signed Witness bundle. Отдельный retained-request файл проходит
strict parsing. Wrapper имеет `unsigned: true`, exact inner Statement и SHA-256;
error не печатает Statement. Нет Kube credentials, Witness key или signer.

## Наблюдавшиеся проверки

`live-run3`: **13/13**, cleanup=true. Cached ordinary Debian Docker без Alpine
или downloads: Go 1.27.3 / OpenSSL 3.5.7 / PG 18.6, kind 0.33.0 / K8s 1.37.0;
actual image/node/tool/binary hashes в reports.

- Selected nonterminal proof не даёт Statement. Qualified production success
  возвращает observed current absence, exact Witness bytes и ожидаемый OCI subject.
- Повторный production read возвращает побайтно тот же wrapper/payload/digest.
  Digest независимо сверён с exact inner bytes из stdout.
- Чужие client/principal/revision/transport/Attempt/plan/target/artifact/version
  отвергаются. RR/SERIALIZABLE, чужие runtime roles, другой registered Controller
  scope и несовпавший реальный LOGIN OID не получают proof.
- Same-bundle valid check действительно write-once: попытка invalid overwrite
  получает 23505 без изменений. Настоящий SecurityOperator revoke затем блокирует
  production preparation, сохраняя terminal state/journal/proofs/use/hold/spend.
- Отдельный враждебный case допускает bytes, подписанные unrelated issuer key,
  через Witness DB capability. Controller DB APIs записывают forged valid,
  selection и qualified terminal metadata. SQL reader действительно возвращает
  reconciled_absent proof; production actual crypto отвергает его без Statement.
  Это не полный захват Witness signer и не обещание защиты от full Controller/KMS
  compromise; показана недостаточность DB metadata для доверия к результату.
- Все preparation calls read-only относительно terminal projection/proofs.
  Actual audit содержит **два** Executor Create 201 и **два** exact Witness GET 404
  без resourceVersion=0; дополнительных runtime mutations/GET нет. replicas=0,
  Pod/image pull/rollout не запускались.

`mutations-run1`: **6/6** named Go failures: retained CI context, terminal phase,
full binding, actual Witness signature, absence-only и subject/template binding.
Build/setup failures не засчитываются; все altered production source hashes
совпали с commit. `root-checks`: build/vet/race exit 0, gofmt чист,
**42 packages PASS / 1848 test pass events**; один Groovy runtime test SKIP.
34 package-level no-test-file events не считаются выполненными тестами.
Structural schema проверена на golden и семи negative variants узким локальным
keyword checker; это не полный сторонний JSON Schema validator. General historical
gate, govulncheck и independent review не запускались.

Сохранены 221 source snapshots; все 212 reported final live source inputs
совпали с implementation commit. Три PEM отдельно проверены как Ed25519 PUBLIC
KEY SPKI; private keys/kubeconfig/binaries не включены. Actual cleanup check
подтвердил отсутствие трёх runtime/PG label sets, трёх kind nodes, шести networks
и четырёх temporary directories.

## Саморевью и следующий срез

Предварительный unit run остановился на отсутствовавшем golden. `live-run1`
получил production Statement, но остановился на неверном nested captured lookup
в runner. `live-run2` прошёл output/repeat/context/ACL/isolation, затем ошибочно
попытался переписать исторический write-once valid check. Исправлены проверки,
добавлены same-bundle refusal и настоящий SecurityOperator revoke. Все ранние
результаты сохранены, оба предварительных live cleanup=true. Это ошибки wiring /
test protocol, не unsafe-acceptance semantic RED. Принят только `live-run3`.

Следующий безопасный срез — отдельная outcome authority/purpose/epoch и полный
attestation predicate с повторной verdict-specific проверкой и durable freeze
exact payload перед KMS Sign. Затем нужны retry/uncertain KMS reply, one accepted
envelope per Attempt, независимая offline verification и publication gate.
Текущий preparation predicate не подписывать как VerifiedOutcomeAttestation.

Пока нет KMS, подписанного outcome envelope, persistent payload freeze или
внешнего CI success API. Current proof должен быть свежим на новом read; выпуск
исторической аттестации после expiry не определён. FW-03/FW-04 в целом, Create
causality/success, ownership/owned Update/adoption, clock/root distribution,
scoped HA/restore и observation/recovery budgets остаются OPEN. Никакой hold
release/refund/retry или historical NO_EFFECT этим срезом не выводится.

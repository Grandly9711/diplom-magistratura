# Standalone offline outcome / nested Witness verification — 08.11.2026

Один Codex, implementation и саморевью. Общий/независимый аудит отложен по
указанию владельца. База `ee5a56ca`, реализация `bd167358`.

**IMPLEMENTED / TESTED:** `aprime-outcome-verify` проверяет существующий
observed-absence outcome и вложенный ObservationWitness proof по independently
retained CI/plan/work и отдельным signed key-state snapshots на явный `AsOf`.
Consumer использует только public files, без DB/KMS/Kube credentials и network.
Проверенное отсутствие даёт JSON с `CISuccess=false` и **exit 3**; invalid input
даёт exit 1 с пустым stdout. Deployment success, ownership, retry, refund,
hold release, historical NO_EFFECT и publication не разрешаются.

[Контракт и запуск](../conformance/outcomeverify/README.md),
[решение/границы](ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.md),
[evidence](OUTCOME-OFFLINE-codex-2026-11-08-evidence/README.md).

## Реализация и доверие

Новый pure `application/outcomeverify` получает только crypto/codec/projection
ports. Rooted outcome authority, rooted Witness bundle и две state подписи
проверяются отдельно. State v1 связывает snapshot-stream ID/revision, отдельный
domain epoch, scope ID/точную цель, purpose, key ID/digest, exact bundle digest,
status и времена. Root/pin/floors/age policy/AsOf заданы оператором вне candidate;
payload/keyid не выбирает trust или expected context. Snapshot root для outcome
совпадает с его authority root; Witness использует свой другой root.

Сначала проверяется actual ECDSA/DSSE над exact opaque payload и type, затем
декодируется Statement. Строгий decoder проверяет текущий canonical Go-struct v1
profile **после** crypto, не JCS. Single OCI subject, complete independent CI
context, principal/client/revision/transport/artifact, store/plan/Attempt/target,
template/artifact correspondence, rooted authority/envelope и terminal binding
должны совпасть. Actual nested Ed25519 и response body/404 semantics проверяются
через прежние observation/owned-fields ports; DB valid/accepted label не используется.

Для повторного pure matching собирается projection из **аутентифицированных
outer claims**, проверенных nested bytes и внешнего root state. Это не новый
primary DB read: offline consumer не знает live journal/latest round и доверяет
outcome signer в утверждении qualified terminal metadata. Witness challenge
и его подпись/точная цель проверяются независимо. Same verified payload bytes
передаются decoder, без пересериализации перед ECDSA и без выбора ключа по hint.

Freshness оценивается по KMS-authenticated DB received_at, signed challenge,
issuer max-age, который обязан укладываться в independent consumer policy,
Witness/root/policy validity и обоим snapshot windows/age limits. Controller
issuedAt и Witness observedAt не обновляют proof. `ValidUntil` — exclusive minimum
всех bounds, включая snapshot IssuedAt + max age. Результат явно содержит AsOf,
EvidenceReceivedAt, ValidUntil, epochs и snapshot IDs/revisions/digests. Он не
означает актуальность на wall clock после этого момента или вечное отсутствие.

Public bootstrap вынесен в собственный `bootstrap/outcomeverify`, без online
observation bootstrap/DB/KMS wiring. Неизвестные config fields/inline root bytes,
aliases/nulls/oversized/nonregular files отказывают. Старый Witness ReadTrust
делегирует тому же actual byte-verifier, доступному offline без файлового I/O.
Shared policy/input predicates экспортированы как structural `ValidAt` /
`ValidExpected`; сами по себе они не дают signature assurance или permit.

## Наблюдавшиеся проверки

Final `live-qualified`: **34/34** public consumer cases; producer cleanup=true.
До consumer получены actual authorized Create 201, actual Witness GET 404 и один
production marker-backed OpenBao KMS outcome. Independent expected JSON retained
до envelope, его hash сверяется отдельно. Operator fixture дополнительно сделал
**13 real KMS resigns** malformed/foreign claims и один nested Witness resign;
это adversarial fixture capability вне production marker protocol, не runtime
issuance. Sanitized provider audit подтверждает **14** completed signatures
(1 production + 13 adversarial). Template replicas=0; запуск образа/rollout
в этом профиле не испытывался.

Первый actual consumer использовал `--network none`, read-only public directory
и отдельный каталог только с offline binary. Затем producer PG/kind/OpenBao
полностью закрыт. Все 34 cases повторены после shutdown с теми же public-only
mounts и без сети. Итого **35 processes: 7 exit 3, 28 exit 1, 0 exit 0**; initial
и post-shutdown valid result побайтно одинаковы. Positive variants: keyid hint,
unknown metadata, URL/raw base64, multiple signatures. Negative cases:

- independent client/principal/revision/transport/Attempt/artifact/version;
- **реально KMS signed** wrong subject/verdict/target/identity/plan/body, corrupted
  nested signature с согласованным signature digest, independently signed foreign
  Witness Attempt, malformed terminal binding/time, noncanonical/non-JSON/wrong type;
- actual root-signed revoked outcome/Witness state, stale/wrong-scope/wrong-purpose/
  epoch/floor state; fresh later snapshots не обновляют expired evidence.

Внешний age policy final fixture явно равен **300000 ms**, как у owned PG baseline;
challenge остаётся 60000 ms, snapshot — 30000 ms. Он не извлекается из candidate.
Consumer с policy 60000 ms корректно отвергал более широкий declared issuer policy.

`root-checks`: Go **1.27.3**, build/vet/test -race/gofmt exit 0; **42 packages PASS /
1968 test pass events**, в том числе **49 offline unit pass events**. Один прежний
Groovy runtime test SKIP. Ordinary Debian Docker, PG **18.6**, kind/Kubernetes
**v1.37**, OpenBao **2.7.2 UBI**; actual IDs/versions/hashes/commands сохранены.

Semantic controls **8/8**: independent CI, subject, nested Witness signature,
revoked state, snapshot age, exclusive boundary, returned ValidUntil age cap и
canonical profile. Все дали named assertions, не compile/setup failure. Отдельный
compiled CLI mutant убрал exit 3: настоящий public proof прошёл, stdout сохранил
CISuccess=false, но process вернул 0; named oracle
`verified-absence-promoted-to-CI-success` обнаружил нарушение.

259 source snapshots; все 240 reported final inputs совпали с implementation
commit. 17 PEM проверены OpenSSL как только PUBLIC KEY SPKI. Live private keys,
tokens/unseal/raw secret audit/binaries/kubeconfigs не включены; deterministic
unit fixture seeds являются тестовыми исходниками, не live KMS key. Actual cleanup
подтвердил отсутствие 3 Docker label sets, 6 networks, 3 kind nodes и 5 temporary
directories. Shared images/tools/build caches сохранены. SQL 001–021, зависимости
и старые evidence packets не менялись. Schema JSON синтаксически прочитан; это не
результат полноценного стороннего JSON Schema engine. General gate / govulncheck /
independent review не запускались.

## Саморевью и следующий безопасный срез

Саморевью воспроизвело **semantic RED до исправления** двух временных границ:
snapshot принимался ровно на max-age boundary, а returned ValidUntil не учитывал
snapshot age cap. Исправлены strict `<` и minimum обоих age bounds; весь offline
unit set затем GREEN. В CLI добавлен non-success exit 3 для проверенного отсутствия,
чтобы простой CI shell gate не превращал действительную подпись в success.

Первый live fixture сериализовал signed snapshots с пробелами/newline; canonical
profile корректно отказал. Генератор исправлен на versioned compact field order,
включая genuinely signed negative vectors. Второй live остановился на external
consumer age policy 60000 при issuer 300000; public-only diagnostic подтвердил,
что это именно ожидаемый policy refusal. Final fixture явно задаёт baseline policy
300000. Предварительные пакеты не переписывались и не считаются final acceptance.

Следующий безопасный срез — связать **signed key-state publication/distribution**
с реальными outcome/Witness SecurityOperator revocation events, отдельными
credentials и externally monotonic pins/floors. Сейчас это operator fixture;
read-only consumer не открывает сеть, не выпускает snapshots и не хранит новый
checkpoint. Нужны отдельные current-trust delivery/root-rotation/restore gates,
затем publication/Archivista/Chainloop ingest + retrieval + independent verification.

Supported verdict пока только observed `reconciled_absent`; succeeded/owned Update,
Create causality, current latest DB round, global envelope uniqueness without DB,
full FW-03/FW-04 и operational/scoped HA gates остаются OPEN. Проверка valid historical
AsOf намеренно не доказывает текущую wall-clock пригодность или live Kubernetes state.

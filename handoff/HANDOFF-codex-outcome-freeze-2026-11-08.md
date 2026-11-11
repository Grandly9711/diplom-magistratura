# Outcome authority / payload freeze before KMS — 08.11.2026

Codex один, реализация и саморевью по указанию владельца. Общий аудит и
независимая приёмка отложены. База `b43eff30`, реализация `05715baf`.
SQL sources 001–019, исторические evidence и зависимости не менялись.

**TESTED:** independent rooted `outcome_attestation` authority + qualified actual
signed absence + retained CI/plan/work → locked re-verification → one immutable
exact unsigned Statement и audit event на Attempt перед будущим KMS.
Это подтверждение хранения, не signed outcome, publication или успех CI.

[Author profile](ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.md),
[контракт/запуск/schema](../conformance/outcomefreeze/README.md),
[evidence](OUTCOME-FREEZE-codex-2026-11-08-evidence/README.md).

## Реализация

Новый `application/outcomefreeze` получает отдельно закреплённые signed policy
bytes/root/epoch+revision floors и opaque preflight proposal. Root Ed25519 DSSE
проверяется реально; keyid не выбирает authority. Policy фиксирует purpose,
status, один enrolled target, KMS key/version reference, P-256 SPKI/digest,
algorithm `ecdsa-p256-sha256-asn1-der`, отдельные epoch/revision и validity.
Production root отделён от Witness root/signing key. `outcomecrypto` проверяет
canonical authenticated document и actual PKIX public key; DB labels недостаточны.

Новая 020 вводит owner-enrolled `pipeline_outcome_security` LOGIN/OID/scope,
policy mirror/history/head с revision CAS и monotonic outcome epoch. Rotation,
scope change и revoke требуют advance; отозванный key ID/material нельзя
восстановить, в том числе через другой authority ID. Witness/artifact trust state
не меняется. Metadata management не заменяет root signature verification.
В live profile management вызывается отдельной SQL SESSION_USER/OID ролью через
owned local fixture; production management mTLS process этим не квалифицирован.

Freeze повторяет actual root/Witness/body/currentness/CI проверки под RC parent,
Attempt/evidence/Witness и authority head SHARE locks. Payload и audit event
коммитятся атомарно. SQL проверяет exact context/proof/public envelope/bytes,
payload SHA-256 и отдельно SHA-256 **DSSE PAE**. Это разные digests. Frozen row
immutable и unique по Attempt; equal replay возвращает canonical первый command
без новой записи. Новый authority/payload не заменяет существующий.

Первый informational issuedAt берётся из coherent DB snapshot proposal;
транзакционная перепроверка сохраняет его, новый процесс читает сохранённый.
Конкурентные preflights могут выбрать разные времена: один wins, conflicting
bytes refuse. Явный следующий re-read/recheck восстанавливает canonical payload;
автоматического retry/re-plan нет. Freeze limit 1 MiB соответствует текущему DSSE
primitive, preparation-only 3 MiB не переносится молча. Preparation golden bytes
не изменились после закрытия внутреннего subject DTO до одного SHA-256.

`aprime-outcome-freeze` имеет только Controller DB capability и public trust.
Success stdout — confirmed storage receipt. Lost COMMIT reply → process error,
stdout пуст; lookup по stable Attempt возвращает historical exact bytes даже
после revoke/expiry, но не current trust/sign permission. Missing read не
доказывает rollback in-flight. Ни KMS credential, ни signing/private outcome key,
ни publication port в runtime не добавлены.

## Наблюдавшиеся проверки

`live-run3`: **17/17**, cleanup=true. Ordinary cached Debian Docker без Alpine
или downloads: Go 1.27.3 / OpenSSL 3.5.7 / PG 18.6, kind 0.33.0 / K8s 1.37.0.
Actual image/node/tool/binary hashes в reports.

- Fake-root signed policy с active DB mirror реально допускается metadata API,
  но production actual root signature check не даёт frozen payload.
- Новый SecurityOperator проверяется по actual LOGIN/OID/scope. Чужие Controller,
  Witness, Executor и historical incident responder не меняют authority. Wrong
  CAS/revision, rotation без epoch advance и restore revoked key отвергаются.
- Authority change после preflight отказывает до записи. Forced **late audit
  INSERT error** действительно возникает после payload INSERT; payload+event
  откатываются, terminal state/journal/proof/checks остаются прежними.
- Два concurrent Commit действительно блокируются на owned parent lock до его
  release. Разные informational times дают разные exact candidates; один
  коммитится, второй получает actual immutable-payload conflict. В БД ровно один
  payload и audit event. Production replay использует первый issuedAt/bytes.
- Locked actual verification удерживает head SHARE: настоящий management rotate
  видимо ждёт по pg_blocking_pids, затем успешно проходит после COMMIT без
  deadlock. Новый valid authority не пересобирает уже frozen Attempt.
- SQL conflict guard имеет named oracle. Удаление только existing-payload
  comparison приводит к `conflicting-frozen-payload-not-refused`; transaction
  ROLLBACK, function восстановлена, original bytes сохранены. Это semantic RED.
- Outcome revoke блокирует freeze, historical lookup сохраняется, Witness epoch
  не изменяется. Три unique Attempts имеют frozen payload: concurrent driver,
  normal production first write и real backend COMMIT-loss recovery. Везде
  reconciled_absent / Operation failed, hold=1/use_authorized/spend сохранены.
- Actual audit: **три** Executor Create 201 и **три** exact Witness GET 404 без
  resourceVersion=0. Freezer не делает Kube calls; replicas=0, Pods/rollout/image
  pull не запускались. New runtime table ACLs и RR/SERIALIZABLE refusal проверены.

Current-source Go semantic controls: `mutations-run3` **6/6** (locked proof,
outcome epoch/purpose/floor, actual root signature, payload-vs-PAE hash) плюс
`mutations-issuedAt-run1` **1/1** (retry меняет issuedAt). Named assertion failures,
не build/setup failure. `root-checks`: build/vet/race exit 0, gofmt чист,
**42 packages PASS / 1878 test pass events**, один Groovy runtime test SKIP.
38 no-test-file package events не считаются выполненными тестами. Schema/golden
и negative vectors проверены local keyword checker; это не full third-party
JSON Schema engine. General historical gate / govulncheck / independent review
не запускались.

Сохранены 231 source snapshots; все 222 reported final live source inputs
совпали с implementation commit. Отдельно экспортированы exact payloads и
payload/PAE hashes для трёх Attempts. Шесть PEM — только Ed25519 PUBLIC KEY SPKI;
P-256 public SPKI в policy. Private keys/kubeconfig/binaries не включены.
Actual cleanup подтвердил отсутствие трёх runtime/PG label sets, трёх kind nodes,
шести networks и семи temporary directories.

## Саморевью и следующие границы

Первый unit run остановился на отсутствовавшем golden. Первый mutation run
обнаружил пять semantic removals, но PAE replacement не компилировался (unused
variable) и **не** засчитан. Replacement исправлен; current-source controls выше.
Первый live run остановился на конфликте имени fixture helper `policy` с inherited
dict, cleanup=true. Саморевью заменило terminal-time issuedAt на first-proposal
time + saved-time replay и добавило отдельный time-retention test/mutant.
`live-run2` прошёл 15/15; final `live-run3` добавил management scope/OID и restore
refusal и прошёл 17/17. Preliminary packets не переписывались.

Следующий безопасный срез — fresh exact-byte verification frozen payload и
independent retained CI/proof/current authority непосредственно перед отдельно
scoped KMS Sign. Provider key/version/GetPublicKey должен совпасть с pinned SPKI;
подписывается digest exact DSSE PAE. Нужны actual KMS failure/uncertain reply,
ECDSA DER verification/envelope, одна accepted attestation на Attempt, offline
verifier и publication gate. DB receipt/digest никогда не передавать как permit.

Пока нет KMS/provider qualification, signed envelope, accepted-envelope table,
offline outcome verifier или внешнего CI success. Смена authority может оставить
старый frozen Attempt unsigned; replacement требует отдельного принятого
протокола. Current Witness proof должен быть свежим для freeze/replay. Clock
health, root distribution beyond pins/floors, scoped HA/restore, другие verdicts,
full FW-03/FW-04, Create causality/ownership/owned Update, observation/recovery
budgets остаются OPEN. Retry/hold release/refund/historical NO_EFFECT не выдаются.

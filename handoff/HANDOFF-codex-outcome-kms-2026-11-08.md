# Outcome KMS signature / envelope verification — 08.11.2026

Один Codex, implementation и саморевью; независимый/общий аудит отложен по
указанию владельца. База `8e648724`, реализация `7bce8765`.

**IMPLEMENTED / TESTED:** exact frozen observed-absence payload → отдельно
авторизованный durable signing marker → настоящий OpenBao Transit Sign → actual
ECDSA/DSSE verification → один accepted envelope и event на Attempt. Успешный
stdout содержит envelope только после подтверждённого acceptance COMMIT.
`reconciled_absent` остаётся currently_absent / history unknown, Operation failed;
consumed budgets/use/hold сохраняются. Retry эффекта, UID/ownership, refund,
hold release, publication и deployment success не выдаются.

[Контракт/запуск](../conformance/outcomesign/README.md),
[provider ADR](ADR-2026-11-08-OUTCOME-KMS.md),
[evidence](OUTCOME-KMS-codex-2026-11-08-evidence/README.md).

## Реализация

Новый pure `application/outcomesign` потребляет Ledger, Checks, Envelopes и KMS
порты. `outcomefreeze.VerifyFrozen` повторяет actual independent root/Witness/
body/CI проверки и сравнивает exact stored bytes, payload hash, DSSE-PAE hash и
authority identity/epoch/revision. Внешний pin/root и текущий DB mirror не
заменяются данными из payload. Saved receipt не является permit.

Новая 021 после 020 вводит отдельную `pipeline_outcome_signer` capability,
одноразово финансируемый outcome SecurityOperator лимит 1..16 раундов,
immutable `may_have_contacted_kms` marker и одну immutable accepted attestation
с event на Attempt. Каждому новому CommandID заранее списываются **два возможных
contacts**: Metadata и Sign. Только подтверждённый новый marker COMMIT выдаёт
одноразовую in-memory capability. Дубликат/неизвестный COMMIT её не выдаёт;
ошибка сети/подписи/позднего audit не возвращает лимит. Новый explicit retry
подписывает тот же frozen payload и exact PAE digest. Успешный cached replay
требует current proof/authority и actual crypto, не списывает новый раунд и не
обращается к KMS.

Completion RC transaction удерживает parent/Attempt/proof/Witness/outcome locks
через оба TLS/HTTP запроса и acceptance COMMIT. После каждого TLS handshake до
HTTP и после Sign заново читается DB time/context и проверяются crypto/raw bytes.
У provider adapter максимум один dial на запрос; нет proxy discovery, redirect,
automatic retry, latest-version или fallback. Сервер/endpoint/credentials заданы
оператором, не извлекаются из signed/untrusted claims.

`outcomekms` — конкретный OpenBao Transit профиль: mandatory logical ServerID,
key/version reference, literal-IP HTTPS, TLS 1.3 chain/name/time + leaf SPKI pin
и client certificate, отдельный restricted token file. Metadata actual version
P-256 SPKI должен точно совпасть с root-signed policy. В Sign передаётся binary
SHA-256(exact DSSE PAE), base64, explicit version, prehashed SHA-256 / ASN.1 DER.
Root policy purpose/epoch независимы от Witness. Runtime не имеет outcome private
key, Witness/root private keys или Kube capability.

OpenBao 2.7.2 принимает CLI-style decimal string `key_version="1"`. Actual probes
обнаружили отказ equal numeric ACL для numeric JSON; strict string ACL проверен
позитивно и отрицательно. Missing/default 0, другая версия, numeric encoding и
wrong prehash/hash/marshaling дают 403. Ограничение версии не ослаблено. Версия в
runtime config остаётся positive integer; response prefix и actual SPKI также
проверяются. Локальный сервер использует официальный **UBI**, Raft и declarative
audit, не dev mode. Это software KMS qualification, не HSM/cloud/FIPS/HA.

`outcomecrypto.VerifyEnvelope` использует bounded DSSE frame decoder, actual
ECDSA VerifyASN1 над exact PAE и external policy SPKI. Сверяются те же
аутентифицированные payload bytes, payload/PAE digests и type; Statement не
пересериализуется до проверки. keyid — hint. Standard/URL-safe, padded/raw base64,
unknown metadata и multiple signatures поддержаны; duplicates/case aliases,
invalid encoding/null/trailing bytes, чужой payload/type/key/DER отказывают.

SQL проверяет scope/LOGIN/OID, RC/currentness, exact bytes/hash, budget/marker и
atomicity, но не имитирует ECDSA. Owner enrolls signer отдельно с Controller
proof-reader capability и actual LOGIN/OID/scope. Funding/authority management
проверены через настоящие отдельные SQL LOGIN; production mTLS installer этих
management capabilities не реализован. Все runtime signer вызовы идут через
отдельный DB client certificate. Token custody и provider ACL остаются deployment
предпосылкой; захваченный runtime с KMS credential вне протокола не моделировался.

## Наблюдавшиеся проверки

Final `live-qualified`: **23/23**, cleanup=true. Docker Go **1.27.3 / Debian
13.7**, PostgreSQL **18.6 / Debian**, kind Kubernetes **v1.37**, OpenBao **2.7.2 /
RHEL 10.2 UBI**. Точные image IDs, repo digest, versions, tool/binary/source hashes
и команды сохранены. Дополнительные библиотеки Go не скачивались; общий audit
gate / govulncheck / independent review не запускались.

- Actual Transit signature прошла runtime ECDSA/DSSE и independent OpenSSL
  SHA-256/PAE verification. Replay вернул exact canonical envelope без KMS I/O.
  Foreign independent CI client отказывает до marker/contact. Wrong signer
  registration scope/OID, old runtime capabilities, direct table ACL и
  REPEATABLE READ/SERIALIZABLE отказывают.
- Owner-only byte poison создал accepted row с правильным raw envelope hash и
  неверной actual signature. Runtime отказал без нового marker/contact.
- Wrong SPKI дал только Metadata. Bad DER, wrong returned version, actual lost
  response после completed backend Sign, read-only token 403 и late audit error
  не выдали envelope. Charges сохранены, same-ID retry не дал I/O; explicit new
  round подписал тот же PAE и оставил один accepted envelope/event.
- Actual DB-clock proof expiry во время первого и второго TLS handshake
  предотвратил соответственно Metadata и Sign HTTP write. Expiry после real Sign
  до ответа предотвратил acceptance. Никакие fixture timestamps не переписывались;
  expired frozen payload не регенерировался и не получил retry permission.
- Actual first-COMMIT reply loss сохранил marker/charge и дал **ноль** KMS
  requests. Actual second-COMMIT reply loss после Sign сохранил accepted
  envelope/event, но process вернул error с пустым stdout. Stable Attempt lookup
  и нормальный fresh verified replay восстановили canonical bytes без Sign.
- Два signer процесса действительно блокировались на parent locks и вернули один
  canonical envelope при одном provider Sign. Queued actual SecurityOperator
  revoke ждал через KMS/acceptance COMMIT; после revoke новый signing/replay use
  отказал, исторические bytes сохранились. Exhausted budget нельзя reset/refund
  или обойти новым ID.
- **15** frozen Attempts, **11** canonical accepted envelopes, **13** successful
  output/replay records, **38** runtime HTTP requests, **17** actual provider
  signatures. Все 17 подтверждены независимым sanitized provider audit. Больше
  signatures, чем accepted envelopes, ожидаемо при lost/corrupt/late-failed
  ответах и explicit retries. Kube audit: **15 Create 201 + 15 exact Witness GET
  404**, no signer Kube I/O, no Pods/rollout/image execution.

`root-checks-final`: build/vet/test -race/gofmt exit 0, **42 packages PASS / 1919
test pass events**, включая 41 KMS unit pass event. Один прежний Groovy runtime
test SKIP. Semantic controls `mutants-final`: **6/6** named assertion failures,
не compile/setup failure: actual ECDSA, exact frozen bytes, PAE digest, same
authenticated bytes, SPKI digest и copied opaque grant reuse.

249 source snapshots; все 232 reported final live inputs совпали с implementation
commit. Exported payload/PAE/authority/envelope bytes сохранены по stable Attempt.
14 PEM проверены OpenSSL как только PUBLIC KEY SPKI. Private keys, root/runtime
tokens, unseal values, raw audit secrets, binaries и kubeconfigs не включены.
Actual post-run cleanup подтвердил отсутствие 14 Docker label sets, 19 networks,
5 kind nodes и 16 temporary directories. Shared images/tools/build cache сохранены.
SQL 001–020 sources, Go dependencies и прежние evidence packets не менялись.

## Саморевью и следующий срез

Саморевью добавило явный TLS 1.3 floor в KMS constructor и уточнило обязанность
provisioning ограничить произвольный supplied token. Initial OpenBao fixture был
исправлен с removed file storage на Raft и с API audit enable на declarative
configuration; проверена active readiness. Новые `sign`/`prepared` helper names
перекрывали inherited fixture methods: переименованы в `sign_outcome`/`frozen_case`,
список intentional overrides проверен. Рекурсивный diagnostic run остановлен и
очищен; он не принят как semantic evidence. Initial copied-grant mutant был
compiled, но wrapped error не совпал с diagnostic oracle: добавлен прямой named
grant-reuse assertion, все шесть current-source controls затем обнаружены.
Первый complete Sign получил 403 от numeric ACL без envelope; strict string
wire/profile отдельно квалифицирован и весь final run затем прошёл. Preliminary
packets сохранены с явным статусом diagnostic, их `passed` не означает final gate.

Следующий безопасный срез — **standalone offline CI verifier**: external pinned
outcome/Witness trust и revocation/epoch snapshot, exact Statement/subject/
predicate semantics, independent expected client/principal/revision/target/
transport и verdict-specific nested Witness proof. Он должен сообщать доверие
на заданную эпоху/момент, не вечную действительность. Нужны отдельные publication
и Archivista/Chainloop interoperability gates. Current internal verifier и
OpenSSL signature check не объявляются полной offline CI acceptance.

Clock health, root/revocation distribution beyond explicit pins/floors, scoped
HA/restore, provider/key rotation qualification, другие verdicts, full FW-03/FW-04,
Create causality/ownership/owned Update и recovery/observation budget gates остаются
OPEN. Никакого same-Effect retry, refund, hold release или historical NO_EFFECT
эта подпись не разрешает. Смена authority/expiry может оставить frozen payload
unsigned; автоматического replacement протокола нет.

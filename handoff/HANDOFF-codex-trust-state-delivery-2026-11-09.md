# One-shot signed trust-state delivery — 08–09.11.2026

Один Codex, реализация и саморевью. Общий/независимый аудит отложен владельцем.
База `88e4e099`, реализация `28dc85de`. Evidence directory датирован началом среза.

**IMPLEMENTED / TESTED:** отдельный read-only mTLS HTTPS feed отдаёт существующий
public publisher head. Fetcher получает один snapshot явно выбранного purpose,
проверяет настоящий root через прежний current core и сохраняет deny через
independent floor CAS + durable local checkpoint. HTTP success не даёт trust/
freshness/outcome/CI clearance. Это одноразовая доставка, не recurring worker.

[Контракт и запуск](../conformance/truststatedelivery/README.md),
[ADR](ADR-2026-11-08-TRUST-STATE-DELIVERY.md),
[evidence](TRUST-STATE-DELIVERY-codex-2026-11-08-evidence/README.md).

## Поведение и полномочия

`aprime-trust-state-serve` получает только public stream directory read-only и
собственные transport server key/certificate, reader CA и reader leaf SPKI pin.
Нет signing root, publisher/producer/floor DB, KMS или Kubernetes credential.
TLS 1.3 проверяет actual client chain/time/clientAuth и enrolled leaf SPKI.
Один stream имеет точный GET route и registered Host. Нет directory listing,
conditional/refresh/proxy API. Session tickets отключены. Ready record означает
только bind; public file читается на каждый запрос, без изменения stream/TTL и
без утверждения его криптографической валидности или latest состояния.

`aprime-trust-state-fetch <config> <purpose>` получает public roots/baselines,
один cache, scoped floor writer credential и отдельный feed reader mTLS key.
URL не поступает из candidate: IP/port/server name/CA/SPKI заданы trusted config,
а route выбирается по enrolled SnapshotID явно выбранного purpose. Нет proxy/
DNS failover/redirect/plaintext/decompression/reused connection/automatic retry.
Один bounded GET должен дать complete HTTP 200 application/json identity body
1..65536 bytes. Иначе нет adoption, output или file/static-floor fallback.

Actual core проверяет root signature, stream/key/bundle/scope, epoch/revision/
status и clock под local lock. Unsigned State/Anchor/Source/HTTP hints не выбирают
root, purpose, status или срок. Active refresh, unknown expired deny, fork,
rollback и weakened deny отказывают. Known expired replay сохраняет ТОТ ЖЕ
signed envelope/window. Новый `Read` filesystem adapter не пишет и не следует
leaf symlink/hard link; unknown/malformed transport не отдаётся как public head.

Remote exact floor read/CAS COMMIT → local file fsync/rename/directory-fsync →
fresh authority reconfirmation и прежние post-I/O core clock checks предшествуют
receipt. Lost floor COMMIT после HTTP может оставить authority впереди cache:
вызов exit 1 без результата, повтор normal use отказывает до explicit read-only
recovery. Автоматического repair/recovery нет. Уже сохранённый deny не откатывается.
Fetch exit 0 административный; обычный verifier сохраняет absence exit 3 /
CISuccess=false. TLS/feed availability не обновляют signed freshness.

## Саморевью

Raw authenticated HTTP regression показал semantic RED: прежний handler
принимал empty-query target `...?` и absolute-form aliases. До исправления
реальный TLS request прочитал public reader на непредусмотренном target.
Добавлены IsAbs/ForceQuery guards, тот же regression GREEN; он также проверяет
encoded path, query, wrong Host и non-GET. Это transport-contract gap, не заявленный
обход root crypto. Before-source, RED/GREEN logs и отдельный guard-removal control
сохранены. Общая JSON/TLS verification policy не ослаблялась.

**7/7 Go semantic controls** дали named RED при снятии complete-source error,
HTTP 200 requirement, redirect refusal, server leaf SPKI, client leaf SPKI,
canonical target и actual root verification. Baseline/restored GREEN; compile/
setup failure не считались detections. Тесты используют actual X.509/TLS и root
signatures с реальными файлами; authority/transfer-error/cancellation wrappers —
явно модели. No second agent/general audit использован.

Go 1.27.3 Debian Docker: build/vet/test -race/gofmt exit 0, **43 packages PASS /
2119 test pass events**, включая **21 delivery event**. Один прежний Groovy runtime
test SKIP; packages without tests не считаются PASS. Dependencies, SQL и прежние
packets не менялись; existing floor migration 002 применяется live fixture.

Первый live профиль до canonical-target correction сохранён отдельно как
prequalified (17/17 PASS). Повторный qualified профиль `28dc85de` прошёл
**17/17, cleanup=true**, **291/291** reported source inputs совпали с Git bytes.
Prequalified server snapshot/hash не выдаётся за final source.

## Наблюдавшийся живой путь

Owned PostgreSQL 18.6, kind/Kubernetes 1.37 и OpenBao 2.7.2 UBI производят один
actual authorized Create 201, Witness GET 404 и production KMS Sign. Actual
SecurityOperator LOGIN fixtures вызывают Witness suspect/outcome revoke,
прежние purpose-root publishers подписывают states. External identity issuance
вне fixture не квалифицирована. Replicas=0/no workload Pods: image rollout и
execution не квалифицированы.

Production feed processes работают на host loopback с public output RO и
отдельным transport key. Consumer получает snapshots настоящим pinned mTLS GET,
проверяет root и сохраняет обе purpose через самостоятельную floor authority.
Active baseline по HTTP не authorizes refresh. При correct positive replay
отвергнуты bad CA/name/server SPKI и valid-CA unenrolled client SPKI.

HTTP 200 с испорченной root signature не меняет checkpoint; malformed public file
даёт отказ. Подменённые unsigned State.status/purpose, Anchor.RootKeyDigest и
Source.Actor не изменили signed decision/selected root. Controlled TLS fixture
responders (не production server behavior) отправляют 202/304/wrong type/gzip/
oversize/truncated/slow headers: один GET на случай, exit 1, remote/local heads
не изменились. Proxy env проигнорирован при действительном direct positive.

Compiled redirect guard mutant делает второй GET на response-selected path,
получает действительный known deny, реально проходит crypto/CAS/fsync и даёт
непредусмотренный admin exit 0. Named `feed-redirect-followed-and-adopted`
обнаруживает нарушение; исходный binary снова отказывает без изменения floor.
Это не ложный CI success и не fake-payload acceptance.

Actual feed stop/restart не включил file fallback. TLS proxy потерял реальный
floor CAS COMMIT reply после полного HTTPS: remote sequence продвинулась, local
head остался старым, receipt отсутствовал. Следующий fetch отказал, explicit
separate read-only recovery закрыл разрыв, затем known replay прошёл.

Восстановленные на feed старые active bytes не очистили retained deny. Producer
PG/kind/KMS закрыты до финальных transfer checks, feeds/floor ещё доступны.
После реального NotAfter неизвестный expired deny в другом cache отвергнут;
known replay сохранил исходное signed window и verifier по-прежнему отказал.

Qualified profile: **32 fetch процесса** — ordinary **10 administrative exit 0 /
21 expected exit 1**, плюс **1 deliberately bad compiled-mutant exit 0**,
обнаруженный oracle. **3 feed процесса**, включая explicit restart, завершились
exit 0. **7 fenced consumer процессов**: baseline verify — 3 exit 3; known-deny
verify — 3 exit 1; recovery — 1 administrative exit 0. Все expected error stdout
пусты. Шесть Docker label sets/сетей и два временных stand roots после обоих
прогонов отсутствуют; десять public PEM разобраны OpenSSL. Live private key,
token, unseal, kubeconfig, executable или raw secret audit не сохранены.

## Пределы и следующий срез

Root/transport enrollment, process clock, independent floor primary/operator,
filesystem/owner/path ancestors остаются trust assumptions. Feed может скрыть
новые публикации или вернуть старую версию. HTTPS не доказывает отсутствие unseen
revocation, а старый active baseline не становится бесконечно свежим. Whole-world
rollback, physical storage/power loss, HA/load, root/key rotation и active
restoration/issuer refresh отдельны от этого протокола.

Следующий безопасный срез — supervised polling с явным failure/stage status,
ограниченными повторами и остановкой на uncertain floor persistence, без auto
recovery или CI permission. General gate, govulncheck и общий/независимый аудит
не запускались.

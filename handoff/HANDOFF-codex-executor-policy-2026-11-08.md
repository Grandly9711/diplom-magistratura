# Executor signed policy/session source — 08.11.2026

Codex один, реализация и саморевью по указанию владельца. Общий аудит и
независимая приёмка отложены. База `e0a36774`, реализация `492ff72c`.
Старые evidence, SQL operationstore 001–015 / dispatchgate 001–003 и
go.mod/go.sum не изменялись.

**TESTED:** отдельный `cmd/aprime-executor` выполняет joined admission/Guard →
одноразовый Create через проверяемую подписанную policy capsule и один захват
реальных TLS credentials. Прежний generated unsigned trust fixture не является
policy source этого entry point. PG/mTLS и настоящий kind проверены отдельно.
Create receipt по-прежнему оставляет Operation `indeterminate`.

[Профиль и ограничения](ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.md),
[запуск и provisioning](../conformance/executorpolicy/README.md),
[evidence](EXECUTOR-POLICY-codex-2026-11-08-evidence/README.md).

## Реализация

Bootstrap отдельно от request задаёт dedicated Ed25519 policy root, domain,
policy ID, срок root, путь capsule и независимый Linux checkpoint. Корневой ключ
не выбирается из DB или DSSE keyid. Root, release и artifact keys различны.
Closed DSSE Document связывает точный Command, raw template SHA-256,
release/artifact authorities, profile/qualification и captured session/CA/name.
Release/artifact подписи проверяются прежним mandatory Validator независимо.

Лизинг действует максимум 120 секунд по primary clock. Source заново читает и
проверяет bytes при каждом обращении: preflight до marker, внутри callback
consume, после consume и после завершения TLS. Время повторно проверяется после
crypto/checkpoint I/O. Missing, malformed, stale и unavailable не дают fallback.
Временный отказ persistence также не выдаёт policy.

Checkpoint заранее provisioned оператором: owner-only 0700 directory, 0600
regular head.json и lock, существующие начальные PolicyID/revision/payload hash.
Runtime не создаёт начальное доверие и не сбрасывает пропавший floor.
Подлинная своевременная новая ревизия сохраняется до проверки Active/Command;
отзыв и foreign-command capsule поэтому также препятствуют rollback. Lower
revision и same-version fork отклоняются после restart. flock, atomic rename и
file/directory fsync обеспечивают подтверждение сохранения в Linux-профиле;
даже равная ревизия повторно подтверждает fsync после возможного uncertain write.

Captured session загружает TLS files один раз и проверяет actual client DER,
clientAuth/lifetime, endpoint hash и pin/reference. Source и transport получают
одни bytes; повторного открытия путей нет. Копия TLS config отделяет DER/key/CA
от sealed handle. Реальный сервер всё равно проверяется по chain/name/time/SPKI.
Строки session/cluster/qualification не объявляются автоматическим enrollment.

Strict JSON schema отвергает duplicate/unknown/case aliases, null, bad Unicode
и noncanonical base64 до capabilities. Request не содержит endpoints/keys/paths.
Result выводится и при ошибке; UseCommitted=false означает неподтверждённый
consume, а не доказанное unused/NO_EFFECT. Exit 0 с HTTP 403/409 — transport
metadata, не успешная доставка. Retry, SSA fallback и adoption отсутствуют.

## Наблюдавшиеся проверки

Обычные cached Docker Debian images, без Alpine и новых downloads. Runtime Go
1.27.3 / OpenSSL 3.5.7 / Debian 13.7, PostgreSQL 18.6. Kind 0.33.0,
Kubernetes/kubectl 1.37.0, pinned node digest / Debian 13.6. Image/tool hashes и
полные команды с exit codes сохранены в reports.

- `live-final`: **7/7**, реальный primary PG, отдельные processes/mTLS; один HTTP,
  replay refusal, signed revocation в SNI hook с **завершённым TLS**, отсутствием
  HTTP и durable revision=2; отдельный новый процесс отвергает старую active=1.
  Legacy unsigned policy, bad root signature, foreign command и fork отклоняются
  до marker. Проверяются actual SQL state/use/holds, а не только error text.
- `kind-final`: **5/5**. Actual CSR/roles/scope policy; Create 201 и другой exact
  Observe GET с совпавшим audit UID; реальный 409 сохраняет foreign UID/owner;
  real RBAC 403 сохраняет charges/hold и uncertainty. Ровно три runtime audit
  Create 201/409/403, replicas=0, Pod отсутствуют. Дополнительно 15 RBAC refusals,
  четыре точных CEL scope cases и named semantic RED до установки policy.
- `mutations-run2`: **9/9** semantic removals обнаружены по named Go assertion:
  root signature, rollback, Command binding, revocation, second time sample,
  duplicate JSON, actual CA binding, detached DER и bootstrap duplicates.
  Compile/setup errors не считаются обнаружением.
- `root-checks-final`: build, vet и `go test -race -count=1 -json ./...` — exit 0,
  **40 packages PASS**, 1756 test pass events; gofmt — пустой вывод, exit 0.
  Один явный SKIP: Groovy runtime недоступен в этом Go image; это не PASS.
- Cleanup=true во всех четырёх integration runs. Дополнительный read-only
  cleanup подтверждает отсутствие четырёх runtime/PG label sets, двух kind
  nodes, шести owned networks и четырёх temporary directories.

Kind-final inputs полностью совпали с implementation commit. Runtime binary
kind-final и live-final побайтно совпал:
`sha256:234885726f757b398ee655966c3a98b655751237d3bd0358e35f24fc54b01d52`.
Live-final использовал прежний runner до добавления kind evidence assertions;
его точная версия восстановлена и проверена по записанному source hash.
Все Go inputs этого прогона совпадают с финальным commit.

Предварительные live-run1 / kind-run1 / root-checks / mutations-run1 сохранены
отдельно. Их более ранние hashes/counts не подменяют final results. Первый unit
fixture сначала упал из-за null slices; исправлены positive control и fixture,
это не semantic RED. В саморевью также устранена маскировка bootstrap decoder
test отсутствующим request: добавлены positive decoding control и прямой
assertion, чувствительность подтверждена девятым mutant. General historical
gate, govulncheck и независимый audit не запускались.

## Статус и следующий срез

Signed short-lease source, sealed credential capture и strict runtime composition
реализованы и проверены в указанном Create-профиле. File durability code проверен
функционально и concurrent/restart tests; real power-loss/crash-fsync fault
injection не выполнялся. Полный restore checkpoint его доверенным владельцем
не fenced. Withholding ещё не виденной новой policy допускает старую до signed
expiry: мгновенный online revocation и clock health остаются OPEN.

Authority publisher, initial floor, cluster/session enrollment и qualification
остаются явно доверенными upstream components. Root rotation/distribution,
production Controller/CRD/Argo, JCS/OCI provenance, scoped lease lifecycle,
полные recovery budgets и verdict-specific classification не закрыты.
Саморевью не является независимой приёмкой. Следующий безопасный срез — связать
сохранённые signed Witness bytes с exact desired-state/Attempt и реализовать
matching/selection FW-03/FW-04 до любой outcome classification. Owned Update,
adoption и успех по одному API receipt по-прежнему запрещены.

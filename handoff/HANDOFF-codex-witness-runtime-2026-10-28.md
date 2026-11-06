**ObservationWitness collection v1 — код для ревью, Kubernetes e2e ещё не принят**

Начало среза: 28.10.2026; оформление и финальная проверка: 29.10.2026. Ветка `codex/witness-runtime-20261028`, база `699f968`.
Это первый реальный процессный путь challenge → exact read → DSSE sign → submit
→ check сохранённых bytes. Он использует принятую криптографию `b9e5404` и
SQL-цепочку 001–012 без изменения их исходников. Новый функциональный шлюз —
`013_observation_bytes.sql`. В main срез не вливался, push не выполнялся.

**AS-IS.** `cmd/aprime-witness` и `cmd/aprime-observation-check` — отдельные
one-shot процессы с deadline, shutdown и разными capability/credential.
Application владеет портами, TLS/HTTP/JSON/crypto/pgx остаются в adapters,
composition — в bootstrap. pgx/v5 v5.11.0 и go.sum повторяют закреплённые версии
conformance; production import разрешён только observationstore и проверяется
отрицательным тестом/мутантом. Legacy Jenkins CLI не изменён.

Оператор задаёт Scope/store/cluster identity, HTTPS origin, CA/name/leaf SPKI,
client certificates и внешнее доверие. Witness signed trust bundle имеет отдельный
payloadType и операторский Ed25519 root; извне закреплены root public key и
SHA-256 всего bundle. БД не выбирает URL/root/ключ из envelope keyid. Подписаны
request/nonce, Operation/Effect/Attempt/resource, cluster/group/resource/ns/name,
container, declaredTargetDigest, endpoint/pin, expected UID, epochs, window и
Snapshot: presence, UID, opaque RV, generation, creationTimestamp, managers,
SHA-256 точных HTTP response bytes, наблюдаемое время.

Нормальная TLS chain/name/time проверка обязательна, SPKI — дополнительная.
Signed pin и проверяемый pin берутся из одних Options; несовпадение отказывает
в New. Proxy/redirect/ambient kubeconfig/SA token не используются. Непустые
PG* переменные отказывают до pgx parser. Один IP/порт DB, без fallback/retry.

SQL-регистрация связывает SESSION_USER, OID, purpose, scope и Witness key ID.
SQL сам блокирует ложный nonce, повтор и истечение по DB clock. Byte pair,
evidence object, verification row и answer фиксируются одной транзакцией;
byte table неизменна и недоступна runtime напрямую. Checker проверяет именно
эти bytes, signature/payload digest, external key/purpose/trust, полный signed
context и DB receipt age перед записью результата. SQL label `valid` сам по себе
не считается криптографией; DB Controller остаётся доверенной capability.

**Граница FW-03/FW-04.** Сейчас нет ни matches, ни historical no-effect, ни
автовыбора proof. Present → unavailable; только точный authenticated Kubernetes
404 Status/NotFound нужного ресурса → currently_absent. Ошибки чтения не дают
snapshot. `declaredTargetDigest` непрозрачен и не сравнивается с response hash.
UID/time/manager — наблюдаемые факты, не причинность. Все доказательства этого
профиля запрещены для терминальной финализации, включая legacy-shaped row без
signed_observations. Отказ откатывает Attempt update/journal/proof целиком.
Публичный старый submit_evidence отказывает новому profile/predicate до занятия
request; исторические профили сохраняют старую реализацию за private wrapper.

Время Witness информационное: окно/свежесть определяют DB issued/expires/receipt
и текущие часы БД. Нет обещания синхронизации часов Witness с БД. Старое либо
будущее observed_at не продлевает DB freshness (есть тест). Ограничивать его
относительно DB receipt без согласованной clock-skew политики сейчас не стал;
FW-04 не закрывается этим полем. Если нужен такой контракт, это решение владельца.

**TESTED.** Отчёты и исходники проверки сохранены в
[`WITNESS-RUNTIME-codex-2026-10-28-evidence`](WITNESS-RUNTIME-codex-2026-10-28-evidence/summary.json).

- Общий `check-aprime.py`: build, vet, gofmt, root race, pinned historical
  protocol и vet пяти nested modules — 11/11, exit 0. Это current source gate,
  не повтор всех пяти live PG baselines.
- Runner: шесть Go-мутантов (SPKI, RV=0, timeout→absent, challenge binding,
  skip signature verification, driver import boundary) пойманы конкретными
  оракулами; SQL mutant «проверять только signed_observations» тоже пойман.
- Owned PostgreSQL 18.6: ACL таблиц/колонок и функций, чужая scope, роль с новым
  OID под старым именем, nonce/replay/DB expiry, bounds, атомарность ошибки записи
  blob, запрет новой collection через legacy API и запрет финализации профиля.
  Исторические matches/currently_absent после 013 сохранили завершение
  succeeded/ReconciledAbsent (две отдельные регрессии).
  Отдельная operator fault fixture создаёт legacy-shaped proof без byte row,
  чтобы проверить профильный запрет независимо от публичного admission.
- Реальные Go binaries в раздельных non-root/read-only контейнерах с разными
  key mounts, собственными DB mTLS certificates и внешним подписанным trust.
  Контейнер Checker действительно не смог прочитать signing key Witness.
  Успешные подписи перепроверены OpenSSL; два status valid получены реальным
  Go checker над сохранёнными bytes. Controller signing key, чужой payloadType
  и изменённая signature получили invalid в БД; finalize отказал. Attempt
  осталась verifying. Все контейнеры и временные private files удалены.
- Этот процессный прогон использует **owned fake HTTPS API, не Kubernetes**.
  Loopback tests доказывают client/parser/crypto поведение, не RBAC/audit kind.

Команда воспроизведения и форма конфигурации — в
[`conformance/observation/README.md`](../conformance/observation/README.md).
Отчёт runner перечисляет реальные SQL/API отказы отдельно от privileged
synthetic valid. Никакие прежние accepted packets/hashes не переписывались.

**TARGET / NOT RUN.** Kind mode подготовлен, но live Kubernetes/audit/RBAC ещё
не проверены. Preflight завершился exit 2 до создания кластера: нет локального
`kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`.
Скачивания не было; владелец запретил установку/загрузку инструментов без явного
согласования. Kind code проверен только компиляцией Python; его успех не заявлен.
Он требует подготовленный образ, использует owned kubeconfig, отдельную internal
Docker network, read-only CSR credential и metadata audit policy. Реальные 403,
GET URI из apiserver audit и воспроизводимый cleanup должны быть доказаны live.

`govulncheck` не установлен: обязательный gate из
[package ADR](ADR-2026-10-22-PACKAGE-LAYOUT.md) — **NOT RUN**. Он не устанавливался.
`go mod tidy` пробовался offline и остановился на отсутствующем go.mod
`github.com/stretchr/testify@v1.3.0`; загрузка не выполнялась. Сборка/vet/race
root и pinned conformance modules проходят с существующим cache. Это не отчёт
об отсутствии уязвимостей. Runtime root import минимален, но security admission
нового dependency не считается полностью принятым до govulncheck и ревью.

Нет Executor, полной Controller reconciliation, Pod/EndpointSlice/config drift
проверок, KMS/HSM или online root distribution. Restore/failover fencing,
многоресурсный план и экспериментальные метрики здесь не реализуются. Политики
matching/selection требуют ответов владельца FW-03/FW-04; их отсутствие не
подменено предположением. Секретный key file не защищает от root хоста.

Замечания Claude по WIP `8cc17df`/`e50643b`: DB admission, pin binding, обход
через старую финализацию/submit и import boundary учтены с тестами. Ограничение
информационного observed_at сохранено явно; свежесть остаётся по DB receipt.
Независимого приёмочного ревью этого коммита пока нет.

Следующий шаг: после подготовки владельцем node image и govulncheck запустить
owned kind профиль, получить реальные RBAC/audit evidence и передать коммит на
независимое ревью. До этого не объявлять ObservationWitness-on-kind закрытым.

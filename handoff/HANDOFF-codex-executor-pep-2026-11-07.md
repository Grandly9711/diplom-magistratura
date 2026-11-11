# Executor PEP: первый Create-срез — 07.11.2026

Один Codex, реализация и саморевью по прямому указанию владельца; общий аудит
и независимая приёмка отложены. Основная реализация: `4e937e51`, база
`c8aa2b4d`. Дополнение журнала runner и evidence сохраняются следующим коммитом.
Прежние SQL и пакеты evidence не переписывались; версии зависимостей не менялись.

**AS-IS:** Create-only PEP и настоящий mTLS/DSSE/PG путь над **изолированным
dispatchgate 001 + новым 003**. Подготовка, qualification, claim и reservation
пока привилегированные synthetic fixtures. Мост от operationstore `001–014`
с реальным producer ещё OPEN. Это не завершённый производственный Executor.

Контракт, запуск и точная граница доверия:
[conformance/executor/README.md](../conformance/executor/README.md).
Журналы, ранние ошибки и снимки исходников:
[новый evidence packet](EXECUTOR-PEP-codex-2026-11-07-evidence/README.md).

## Что реализовано

`application/executor` принимает отдельно удержанный intake Context и immutable
command. До consume проверяются их полное совпадение с frozen preparation,
внутренняя согласованность Context, точный scope/attempt/Guard/reservation/session,
Open, отсутствие incident, qualification, gate/roster/cluster generations,
worker/epoch, lease и сроки Guard/session. Внешний Source обязателен; DB labels
не заменяют текущую криптографическую проверку.

`executorpolicy` реально перепроверяет release DSSE и независимо подписанное
artifact permission разными Ed25519-ключами, текущие purpose/status/window/epoch,
principal, target/request/revision и captured MutateOwned session. Новый custom
artifact predicate — узкое signed permission, **не OCI provenance/transparency**.
Source должен быть аутентифицированным актуальным локальным источником политики;
production signed trust-bundle loader и enrollment ещё не реализованы.

`executorcodec` ограничивает Create до закрытого Deployment JSON-профиля:
точные name/namespace/owner annotation, совпадающие selector/template labels,
optional replicas и один named container с immutable image digest. Проверяется
SHA-256 **полных exact JSON bytes** (`aprime/deployment-template-bytes/v1`),
не предполагаемый SecureWorkload/JCS projection. Дубликаты/aliases/null/unknown
fields, невалидный UTF-8 и неподдержанные pod options отвергаются; bytes не
пересобираются.

`executorstore` использует отдельный LOGIN/mTLS connection без pool/reconnect/
retry, явный primary READ COMMITTED transaction и DB `clock_timestamp()`.
Новая `003_executor_pep.sql` добавляет operator-only OID pins и immutable
preparation pins. Чтение и consume держат прежний parent/claim lock order,
проверяют actual SESSION_USER/OID/scope и history; прежний raw consume становится
private. Пустые pins не квалифицируют существующие preparations автоматически.
SQL не проверяет подпись; доверенный Go и executor LOGIN входят в TCB.

Только подтверждённый новый consume COMMIT создаёт opaque command. Копии делят
одноразовый Claim; нет публичного конструктора capability. Service перепроверяет
metadata/crypto после COMMIT, затем transport делает то же после mTLS handshake
до HTTP bytes. `kubemutate` посылает один exact POST на фиксированную collection
URL. Explicit IP, CA/name/SPKI и digest реального client certificate привязаны
к session. Proxy/HTTP2/redirect/reuse/retry/fallback закрыты.

При lost COMMIT reply I/O не начинается. `UseCommitted=false` означает отсутствие
подтверждения, **не unused**: БД могла уже израсходовать право. После подтверждённого
consume любой отказ, 409 или потеря ответа сохраняет расход/hold; replay ничего
не выдаёт. HTTP 201 и response digest — metadata, не успех Deployment/EffectAttempt,
ResourceBinding или основание для NO_EFFECT. Последняя локальная проверка не
создаёт fence против более позднего revoke на стороне Kubernetes.

## Саморевью и наблюдавшиеся проверки

| Проверка | Наблюдение |
|---|---|
| RED при снятом command comparison | Все пять подмен достигли consume/I/O; named test реально упал |
| Root build / vet | exit 0 / 0 |
| Root race `-count=1 -json ./...` | 38 packages PASS, exit 0 |
| gofmt изменённых Go packages | пустой вывод |
| Реальный PostgreSQL + отдельный Go process + loopback mTLS API | 15/15, cleanup=true |
| Адресные семантические мутанты | 8/8 обнаружены named tests, compile/setup error не считается |

Единственный named root SKIP — legacy
`TestGroovyRuntimePreservesShellCommand`: Groovy runtime отсутствует. Общий
исторический gate, govulncheck и независимое ревью в этом срезе не запускались.

Мутанты отключают full command comparison, одноразовость copied capability,
Guard expiry, согласованность retained Intent, финальный post-TLS check,
artifact purpose, body digest и реальную Ed25519 signature check. Все восемь
отключений дают ожидаемый поведенческий отказ теста. Первый запуск harness
упал из-за noexec `/tmp` внутри Docker: это сохранённый infrastructure failure,
**не обнаружение мутанта**. После явного exec tmpfs accepted run зелёный.

Live-профиль: PostgreSQL 18.6 Debian, Go 1.27.3 и OpenSSL 3.5.7 в обычном Debian
13.7 Docker, cached image IDs сохранены. Никакого Alpine. Go процесс non-root/
read-only, без signer keys; host networking используется для явных owned
loopback DB/API endpoints. OpenSSL подписывает fixture отдельно от Go verifier,
но это не независимый рецензент. API — Python fixture, **не Kubernetes**.

15 live сценариев включают exact POST/no replay, invalid release signature,
foreign command, artifact-purpose, Guard Deny, неверный TLS pin, redirect,
AlreadyExists, lost HTTP response, revoke после TLS, closed gate, expired lease,
смену worker/epoch/OID и **реальную потерю ответа COMMIT**. Owned PG fault proxy
наблюдает backend `COMMIT`, обрывает ответ, после чего БД содержит
`unused → use_authorized`, HTTP отсутствует и reconnect/replay отказывает.
Это fault injection с тестовыми ключами, не hostile-network MITM proof.

При саморевью добавлен отдельный запрет противоречивого retained Intent даже
при таком же Context в БД. Race выявлял небезопасный test-hook: заменён на atomic
pointer, обмен captured body — на channel. Неверная ранняя pin fixture отказывала
до consume из-за несовпадения command; она исправлена так, чтобы real TLS pin
отказ происходил после подтверждённого consume. Failed run сохранён отдельно.

## Реализовано и открыто

- **IMPLEMENTED/TESTED:** одноразовый Create consume/opaque command, exact body
  и session, actual signatures/current checks, отказ после TLS, сохранение
  расхода при потере COMMIT/HTTP ответа в указанном изолированном профиле.
- **OPEN:** joined bridge от admission/Guard `001–014`, real preparation/claim/
  reservation/qualification producers, полные budgets/hold invariants, signed
  policy loader, authenticated Controller intake и upstream canonicalization.
- **OPEN:** actual Kubernetes mutation/RBAC/SSA и production composition.
  Owned Update/adoption закрыты до verified Witness/binding и FW-03/FW-04;
  Tor transport не реализован и fallback отсутствует. Никакого deployment verdict
  этим срезом не выдаётся; прежние запреты collection finalization сохранены.

Следующий безопасный срез — связать fresh consume с настоящей immutable
preparation и reservation из admission/Guard kernel, не придавая surrogate
fixtures статус доверенного producer, затем проверить Create на owned kind.

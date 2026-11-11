# Release authorization verifier — 06.11.2026

Codex, один исполнитель и автор саморевью, по указанию владельца. Общий аудит
и независимая приёмка отложены. Реализация: `8ab6178c`; документация/evidence —
следующий коммит этой ветки. Старые evidence и SQL `001–013` не изменены.

## Реализованный срез

Добавлены application service `application/releaseauth`, Ed25519/DSSE adapter
`adapters/releasecrypto` и executable `cmd/aprime-release-check`. Сервис принимает
frozen envelope/payload, отдельно сохранённый SHA-256 и **независимые** Expected,
Authority, Clock. Политика и ключ поступают от caller, не из envelope/CR/Argo.
Проверяются exact bytes, подпись, текущие purpose/status/epoch/key pin, окно
ключа, signed notAfter и точный binding domain/spec version/artifact/CR/target/
request/transport. Положительный результат приватно хранит detached bytes.
Повторный вызов не использует cached valid label.

Саморевью добавило обязательные `controlDomainID` и
`canonicalizationVersion`: valid signature другого домена/версии отвергается.
Authority также должна принадлежать ожидаемому домену. Подпись разрешает только
`deploy`; signed config revision может отличаться от application source revision.
Signed notAfter сохраняется, не подменяется 10-минутным TTL.

Применён узкий прототипный wire profile: in-toto Statement/v1 с одним sha256
subject и одной DSSE signature, закрытый custom predicate. `predicateType` URI
и spec projection version — внешние pins. Реальный домен проекта не выбран.
К4/К12, весь SecureWorkload draft и алгоритм канонизации этим коммитом не
принимаются. Формат, входы и точные ограничения:
[conformance README](../conformance/releaseauth/README.md).

DSSE primitive повторно использован через точечный разрешённый adapter bridge.
В нём добавлен только wrapper существующей проверки Unicode/JSON/depth;
прежняя signature verification не переписана. Application не получил crypto,
JSON, filesystem, сетевые или driver imports. Legacy Jenkins CLI не менялся.

## Наблюдавшаяся проверка

Все результаты ниже — авторские, не независимое ревью. OpenSSL — отдельная
реализация подписи для protocol oracle, не второй рецензент.

| Проверка | Фактический результат |
|---|---|
| RED без binding | 18 именованных чужих контекстов приняты, тест действительно падает |
| RED domain/version до исправления | 2 именованных теста падают из-за ошибочного принятия |
| Focused `go test -race` | CLI, releaseauth, releasecrypto, DSSE, architecture PASS |
| Root `go build -buildvcs=false ./...` | exit 0 |
| Root `go vet -buildvcs=false ./...` | exit 0 |
| Root `go test -buildvcs=false -race -count=1 -json ./...` | 33 пакета PASS, exit 0 |
| gofmt изменённых Go packages | пустой вывод, exit 0 |
| Docker OpenSSL → Go executable | 28/28: 2 positive и 26 refusal, cleanup true |
| Семантические мутанты в disposable source copies | 10/10 обнаружены именованными тестами, baseline PASS |

Один именованный legacy-тест `TestGroovyRuntimePreservesShellCommand` — SKIP:
Groovy runtime отсутствует; syntax regression vectors проходят. Остальные
package-level skip events относятся к пакетам без test files. Это не утверждение
о выполнении live PostgreSQL/kind или полного Jenkins/Groovy runtime.

Команды, exit codes и verbatim stdout/stderr сохранены в JSON в
[новом пакете](RELEASE-VERIFIER-codex-2026-11-06-evidence/README.md).
Тестовый бинарник собран Go 1.27.3 внутри обычного Debian 13.7
`golang:latest`, один раз разрешённого в image ID
`sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c`.
OpenSSL 3.5.7. Сеть контейнеров отключена, checker non-root/read-only и получает
только public inputs. Test-only signing key находится в отдельном mount signer;
его bytes и binary в Git не включены. Run создаёт новые fixtures с текущим
временем; сохранённые fixtures — свидетельство прошлого check, не актуальный grant.

Мутанты: отключение domain, spec version, principal, request, purpose, второго
чтения времени, duplicate/alias защиты, реальной Ed25519 проверки; добавление
ошибочного равенства config/source revision. Compile error не считается
обнаружением. Рабочий код мутантами не менялся.

## Проверенные и открытые границы

- **IMPLEMENTED/TESTED:** signature над точными bytes; ошибочный keyid не выбирает
  ключ; корректная чужая подпись отвергается; внешние purpose/status/epoch/key
  pin; expiry после crypto; закрытый predicate и строгий Unicode/JSON;
  отсутствие успешного stdout при отказе проверки.
- **OPEN:** подлинность и актуальность Authority snapshot — обязанность caller.
  CLI не загружает подписанный trust bundle и не доказывает online revocation.
  UTC wall clock CLI — reported check time, не доказательство доверенных DB часов.
- **OPEN:** upstream CR codec/canonicalization, ArtifactAuthorization, store
  identity/enrollment, replay/recreate/UID binding и одноразовое DB admission.
  Expected должен происходить от проверенного intake/policy, а не быть копией
  только что декодированной подписи. Проверка `intentRevision` удостоверяет
  signed claim issuer, не конкретный Argo sync.
- **OPEN:** SQL `008–009` по-прежнему записывает metadata внешней проверки.
  Компонент не делает database grants/admission, не создаёт AuthorizedCommand,
  Attempt или dispatch. Receipt JSON не заменяет повторной проверки у PEP.
- **OPEN:** FW-03/FW-04 observation matching/selection; collection proofs
  остаются nonterminal по `013`. PostgreSQL/kind для этого нового среза не
  требовались и повторно не запускались. Broad/historical audit и govulncheck
  не запускались по указанию владельца.

## Следующая безопасная задача

Context-preserving admission bridge: сохранять verified bytes вместе с полным
независимым Expected и policy provenance, связать их с текущим registered store
и авторизованным scope; при приёмке и у Guard/PEP заново проверять frozen envelope,
актуальную политику и согласованное время. Не подключать checker только по
artifact digest к существующему metadata API: так потеряется проверенный контекст.

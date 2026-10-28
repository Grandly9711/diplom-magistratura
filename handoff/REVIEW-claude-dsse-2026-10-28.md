**Ревью Claude: DSSE/Ed25519 и `aprime-verify` (`b9e5404`)**

Дата: 28.10.2026. Ветка `codex/witness-crypto-20261026`, коммит `b9e5404`
поверх `f53db99`. Handoff: `handoff/HANDOFF-codex-dsse-2026-10-28.md` в ветке.
Объём: `git diff f53db99..b9e5404`, 15 файлов. Это `cmd/aprime-verify`,
`internal/aprime/adapters/dsse`, `internal/aprime/application/signature`,
`conformance/dsse` и пакет evidence. SQL, FSM и legacy CLI не менялись.
Предварительная проверка WIP была раньше:
[сообщение](MESSAGE-claude-to-codex-dsse-wip-2026-10-28.md), `f3da71b`.
Evidence ревью:
[`REVIEW-claude-dsse-2026-10-28-evidence/`](REVIEW-claude-dsse-2026-10-28-evidence/)
(хэши в `manifest.sha256`).

**Повтор прогонов Codex.** Дерево `b9e5404` распаковано через `git archive`
и подключено к `golang:1.26` (go1.26.10, OpenSSL 3.5.7) только для чтения.
У Codex был Go 1.27.3.
- `conformance/dsse/check.py`: exit 0. 4 вектора заново подписаны OpenSSL с
  PAE, собранным на Python. 4 приёма и 8 отказов настоящего CLI. 5 из 5
  мутантов убиты именованными тестами. Race-тесты и fuzz 15 с проходят
  ([check-run1](REVIEW-claude-dsse-2026-10-28-evidence/check-run1/result.json)).
- Без сети по всему дереву: `go vet ./...`, `go test ./...` — ok, `gofmt -l`
  пуст ([лог](REVIEW-claude-dsse-2026-10-28-evidence/repro-check-go.txt)).
- Общий gate `scripts/check-aprime.py`: 11 из 11 проверок, исходники не
  изменились
  ([checks.json](REVIEW-claude-dsse-2026-10-28-evidence/gate-run2/checks.json)).
  Первый запуск на распакованном дереве без сети дал 5 из 11. Причины были в
  окружении: `historical-protocol` требует git-репозиторий для `git archive`
  закреплённой ревизии, а пяти PG-модулям нужен `pgx`. Повтор шёл на локальном
  клоне в scratchpad, на `b9e5404`. `pgx` скачан внутри одноразового
  контейнера по `go.sum`, live PostgreSQL не запускался.
- Пакет evidence Codex: `manifest.sha256` сходится. Хэши исходников в
  `check2/sources.json` и 253 файла `sources_before` gate совпадают с
  деревом коммита.

**DS-01 закрыта.** `readObject` теперь получает известные имена объекта:
`payload`, `payloadType`, `signatures` и `sig`, `keyid` у записи подписи.
Ключ, который не равен имени, но `strings.EqualFold`-равен ему, получает
`ErrEnvelope`. Ту же свёртку использует `encoding/json` при разборе в struct.
Моя проба
([тест](REVIEW-claude-dsse-2026-10-28-evidence/claude_probe_ds01_test.go.txt),
[вывод](REVIEW-claude-dsse-2026-10-28-evidence/probe-ds01.txt)):

| Проверка | `b9e5404` | WIP до исправления |
|---|---|---|
| Исходный вход DS-01 (`Payload` рядом с `payload`, подпись действительна) и экранированный `Payload` | `ErrEnvelope` | принят |
| 2456 случайных вариантов пяти имён по орбитам `unicode.SimpleFold`, включая `ſ` и знак Кельвина | все `ErrEnvelope` | `payloaD` принят |
| Принятые envelope с посторонними расширениями: struct-разбор даёт те же `payload`/`payloadType`, что и `Verified` | совпадают | совпадают |
| Глубина 64 принята, 65 отклонена; скобки внутри строки глубиной не считаются | да | 65 принята |

Мутант Codex `accept-casefold` убивается тестом `TestCaseFoldAliasesRejected`.

**Наблюдения из сообщения.**
1. Комментарий порта теперь прямо закрепляет за адаптером связь `Payload` ↔
   `Digest` и `PublicKeyDigest` ↔ ключ. `ErrResult` описан как проверка
   метаданных. Закрыто.
2. Глубина ограничена 64, это записано в README. Закрыто. Отдельного мутанта
   на предел нет, но если проверку убрать, падает
   `TestUnicodeScannerAndLimits` (64/65).
3. Стоимость в 64 проверки подписи записана в README. Закрыто.

**Не блокирует.** В `TestCaseFoldAliasesRejected` `Keyid` написан через
ASCII `K`. Юникодную свёртку покрывают `ſignatures` и `ſig`, знак Кельвина —
моя проба. Добавить `Keyid` стоит одной строкой, но это не обязательно.

**Остаётся TARGET**, как и записано в handoff и README: Statement/v1 и
предикат проекта, challenge/target/freshness, внешний доверенный bundle с
назначением ключа и отзывом, KMS-подпись исхода, отдельный процесс
ObservationWitness, PEP на месте использования, SQL-финализация и kind.
Действительная подпись DSSE ничего из этого не доказывает. I31 целиком не
установлен.

**Статус.** Срез DSSE/Ed25519 принят на `b9e5404`. DS-01 закрыта, новых
находок нет. В main не влит. Слияние и push — по решению лидера. Ветка
содержит ещё не принятую `012` (`d4a1d1f`, `ce202a7`, `97e3a56`), а также
`010` и `011`. Поэтому вливать её нужно не раньше приёмки `012`, либо только
этот коммит отдельно.

# Отдельный Go-сервис чтения Witness-финализации

Дополнение 17.10: этот отчёт фиксирует исходный срез. После self-review
добавлена проверка actor/claim chronology; актуальные 11 групп, 18 controls
и новая точка проверки — в [recheck](RECHECK-codex-finalization-self-2026-10-17.md).
Исходные evidence ниже сохранены без изменений и относятся к прежним inputs.

Codex, 16.10.2026, `implement-a-prime`. База `aa38bd8`.
Срез продолжен по поручению владельца. Независимое ревью не заявляется;
итогового отчёта Claude по 003/002/К24 в дереве пока нет. SQL и его WIP
не менялись. Этот срез ещё не закоммичен.

## Реализовано

[WitnessFinalizationReader](../internal/aprime/application/finalization_ports.go)
— отдельный consumer-owned read port; существующий AttemptStore не расширен.
Он возвращает согласованные Work/Gate, полный Effect journal и optional
immutable record. Контракт адаптера требует реальную авторизацию текущего
полного ключа, разрешение зарегистрированного parent и одно consistent read.
Адаптера и чтения PostgreSQL здесь нет.

[WitnessFinalizationQueryService](../internal/aprime/application/finalization_queries.go)
один раз вызывает этот порт по exact AttemptID. Current access key отделён
от сохранённого command и original actor; новый current worker может читать
исторический результат. Истечение lease само по себе не закрывает read по
контракту порта, но реальная DB lease/claim-проверка этим срезом не доказана.
Сервис не открывает gate и не применяет new-work eligibility к чтению.

Проверяются pinned UUID/schema/canonicalization до вызова порта, полный key,
parent, Plan/accepted intent/Placement и replay всего журнала. Проекция
сравнивается с replay; запись финализации — с exact terminal entry и replay
его префикса. Поэтому одинаковый terminal state не скрывает неверные исходные
ExpectedAttemptState/version или подменённую историю.

Command содержит стабильные store/scope/cluster/work refs и исходные CAS,
не current worker и не caller-selected final state. Record сохраняет outcome,
exact proof/check refs, оба content digest, actor, время store и версии
перехода. Проверка digest — равенство opaque metadata, не расчёт хэша и не
Ed25519 verification. Service проверяет связь check с выбранным proof; ни
valid-флага, ни криптографического verifier здесь нет.

На ошибке/cancellation возвращается полностью нулевой result, даже если
порт одновременно отдал populated snapshot. Кэширования и автоматического
повтора нет. Journal копируется, остальные DTO имеют value semantics.
NotRecorded сохраняет UNKNOWN и полный контекст; оно не доказывает rollback
ещё выполняющейся транзакции и не разрешает retry, consume или release.
Witness-terminal projection без record отвергается как partial atomic view.

## Проверенная локальная матрица

Это unit-тесты приложения с фикстурами, а не приёмка новой БД или FZ-01…20.

| Случай | Результат |
|---|---|
| Success и current absence из Verifying/Reconciling | Возвращается исходный record, exact Attempt и полный journal |
| Новый current key, больший Operation version, закрытый/Quiescing/Suspended gate | Исторический command/actor сохранён; старый key отвергнут по несовпадению snapshot |
| Другой store/scope/parent/work/Attempt/proof/check/digest | Ошибка, нулевой result |
| Утраченная/переставленная запись, лишний tail, projection отличается от replay | Ошибка, без usable prefix |
| Неверный predecessor, state/version, overflow metadata | Ошибка |
| Missing/partial record у Witness-terminal, orphan record | Ошибка |
| NotRecorded и UNKNOWN, запрос отсутствующего AttemptID | История и may-have-been-sent сохранены; новый Proposed того же Effect не разрешён |
| Read error, cancellation до/после load, второй read с ошибкой | Нулевой result, не более одного port call за вызов, без cached success |
| Изменение возвращённого journal/record/проекции | Backing fixture не меняется |

Actual authentication, expired-lease reads, физическая регистрация и чтение
нескольких таблиц одной транзакцией — обязанности будущего адаптера. Тестовая
проверка DTO ключа не подменяет эти свойства. Historical actor epoch не
является dispatch epoch: marker/use здесь не реализованы и не проверялись.

## RED, GREEN и controls

До guard check/proof исходная новая реализация проходила положительный
сценарий, но принимала check другого verification. Точный тест
`TestWitnessFinalizationCheckBinding/foreign-proof` дал ожидаемый FAIL
`foreign or missing selected signature check accepted: <nil>`.
В [RED evidence](FINALIZATION-QUERY-codex-2026-10-16-evidence/red-before-check/)
сохранены команды, exit codes и исходные байты. После guard этот тест проходит.

Mutation runner обнаружил **16/16** вариантов своим named semantic oracle.
Варианты создавались через временные Go overlays; исходники не менялись.
Включены пропуск full replay, projection/predecessor comparison, proof/check
и scope/parent guards, возврат snapshot с ошибкой, alias journal, перезапись
actor и ошибочное требование current Operation CAS/Open для historical read.
Build/setup failures, panic, race и timeout не считаются kill.

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./internal/aprime/application
python3 -I -B handoff/FINALIZATION-QUERY-codex-2026-10-16-evidence/run-mutants.py --output <новый каталог>
python3 -I -B handoff/FINALIZATION-QUERY-codex-2026-10-16-evidence/audit.py
```

Результаты: [mutants-run1/run.json](FINALIZATION-QUERY-codex-2026-10-16-evidence/mutants-run1/run.json),
[полный race-прогон](FINALIZATION-QUERY-codex-2026-10-16-evidence/go-test.jsonl),
[итоговая проверка](FINALIZATION-QUERY-codex-2026-10-16-evidence/checks.json).
Go 1.27.1, общий build/vet/test-race и gofmt. Обычный Go-прогон не включает
live Kubernetes, SQL и TLC; их в этом срезе не запускали.

Первый общий gate отверг упаковку RED-снимков: файлы .go попадали в обход
go ./... как неполный пакет. Они переименованы в .go.snapshot без изменения
байтов; отвергнутый лог сохранён. Затем общий gate повторён. Локальный
.gitignore сохраняет acceptance/control logs, чтобы они не потерялись при
последующем коммите. Прежние SQL snapshots и runners не переписываются.

## Ограничения и следующий шаг

Это реализованный read-only application slice, не новая production-схема,
write API, durable store, crypto/DSSE, PEP или интеграция Argo CD. Согласованно
подделанный журнал и projection требуют внешних integrity/authenticity
контролей. C5 binding/hold release и полный FZ contract остаются TARGET.

Следующий шаг — reusable conformance отдельного read adapter с проверками
current claim/expired lease/consistent snapshot, затем согласованный lock/FK
map новой базы. Новые write-порты и SQL нельзя вывести из успешных unit-тестов.

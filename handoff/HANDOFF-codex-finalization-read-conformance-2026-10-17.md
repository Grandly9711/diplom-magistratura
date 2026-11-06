# Повторно используемый контракт чтения Witness-финализации

Дополнение после self-review: первоначальный набор ниже содержал пробел
FQR-02. Добавлены предыдущие Attempts; актуальны 10 групп, 17 controls и
[новый recheck/auditor](RECHECK-codex-finalization-self-2026-10-17.md).
Прежние evidence 9/16 сохранены побайтно как исторические результаты.

Codex, 17.10.2026, `implement-a-prime`. Git base `aa38bd8`.
Вход — предыдущий незакоммиченный application read-срез от 16.10.
Его Go-файлы сохранены побайтно; новый код находится в отдельном
[conformance/finalizationstore](../conformance/finalizationstore/README.md).
Этот срез ещё не закоммичен. Итогового ревью Claude по 003/002/К24 нет,
его WIP и SQL не менялись. Это авторская проверка, не независимая приёмка.

## Добавлено

`Run(t, Factory)` вызывает runtime port напрямую и через query service.
Seeds содержат точный ordered journal; factory получает исходные факты,
а не готовый Effect для возврата. Ожидаемая проекция выводится отдельно от
runtime read. Тестовые UUID и RG-02 hash задают метаданные; регистрации нет.

Восемь обязательных fixture hooks отделяют authenticated client от setup:
OpenReader, Inspect, ExpireClaim, ReplaceClaim, SetOperation, SetGate,
SetJournal, InjectReadError. Inspect сохраняет raw projection и journal
раздельно и видит весь fixture inventory и raw lease expiry. Unsupported
hook — setup error, никогда не SKIP. Реальная factory обязана использовать
настоящий адаптер/credentials, без mock-авторизации вокруг runtime read.

Проверены девять групп: reopen/outcome, current claim, closed work, полный
scope/parent/principal, read errors, cancellation, authoritative journal,
detached snapshots, concurrent reads. Полная матрица — в README пакета.
После reads/denials raw state не меняется. Смена worker оставляет исходные
actor/epoch и CAS completion record; новый current key не служит credentials
для старого клиента. Истечение lease допускает только чтение без renewal.

Ошибки raw adapter не маскируются успешной защитой application service:
отдельно проверяются error-zero, отказ неавторизованному клиенту, missing-ID
record filtering, detached journal и invalid history. Согласованно заменённый
валидный журнал может быть отвергнут или проигран полностью; старую проекцию
нельзя вернуть как наблюдение новой истории. Integrity журналов этим не доказана.

## Наблюдённые результаты

Go 1.27.1 linux/amd64, `go.mod` требует Go 1.26; внешних Go-зависимостей нет.
Тестовая factory реализована только в `_test.go`, под mutex. Это модель.

- **RED:** первый overlay удаляет principal check. `ExactAuthority` получает
  ошибочно успешный raw read и даёт ожидаемый named FAIL (exit 1).
- **GREEN:** исходная модель проходит `-race`: 9 групп, 50 PASS events с
  родительскими subtests, без SKIP. 12 параллельных read calls входят в один
  сценарий; это не 12 дополнительных независимых инвариантов.
- **Controls:** 16/16 overlay-вариантов обнаружены. Помимо principal/current
  epoch/scope/parent включены renewal, отказ expired/closed read, неверный
  missing-ID record, suppressed/leaking errors, journal bypass, alias history,
  переписывание actor/CAS и игнорирование cancellation. Build/setup errors,
  panic, timeout и data race не засчитываются как kill.
- Прежний application read-срез снова проверен его auditor: RED, 10 групп,
  16/16 controls; его Go/SQL inputs не изменились.
- **Общий gate:** build, vet, gofmt и `go test -race -json ./...` завершились
  с exit 0; 15 пакетов с тестами прошли, в application — 28 top-level PASS.
  Единственный test SKIP — прежний необязательный
  `TestGroovyRuntimePreservesShellCommand`; ещё четыре package skip означают
  отсутствие тестов при обычных build tags, включая live B08. Новый пакет
  проходит полностью. Общий race запускался вне sandbox ради локального
  HTTP listener legacy-тестов, без внешнего PostgreSQL/Kubernetes/TLC.

Mutation runner не редактирует исходники; overlay хранится временно,
исходный/изменённый SHA и точный diff — в evidence. RED control выполняется
до полного GREEN. Это fail-on-removal проверка нового набора, а не найденный
дефект существующего PostgreSQL-адаптера. Auditor сверил 41 исходный вход,
RED и каждый named FAIL/diff, общий JSON-прогон, контрольные суммы gate logs
и отсутствие игнорируемых evidence. Итог: `accepted=true` в `checks.json`.

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/finalizationstore
python3 -I -B handoff/FINALIZATION-READ-CONFORMANCE-codex-2026-10-17-evidence/run-mutants.py --output <новый каталог>
python3 -I -B handoff/FINALIZATION-READ-CONFORMANCE-codex-2026-10-17-evidence/audit.py
python3 -I -B handoff/FINALIZATION-QUERY-codex-2026-10-16-evidence/audit.py
```

Evidence: [run.json](FINALIZATION-READ-CONFORMANCE-codex-2026-10-17-evidence/mutants-run1/run.json),
[baseline](FINALIZATION-READ-CONFORMANCE-codex-2026-10-17-evidence/mutants-run1/baseline.log),
[общий Go](FINALIZATION-READ-CONFORMANCE-codex-2026-10-17-evidence/go-test.jsonl),
[итоговая сверка](FINALIZATION-READ-CONFORMANCE-codex-2026-10-17-evidence/checks.json).
Локальный `.gitignore` сохраняет логи. В evidence нет `.go` файлов, которые
могли бы попасть в `go ./...`. Evidence остаётся в рабочем дереве до коммита.

## Граница и следующий шаг

Это reusable read contract с тестовой factory. Production-схема, driver/adapter,
real authentication, trusted server clock, atomic SQL snapshot, crypto, C5 release
и процессы A′ не реализованы. Два возможных исхода неизвестного завершения
заданы seed-состояниями; finalization write port и COMMIT fault injection не
добавлены. По `NotRecorded` повтор не разрешается. Число application port calls
ничего не говорит о внутренних SQL/transport retries будущего адаптера.

Live Kubernetes, PostgreSQL и TLC в этом срезе не запускались. SQL-часть Claude
сохранена для его ревью. Следующая работа — общая карта authority/lock/FK и
согласованного primary read для новой базы, затем подключение реального адаптера
к тем же тестам. Успешная mutex-модель не даёт основания объявлять это готовым.

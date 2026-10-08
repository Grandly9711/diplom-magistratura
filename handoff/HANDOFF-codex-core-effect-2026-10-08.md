# Handoff: Effect aggregate — Codex, 08.10.2026

База: `4f0bf70` + сохранённое рабочее дерево. Владелец попросил продолжить
собственный срез, пока Claude занят. Codex владеет
`internal/aprime/effect/{doc.go,aggregate.go,aggregate_test.go}` и этим handoff.
Пакет использует ранее проверенный `internal/aprime/attempt`; второй FSM нет.
Admission/B08 WIP Claude, CLI, SQL, manifests и зависимости не изменены.
Первоначальный срез закоммичен в `f7f27f1`. Независимое ревью Claude
`REVIEW-claude-core-effect-2026-10-08.md` поступило 08.10: блокирующих ошибок
логики не найдено, подтверждены EA-01/EA-02 в тестах. Последующие исправления
и уточнения EA-03/EA-04 — в `REVIEW-RESPONSE-codex-core-effect-2026-10-08.md`;
повторное независимое ревью исправлений ещё требуется.

## Что реализовано

`New` закрепляет ссылки Operation/Effect/Plan. `BeginAttempt` создаёт очередную
Proposed Attempt с уникальным в пределах Effect ID и возрастающим номером.
`Advance` принимает событие для последней точной Attempt и получает состояние
из FSM 09. Caller не передаёт желаемое терминальное состояние.
Все операции возвращают новые value snapshots; ошибки, прежние предложения
и редактирование результатов `Identity`/`Attempts` не меняют историю.

Основания событий представлены `Basis`: kind, record reference и точная
связь Operation/Effect/Plan/Attempt. Guard, команда, receipt и терминальное
основание сохраняются раздельно. Основание неизвестного типа, пустая ссылка,
чужая связь или повторное использование пары kind/reference отклоняются.
События неопределённости не могут принести proof или новый резерв.

Same-Effect retry разрешён структурно только после `FailedNoEffect` с
правильно связанным основанием NO_EFFECT либо `Cancelled` до marker с
основанием отмены. Это соответствует FSM 09, описанию локальной отмены
в `ARCHITECTURE-REPORT.md` и `enforce_safe_retry` исторического SQL-снимка;
снимок не выдаётся за рабочую БД или принятую новую схему.
Application обязан отказать в новой Attempt, если Operation завершена,
отклонена, отменена или superseded: в том числе при истечении/отзыве
авторизации и удалении/prune CR по контракту §6.2 и §8. У CancellationRecord
здесь нет причины; caller различает восстановление живой Operation и её
окончательное прекращение. Одной локальной eligibility недостаточно.
Новая Attempt не наследует Guard, reservation, command, receipt или outcome:
ей нужны новые ссылки на Guard/reservation. Повторный proof с новым Binding,
но прежней парой kind/reference, отклоняется в пределах этого Effect.

`ReconciledAbsent`, успешный исход, отказ, NoOp, AttentionRequired и любые
незавершённые состояния повтор не разрешают. `NotFound` и receipt сами по себе
не доказывают NO_EFFECT и не позволяют начать новую Attempt. Пара kind/reference
задаёт локальное пространство ссылок: ту же строку с другим kind этот пакет
не отклоняет. Application обязан разрешить ссылку в корректную неизменную
запись и проверить её семантику; переименование receipt не доказывает NO_EFFECT.
Глобальная уникальность ID между видами будущего store этим срезом не выбрана.
Возможная отправка сохраняется в старой Attempt и после доказанного
NO_EFFECT; новая начинается с `not_committed`. Статус отправки одной Attempt
не убывает при утрате evidence и reconciliation.

У Effect и Attempt есть версии предложений; успешные переходы, в том числе
ObserveOrWait, увеличивают их. Ошибки не меняют версии, переполнение отклоняется.
Это токены для будущего expected-version/CAS, без реализации записи или lease.

## Проверки и границы

Первоначальная ревизия: Go 1.27.1, Linux/amd64, WSL2. Десять новых тестов проверяют все 13 состояний
по правилу нового Attempt, точные виды/связи оснований, сохранение истории,
повторное использование записей, неопределённость, версии и запрет позднего
события прошлой Attempt. Восемь ранее добавленных FSM-тестов также проходят.

| Проверка | Наблюдаемый результат |
|---|---|
| `go test -race -count=1 -v ./internal/aprime/...` | exit 0, baseline mutant runner |
| 14 Go-overlay mutants | каждый exit 1 с ожидаемой semantic-диагностикой; runner exit 0 |
| `go build -buildvcs=false ./...` | exit 0 |
| `go vet ./...` | exit 0 |
| `go test -buildvcs=false -race -count=1 ./...` | exit 0 вне sandbox |
| `gofmt -l internal/aprime` | exit 0, вывод пуст |
| `git diff --check` | exit 0 |

Для Go-проверок используется `GOCACHE=/tmp/diplom-resume-go-cache`.
Первый запуск с default cache получил read-only error, а полный sandbox-прогон
также не смог открыть loopback socket для httptest. Повтор вне sandbox разрешён
через механизм approval и завершился успешно. Оба результата сохранены.
Default Go suite не запускает tagged live-conformance; k3s, PostgreSQL и Argo CD
этим срезом не проверялись и не изменялись.

Evidence: [команды и exit codes](CORE-EFFECT-codex-2026-10-08-evidence/checks.json),
[полный race](CORE-EFFECT-codex-2026-10-08-evidence/full-race.txt),
[мутанты](CORE-EFFECT-codex-2026-10-08-evidence/mutants-final/mutants.json),
[пояснения и повтор прогона](CORE-EFFECT-codex-2026-10-08-evidence/README.md).
Хэши окончательных Go-файлов и диаграммы — в `final-sources.sha256`.

**Ссылка на запись не доказывает её существование, подпись, происхождение,
срок действия или протокольный NO_EFFECT.** «Новый Guard/reservation» здесь
означает локально неиспользованную ссылку, а не свежесть по ClockPort,
право principal или резерв реального бюджета. Новое имя не делает подложный
proof действительным. Application/verifier/store должны проверить содержание
каждой записи, точную цель и актуальное доверие независимо от этого пакета.
Advance не предоставляет dispatch capability и не создаёт ResourceBinding.

Два workers могут получить успешные предложения из одного исходного value.
Go `-race` и эти тесты не доказывают уникальность в БД, CAS, epoch fencing,
атомарность reservations/marker перед I/O или полномочия ролей.
Нет restore API, чтения БД и проверки подложных persisted rows.
Метаданные не заменяют аудит переходов, Witness, PEP или outcome attestation.

| Инвариант / этап | Статус этого среза |
|---|---|
| I14, отсутствие blind same-Effect retry | локальные metadata rules реализованы и tested; runtime proof открыт |
| I19, точный immutable Plan | ID закреплён и проверяется в Binding; содержание и digest Plan ещё не реализованы |
| I12, write-ahead reservation/marker | статус и ссылки моделируются; durable transaction + I/O ordering открыты |
| I18 | receipt не финализирует успех; fresh verifier и BoundTarget открыты |
| I23, I31 | виды оснований и состояния разделены; проверка proof/подписи и SQL finalization открыты |
| Э4 | Attempt FSM + Effect metadata aggregate готовы к peer review; ядро целиком не принято |
| H1 / TLA+, H2 | этим срезом не доказаны / не реализованы |

Следующий безопасный срез: immutable TargetSpec/Plan и application/store ports
с явным expected-version, разделением проверки основания и предложения перехода.
До SQL/crypto freeze по-прежнему нужны принятые договорённости B09/B13 и полный
ADR crypto-suites; этот код не выбирает алгоритмы, canonical bytes или новую DDL.

Для независимого ревью: проверить Cancelled до marker, различие NO_EFFECT/current
absence, все четыре поля Binding, повторное использование Guard/reservation/proof,
отсутствие у value snapshot полномочий отправки и пределы локального version token.

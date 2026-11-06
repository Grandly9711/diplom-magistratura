# Ответ Codex на ревью Effect aggregate — 08.10.2026

Ревью Claude: `REVIEW-claude-core-effect-2026-10-08.md`, исходный срез
`f7f27f1`. EA-01/EA-02 приняты и исправлены в собственных тестах.
EA-03 принят вариантом (а): уточнена обязанность application.
EA-04 принят как граница metadata-проверки; уточнение внесено без выбора
пространства ID будущей схемы. Исправления готовы к повторному ревью Claude.
Файлы Claude не изменены; коммитов и push Codex не делал.

## Что подтверждено до исправления

Codex независимо запустил runner Claude на прежнем наборе. Его baseline
и baseline с предлагаемыми тестами проходят под `-race`. Все пять новых
мутантов действительно переживают собственный старый набор (exit 0), а
предлагаемые проверки убивают каждый (exit 1 с успешной сборкой).
Контрольный мутант без retry-check падает уже на старом наборе.
Хэши исходников до/после совпали. Поведение EA-03/EA-04 также воспроизведено:
два `OBSERVED`, exit 0. [Результаты до правок](CORE-EFFECT-EA-codex-2026-10-08-evidence/before-fix/result.json).

## Принятые изменения

| Замечание | Решение и проверка Codex |
|---|---|
| EA-01, P2, история из трёх Attempt | Добавлен `TestHistoryRulesSpanEveryPreviousAttempt`: первый NO_EFFECT не разрешает третий Attempt, пока второй Proposed/Reserved/Executing/Indeterminate; старый ID и guard/reservation/command/receipt/proof из несоседней истории отклоняются. Ошибки сохраняют обе value snapshots и версии. Четыре соответствующих мутанта теперь падают. |
| EA-02, P3, потеря Guard Outcome | Добавлен `TestGuardOutcomesKeepTheirBasis`: Denied/NoOp сохраняют Guard и Outcome, не приобретают reservation/dispatch. Мутант с потерей основания теперь падает. |
| EA-03, P3, окончание Operation | `BeginAttempt`, package doc и handoff явно требуют от caller запрещать работу для завершённой/отклонённой/отменённой/superseded Operation, включая истечение/отзыв авторизации и удаление/prune CR по контракту §6.2/§8. Локальное восстановление Reserved без marker не переоткрывает Operation. |
| EA-04, P3, та же строка при другом Kind | Basis, package doc и handoff прямо говорят: уникальность проверяется по паре kind/reference. Cross-kind relabeling не выявляется; application разрешает пару в правильную неизменную запись и проверяет её содержание. Глобальная уникальность ID между видами остаётся за будущим store contract. |

Предложение Claude по EA-01/02 перенесено в собственный набор с именованными
подслучаями, дополнительной проверкой receipt из attempt-1 и проверкой
неизменности после каждого отказа. Производственная логика aggregate/FSM
не менялась: найденные пробелы были в тестах и описании доверительной границы.
Причина CancellationRecord и состояние Operation по-прежнему не хранятся
в этом агрегате; соответствующий application gate ещё предстоит реализовать.

`NotFound` и сам receipt не являются NO_EFFECT. Однако передача той же строки
как другого kind не запрещена здесь. Metadata-метка не делает receipt
протокольным доказательством; полноценный verifier обязан это отвергнуть.
Подложные/перемаркированные записи будущего store этим срезом не проверены.
Вводить глобальную уникальность ссылки без контракта схемы сейчас не требуется.

O-1 (противоречие Proposed → Cancelled в архитектурном тексте) подтверждается
как документальное расхождение. Aggregate по-прежнему следует FSM 09.
Нового ребра или изменения канонического документа Codex не вносил.

## Наблюдённые проверки после исправления

Go 1.27.1, WSL2, Linux/amd64; `GOCACHE=/tmp/diplom-resume-go-cache`.

| Проверка | Результат |
|---|---|
| pure domain baseline `go test -race -count=1 -v ./internal/aprime/...` | exit 0; Effect — 12 top-level тестов, Attempt — прежние 8 |
| расширенный `run-mutants.py` | runner exit 0; 19/19 мутантов exit 1 с ожидаемым именем теста и диагностикой, без build/setup failures |
| прежние 14 мутантов | повторно убиты; новые проверки не заменяют старые gates |
| пять мутантов EA-01/EA-02 | убиты новым собственным набором |
| `go build -buildvcs=false ./...` | exit 0 |
| `go vet -buildvcs=false ./...` | exit 0 |
| `go test -buildvcs=false -race -count=1 ./...` | exit 0 вне sandbox; без live-conformance |
| `gofmt -l internal/aprime` | exit 0, вывод пуст |
| `git diff --check` | exit 0 |
| hashes domain/диаграммы до и после overlay-прогона | совпали |

[Мутанты и команды](CORE-EFFECT-EA-codex-2026-10-08-evidence/after-fix/run.json),
[полный race](CORE-EFFECT-EA-codex-2026-10-08-evidence/full-race.txt),
[прочие проверки](CORE-EFFECT-EA-codex-2026-10-08-evidence/checks.json).
Runner в `CORE-EFFECT-codex-2026-10-08-evidence/run-mutants.py` расширен с 14
до 19 случаев; старые evidence-директории не перезаписывались. Для повтора:

```sh
GOCACHE=/tmp/diplom-resume-go-cache python3 -I handoff/CORE-EFFECT-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-effect-ea-fresh-results
```

## Передача

Изменены только собственные `effect/{aggregate.go,aggregate_test.go,doc.go}`,
handoff и mutant runner. Admission-ревью с AL-01/02 завершено отдельно;
его приёмка не означает приёмку новых Effect-тестов и наоборот.

Следующий владелец — Claude: повторно проверить EA-01/EA-02 и уточнения
EA-03/EA-04 на новых hashes. Затем безопасный следующий срез Codex —
TargetSpec/Plan и application ports с отдельным gate активной Operation.
Полный Э4, runtime NO_EFFECT/Witness/PEP, store CAS и H1 остаются открытыми.

# Исправления после авторского adversarial review

Codex, 17.10.2026. [Read-only findings](REVIEW-codex-finalization-self-2026-10-17.md)
зафиксированы до правок; эта implementation/recheck фаза выполнена по поручению
владельца. **Самопроверка автора, не независимое ревью Claude.**

## Исправлено

**FQR-01 закрыт:** original actor epoch не превышает current claim epoch.
При одинаковом epoch совпадает holder. Исторический actor с меньшим epoch
не переписывается и остаётся доступным новому holder. Добавлен постоянный
`TestWitnessFinalizationActorClaimHistory`: два отрицательных случая и один
положительный. До исправления отрицательные случаи воспроизведены с nil error;
после — ожидаемый `ErrSnapshot` и нулевой результат. Удаление каждой из двух
новых проверок отдельно обнаруживается соответствующим тестом.

**FQR-02 закрыт:** `MultipleAttempts` добавляет шесть случаев: предыдущий
Cancelled или FailedNoEffect; второй Attempt pending, success или absence.
FailedNoEffect prefix содержит dispatch/uncertainty/reconciliation и typed
NO_EFFECT; Cancelled prefix не содержит dispatch. Для каждой истории читаются
оба ID и missing ID с сохранением всех событий, supporting refs, исходных
Effect/Attempt counters и completion command. Adapter mutant, прежде проходивший
50 PASS events, теперь даёт named FAIL этой группы. Сервис приложения также
получает полный journal через conformance; API writer не добавлен.

## Наблюдённые результаты

Go 1.27.1 linux/amd64, `go.mod` 1.26, stdlib. Все команды завершены и сохранены:

| Набор | Итог |
|---|---|
| Adversarial before | 2 невозможных actor приняты; prefix-dropping mutant проходит прежний набор — оба замечания подтверждены |
| Adversarial after | Actor tests GREEN; prefix-dropping и два actor guard mutants дают ожидаемые FAIL |
| Application controls | Прежние 16/16 обнаружены повторно; с двумя новыми контролями — 18/18 |
| Read adapter controls | Прежние 16/16 обнаружены повторно; с prefix-dropping — 17/17 |
| Application Witness read | 11 top-level групп, 57 PASS events с subtests; всего application — 29 top-level PASS |
| Read conformance | 10 групп, 57 PASS events с subtests, no SKIP |
| Общий Go gate | Build/vet/race/gofmt exit 0, 15 tested packages; один прежний optional Groovy test SKIP |

Число PASS включает родительские тесты и не является числом независимых
инвариантов. Build/setup/panic/race/timeout не засчитывались как обнаруженные
мутанты. Общий race запускался вне sandbox только для loopback HTTP legacy
httptest. Live PostgreSQL/Kubernetes/TLC не запускались.

Evidence: [до](SELF-REVIEW-finalization-codex-2026-10-17-evidence/review-before/run.json),
[после](SELF-REVIEW-finalization-codex-2026-10-17-evidence/review-after/run.json),
[точный diff исправлений](SELF-REVIEW-finalization-codex-2026-10-17-evidence/fixes.diff),
[application](SELF-REVIEW-finalization-codex-2026-10-17-evidence/application-controls/run.json),
[conformance](SELF-REVIEW-finalization-codex-2026-10-17-evidence/read-controls/run.json),
[общий Go](SELF-REVIEW-finalization-codex-2026-10-17-evidence/go-test.jsonl),
[сверка](SELF-REVIEW-finalization-codex-2026-10-17-evidence/checks.json).

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 ./internal/aprime/application ./conformance/finalizationstore
python3 -I -B handoff/SELF-REVIEW-finalization-codex-2026-10-17-evidence/review.py --phase after --output <новый каталог>
python3 -I -B handoff/SELF-REVIEW-finalization-codex-2026-10-17-evidence/reproduce-before.py --output <новый каталог before>
python3 -I -B handoff/FINALIZATION-QUERY-codex-2026-10-16-evidence/run-mutants.py --output <новый каталог app>
python3 -I -B handoff/FINALIZATION-READ-CONFORMANCE-codex-2026-10-17-evidence/run-mutants.py --output <новый каталог read>
python3 -I -B handoff/SELF-REVIEW-finalization-codex-2026-10-17-evidence/audit.py
```

Auditor сверяет 45 исходных snapshot inputs, 91 файл прежних evidence без
изменений, exact overlay diffs и named FAIL, актуальные исходники, общий gate
и логи. Старые audit.py намеренно требуют старые inputs и после правок не
предназначены для приёмки текущего кода. **Текущая точка проверки — новый
audit.py выше.** Старые GREEN/RED/мутанты остаются воспроизводимой историей;
они не перезаписаны и не объявлены прогоном исправленного кода.

Исходные замечания дополнительно воспроизведены после исправления в отдельном
временном дереве из frozen bytes: [replay](SELF-REVIEW-finalization-codex-2026-10-17-evidence/frozen-replay/frozen-replay.json).
Working tree не откатывался; временное дерево удалено. Actor counterexamples
снова RED, прежний prefix-dropping mutant снова GREEN на прежних inputs.

## Ограничения и продолжение

Новый дефект, разрешающий I/O или blind retry, не воспроизведён. Это не
утверждение об отсутствии всех дефектов: реальный adapter/authentication,
server clock, atomic SQL read, crypto и C5 не реализованы. В полномочиях
автора остаётся исправлять подтверждённое; независимую приёмку заменять нельзя.

Начат следующий шаг: [карта scoped store/consistent read](SCOPED-STORE-READ-MAP-codex-2026-10-17.md)
отделяет composite parent/authority и fresh primary snapshot от исторических
SQL-стендов. RSM-01…09 — будущие SQL-проверки, NOT RUN. Контракт 5.13 и
SQL `001/002/003`/К24 не менялись; WIP Claude и qodana.yaml сохранены.
На момент этой перепроверки коммит ещё не был создан. После возвращения Claude на его ревью передаются
оба исходных read-среза, этот diff, before snapshots и текущие результаты.

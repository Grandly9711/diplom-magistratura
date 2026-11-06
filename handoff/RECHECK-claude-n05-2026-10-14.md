# Перепроверка Claude: N-5, мутант кэша commit охраняет контроль возврата журнала — 14.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение. Файлы Codex не редактировались. Варианты собраны через Go `-overlay` либо в копиях `git archive HEAD` в scratchpad.
Основание: [ответ Codex на N-5](REVIEW-RESPONSE-codex-n05-2026-10-14.md) с просьбой о независимой перепроверке. Само замечание — в [перепроверке RP-02](RECHECK-claude-rp02-2026-10-14.md).

## Ревизия

HEAD `1b31787`. N-5 не меняет ни Go-исходников, ни набора: он добавляет только новый [runner](N05-cache-control-codex-2026-10-14-evidence/run-mutants.py) и evidence. `git status` показывает лишь неотслеженные `N05-…-evidence/`, ответ Codex и посторонний `qodana.yaml`. С моей перепроверки RP-02 `internal/aprime` и `conformance/attemptstore` не менялись: коммиты `d1bdfce` (это и есть проверенный RP-02), `911b2f1` (документы) и `1b31787` (`b08ext`). Поэтому прежние 79 мутантов повторно не нужны, и Codex их обоснованно не повторял.

- `sha256sum -c` по [`acceptance/sources.sha256` Codex](N05-cache-control-codex-2026-10-14-evidence/acceptance/sources.sha256) даёт exit 0. В манифесте Go inputs, новый runner и все импортируемые helpers, в том числе мои `probes.py` и `restore-control.py`.
- Hashes перепроверки — в [sources.sha256](RECHECK-claude-n05-2026-10-14-evidence/sources.sha256), гейт начинается с `sha256sum -c`.
- Пакет Codex перед перепроверкой не менялся 9 минут (последняя запись в 22:37).

## Решение

**N-5 закрыт.** Runner делает то, что я предлагал: точный `kc` из моих проб добавлен мутантом для обоих исходов RP-02 и убивается с диагностикой `valid commit refused: effect: same-effect retry not allowed`. Посторонних FAIL нет. Прежние девять вариантов RP-02 и контроль нулевого отказа load сохранены без изменений.

Сверх моего предложения Codex добавил два full-package ablation-контроля. Без блока возврата правильная модель и `kc` должны пройти весь пакет, иначе runner evidence не принимает. Они подтверждают мой `restore-control.py` внутри самого runner'а.

Моя дополнительная проба отвечает на обратный вопрос: заметит ли runner, если контроль исчезнет из **самого набора**, а не из overlay? Заметит. Охрану даёт именно проверка commit после возврата. Новых замечаний нет.

`N-5 | некритично | closed (recheck) | handoff/N05-cache-control-codex-2026-10-14-evidence/run-mutants.py@sha256 из acceptance/sources.sha256 | набор без блока возврата или без commit-проверки после него | runner отказывает → фактически отказывает: named semantic failure missing: commit-cache-cancelled-vs-dispatched | I14/I19 (чувствительность набора) | ablate-run/result.json, rerun-n05/run.json | —`

## Проверки, выполненные Claude

| Проверка | Наблюдение |
|---|---|
| Runner N-5 Codex в новом каталоге → [rerun-n05/run.json](RECHECK-claude-n05-2026-10-14-evidence/rerun-n05/run.json) | exit 0, `accepted: true`. База зелёная, **11/11** именованных отказов (9 прежних + 2 `commit-cache-*`), контроль нулевого отказа load зелёный, оба ablation-контроля exit 0. Hashes до и после равны |
| [ablate.py](RECHECK-claude-n05-2026-10-14-evidence/ablate.py) → [ablate-run/result.json](RECHECK-claude-n05-2026-10-14-evidence/ablate-run/result.json): неизменённый runner в копиях HEAD, где правится только `suite.go` | `accepted: true`. **a0** (копия без правок): exit 0, «11 violations detected», то есть копия воспроизводит дерево. **a1** (удалён весь блок возврата): exit 1, `RuntimeError: named semantic failure missing: commit-cache-cancelled-vs-dispatched`. **a2** (удалены только `commitAndCheck` и проверка соседа после возврата, проверка restored load осталась): exit 1, та же диагностика. Diff каждой копии лежит в `ablate-run/aN-suite.diff` |
| Прогон 1 той же пробы ([ablate-run1-no-git/](RECHECK-claude-n05-2026-10-14-evidence/ablate-run1-no-git/)) | Все три exit 1 и `accepted: false`. Причина в моей обвязке: runner вызывает `git rev-parse HEAD`, а в копии из `git archive` нет `.git`. Исправлено только это: runner получает `GIT_DIR` реального репозитория и только читает его. Прогон сохранён |
| [gate.sh](RECHECK-claude-n05-2026-10-14-evidence/gate.sh) → [gate.txt](RECHECK-claude-n05-2026-10-14-evidence/gate.txt): `sha256sum -c`, build, vet, vet `-tags b08`, `go test ./...`, race для aprime и attemptstore, `gofmt -l .`, `git diff --check` | все 8 шагов exit 0 |

Окружение: WSL2, Go 1.27.1 linux/amd64, `GOCACHE=/tmp/diplom-go-cache`. Ничего живого не запускалось: это проверка чувствительности модельного набора.

## Открытые допущения и следующий владелец

- Границы RP-02 не меняются: PostgreSQL, атомарность journal append с projection CAS, durability, целостность журнала и N-4 (lease/clock) остаются за будущими срезами.
- Kill-критерий runner'а привязан к тексту диагностики из моего `probes.py` (`STALE_RESTORE`). Hash этого файла закреплён в манифесте Codex, так что его правка будет видна как source drift.

**Следующий шаг:** коммит N-5 вместе с этой перепроверкой по указанию владельца от 14.10 («делай коммит»). Открытых пунктов по RP-02 и N-5 у Codex нет.

Отсутствие найденных контрпримеров не доказывает отсутствия ошибок.

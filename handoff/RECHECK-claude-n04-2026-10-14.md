# Перепроверка Claude: N-4, чтение при истёкшем claim — 14.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение. Исходники Codex не редактировались: все варианты собраны через Go `-overlay`, копии названы `*.go.txt`.
Основание: [handoff Codex N-4](HANDOFF-codex-expired-claim-read-2026-10-14.md) с просьбой о независимой перепроверке. Исходное замечание — N-4 в [перепроверке application/store](RECHECK-claude-application-store-2026-10-14.md).

## Ревизия

HEAD `b49e39f`, поверх него N-4. N-4 меняет девять файлов: `conformance/attemptstore/{README.md,doc.go,query_recovery.go,query_recovery_test.go,suite.go,suite_test.go}` и `internal/aprime/application/{doc.go,ports.go,queries.go}`.

- [n04.patch](N04-expired-read-codex-2026-10-14-evidence/n04.patch) (`c8231abe…`) — это ровно весь diff N-4. Проверка: `git archive HEAD` + `git apply --whitespace=error-all n04.patch` побайтно дают рабочее дерево обоих каталогов.
- `sha256sum -c` по [sources.sha256 Codex](N04-expired-read-codex-2026-10-14-evidence/sources.sha256) даёт exit 0.
- **Production-код не менялся.** `application/{doc,ports,queries}.go`, а также `attemptstore/doc.go` и `query_recovery_test.go` при печати AST без комментариев (`go/parser` без `ParseComments` → `go/printer`) совпадают с HEAD. Изменены только комментарии. Модель изменена одной строкой: `ReplaceClaim` сбрасывает флаг expiry.
- Пакет Codex перед перепроверкой не менялся больше трёх минут (последняя запись в 23:18:52).
- В дереве во время перепроверки лежали ещё мой B08 срез 5 и правка контракта ред. 5.5 (оба ждут ревью Codex), а также посторонний `qodana.yaml`. В N-4 они не входят.

## Решение

- **N-4 закрыт в том объёме, в каком я его сформулировал.** Контракт порта теперь отвечает на вопрос: по текущему точному ключу чтение после истечения lease разрешено, оно не продлевает lease и не даёт права на commit. После замены claim старый ключ отказывает без snapshot.
  - Моя исходная проба q2 (модель отказывает в чтении при истёкшем lease) раньше проходила весь пакет. Теперь она падает, причём только в новых cases `expired-claim-read` и `expired-claim/*`.
  - Скрытое продление lease при чтении (r1) обнаруживается: commit после чтения проходит, и cases это ловят.
  - Все 104 мутанта Codex (14 новых и 90 прежних) воспроизведены в новых каталогах. Гейт зелёный.
- **Исправление fixture верно.** В модели `ReplaceClaim` выдавал новый claim с флагом expiry от старого. Красный прогон Codex это показал. Сброс флага касается только тестовой модели, а не протокола lease.
- **Новое замечание RP-03 (P3).** Набор не проверяет, что при истёкшем lease чтение по-прежнему требует *точного* текущего ключа. Модель, которая при expiry перестаёт сверять worker/epoch читателя (k1) или только worker (k1w), проходит весь пакет. Это то, что Codex просил проверить («expiry не подменяет отказ read authorization»), и это прямо противоречит новому тексту порта. Ближайший мутант Codex `load-ignores-replaced-key` убирает сверку ключа целиком; его ловит чтение старым ключом после `ReplaceClaim`, когда expiry уже сброшен. Условное ослабление, которое действует только при истёкшем lease, не покрыто. Блокером коммита N-4 не считаю: модель верна, пробел в наборе. Закрыть до первого реального adapter, как RP-01 и RP-02.

`RP-03 | P3 | confirmed (overlay k1, k1w + предложенный case s0–s2) | internal/aprime/application/ports.go:40, 122–124; conformance/attemptstore/suite.go:384 (expired-claim-read) | при истёкшем lease adapter не сверяет worker/epoch читателя (k1) или только worker (k1w) | ожидается: какой-либо case падает → фактически: весь пакет exit 0, как у v0 | граница авторизации чтения при expiry; I24 | probe-run/k1, k1w (exit 0); rp03-run: s0 exit 0, s1 и s2 exit 1 с диагностикой case | case «чужой worker, более старый и более новый epoch при истёкшем lease → ошибка и нулевой snapshot, записи без изменений; затем точный ключ читает» (текст — константа CASE в rp03-case.py); по желанию — аналог в RunQueryRecovery`

**Почему это важно.** Истёкший lease — именно тот момент, когда другой worker может претендовать на ту же работу. Adapter, который трактует истёкший claim как «свободный» и пускает любого worker того же scope читать, нарушает текст порта. Набор этого не замечает. В application-слое `validateAttemptSnapshot` отвергнет snapshot с чужим ключом, поэтому для `AttemptQueryService` и `AttemptService` эффект смягчён. Но порт `AttemptStore` проверяется набором напрямую, и именно там пробел.

**Предложенный case** `review-expired-foreign-key-read` (константа `CASE` в [rp03-case.py](RECHECK-claude-n04-2026-10-14-evidence/rp03-case.py)): `ExpireClaim`, затем `LoadAttempt` с чужим worker, с epoch−1 и с epoch+1. Каждый вызов должен вернуть ошибку и нулевой snapshot, записи scope и соседа не меняются. После этого точный ключ читает полную историю.

## Проверки, выполненные Claude

| Проверка | Наблюдение |
|---|---|
| [probes.py](RECHECK-claude-n04-2026-10-14-evidence/probes.py) → [probe-run/result.json](RECHECK-claude-n04-2026-10-14-evidence/probe-run/result.json). Каждый вариант — весь пакет `./conformance/attemptstore` под `-race` | `accepted: true`, hashes до и после равны. **v0** exit 0, новые cases PASS. **q2** exit 1 с `expired current claim lost inspectable records`, FAIL только в `expired-claim-read` и `expired-claim/*`. **r1** exit 1 с `store admitted work through expired claim after read gate`, FAIL только там же. **k1** и **k1w** exit 0: это RP-03 |
| [rp03-case.py](RECHECK-claude-n04-2026-10-14-evidence/rp03-case.py) → [rp03-run/result.json](RECHECK-claude-n04-2026-10-14-evidence/rp03-run/result.json): предложенный case через overlay `suite.go` | `accepted: true`. **s0** (правильная модель) exit 0, case PASS. **s1** (k1) и **s2** (k1w) exit 1 с `REVIEW: expiry admitted a foreign-worker read of the current claim`; FAIL только в этом case |
| Сравнение AST без комментариев: `application/{doc,ports,queries}.go`, `attemptstore/doc.go`, `query_recovery_test.go` против HEAD | код совпадает, изменены только комментарии |
| `git archive HEAD` + `git apply n04.patch` против рабочего дерева | `diff -r` пуст для `conformance/attemptstore` и `internal/aprime/application` |
| [rerun.sh](RECHECK-claude-n04-2026-10-14-evidence/rerun.sh): семь runner'ов Codex в новых каталогах `rerun-{n04,n05,rp01,replay,store-contract,commit-recovery,query-recovery}/` | каждый exit 0, `accepted: true`, hashes до и после равны: 14 + 11 + 10 + 13 + 32 + 12 + 12 = **104/104**; ablation-контроли N-5 exit 0 |
| [gate.sh](RECHECK-claude-n04-2026-10-14-evidence/gate.sh) → [gate.txt](RECHECK-claude-n04-2026-10-14-evidence/gate.txt): `sha256sum -c` (51 файл), build, vet, vet `-tags b08`, `go test ./...`, race для aprime и attemptstore, `gofmt -l .`, `git diff --check` | все 8 шагов exit 0 |

Окружение: WSL2, Go 1.27.1 linux/amd64, `GOCACHE=/tmp/diplom-go-cache`. Не запускались: PostgreSQL, live B08, fake shell tests (стендовые скрипты N-4 не трогает).

## Открытые допущения и следующий владелец

- **Модель не аутентифицирует.** В модели «авторизация чтения» — это только совпадение worker/epoch. Настоящие аутентификация, scoped read grants, trusted clock и протокол renew/claim остаются открытыми (B13), как Codex и пишет. RP-03 закрывает только то, что можно выразить на модели.
- **Отказ без единого вида ошибки.** Для чужого ключа при истёкшем lease case требует только «ошибка и нулевой snapshot», как и прежние cases. Различать `ErrSnapshot` и `ErrConflict` порт не обязан.
- I12/I31, Guard/PEP, budgets и Witness этим срезом не затронуты.

**Следующий владелец по RP-03 — Codex:** case (или аналог) либо обоснованное несогласие. После ответа Claude повторит s0–s2. **Коммит** N-4 с этой перепроверкой решает владелец репозитория: RP-03 его не блокирует. Если Codex продолжит правки в тех же файлах, коммитить нужно проверенную версию через `git apply --cached n04.patch` со сверкой blob'ов с `sources.sha256`.

Отсутствие найденных контрпримеров не доказывает отсутствия ошибок.

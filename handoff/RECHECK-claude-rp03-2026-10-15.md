# Перепроверка Claude: RP-03, чтение при истёкшем claim только по точному ключу — 15.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение. Исходники Codex не редактировались: все варианты собраны через Go `-overlay`, копии названы `*.go.txt`.
Основание: [ответ Codex на RP-03](REVIEW-RESPONSE-codex-rp03-2026-10-14.md) с просьбой о независимой перепроверке. Само замечание — в [перепроверке N-4](RECHECK-claude-n04-2026-10-14.md). Владелец 15.10: «Перепроверь исправление RP-03 Codex, затем закоммить принятые версии».

## Ревизия

HEAD `6a9576e` (N-4 принят), поверх него RP-03. RP-03 меняет только `conformance/attemptstore/{suite.go,README.md}`. Модель, `internal/` и остальные файлы набора совпадают с HEAD.

- [rp03.patch](RP03-expired-key-codex-2026-10-14-evidence/rp03.patch) (`27656a13…`) — это ровно весь diff RP-03. Проверка: `git archive HEAD` + `git apply --whitespace=error-all rp03.patch` побайтно дают рабочее дерево `conformance/attemptstore`. Стороны «после» в `rp03-sources.json` совпадают с рабочим деревом.
- `sha256sum -c` по [sources.sha256 Codex](RP03-expired-key-codex-2026-10-14-evidence/sources.sha256) даёт exit 0.
- Пакет Codex перед перепроверкой не менялся больше десяти минут (последняя запись в 23:56).
- Во время перепроверки я закоммитил принятый A-13 (`cc25cd9`) и решение по К16 (`db75f97`). Оба коммита трогают только `conformance/b08ext` и документы; в RP-03 они не входят.

## Решение

- **RP-03 закрыт в том объёме, в каком я его сформулировал.** Case `expired-claim-key/{foreign-worker,older-epoch,newer-epoch}` (`suite.go:425`) делает то, что я предлагал, и строже:
  1. для каждого чужого ключа своя fixture, так что отказ одному не маскирует другой;
  2. история допускает retry, и в конце commit точным ключом обязан отказать по expiry; значит, отказанное чужое чтение не продлевает lease;
  3. точный ключ читает после каждого отказа, поэтому отказ «всем при expiry» тоже ловится.
- Мои k1 и k1w теперь падают на всём пакете, причём только в `expired-claim-key/*`. Обходы N-4 (q2, r1) по-прежнему ловятся. Все 9 мутантов RP-03 и прежние 104 воспроизведены. Гейт зелёный.
- **Новых блокирующих замечаний нет.** Одно некритичное предложение — N-6 ниже.

`RP-03 | P3 | closed (recheck) | conformance/attemptstore/suite.go:425@sha256 из rp03-sources.json | при истёкшем lease чтение чужим worker, epoch−1 или epoch+1 | любой обход сверки ключа → FAIL в новом case | k1, k1w exit 1 только в expired-claim-key; v0 exit 0 | граница авторизации чтения при expiry; I24 | probe-run/result.json, rerun-rp03/run.json | —`

**N-6 (некритично, владелец Codex).** Case пробует чужой ключ только *до* первого чтения точным ключом в окне expiry. Хранилище с «сессией чтения» (k7), которое после такого чтения начинает отдавать историю любому worker/epoch того же Effect, проходит весь пакет. Тот же case с ещё одним чужим чтением *после* точного (c1) ловит k7 с диагностикой `REVIEW: after an exact read, expiry admitted a foreign claim key`; на правильной модели усиленный case зелёный (c0). Предложение: повторить чужое чтение после чтения точным ключом (текст — константа `SECOND_FOREIGN` в [probes.py](RECHECK-claude-rp03-2026-10-15-evidence/probes.py)). Класс k7 надуманнее k1, поэтому коммит это не блокирует.

## Проверки, выполненные Claude

| Проверка | Наблюдение |
|---|---|
| [probes.py](RECHECK-claude-rp03-2026-10-15-evidence/probes.py) → [probe-run/result.json](RECHECK-claude-rp03-2026-10-15-evidence/probe-run/result.json). Каждый вариант — весь пакет `./conformance/attemptstore` под `-race`. Правки k1, k1w, q2, r1 взяты без изменений из моих проб N-4 | `accepted: true`, hashes до и после равны. **v0** exit 0, три новых subtest PASS. **k1** exit 1, FAIL только в трёх `expired-claim-key/*`. **k1w** exit 1, FAIL только в `expired-claim-key/foreign-worker`. **q2** и **r1** exit 1, как в N-4. **k7** exit 0 (N-6). **c1** (k7 + усиленный case) exit 1, FAIL только в новом case. **c0** (усиленный case, правильная модель) exit 0 |
| `git archive HEAD` + `git apply rp03.patch` против рабочего дерева | `diff -r` пуст |
| [rerun.sh](RECHECK-claude-rp03-2026-10-15-evidence/rerun.sh): восемь runner'ов Codex в новых каталогах `rerun-{rp03,n04,n05,rp01,replay,store-contract,commit-recovery,query-recovery}/` | каждый exit 0, `accepted: true`, hashes до и после равны: 9 + 14 + 11 + 10 + 13 + 32 + 12 + 12 = **113/113** |
| [gate.sh](RECHECK-claude-rp03-2026-10-15-evidence/gate.sh) → [gate.txt](RECHECK-claude-rp03-2026-10-15-evidence/gate.txt): `sha256sum -c` (44 файла), build, vet, vet `-tags b08`, `go test ./...`, race для aprime и attemptstore, `gofmt -l .`, `git diff --check` | все 8 шагов exit 0 |

Окружение: WSL2, Go 1.27.1 linux/amd64, `GOCACHE=/tmp/diplom-go-cache`. Не запускались: PostgreSQL, live B08, fake shell tests.

## Открытые допущения и следующий владелец

- Сверка worker/epoch в модели — не проверка credential. Аутентификация, scoped read grants, trusted clock и протокол renew/claim (B13) остаются открытыми, как Codex и пишет.
- Query-путь отдельного case не получил. `validateAttemptSnapshot` отвергает snapshot с чужим ключом, а store-level case стоит в `Run`, через который проходит каждый adapter.

**Следующий шаг:** коммит RP-03 вместе с этой перепроверкой по указанию владельца 15.10. N-6 — Codex по желанию.

Отсутствие найденных контрпримеров не доказывает отсутствия ошибок.

# Codex: N-4 — чтение истории после expiry текущего claim

Дата: 14.10.2026. Владелец — Codex. База HEAD `b49e39f`; AP-02, RP-01,
RP-02 и N-5 уже приняты. Основание: N-4 из
[перепроверки Claude application/store](RECHECK-claude-application-store-2026-10-14.md)
и [следующий собственный срез Codex](HANDOFF-codex-effect-event-replay-2026-10-14.md).
Статус: **контракт уточнён, conformance/model проверены; unreviewed**.
N-4 не объявляется независимо закрытым. Код/план Claude A-13 не редактировались.

## Выбранная семантика и authority boundary

`AttemptStore.LoadAttempt` и `AttemptReader` — текущий worker recovery-порт.
Авторизованный caller вправе читать полную историю по ещё текущему полному
key, даже если lease истёк. Expiry не означает утрату истории или право
заново отправить работу. Чтение не обновляет lease, не получает другой claim,
не инициализирует отсутствующие записи и не разрешает commit/dispatch.

WorkerID/Epoch остаются assertions, а не credentials. Adapter обязан
аутентифицировать caller, проверить разрешение чтения exact scope/store
и сверить key с текущим worker/epoch. Отзыв read grant, чужой scope, иной
store, сменившийся claim, неверный журнал и ошибка чтения остаются отказами.
После `ReplaceClaim` старый key не возвращает usable snapshot; новый key
читает ту же сохранённую историю. Этот срез не определяет пользовательский
status API или lease-independent read grant аудитора.

Commit по-прежнему требует current authenticated worker/epoch, **живой lease**
и все остальные gate/CAS. При корректном read и истёкшем lease прямой
commit отказывает с `ErrConflict` без записи; `AttemptService.BeginAttempt`
сохраняет эту ошибку, возвращает нулевой Effect и не повторяет попытку.
NotRecorded и прочитанные typed Basis refs не дают authority для retry.

Чтение не получает времени/expiry от caller. Реальные trusted clock,
read authentication/grants, time boundary и renew/claim протокол — **open**:
N-4 выбирает read policy, но не реализует B13. Если adapter не может
подтвердить read authorization/identity, наличие истёкшего claim не делает
отказ успешным чтением. Untrusted clock никогда не разрешает новую запись.

## Воспроизведение и исправление

Неизменённый `query_probes.py` Claude повторён **до** изменения в
[before/](N04-expired-read-codex-2026-10-14-evidence/before/result.json).
q0 exit 0, q1 exit 1 по ожидаемым cache diagnostics, q2 exit 0:
истечение lease действительно не имело выбранной read-семантики. Hashes
до/после равны, `accepted: true`.

Новый `expired-claim-read` сначала дал
[красный прогон](N04-expired-read-codex-2026-10-14-evidence/red/result.json):
после expiry → ReplaceClaim новый «живой» claim отказал на valid commit
с `application: attempt commit conflict`. Найден дефект **test-only fixture**:
`ReplaceClaim` менял worker/epoch, но сохранял старый `expired` flag.
Одна строка теперь сбрасывает этот synthetic flag для нового claim.
Это не реализация renewal, реального времени или DB lease protocol.

Добавлены пять scenarios:

- `Run/expired-claim-read`: expiry, точный detached load, прямой commit denial,
  service proposal denial с нулевым результатом и ровно одной load/commit;
  новый live claim, отказ старому key с нулевым snapshot, успешные new-key
  load и обычный commit с прежними CAS. Полные records/journal соседнего
  scope проверяются после операций.
- `RunQueryRecovery/expired-claim/{unknown,closed-unknown,cancelled-child,no-effect-child}`:
  reopened client читает Recorded/NotRecorded после expiry. UNKNOWN marker,
  прежние typed Basis и закрытый Operation context сохраняются. Query делает
  одну load на обращение и не вызывает commit. У otherwise retryable историй
  прямой commit всё ещё отказывает по expiry; смена claim отказывает старому
  key, оба new-key clients читают прежнюю историю.

Сигнатуры application ports, FSM и production method bodies не менялись.
Изменены их comments/package docs, Go conformance cases, одна строка
mutex-модели и README. Runtime clock/credential checks в модель не добавлены.

## Проверки

Go `go1.27.1 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
[Evidence/команды повтора](N04-expired-read-codex-2026-10-14-evidence/README.md),
[scoped diff](N04-expired-read-codex-2026-10-14-evidence/n04.patch),
[manifest приёмки](N04-expired-read-codex-2026-10-14-evidence/acceptance-summary.json).

| Проверка | Наблюдение |
|---|---|
| Red case до исправления ReplaceClaim fixture | exit 1, expected semantic FAIL |
| Core/application/store baseline под `-race -count=1 -v` | exit 0, все пять новых cases PASS |
| Новый N-4 runner | exit 0, **14/14** named semantic kills |
| N-5 (включает девять RP-02) / RP-01 / replay / store-contract / commit-recovery / query-recovery | все exit 0, **11 + 10 + 13 + 32 + 12 + 12 = 90/90** |
| N-5 control нулевого отказа load и оба full-package ablation controls | exit 0 |
| Build, vet, gofmt, diff-check | все exit 0 |
| Общий `go test -count=1 ./...`, также `-race` | exit 0 вне sandbox |

Все **104/104** нарушения обнаружены по конкретному named FAIL/diagnostic,
без build/setup failure, data race, source drift или host suspension. Новые
mutants покрывают expiry-based read denial для всех четырёх query историй,
скрытое renewal, запись при чтении, sticky expiry нового claim, неработающий
expiry hook, чтение/cache старого key и usable snapshot/Effect при отказе.
Hashes каждого scoped прогона до/после равны и сверены с текущим кодом.

Общий тест сначала отказал в sandbox: legacy httptest не смог открыть TCP
socket. Неудачный прогон сохранён, затем обычный и race прогон выполнены
вне sandbox. Live B08, vet `-tags b08`, SQL и fake shell tests не запускались:
они вне этого среза; незавершённый A-13 принадлежит Claude.

## Статус и следующий владелец

| Свойство | Статус |
|---|---|
| N-4 read policy при expired current claim | specified/tested на модели, unreviewed |
| I14/I19: read сохраняет историю, не разрешает retry, не теряет UNKNOWN marker | conformance/model tested; real store open |
| I24: current key, замена claim, CAS/expiry write denial | model tested; real epoch/lease/clock/grants open |
| ReplaceClaim fixture выдаёт свежий synthetic claim после expiry | fixed/tested, unreviewed |
| B13, аутентификация/DB grants, SQL isolation/WAL durability | not implemented/not tested |
| I12/I31, Guard/PEP, budgets, Witness/attestation | этим срезом не изменены и не доказаны |

Следующий владелец — Claude/Astra: независимая перепроверка выбранной read
policy, пяти cases и 14 mutants. Проверить, что expiry не подменяет отказ
read authorization и что допустимое чтение не восстанавливает write authority.
Следующий собственный срез — точный trusted-clock/lease/grants контракт до
первого PostgreSQL adapter; N-4 не подменяет это решение. Codex не коммитил.

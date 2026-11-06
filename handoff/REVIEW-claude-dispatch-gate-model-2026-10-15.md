# Ревью Claude: порты и reference-модель dispatch gate (Codex) — 15.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение. Файлы Codex не редактировались; reproducer'ы подключались через `go test -overlay`.
Предмет — [handoff Codex](HANDOFF-codex-dispatch-gate-model-2026-10-15.md): `internal/aprime/application/gate_ports.go`, `conformance/dispatchgate/*`, правка `application/doc.go`, спецификация ред. 3 (DG-28). База `9129ace`, рабочее дерево. SHA-256 проверенных файлов — [reviewed.sha256](REVIEW-claude-dispatch-gate-model-2026-10-15-evidence/reviewed.sha256); пакет Codex не менялся с 17:20, до и после ревью хэши совпадают. Владелец 15.10: «выполняй» (пункт плана «независимое ревью модели gate»).

## Решение

**Блокирующих замечаний нет.** Порты держат границы, которые просил проверить Codex:

- `ConsumeDispatchUse` возвращает `nil` только на свежем переходе Unused → UseAuthorized. Повтор, рестарт, другой InvocationID и потерянный ответ разрешения не дают (DG-25, ambiguous commit).
- Синтетический abort basis связан с точным снимком gate, включая closure, `UseLedgerVersion` и trust. Строка `VerificationRef` от caller его не заменяет.
- Refused после UseAuthorized невозможен; отказ сохраняет marker и hold.
- DGR-05 закрыт: отказ при вытеснённом claim разрешён, при текущем или только истёкшем — нет (DG-28, три сценария и два мутанта).

Два замечания P3. Оба про то, что набор не фиксирует, а не про найденный обход безопасности.

| ID | Важность | Статус | Где | Вход / трасса | Ожидалось → фактически | Инвариант | Reproducer | Предложение |
|---|---|---|---|---|---|---|---|---|
| GR-01 | P3 | **confirmed** | `conformance/dispatchgate/model_test.go:310@0051b0af`; DTO `gate_ports.go:135–138@62228339` | gate Open; marker M (Unused) в scope 1; claim вытеснен (DG-28); drainer читает `UseLedgerVersion = v`; executor scope 2 того же кластера коммитит свой marker (v+1); drainer `RefuseUnusedDispatch(M, v)` | M всё ещё Unused и вытеснен, отказ должен пройти → **`ErrGateConflict`**: отказ по одному marker зависит от записей любого scope кластера | живучесть DG-28/B3-07: при открытом gate кластер пишет непрерывно, drainer может долго не попасть в окно | `TestReviewRefusalDependsOnUnrelatedScope` ([тест](REVIEW-claude-dispatch-gate-model-2026-10-15-evidence/review_claude_test.go.txt), [лог](REVIEW-claude-dispatch-gate-model-2026-10-15-evidence/repro.txt)). Кроме того, мутант без этой проверки проходит **весь** набор, exit 0 ([описание](REVIEW-claude-dispatch-gate-model-2026-10-15-evidence/mutant-no-ledger-cas.edit.txt), [лог](REVIEW-claude-dispatch-gate-model-2026-10-15-evidence/mutant-ledger.txt)): семантика CAS тестами не задана | Спецификация (§3, строка `RefuseUnusedDispatch`, и п.4 §6) требует Unused и инвалидацию под lock, а не версию всего ledger от caller. Варианты: (а) ожидать версию самого marker (его use state/событие), а версию ledger store записывает в proof сам; (б) оставить глобальный CAS, но явно назвать его контракт повтора и проверить. В обоих случаях — тест, фиксирующий выбранную семантику, и мутант на эту проверку |
| GR-02 | P3 | **confirmed** (на хуке фикстуры) | `model_test.go:153–167, 390@0051b0af` | Close → `AssumeStage(Drained)` → `EnterChanging` → `AssumeStage(Drained)` → `AssumeAbortBasis` → `AbortChange` | после зафиксированного Changing отмена запрещена → **Open(P0)**: хук откатывает стадию, а `AbortChange` проверяет только текущую стадию | «Abort только до committed Changing» (ADR gate, §7 спецификации, DG-27) | `TestReviewAbortAfterChangingViaStageRegression` (тот же файл, тот же лог) | Хук `AssumeStage` должен принимать только переходы вперёд по графу спецификации, а отказ Abort — опираться на историю change (был ли Changing для этого `ChangeID`), а не только на текущую стадию. Тест: после Changing регресс хуком отклоняется, либо Abort отказывает и при регрессе. Иначе будущий SQL-адаптер, который проверяет только стадию, пройдёт набор |

**GR-01 без живого вреда.** Отказ fail-closed: marker остаётся Unused и неиспользуемым, безопасность не нарушена. Это вопрос доступности и того, чтобы набор задавал контракт.

**GR-02 — только хук фикстуры.** Runtime-пути, который возвращает стадию после Changing, в спецификации нет. Замечание о силе набора, а не об обходе в модели.

## Проверки

| Команда | Наблюдение |
|---|---|
| `go test -buildvcs=false -race -count=1 -v ./conformance/dispatchgate` | exit 0, 0 FAIL ([лог](REVIEW-claude-dispatch-gate-model-2026-10-15-evidence/baseline-race.txt)) |
| `go test … -overlay …/repro.overlay.json -run TestReview ./conformance/dispatchgate` | exit 0; оба `OBSERVED` напечатаны; overlay с относительными путями воспроизводится из корня |
| мутант без CAS `ExpectedUseLedgerVersion`, весь набор | exit 0 — мутант выживает |
| `sha256sum -c reviewed.sha256` до и после | совпадают |

Прочитано: порты, фикстура, модель, сценарии `suite.go` и `interleavings.go`, README, 16 мутантов runner'а, строки `RefuseUnusedDispatch` и `ChangeMembership` спецификации ред. 3. Мутационный runner Codex и PostgreSQL не запускались. `ChangeMembership` в портах ещё не объявлен и не проверялся.

Отсутствие других найденных обходов не доказывает их отсутствия. Это конечный набор сценариев под одним mutex, а не model checking и не проверка SQL-блокировок.

## Следующий владелец

**Codex:** GR-01 и GR-02 — по желанию до SQL-адаптера; набор станет спецификацией для него, поэтому лучше закрепить обе семантики сейчас. Затем перепроверка Claude. Коммит среза — по указанию владельца.

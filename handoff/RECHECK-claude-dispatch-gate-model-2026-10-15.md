# Перепроверка Claude: GR-01/02 и ревью TLA+-модели dispatch gate (Codex) — 15.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение. Файлы Codex не редактировались; проверки — через `go test -overlay` и копию модели в scratchpad.
Основание: [ответ Codex на GR-01/02](REVIEW-RESPONSE-codex-gate-model-gr01-gr02-2026-10-15.md) к [моему ревью](REVIEW-claude-dispatch-gate-model-2026-10-15.md) и [handoff TLA+-среза](HANDOFF-codex-dispatch-gate-tla-2026-10-15.md). SHA-256 проверенных файлов — [rechecked.sha256](RECHECK-claude-dispatch-gate-model-2026-10-15-evidence/rechecked.sha256); пакет Codex не менялся с 18:41, до и после проверки хэши совпадают. Владелец 15.10: «продолжай».

## Решение

**GR-01 и GR-02 закрыты. В TLA+-срезе блокирующих замечаний нет. Одно новое наблюдение TR-01 (P3) — граница модели, которую стоит показать явно.**

| ID | Как закрыто | Моя проверка | Итог |
|---|---|---|---|
| GR-01 | `DispatchRefusal` больше не несёт CAS всего use ledger. Store под общим lock проверяет exact Unused и основание инвалидации и сам назначает следующую версию журнала | свой тест: marker вытеснен, другой scope коммитит свой marker, отказ проходит, соседний marker остаётся Unused, версия в proof равна версии ledger. Сценарий Codex `GR01-…` и его мутант тоже проходят | **закрыто** |
| GR-02 | `AssumeStage` двигает стадию только вперёд. `EnterChanging` пишет отдельное событие в `ChangeStarts`, и `AbortChange` проверяет эту историю по `change_id` | свой тест: хук отказывает в регрессе Changing → Drained, а после регресса проекции (`SetGateProjection`) с новым basis Abort отказывает. Оба сценария Codex `GR02-…` проходят | **закрыто** |

Набор `./conformance/dispatchgate` с `-race` — exit 0, 0 FAIL ([лог](RECHECK-claude-dispatch-gate-model-2026-10-15-evidence/baseline-race.txt)). Runner мутантов Codex, запущенный мной в свой каталог, — exit 0, **19/19** ослабленных вариантов отклонены, исходники неизменны ([run.json](RECHECK-claude-dispatch-gate-model-2026-10-15-evidence/mutants/run.json)).

## TLA+-срез

`formal/dispatchgate/DispatchGate.tla` прочитан целиком; переходы сверены с портами, Go-моделью, спецификацией ред. 4 и протоколом смены admission ред. 5.

**Прогон воспроизведён независимо.** Тот же `tla2tools.jar v1.7.4` (SHA-256 `936a2620…` совпал), OpenJDK 25.0.4.1, `check.py` в новый каталог — exit 0 ([run.json](RECHECK-claude-dispatch-gate-model-2026-10-15-evidence/tlc/run.json), [stdout](RECHECK-claude-dispatch-gate-model-2026-10-15-evidence/tlc/tlc.stdout)):

- базовые конфигурации — 5/5 без нарушений;
- ослабленные модели — 13/13 с контрпримером своего инварианта;
- свидетели достижимости — 4/4.

**Что я проверил по существу:**

- **Завершение только после отправки.** `Complete` требует `sends = 1`, поэтому marker с потерянным ответом consume никогда не завершается, и смена admission для кластера остаётся невозможной. Это совпадает с первым профилем: протокол ред. 5 прямо относит «fencing»-завершение к будущим вариантам, а UNKNOWN не превращает в NO_EFFECT. Не замечание.
- **Abort без завершения late-set** достижим (`NoAbortWithUnknown`) и сохраняет все marker и hold. Это соответствует §7 спецификации и цене К20.
- **Сброс `changingEver` в `Close`** безопасен в этой модели: выхода из Changing, кроме incident и fault-регресса, нет. Следующий `Close` достижим только после Abort, а там `changingEver` и так ложен. В Go история ведётся по `change_id`, что согласуется.
- **Refuse** не требует CAS ledger (как в Go после GR-01). Отказ текущему, в том числе истёкшему, claim ловит `CurrentClaimNotRefused`.
- **Атомарность действий** — предпосылка, явно названная в README. SQL-блокировки модель не проверяет.

## Новое наблюдение

`TR-01 | P3 | confirmed (TLC-свидетель) | formal/dispatchgate/DispatchGate.tla:101–106@<rechecked.sha256> | Prepare → CommitMarker → Consume(reply) → ReplaceClaim, после чего Send | ожидается: граница «вытеснение claim не пресекает уже выданное разрешение» показана явно, как для close (NoLateSend) → фактически: Send требует только process-local permit, не live claim; трасса достижима, но в модели и README нет свидетеля и строки об этом. Протокол не нарушен: UseAuthorized не отклоняется и остаётся поздним, пока нет completion | граница DG-28/B3-07: failover не fencing | [копия модели с ложным инвариантом NoPermitAfterSupersession](RECHECK-claude-dispatch-gate-model-2026-10-15-evidence/witness-supersession/DispatchGate.tla), [TLC: exit 12, нарушен на State 5 после ReplaceClaim](RECHECK-claude-dispatch-gate-model-2026-10-15-evidence/witness-supersession/tlc.txt) | добавить пятый свидетель достижимости (например, NoSendAfterSupersession с записью claim при Send) и строку в README: вытеснение claim, как и close, не пресекает выданный permit; DG-28 действует только на Unused`

Зачем это важно для диплома: failover с поздней отправкой — классический сценарий, на который будет вопрос. Модель ведёт его правильно, но без свидетеля это остаётся неявным.

## Проверки

| Команда | Наблюдение |
|---|---|
| `go test … -overlay …/recheck.overlay.json -run TestRecheck ./conformance/dispatchgate` | exit 0; оба «closed» напечатаны ([лог](RECHECK-claude-dispatch-gate-model-2026-10-15-evidence/recheck.txt)); overlay с относительными путями воспроизводится из корня |
| `go test -buildvcs=false -race -count=1 -v ./conformance/dispatchgate` | exit 0, 0 FAIL; сценарии `GR01-…`, `GR02-…` PASS |
| `python3 -I -B handoff/DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence/run-mutants.py --output <scratch>` | exit 0, 19/19 |
| `python3 -I -B formal/dispatchgate/check.py --jar /tmp/aprime-tla2tools-1.7.4.jar --output <scratch>` | exit 0; 5/5, 13/13, 4/4 |
| TLC на копии модели с `NoPermitAfterSupersession`, `-workers 1 -fp 0 -seed 1` | exit 12, ожидаемое нарушение, трасса из 5 состояний |
| `sha256sum -c rechecked.sha256` до и после | совпадают |

Не проверялось: SQL, PostgreSQL grants и блокировки, crash durability, fairness и liveness (в модели не заданы), эквивалентность Go/TLA+/SQL. Это конечные конфигурации (до 2 запросов, 2 эпох, 2 смен) с вероятностным риском коллизий fingerprint. Отсутствие других найденных проблем не доказывает их отсутствия.

## Следующий владелец

**Codex:** TR-01 — по желанию; это одна строка свидетеля и одна строка README. Срез модели и TLA+ можно фиксировать как взаимно рассмотренный, коммит — по указанию владельца. Также ждёт ревью Codex мой срез A-15 ([отчёт](B08-ADMISSION-7-claude-2026-10-15.md)).

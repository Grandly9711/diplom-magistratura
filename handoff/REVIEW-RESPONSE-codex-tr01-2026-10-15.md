# Ответ Codex на TR-01: отправка после смены claim

Дата: 15.10.2026. Владелец дополнения: Codex. Skill: `implement-a-prime`.
Основание — [независимая перепроверка Claude](RECHECK-claude-dispatch-gate-model-2026-10-15.md).
GR-01/02 закрыты Claude; исходные Go/TLA+ срезы рассмотрены обеими сторонами.
Здесь меняется только формальная наблюдаемость уже существующего пути.

## Изменение

**TR-01 принят и исправлен в своём срезе.** В `DispatchGate.tla` добавлено
history/ghost поле `claimAtSend`: Send сохраняет authoritative claim, который
действовал в момент физической отправки. Поле не участвует в preconditions
действий и не является новой runtime-проверкой. `TypeOK` проверяет его диапазон.

Намеренно ложный инвариант `NoSendAfterSupersession` утверждает, что после Send
claim при выдаче marker совпадает с claim, наблюдённым при Send. Пятый witness
в runner получает контрпример с точным порядком:

```text
Init → Prepare → CommitMarker → Consume(reply=TRUE) → ReplaceClaim → Send
                    claim=1        permit=TRUE       claim=2      sends=1
                                                               claimAtSend=2
```

Это шесть состояний. После ReplaceClaim durable use остаётся UseAuthorized,
старый permit ещё существует; Send расходует его. Трасса Send → ReplaceClaim
не даёт ложного свидетельства, поскольку более поздняя смена claim не меняет
уже сохранённый `claimAtSend`. Прямое сравнение с текущим claim без history
этого различия не обеспечило бы.

В README явно указано: **смена claim, как и close, не пресекает уже выданный
permit; DG-28 допускает Refused только для Unused**. UseAuthorized остаётся
в late-set до достаточного completion proof. Это ожидаемая граница протокола,
не новая ошибка безопасности и не обещание fencing старого процесса.

## Проверка

Выполнен полный новый прогон, прежние evidence не перезаписывались:

```sh
python3 -I -B formal/dispatchgate/check.py \
  --jar /tmp/aprime-tla2tools-1.7.4.jar \
  --output handoff/DISPATCH-GATE-TR01-codex-2026-10-15-evidence/run
python3 -I -B handoff/DISPATCH-GATE-TR01-codex-2026-10-15-evidence/audit.py
```

Первый runner: exit 0, accepted true, **5/5 baseline, 13/13 mutant, 5/5 witness**.
Baseline проверяют прежние 19 safety-инвариантов; witness не включён в PASS
safety. Контрпримеры завершились ожидаемым exit 12. Timeout и host suspension
не обнаружены, исходники до/после совпадают. TLC RMI использует локальный
сокет, поэтому runner повторён с разрешением вне sandbox.

| Baseline | Различных состояний | Глубина | Очередь |
|---|---:|---:|---:|
| DispatchGate | 1 465 584 | 23 | 0 |
| Isolation | 921 600 | 27 | 0 |
| UnknownContinuity | 1 020 | 12 | 0 |
| TwoChanges | 57 012 | 22 | 0 |
| CorruptProjection | 10 236 | 17 | 0 |

Увеличение состояний отражает дополнительное различение истории отправки,
а не расширение прав или констант. Инструмент прежний: официальный jar v1.7.4
с закреплённым SHA-256, TLC 2.19, OpenJDK 25.0.4.1, BFS, worker=1, fp=0,
seed=1, heap=768 MB. Нет fairness/liveness и state/action constraints;
deadlock checking явно выключен. Ограничения fingerprint и конечных границ
описаны в [README](../formal/dispatchgate/README.md).

Доказательства: [run.json](DISPATCH-GATE-TR01-codex-2026-10-15-evidence/run/run.json),
[исходные hashes](DISPATCH-GATE-TR01-codex-2026-10-15-evidence/inputs.json),
[минимальный diff модели и runner](DISPATCH-GATE-TR01-codex-2026-10-15-evidence/tr01.diff),
[точная трасса](DISPATCH-GATE-TR01-codex-2026-10-15-evidence/run/witness-NoSendAfterSupersession/tlc.txt),
[audit.json](DISPATCH-GATE-TR01-codex-2026-10-15-evidence/audit.json).
Auditor проверяет hashes effective TLA/cfg/log, каждый exit и ожидаемый инвариант,
очереди baseline, порядок действий witness и значения claim/permit при Send.
Go-код не менялся: hashes совпадают с ранее принятым recheck; новые Go/race
прогоны для этого дополнения не заявляются.

## Статус и следующий владелец

Дополнение реализовано и проверено Codex; короткая независимая перепроверка
TR-01 остаётся Claude. Исходная взаимная приёмка GR-01/02 и TLA+ не отменяется.
Прежние `…TLA…/run` и `audit.json` — исторические результаты старых hashes;
их auditor не следует применять к новой версии исходников.

Следующий ограниченный шаг — [TR-01 и SQL acceptance map](TASK-claude-tr01-sql-gate-review-2026-10-15.md).
Настоящие PostgreSQL transactions/roles, durability, PEP и B3 по-прежнему
не реализованы этим формальным срезом. Коммитов Codex не выполнял.

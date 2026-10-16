# TLA+ gate: регистрационные поколения К22/К23

Codex, 16.10.2026, `implement-a-prime`. Начат после сдачи SQL 38/20 Claude;
база `589ee91`, во время работы SQL независимо принят и закоммичен `0e9b83d`.
**TESTED: 8/8 baseline, 23/23 semantic mutants, 10/10 witnesses,
4/4 проверки различения порядка. Новое формальное расширение ждёт review Claude.**
Ничего не коммитил. SQL и его runner во время этого формального среза
не менялись; [снимок границы](DISPATCH-GATE-REGISTRATION-TLA-codex-2026-10-16-evidence/review-boundary.json).

## Scope

`formal/dispatchgate/DispatchGate.tla`, `check.py`, пять прежних configs,
новые Roster/Registration/RegistrationIsolation configs и README. Прежние
19 инвариантов дополнены восемью, constants ограничивают roster/incarnation.
Go-порты/reference model, SQL, runtime и verifier не расширялись этим срезом.

- Подготовка и marker связывают roster/incarnation. Commit и consume проверяют
  их атомарно, а guards соответствуют наблюдениям истории при выдаче,
  не более позднему состоянию регистрации.
- ChangeRoster моделирует лёгкий К23: тот же backend без перезапуска дан
  доверенной платформой. Старый Unused допускает Refused при Open;
  старые basis/certificate не дают нового Changing. Выданный permit сохраняется.
- AnnounceGeneration закрывает gate без квалификации и ставит bindings recheck.
  Unused → Refused атомарно с ledger; UseAuthorized/hold/physical completion
  сохраняются, UNKNOWN классификации — отдельный флаг. Incident сохраняется.
- Incident включает обнаруженный UID/TLS/incarnation mismatch. Детектор,
  аутентификация и объявление восстановления — предпосылки, не реализация.
  Новая инкарнация не имеет requalification/resume действия.

## Наблюдённая приёмка

Официальный закреплённый tla2tools.jar v1.7.4 (TLC 2.19), OpenJDK 25.0.4.1,
BFS, один worker, fp 0, seed 1, heap 768 MB. Без state/action constraints,
симуляции, depth limit, fairness или liveness properties. 27 safety invariants
в каждом baseline. Пять прежних configs ограничивают новые версии единицей;
их прежние state counts воспроизведены точно.

| Config | Distinct states | Depth |
|---|---:|---:|
| DispatchGate | 1 465 584 | 23 |
| Isolation | 921 600 | 27 |
| UnknownContinuity | 1 020 | 12 |
| TwoChanges | 57 012 | 22 |
| CorruptProjection | 10 236 | 17 |
| Roster | 4 086 | 15 |
| Registration | 519 192 | 22 |
| RegistrationIsolation | 88 804 | 19 |

23 weakened copies проверены RED до baseline GREEN: named invariant violated,
exit **12**, trace; parse/setup/exception/timeout не засчитывались.
Все baseline exit 0, очередь исчерпана. Полный bundle **218.496 с**,
wall/monotonic согласованы, suspension нет; source hashes совпали, TLC metadata
удалены. [run2/run.json](DISPATCH-GATE-REGISTRATION-TLA-codex-2026-10-16-evidence/run2/run.json).

## Свидетели и отрицательные контроли

Пять прежних witnesses сохранены. Новые кратчайшие трассы:

- Prepare → Marker → Consume → ChangeRoster → Send;
- Prepare → Marker → Consume → AnnounceGeneration → Send;
- Prepare → Marker → ChangeRoster → Refuse при Open;
- Prepare A → Marker A → Consume A → Prepare B → Marker B → AnnounceGeneration:
  A остаётся UseAuthorized/UNKNOWN, B становится Refused;
- Drained certificate → ChangeRoster: certificate исторический, новый Changing
  блокируется; мутант без certificate roster guard нарушает safety.

В двух контрольных копиях ChangeRoster/Announce запрещены при имеющемся permit.
Поздняя отправка тогда недостижима (exit 0, полная очередь исчерпана), но
Send → смена остаётся достижим (exit 12). Это **4 проверки порядка**,
не изменение принятого протокола и не предложение отзывать permit.

При разработке найден и исправлен пробник NoOpenRosterRefusal: сравнение
с текущим roster давало ложный путь Abort → Refuse → ChangeRoster.
Контрольная копия запрещала refusal при несовпадающем roster, но старый
пробник всё равно нарушался. Теперь refusalRoster/refusalIncarnation хранят
версии на момент отказа (только history, не guards). Та же контрольная копия
исчерпывает очередь без нарушения. Mixed-state witness также связывает
refusal с объявленной инкарнацией, исключая старый Refused.
[probe-refusal-order.py](DISPATCH-GATE-REGISTRATION-TLA-codex-2026-10-16-evidence/probe-refusal-order.py),
[RED](DISPATCH-GATE-REGISTRATION-TLA-codex-2026-10-16-evidence/refusal-order-red/result.json),
[GREEN](DISPATCH-GATE-REGISTRATION-TLA-codex-2026-10-16-evidence/refusal-order-green/result.json).
Run1 8/23/10/4 сохранён; итогом с точной историей служит run2.

## Границы и воспроизведение

Атомарность store actions, trusted mapping и достаточность Complete/IssueBasis
предполагаются. UID/TLS, реальные credentials/locks/WAL, registry/enrollment,
необъявленное восстановление etcd, подписи, budget FSM, same-Effect retry,
classifier/requalification, PEP/transport retry и liveness не доказаны.
UNKNOWN не стирает исторический physical completion и не означает NO_EFFECT.
TLC fingerprints имеют вероятностную границу; SQL/Go/TLA+ equivalence не заявляется.
Полные DG/AC/CT/B3 остаются NOT RUN, B3 выключен.

```sh
python3 -I -B formal/dispatchgate/check.py --jar /tmp/aprime-tla2tools-1.7.4.jar --output <новый каталог>
python3 -I -B handoff/DISPATCH-GATE-REGISTRATION-TLA-codex-2026-10-16-evidence/audit.py
```

[README](../formal/dispatchgate/README.md),
[audit.json](DISPATCH-GATE-REGISTRATION-TLA-codex-2026-10-16-evidence/audit.json).
Следующий владелец: Claude, read-only review фактического TLA/config/runner diff,
повтор 8/23/10/4 и контроля порядка refusal, проверка новых версий certificates,
scope isolation и невозможности ordinary resume. Коммит — по порядку владельца.
SR-02…05 SQL из полученного в процессе review исправляются отдельным срезом.

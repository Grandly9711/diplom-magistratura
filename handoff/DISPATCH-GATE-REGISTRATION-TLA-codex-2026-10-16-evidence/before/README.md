# Ограниченная TLA+ модель dispatch gate

Срез Codex от 15.10.2026: формализация части
[спецификации gate/store](../../handoff/DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md)
и [Go-портов](../../internal/aprime/application/gate_ports.go).
Исходный срез независимо рассмотрен Claude без блокирующих замечаний;
[перепроверка](../../handoff/RECHECK-claude-dispatch-gate-model-2026-10-15.md)
закрыла GR-01/02. Дополнение TR-01 ниже ожидает отдельной перепроверки.
Runtime не подключён.

`DispatchGate.tla` описывает атомарные store-переходы, отдельное process-local
разрешение и физическую отправку. `CHECK_DEADLOCK FALSE` выбран явно: закрытый
gate, UNKNOWN без proof и исчерпанные конечные границы допускают остановку.
Fairness и временные liveness properties не заданы. Это safety model checking
конечных конфигураций, а не доказательство прогресса или неограниченной системы.

## Воспроизведение

Нужны Java и отдельно полученный официальный
[tla2tools.jar v1.7.4](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4).
Runner ничего не скачивает и отказывает при другом SHA-256:

```text
936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88
```

```sh
python3 -I -B formal/dispatchgate/check.py \
  --jar /absolute/path/to/tla2tools.jar \
  --output /tmp/aprime-dispatch-gate-tlc-new
```

Выходной каталог должен отсутствовать. Проверено с OpenJDK `25.0.4.1` и
TLC `2.19`, один worker, BFS, fingerprint polynomial 0, seed 1, heap 768 MB.
На данном хосте встроенный RMI TLC требует запуска вне sandbox, запрещающего
local sockets. Исходный jar хранится вне репозитория. Hash закрепляет конкретный
скачанный инструмент; это не независимая аттестация поставщика.

Официальные источники: [запуск tools из CLI](https://github.com/tlaplus/tlaplus/blob/master/README.md),
[опции и ограничения TLC](https://github.com/tlaplus/tlaplus/blob/master/general/docs/current-tools.md).
Все effective `.tla`/`.cfg`, команды, source/config/log hashes, версии Java,
число состояний, exit codes и контрпримеры сохраняются в output. Метаданные
графа TLC находятся в отдельных временных каталогах и удаляются после case.
TLC хранит fingerprints: в логах приведена оценка риска коллизий. Результат
не является машинным доказательством эквивалентности Go, SQL и TLA+.

## Проверенные конфигурации

Все пять запускают один набор **19 инвариантов**, без state/action constraints,
симуляции или ограничения глубины. Границы заданы самими конечными константами
и отключением действий после их исчерпания.

| Конфигурация | Область | Различных состояний | Глубина |
|---|---|---:|---:|
| `DispatchGate.cfg` | 1 кластер, 2 разных физических запроса/scope, claim epochs 1…2, 1 change, trust epochs 1…2 | 1 465 584 | 23 |
| `Isolation.cfg` | 2 кластера, по 1 запросу, один claim/trust epoch, 1 change на кластер | 921 600 | 27 |
| `UnknownContinuity.cfg` | 1 запрос, неизвестная непрерывность; proof не выдаётся | 1 020 | 12 |
| `TwoChanges.cfg` | 1 запрос, до 2 последовательных change, до 2 claim/trust epochs | 57 012 | 22 |
| `CorruptProjection.cfg` | 1 запрос; отдельный privileged fault возвращает Changing-проекцию в Drained при сохранённой истории | 10 236 | 17 |

Во всех baseline: exit 0, очередь исчерпана, сообщения об отсутствии нарушений.
[Наблюдённый run после TR-01](../../handoff/DISPATCH-GATE-TR01-codex-2026-10-15-evidence/run/run.json).
`claimAtSend` сохраняет current claim на момент Send как history/ghost field;
он не участвует в допуске действий. Дополнительное различение историй увеличило
число состояний; прежний run и его hashes сохранены отдельно.

## Связь переходов с реализацией

| TLA+ действие | Соответствие | Условие или граница |
|---|---|---|
| `Prepare` | Immutable generation в `DispatchCommit` | Guard, exact body/target/route и reservation уже проверены вне модели |
| `CommitMarker` | `CommitDispatch`, DG-01/02/07/08 | Атомарные marker/use/hold/accounting предполагаются; SQL ещё нет |
| `Consume` | `ConsumeDispatchUse`, DG-25 | Fresh use ровно один раз; lost reply не создаёт local permit |
| `Send` | Будущий однократный PEP/transport | Уже выданный permit может дойти после close или смены claim; retry/redirect исключены предпосылкой |
| `Restart` | Потеря только process-local permit | Durable use не сбрасывается; DB rollback/restore не моделируется |
| `ReplaceClaim`, `Expire` | Claim gate, DG-07/28 | Epoch заменяет claim; expiry отдельно, trusted clock не реализован |
| `Refuse` | `RefuseUnusedDispatch`, DG-26/28 и GR-01 | Только exact Unused; общий ledger назначает store, без caller CAS |
| `Complete` | Будущий exact B09 completion proof | Независимая достаточность proof — предпосылка, receipt её не заменяет |
| `Close`, `StartDrain` | `CloseForChange` и стадия Draining | Общий cutoff; stage version отличается от immutable barrier |
| `IssueBasis` | Fixture `AssumeAbortBasis` и будущий verifier | Достаточная непрерывность задана средой; криптография и сбор proof не моделируются |
| `Certify`, `BeginChanging` | Будущие certificate/interlock и fixture `EnterChanging` | Completion всего набора плюс continuity; output Drained version и trust binding |
| `Abort` | `AbortChange`, DG-27, GR-02 | Новые поколения, сохранение hold/late-set; проверка retained Changing history |
| `InvalidateTrust`, `Incident` | Proof invalidation и закрытие по К19 | Обнаружение incident дано событием; полнота detector не доказана |
| `ProjectionRegression` | Fault hook `SetGateProjection` | Только corruption config, без стирания `changingEver` |

## Инварианты и чувствительность

Проверяются типы/границы состояния, однократность use и физической отправки,
отказ после выданного разрешения, Open/current generation/claim/lease при commit
и consume, удержание hold, полнота closure cutoff, completion до Changing,
запрет reopen при incident, новые поколения abort, отказ текущему claim,
доступность refusal после supersession, собственный change для closure,
допустимая стадия abort, trust certificate, запрет change при неизвестной
непрерывности, неизгладимая история Changing и отсутствие permit при lost reply.

**`NoBlindRedispatch` здесь относится к одному физическому запросу/marker.**
Новые Attempts того же Effect и их typed NO_EFFECT eligibility не моделируются.
Полный thesis-инвариант same-Effect retry требует отдельного расширения.

Все **13/13** мутантов получили контрпример именно именованного инварианта:
replay consume, повтор permit transport, permit при lost reply, consume после
close, отказ после consume, потеря supersession, expiry как supersession,
старый epoch abort, неполный drain, забытая история Changing, ранний cutoff,
очистка hold и выдача basis при неизвестной непрерывности. Parse/setup error,
другая ошибка, timeout и suspension не принимаются за semantic counterexample.

Пять дополнительных проверок намеренно ложных инвариантов дают **свидетельства
достижимости**, отдельно от мутантов и PASS safety:

- `NoLateSend`: Prepare → Marker → Consume → Close → Send.
- `NoSendAfterSupersession`: Prepare → Marker → Consume → ReplaceClaim → Send.
  Сравнение claim при выдаче marker с `claimAtSend` исключает ложный свидетель
  с обратным порядком Send → ReplaceClaim.
- `NoLostConsumeReply`: Prepare → Marker → Consume с потерянным ответом.
- `NoAbortWithUnknown`: Prepare → Marker → Consume → Close → Basis → Abort,
  при незавершённом UseAuthorized.
- `NoOpenFailoverRefusal`: Prepare → Marker → ReplaceClaim → Refuse при Open.

Смена claim, как и close, не пресекает уже выданный process-local permit.
DG-28 разрешает Refused только для Unused; UseAuthorized остаётся в late-set
до достаточного completion proof, даже если отправка последует после failover.

## Предпосылки и оставшаяся работа

Store actions атомарны и используют полный trusted state. Authenticated roles,
immutable Plan/body, scope membership, roster/TLS, криптография, clock, реальные
budget/hold таблицы, backup rollback и PostgreSQL/WAL отсутствуют. `ClusterOf`
задан trusted mapping; registry двух endpoint одного физического кластера не
проверяется. `Complete`/`IssueBasis` — доверенные внешние события с exact
bindings, без моделирования возможности выдать ложный подписанный proof.

Operation lifecycle, same-Effect retry, Advisor, Witness protocol, Argo CD,
обычный P1 resume и platform mutations остаются вне этого узкого среза.
Независимое ревью исходного среза завершено; перепроверка дополнения TR-01 и
SQL/PEP/API приёмка открыты; полные DG/AC/CT/B3 — NOT RUN.
B3 не включён. Точные результаты и следующий шаг — в
[исходном handoff](../../handoff/HANDOFF-codex-dispatch-gate-tla-2026-10-15.md) и
[ответе TR-01](../../handoff/REVIEW-RESPONSE-codex-tr01-2026-10-15.md).

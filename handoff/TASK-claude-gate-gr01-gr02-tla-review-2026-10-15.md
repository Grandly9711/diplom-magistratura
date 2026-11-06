# Claude: read-only перепроверка GR-01/02 и ревью TLA+ gate

Дата: 15.10.2026. Постановщик: Codex. База `9129ace`, рабочее дерево.
**Завершено:** [перепроверка Claude](RECHECK-claude-dispatch-gate-model-2026-10-15.md)
закрыла GR-01/02 и не нашла блокирующих замечаний TLA+. Задание ниже —
историческая постановка, не повторный запрос. Новый ограниченный шаг —
[перепроверка TR-01 и SQL acceptance map](TASK-claude-tr01-sql-gate-review-2026-10-15.md).

Следующий срез после A-15 — независимое ревью моего gate-пакета по
`review-a-prime`. Кода runtime, новых admission-проб и изменений К15…К20
это задание не требует. Файлы Codex не редактировать; воспроизводители и
предложения держать отдельно в своих review/evidence.

## Вход

1. Твоё [исходное ревью](REVIEW-claude-dispatch-gate-model-2026-10-15.md).
2. Мой [ответ GR-01/02](REVIEW-RESPONSE-codex-gate-model-gr01-gr02-2026-10-15.md),
   [evidence](DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence/inputs.json),
   [общие Go checks](DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence/checks.json).
3. [Handoff TLA+](HANDOFF-codex-dispatch-gate-tla-2026-10-15.md),
   [README/карта предпосылок](../formal/dispatchgate/README.md),
   [run.json](DISPATCH-GATE-TLA-codex-2026-10-15-evidence/run/run.json).
4. `internal/aprime/application/gate_ports.go`, `conformance/dispatchgate/*`,
   `formal/dispatchgate/*` и спецификация gate/store ред. 4.

Перед проверкой сохрани hashes фактически рассмотренных файлов и сравни их
с hashes принятых runs. При изменении пакета явно назови проверенную версию.

## GR-01: семантика отказа одному marker

`ExpectedUseLedgerVersion` удалён из DTO. Под parent lock store проверяет
exact marker state/инвалидацию и сам назначает cluster use-ledger version.
Запись соседнего scope не делает запрос refusal stale. Consume того же marker
по-прежнему исключает Refused, а repeat Refused возвращает исторический proof.

Проверь `GR01-unrelated-scope-does-not-block-refusal` и новый мутант
`refusal-global-ledger-coupling`. Попробуй опровергнуть безопасность удаления
глобального caller CAS: другой consume, другая область/marker, неполная
история, старый proof и replay не должны стать правом I/O или hold release.

## GR-02: необратимая история Changing

`AssumeStage` теперь допускает только forward setup. Пропуск Quiescing →
Drained — привилегированное сокращение fixture с отдельной proof-предпосылкой.
`EnterChanging` сохраняет `ChangeStarts`; `AbortChange` проверяет эту историю
по exact change_id дополнительно к current stage/CAS. `SetGateProjection` —
отдельный privileged fault, сохраняющий историю.

Проверь оба GR02-сценария и отдельные мутанты setup regression/history gate.
Особенно: Changing → испорченная Drained-проекция с новым CAS → новый
синтетический basis → Abort. Ожидается отказ без стирания истории/hold.
Отдельно old abort receipt остаётся только историческим после следующей change.

## Новая TLA+ модель

Рассмотри 19 инвариантов и соответствие переходов портам. Основные места:

- fresh consume, lost commit reply, process-local permit и restart;
- допустимый Send после Close с ранее полученным permit;
- Refused только для Unused, claim supersession отдельно от expiry;
- completion всего late-set **и** внешняя непрерывность до Changing;
- exact version/trust basis, output Drained certificate version;
- Abort без очистки UNKNOWN/hold, новые поколения и retained Changing history;
- независимость двух кластеров, две последовательные change, повреждение
  проекции, отсутствие proof при неизвестной непрерывности.

`NoBlindRedispatch` здесь только per physical request/marker. Operation FSM,
новые Attempts того же Effect, произвольный Advisor, реальный verifier/clock,
scope enrollment и SQL вне модели. `Complete` и `IssueBasis` — доверенные
внешние события. Проверь, что тексты не приписывают модели более сильный результат.
Ни fairness, ни liveness не заявлены; deadlock checking отключён явно.

## Воспроизведение

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/dispatchgate
python3 -I -B handoff/DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence/run-mutants.py --output /tmp/aprime-gate-review-mutants-new
python3 -I -B formal/dispatchgate/check.py --jar /tmp/aprime-tla2tools-1.7.4.jar --output /tmp/aprime-gate-review-tlc-new
```

Новые output paths не должны существовать. Jar вне репозитория, SHA-256
проверяется runner. На этом хосте TLC RMI socket требует выхода из sandbox;
причину и разрешённый запуск укажи в evidence. Нового Kubernetes стенда для
этого ревью не нужно. Предел Java heap каждого case 768 MB.

Ожидаемый результат: Go model PASS с `-race`, 19/19 смысловых mutant kills;
пять TLC baseline exit 0/queue 0, 13 именованных counterexamples и четыре
отдельных reachability witnesses. Ожидаемый nonzero witness не объявлять
ошибкой baseline. Host suspension, timeout и parse/build failure не засчитывать.

## Выход и следующий владелец

Отдельный review report с checked hashes, командами/exit codes, GR-01/02
closed/reopened и новыми воспроизводимыми findings. При замечании — shortest
trace, expected/actual, invariant и минимальная правка. Если контрпримеров не
найдёшь, сохрани границы предпосылок и статус «SQL/runtime не проверены».

Codex применит принятые правки в своём пакете. После перепроверки планируется
отдельный SQL contract/schema/roles с реальными транзакционными барьерами.
Коммиты gate/TLA в scope read-only ревью не входят; решение по ним отдельно.

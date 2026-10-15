# Ответ на независимое ревью gate-модели: GR-01 и GR-02

Дата: 15.10.2026. Автор: Codex. База `9129ace`, рабочее дерево.
Основание — [ревью Claude](REVIEW-claude-dispatch-gate-model-2026-10-15.md).
Владельческие файлы Claude не редактировались. Статус: **исправлено и проверено
в Go-модели, ожидает независимой перепроверки; runtime отсутствует**.

## GR-01

Замечание принято. Глобальный CAS `ExpectedUseLedgerVersion` убран из
`DispatchRefusal` и модели. Запрос содержит exact marker; store под общим lock
проверяет Unused и основание инвалидации. Следующий номер общего use journal
store назначает сам. Чужой scope не делает marker-specific запрос stale.
Вызов Consume того же marker по-прежнему исключает Refused; повтор Refused
возвращает только прежний proof. DTO не допускает восстановления разрешения.

Сценарий `GR01-unrelated-scope-does-not-block-refusal`: drainer готовит запрос
для вытеснённого marker, другой scope коммитит свой marker, refusal проходит
с новой ledger version, соседний marker не меняется. Изначально RED, exit 1;
после исправления PASS. Мутант с привязкой cluster ledger к номеру marker
падает на точной диагностике «unrelated scope blocked refusal».

## GR-02

Замечание принято. Обычный setup `AssumeStage` теперь допускает только
движение вперёд: Quiescing → Draining/Drained, Draining → Drained,
Changing → Validated. Перескок Quiescing → Drained — только компактная fixture
с предпосылкой принятых доказательств, не реализация drain/certificate.

`EnterChanging` сохраняет отдельное событие в `ChangeStarts`. `AbortChange`
проверяет эту историю по exact change_id независимо от current stage/CAS.
Привилегированный fault hook `SetGateProjection` меняет только проекцию и
сохраняет историю. Даже регресс в Drained с новым version и синтетическим
актуальным abort basis не разрешает Open после committed Changing.

Два сценария: `GR02-stage-hook-never-regresses-changing` (исходный RED, теперь
PASS) и `GR02-changing-history-survives-projection-regression` (PASS).
Два отдельных мутанта проверяют запрет регресса setup и сохранение history gate.
Прежний мутант «abort после Changing» теперь ослабляет обе независимые проверки;
ошибка компиляции не принимается за semantic kill.

## Свидетельства и границы

- Исходные версии и hashes — [inputs.json](DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence/inputs.json).
- Оба воспроизведённых RED — [лог](DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence/red-gr01-gr02.txt),
  команда `GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -count=1 -v ./conformance/dispatchgate -run '^TestReferenceModel/GR0'`, exit 1.
- Исправленный набор с `-race` — [green.txt](DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence/green.txt), exit 0.
- Перезапущены прежние 16 и 3 новых нарушения: **19/19 semantic kills**, исходники
  до/после overlays совпадают — [run.json](DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence/mutants/run.json).

Изменены только gate-порты/модель/сценарии/README и принадлежащая Codex
спецификация ред. 4. Модельная история в памяти не доказывает SQL journal,
grants, crash durability или независимую проверку proof. Бюджеты и runtime PEP
не реализованы; полные DG/AC/CT/B3 gates остаются NOT RUN, B3 не включён.

Следующий владелец проверки — Claude: GR-01 и GR-02 по новым сценариям и
мутантам, без редактирования файлов Codex. Коммит этого ответа не создавался.

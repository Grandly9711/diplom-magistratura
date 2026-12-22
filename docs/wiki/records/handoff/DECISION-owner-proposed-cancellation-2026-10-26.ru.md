# Решение владельца: Proposed → Cancelled

<details>
<summary>На других языках</summary>

**Русский** · [English](DECISION-owner-proposed-cancellation-2026-10-26.en.md) · [简体中文](DECISION-owner-proposed-cancellation-2026-10-26.zh-CN.md)

</details>

<a id="решение-владельца-proposed--cancelled"></a>

Источник — прямое сообщение владельца 26.10.2026, AD-03/AD-04/TI-01. Это разрешение на изменение в одном срезе Go FSM, диаграммы 09 и SQL FSM; историческая `001` и принятые пакеты доказательств не переписываются.

Условия владельца:

- Только `dispatch_status=not_committed`, без reservation, marker и use; те же блокировки и порядок, что у reserve.
- При сохранённом Guard deny/noop отмена запрещена: завершение только в denied/noop. Отмена допустима без Guard либо при больше не действующем Allow.
- Только типизированные причины: `SessionExpiredBeforeReserve`, `EpochChangedBeforeReserve`, `GuardAllowExpiredBeforeReserve`, `AuthorizationExpiredBeforeDispatch`, `OperationCancelled`. Их предикаты проверяет SQL по часам/эпохе БД, а не по утверждению caller.
- Вызывает coordinator/platform-capability, не работник.
- Технические причины допускают новую Attempt со свежими session и Guard; `OperationCancelled` запрещает новые Attempt. Старый Allow не переиспользуется.
- `effect.Replay` принимает журнал с новым переходом.

Обязательная проверка владельца: `deny_dead_end`, `reserved_dead_end`, `allow_expired_before_reserve`, `session_expired_before_reserve`; обе гонки cancel/reserve и cancel/запись Guard в двух порядках; отказы при маркере, после deny/noop, ложной причине, устаревшей эпохе и работник-вызове; смысловые мутанты без `not_committed` и без запрета после deny/noop.

Реализация в историческом operationstore не объявляется общей runtime-схемой. Reservation/use проверяются по доступным budget reservations, истории переходов, dispatch marker и квитанция. При наличии отдельного `aprime_gate` API отказывает: проверенная связь его reservation/marker/use ledger с этим store пока отсутствует. Это fail-closed граница реализации, не утверждение, что два kernel объединены.

[Исходный документ](../../../../handoff/DECISION-owner-proposed-cancellation-2026-10-26.md)

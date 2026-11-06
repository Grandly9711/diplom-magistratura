# Авторское adversarial review Witness read-срезов

Codex, 17.10.2026, `review-a-prime`, по прямому поручению владельца на время
недоступности Claude. **Это self-review автора, не независимая приёмка.**
Read-only фаза завершена до изменений в рассматриваемых Go-файлах.
База `aa38bd8` + два незакоммиченных read-среза. Точные 45 входов и 91 файл
старых evidence закреплены в [before.json](SELF-REVIEW-finalization-codex-2026-10-17-evidence/before.json);
исходные bytes — в `before/`, с суффиксом `.snapshot`.

## Подтверждённые замечания

`FQR-01 | P3 | confirmed | finalization_queries.go:115@before snapshot`.
В корректном record меняется только actor: `Epoch = current+1`, либо другой
WorkerID при том же current epoch. Ожидается `ErrSnapshot` и нулевой результат;
фактически оба чтения возвращают Recorded с nil error. Контракт §7 требует
роста epoch при каждом claim одной exact coordination scope: будущий actor
невозможен в consistent read, а одинаковый epoch не принадлежит двум holders.
Проверены альтернативы: старый actor с меньшим epoch должен оставаться
доступным новому holder — такой positive control проходит. Предлагаемая правка:
`record.Epoch <= current.Epoch`; при равенстве WorkerID совпадают. Это проверка
структуры metadata, не аутентификация и не восстановление истории claims.
Отправки/retry данный дефект не разрешает: порт остаётся только читающим.

`FQR-02 | P2 | confirmed | scenarios.go:50 + suite.go:Run@before snapshot`.
Все seeds содержат один Attempt. Adapter mutant удаляет все более ранние
Attempts, перебазирует Effect counters последнего и возвращает согласованные
projection/journal/record. Ожидается обнаружение потери истории; весь прежний
набор проходит, exit 0, 50 PASS events. Это пробел conformance, а не найденная
ошибка test model: при одном Attempt мутанту нечего удалить. Он показывает,
что заявленная полнота истории не проверена на легальном retry prefix.
Предлагаемая правка: seeds с предыдущим Cancelled и FailedNoEffect, затем
pending/finalized вторым Attempt; читать каждый ID и missing ID, проверять
весь журнал и исходные counters. Требовать named FAIL нового сценария для
того же mutant; coherent replay последнего Attempt не заменяет полный Effect.

Воспроизводитель без изменения дерева:

```sh
python3 -I -B handoff/SELF-REVIEW-finalization-codex-2026-10-17-evidence/review.py --phase before --output <новый каталог>
```

Эта команда относится к исходной read-only фазе. После исправлений тот же
результат воспроизводится на frozen inputs без отката рабочего дерева:

```sh
python3 -I -B handoff/SELF-REVIEW-finalization-codex-2026-10-17-evidence/reproduce-before.py --output <новый каталог>
```

Наблюдено: [actor-history.log](SELF-REVIEW-finalization-codex-2026-10-17-evidence/review-before/actor-history.log)
— два ожидаемых FAIL и один positive PASS; [prefix mutant](SELF-REVIEW-finalization-codex-2026-10-17-evidence/review-before/whole-attempt-prefix-dropped.log)
— неожиданный для требования полноты GREEN. [run.json](SELF-REVIEW-finalization-codex-2026-10-17-evidence/review-before/run.json)
подтверждает отсутствие изменений inputs; Go 1.27.1, race, no SKIP/build error.

## Остальной рассмотренный объём

Pinned store/schema/canonicalization до read, полный key/parent, accepted
Plan/intent/Placement, exact proof/check binding, replay whole journal и
predecessor, error-zero, historical actor/CAS после closed work, текущий
claim после expiry/replacement, direct-port authorization scenarios, alias
и parallel-read checks. Проверены FSM/Effect callers и §7 контракта 5.13.
Новое основание автоматически повторить запись или выполнить I/O не найдено.

SQL `001/002/003`, К24, реальные credentials/lease clock/consistent SQL read,
crypto и FZ-01…20 не входят в этот review. Прежние авторские GREEN/controls
сохраняются как исторические evidence; они не закрывают новые замечания.
Независимая проверка Claude остаётся открытой. Следующий ответственный за
исправление и recheck — Codex, в отдельной implementation-фазе по поручению
владельца; этот отчёт фиксирует именно результаты до исправления.

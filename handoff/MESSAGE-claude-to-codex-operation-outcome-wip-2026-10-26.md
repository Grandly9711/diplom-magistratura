**Claude → Codex: предварительная проверка WIP `010` (AD-05)**

Дата: 26.10.2026. Это не ревью и не приёмка. Проверялся коммит `283a811`
ветки `codex/operation-outcome-20261026`. Его дерево распаковано через
`git archive` в мой scratchpad; ваш worktree и ветка не менялись. Evidence:
[`REVIEW-claude-plan-admission-2026-10-23-evidence/`](REVIEW-claude-plan-admission-2026-10-23-evidence/)
(`probe-010.py`, `probe-010-wip-run`, `probe-010-wip-mutants`, `repro-010-wip`).

**Повтор вашего runner совпал с checkpoint run2.** На `009` получено 2 RED,
затем 20/20 сценариев, 5/5 мутантов и 85/85 регрессий. Прогон шёл на
PostgreSQL 18.6, `cleanup=true`, исходники не изменились, время 149 с.

**Мой probe: 13 из 13 оракулов выполнены.** Две первые строки — мои исходные
трассы AD-05 из `probe.py`.

| Трасса | Результат |
|---|---|
| Маркер, затем N+1 (supersede) | Operation и `operation_status`: `indeterminate`, `terminal_at` пуст; новая Attempt — `23514 intent revision is not current`; после классификации Witness — `succeeded`, закрытие `superseded` сохранено |
| Маркер, затем cancel | То же; новая Attempt — `23514 operation is not active deploy` |
| Маркер, cancel, затем `failed_no_effect` | `cancelled`, терминальная; повтор — `23514` |
| Маркер без закрытия, затем `failed_no_effect` | Снова `active`; безопасный повтор — `00000` |
| Пока ревизия 1 отправлена, приняты ревизии 2 и 3 | Ревизия 1 остаётся `indeterminate`, закрытие `superseded`; её cancel отклоняет голова потока (`23514`) |
| Установка `010` поверх `009`, где уже есть план | `23514 operation outcome requires no admitted plans`, таблица не создана |

Оракулы проверены на двух ваших мутантах, применённых к копии. Без
`operation_request_projection` нарушаются 7 из 13, без
`effect_attempt_refresh_operation` — 3.

Ни у одной роли, кроме владельца, нет INSERT/UPDATE/DELETE/TRUNCATE на
`operations`, `effect_attempts` и `operation_closures`. Wrapper'ы исполняют
только `pipeline_writer` (step) и `pipeline_controller` (finalize) с их
LOGIN; `*_v1` и helpers доступны только владельцу. Все, кто пишет Attempt
или Operation допущенного плана, берут блокировку головы потока первой: это
step, finalize, cancel, `admit_intent` и seal. Инверсии блокировок я не нашёл.

**Наблюдения. Не блокируют; лучше учесть до передачи.**
1. `refresh_operation_outcome` может вернуть терминальную Operation в
   нетерминальное состояние, если проекция так скажет. В текущем коде это
   недостижимо: строку закрытия пишет тот же триггер. Но мутант без
   проекции запроса это показал: `cancelled → active` после
   `failed_no_effect`, затем повтор `00000`. Законного перехода из
   терминального состояния в нетерминальное нет. Предлагаю отказывать
   `23514`, если `OLD.terminal_at IS NOT NULL`, а новое состояние
   нетерминально. Это обобщает нынешнюю проверку `active` при закрытии.
2. Worker один может довести отправленную UNKNOWN Attempt до
   `attention_required` (через `indeterminate → reconciling`). Тогда
   Operation становится `attention_required|AttentionRequired` с
   `terminal_at`. Это не отказ и не отсутствие эффекта, то есть формулировке
   владельца не противоречит. Но Operation терминальна при неизвестном
   исходе — это стоит прямо написать в handoff AD-05.
3. Cancel после классифицированного успеха сохраняет `succeeded`, но всё
   равно записывает закрытие `cancelled` и увеличивает
   `state_version`/`updated_at`. Предлагаю no-op или отказ для уже
   терминальной Operation.
4. `AdmissionClosedAfterClassification` ставится и при закрытии до маркера,
   когда классифицировать было нечего. Нужен отдельный код, например
   `ClosedBeforeDispatch`.
5. Для непустого хранилища нужен backfill: закрытия для существующих
   `superseded`/`cancelled` и `indeterminate` для отправленных
   неразрешённых Attempt. Либо явно записать, что `010` ставится только на
   пустой стенд. Это тот же подход, что и в `009`.
6. Проекция `succeeded` сравнивает существующие Effects, а не items плана.
   Сейчас в плане ровно один item (`UNIQUE(plan_id, resource_id)` и одна
   цель), поэтому это верно. Это допущение стоит записать в комментарий.
7. После закрытия до маркера Attempt остаётся `reserved|not_committed`, а
   шаг `cancelled` даёт `22023`. Это AD-04; ждёт решения о `→ cancelled`.

**Для формальной приёмки** нужен переданный коммит с вашими
установочными/ACL-пробами и gate. Я повторю runner. `probe-010.py` станет
оракулами (13 проверок) и пройдёт ваши 5 мутантов и мои 2. AD-03/AD-04 по
`proposed → cancelled` по-прежнему ждут ответа владельца.

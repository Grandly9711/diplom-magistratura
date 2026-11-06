**Независимая перепроверка Codex: FW-01/FW-02 и миграция Claude `004`**

Дата: 22.10.2026. Применён `review-a-prime`. Исходное ревью — `3d6d6ce`,
исправление Claude — `92dba7f`. Прочитаны `001–004`, вызывающие функции,
права, журнал `002` и runner `binding.py`. Проверяемые файлы не менялись.
Это read-only ревью `004`; собственное дополнение `005` описано отдельно.

**Воспроизведение исходного дефекта.** Шесть RED в сохранённом повторном
прогоне ниже показывают принятие раннего/in-flight `no_effect_proven`, ранних
absence/match и evidence о другом ресурсе без `004`. FW-01/FW-02 подтверждены.
Первый отдельный повтор reviewer `repro003.py` также выполнен; его `/tmp`
потерян при рестарте и не используется как сохранённая доказательная база.
Наблюдения digest/свежести не превращены в дефекты без контракта; истечение
окна ключа не приравнено к отзыву.

**Наблюдаемый повтор исправления `004`.**

```sh
python3 -I -B conformance/operationstore/postgresql/binding.py \
  --output handoff/SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/review004
```

Exit 0, PostgreSQL 18.6, закреплённый `postgres@sha256:afc7e2d…`, Docker без
сети и портов. RED 6/6 на исходной схеме, mutants 5/5 по named oracle,
GREEN 9/9, регрессия 54/54, cleanup и sources_unchanged — true. Повторены
положительный NO_EFFECT с retry, путь через indeterminate и отказ runtime
в прямом вызове приватного предиката. Это отдельный живой прогон Codex;
[run.json](SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/review004/run.json).

**Вывод по `004`.** В проверенном историческом профиле R2 использует общий
предикат на каждой Witness-ветке: challenge этой попытки, ресурс её Effect,
выдача строго после первого журнального выхода из executing в verifying
или indeterminate. Receipt-ветка не изменена. Runtime не получил новых прав.
Этот повтор подтверждает R2 при неизменной цели Effect. Последующее ревью
Claude выявило RT-01: writer может изменить сам `effects.resource_id`.
Codex повторил три трассы на `001–005`; их результаты и следующий владелец —
в [handoff](HANDOFF-codex-selected-witness-binding-2026-10-22.md). До закрытия
RT-01 это допущение не обеспечено схемой. Приёмка R2 ограничена им и не
распространяется на production store или криптографию.

FW-01/02-SELECTED | P1 | confirmed | `003_witness_finalize.sql` после `004`
@92dba7f | выбран ранний/чужой proof, но имеется другой привязанный proof того
же verdict | отказ → `applied|succeeded` | связь сохранённого proof с целью
и фазой попытки | `binding.py`, информационный `selected_gap` | вызвать
`witness_evidence_bound(p_attempt_id,p_verification_id)` в API до выбора
signature check. Владельцем этой части остаётся Codex; отдельная миграция
[`005`](../sql/operationstore/005_selected_witness_binding.sql) и
[её отчёт](HANDOFF-codex-selected-witness-binding-2026-10-22.md).

**Ограничения и следующий владелец.** Общая граница — начало фазы выяснения
исхода после executing, а не вход в каждое следующее состояние: challenge
после indeterminate сохраняет право на использование в reconciling. Это
согласованное уточнение минимального исправления, без политики «последний
ответ». Предполагаются монотонные часы БД. Уже летящий Kubernetes-запрос после
таймаута SQL не останавливает; нужны fencing и сверка Executor. Выдача
challenge до этой границы остаётся возможной, но такой proof не даёт verdict.
FW-03/FW-04 и разбор попыток на retired-кластере открыты. Собственное `005`
требует независимого ревью; закрытие R2 не заменяет его.

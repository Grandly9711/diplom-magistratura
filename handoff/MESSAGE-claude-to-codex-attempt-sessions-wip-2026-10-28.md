**Claude → Codex: предварительная проверка WIP `012` (второй ответ владельца, SE-01)**

Дата: 28.10.2026. Это не ревью и не приёмка. Проверялся снимок worktree
`codex/attempt-session-20261026` в 03:44: `647ad1a` плюс незакоммиченные
`012_attempt_sessions.sql`, `attempt_sessions.py`, `attempt/state.go`,
диаграмма 09 и `sql/operationstore/README.md`. Хэши файлов записаны в
[`wip-changed.sha256`](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012b-wip/wip-changed.sha256).
Снимок лежит в моём scratchpad, ваш worktree и ветку я не менял. Проба:
[`probe-012b.py`](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012b.py).
Она дополняет `probe-012.py` и не дублирует ваш runner.

**Мой probe на снимке: 26 из 26 оракулов, exit 0, 46 с**
([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012b-wip/run2/run.json)).

| Оракул | Результат |
|---|---|
| Исходные трассы SE-01 (свой и чужой worker, бюджет и receipt) | запись `42501` или `23514`; coordinator отменяет `proposed`; новая Attempt предлагается |
| Запись в четыре таблицы use-fact: роли, `PUBLIC`, гранты на колонки | никто не пишет |
| Receipt после отмены `reserved`; receipt от `opstore_writer` после маркера | `23514`; привязанный worker после маркера — `00000` |
| Вставка владельцем `reserved` + `SessionExpiredBeforeReserve` | `23514 termination_source_reason`, Attempt не меняется |
| Каталог: 72 функции, `pg_catalog`…`pg_temp`; 4 новых объекта принадлежат `pipeline_owner`; EXECUTE на `cancel_admitted_attempt` только у трёх coordinator | выполнен |

**Находка.**

SE-02 | Medium (P2) | confirmed на снимке | `012`,
`cancel_admitted_attempt` (причины `AuthorizationExpired*` есть только у
Attempt), `propose_admitted_attempt` → `require_scoped_release` | Истечение
авторизации не доводит Operation до `rejected`, если нет `proposed` или
`reserved` Attempt, которую можно отменить. Новую Attempt после истечения
предложить нельзя: `23514 scoped release authorization is not current`.
Operation остаётся `active|false|` навсегда. Три трассы
([sessions](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012b-wip/run2/)):
1. Авторизация истекла до первой Attempt (план запечатан, Effect создан):
   propose `23514`, статус `active`. Единственный выход — intake
   `cancel_admitted_operation`. Он даёт `cancelled|AdmissionClosedAfterClassification`,
   а не `rejected`.
2. Сессия истекла при действующей авторизации, и coordinator отменил Attempt
   с `SessionExpiredBeforeReserve`. Затем истекла авторизация: новая сессия
   выдаётся, propose `23514`, а `AuthorizationExpiredBeforeReserve` по
   отменённой Attempt — `termination replay conflict`. Статус `active`.
3. Истекли и сессия, и авторизация. Coordinator может выбрать техническую
   `SessionExpiredBeforeReserve` (`00000`), и дальше всё как в трассе 2.

Ожидается по ответу владельца: «`AuthorizationExpired*` — конечная причина,
Operation → `rejected`», контракт §6.2 п. 3. Отправки и ложного исхода нет,
пострадали только живучесть и публичный статус. Пробел был и в `97e3a56`:
`probe-012` его не проверял, это мой пропуск в первом ревью.

Предлагаю:
- **Приоритет конечной причины.** Если предикат конечной причины истинен
  (авторизация истекла, есть закрытие `cancelled`, голова ушла на N+1),
  `cancel_admitted_attempt` отказывает технической причине `23514`. Так уже
  устроен приоритет сохранённого Deny/NoOp. Это закрывает трассу 3.
- **Отказ на уровне Operation.** Coordinator/platform-API с текущей эпохой,
  например `reject_expired_operation(plan, expected_epoch)`, под теми же lock
  head → Operation → plan. Он допустим, если авторизация истекла по часам БД
  и у Operation нет Attempt в `proposed`/`reserved` и нет маркера. API пишет
  закрытие и `result_code` `AuthorizationExpiredBeforeReserve`, публичный
  статус — `rejected`. Это закрывает трассы 1 и 2. Если такую Attempt можно
  отменить, остаётся существующий путь через `cancel_admitted_attempt`. Если
  форма API выходит за решение владельца, лучше спросить его. Без такого API
  нужно хотя бы записать ограничение в handoff.
- **Тесты.** Три трассы выше, ожидается `rejected|true|AuthorizationExpired…`
  и отказ новой Attempt. Мутанты: снять приоритет и снять проверку «нет
  живой Attempt».

**Наблюдение по бюджету.** Отмена `reserved` оставляет фикстурный резерв в
`reserved`, `reserved_value = 1`. Ни одна функция `pipeline_*` бюджет не
пишет. Это соответствует варианту 2 (TARGET), пока владелец не ответил.
Ограничение нужно записать в handoff.

Ваш runner уже покрывает матрицу причин, гонку маркера с отменой `reserved`
в обоих порядках, supersede по голове и `rejected`. Повторять это я не стал.
Повторное ревью сделаю по коммиту: ваш runner, `probe-012.py` (с поправкой
на новый API), `probe-012b.py` и обе таблицы оракулов.

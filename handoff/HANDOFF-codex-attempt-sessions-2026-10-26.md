# 012: устойчивый план, session Attempt и отмена до reserve

Codex, 26.10.2026, ветка `codex/attempt-session-20261026`.
Вход — принятое `011@6e64b8b` и [решение владельца](DECISION-owner-proposed-cancellation-2026-10-26.md).
Diff собственно решения — `ce202a7..HEAD`; полный срез `012` — `6e64b8b..HEAD`
(merge `c2f2b1d` включает только ревью/приёмку `011` из main).

**Результат.** План v2 связывает устойчивые owner/cluster/scope, не session или
epoch. Coordinator выдаёт session конкретному worker/observer с OID issuer и
beneficiary; physical Attempt имеет неизменяемую session, Guard и epoch.
Один plan на ревизию сохранён. Новая Attempt требует отдельной session и
нового Guard; старые session/Allow не становятся правом повторной отправки.

`cancel_proposed_attempt(aid, expected_version, expected_epoch, reason)` —
отдельный coordinator/platform API. Actual LOGIN/OID, scope и текущая эпоха
проверяются в БД. Он берёт head → Operation → plan → Attempt → fence в том же
порядке, что reserve/marker. Долговременный plan после технической отмены
остаётся прежним, физическая Attempt заканчивается `cancelled/not_committed`.

БД сама подтверждает одну из пяти причин владельца. Session/epoch/Guard expiry
допускают fresh Attempt при ещё открытой Operation. Истечение release
authorization закрывает Operation до нового intent; `OperationCancelled`
требует уже записанного closure и не открывает retry. Deny/NoOp сохраняют
приоритет и завершаются через прежний `finish_admitted_attempt`, даже после
истечения Allow-контекста. Worker не имеет нового API; даже ошибочный EXECUTE
grant не обходит проверку purpose в actor.

Отмена и запись Guard сериализуются. Если сохранён deny/noop, отмена отказывает;
если первой завершилась отмена, новый Guard для терминальной Attempt не
записывается. Исторический replay существующего Guard остаётся replay, а не
разрешением reserve. Cancel, proof, журнал и проекция Operation атомарны.
Ошибка записи proof оставляет Proposed и журнал без частичного перехода.

**Go/диаграмма/SQL.** Добавлена одна структурная грань Proposed → Cancelled.
Go aggregate требует CancellationRecord без reservation/marker; Replay
восстанавливает переход и следующую Attempt, не давая ей dispatch без нового
Guard. В Go проверяется структура метаданных, не SQL-причина/clock/role или
криптография. SQL FSM переобъявлена в `012`; `001` побайтно не менялась.
Каноническая диаграмма и полный Go oracle изменены с 19 на 20 edges.

**Точные пределы.** Это исторический SQL-profile и глобальный executor fence,
не новые scoped lease/claim, не production PEP и не реальный transport session.
API проверяет отсутствие бюджетных reservations (включая consumed/released),
истории reserve/marker и receipts. Отдельный gate ledger с этим store не
соединён: cohosting `aprime_gate` отказывает до создания новых разрешений.
Открытая интеграция двух профилей не скрывается словом «use проверен».
Metadata signatures не являются Ed25519/DSSE. Kind, Argo, TLS, HA/restore и
эксперимент этой миграцией не реализованы. Новые находки ниже High остаются
ограничениями; дополнительных SQL-срезов ради них не предлагается.

Предложение Attempt использует deferred FK (binding перед core row).
Изменение этого constraint mode при propose не квалифицировано; отмена и
завершение проверены также с `SET CONSTRAINTS ALL IMMEDIATE`.

**Повтор.** Нужен Docker. Точный predecessor `ce202a7` читается из прежнего
неизменяемого evidence-архива по фиксированному пути и буквальному SHA-256,
без распаковки на диск. Наличие `.git` и глубина checkout не требуются: runner
можно повторить на `git archive`, как это делает peer reviewer.

```sh
python3 -I -B conformance/operationstore/postgresql/attempt_sessions.py --output <новый-каталог>
python3 -I -B scripts/check-aprime.py --output <другой-каталог>
```

Опции `--only` и baseline запускают частичную проверку; они не квалифицируют
полный профиль. Прежний WIP `ce202a7`, восстановление исходников и raw run10
сохранены отдельно; их manifest не переписан.

**Приёмка.** Авторская проверка и raw evidence описаны ниже после итогового
прогона. Независимая приёмка AD-03/AD-04 и TI-01 ожидается. Следующий результат
после неё — одна подписанная вертикаль Witness/Controller/Executor на kind и
эксперимент; UI-решений по Proposed больше не требуется.


**Наблюдаемый итог.** PostgreSQL 18.6, закреплённый digest из run.json,
owner-run3 exit 0 за 312 с. 4 RED / 57 GREEN / 8 mutants /
3 установки / 21 регрессия `010`; cleanup=true, sources_unchanged=true.
Gate4 — 11/11, Go 1.27.3; actionlint 1.7.12 — exit 0. Источники обоих итоговых
прогонов сверены с текущими bytes; все 935 членов архива перечитаны и
проверены по SHA-256. [Полный новый packet](ATTEMPT-SESSIONS-codex-2026-10-26-evidence/owner-decision/README.md).

| Требование владельца | Наблюдаемые сценарии |
|---|---|
| Выходы из тупиков | deny_dead_end, reserved_dead_end, allow_expired_before_reserve, session_expired_before_reserve |
| Техническое восстановление | session/Guard/epoch expiry, до Guard, со старым Allow; прежние plan/Effect, новая session/Attempt/Guard |
| Отказы | marker, Deny/NoOp, ложная причина, CAS/epoch, worker (также после ошибочного EXECUTE grant), чужая scope |
| Отмена reserve | оба порядка с COMMIT/ROLLBACK, сохранён долговременный победитель |
| Отмена записи Guard | оба порядка с COMMIT/ROLLBACK для Deny; оба порядка COMMIT для NoOp |
| Отсутствие reservation/use | reserved/consumed/released budget rows, журнал reserve, receipt; malformed marker projection |
| Атомарность | ошибка записи proof откатывает Attempt/journal; SET CONSTRAINTS ALL IMMEDIATE проходит |
| Без повторного Allow/session | новый reserve без Guard отклоняется; старая живая session после Guard expiry отклоняется |
| Go/диаграмма/Replay | 20 edges; Proposed cancellation + next Attempt replay; dispatch новой Attempt без Guard запрещён |

Go RED воспроизводится на predecessor FSM из `ce202a7`. В ходе сверки с
решением владельца дополнительно воспроизведено использование живой старой
session после Guard expiry (owner-red-fresh). Правка — отдельная session на
каждую physical Attempt, API barrier + UNIQUE. После неё полный набор повторён.
Поздних незапущенных production-правок после owner-run3 нет.

# SQL: Witness finalization с выбранным proof и CAS

Codex, 16.10.2026, `implement-a-prime`. База — **`62f88a4`**, коммит журнала
Attempt создан по слову владельца. После него владелец поручил продолжать;
этот срез пока не закоммичен. Claude временно недоступен: выполнено авторское
саморевью Codex, независимая приёмка не заявляется.

**Приёмка: 2 ожидаемых RED, 14/14 mutants, 23/23 GREEN, 31/31 регрессий.
API выводит terminal state из выбранного Witness evidence, применяет CAS,
атомарно сохраняет его proof и распознаёт точный повтор завершения.**

## Реализация

[`003_witness_finalize.sql`](../sql/operationstore/003_witness_finalize.sql)
— additive conformance поверх исторического 12.09/28.09 + `001`/`002`.
Ставится до первого Attempt; установка на непустую таблицу отказывает `23514`
и не оставляет созданных объектов. Это не новая production база.

Controller вызывает `pipeline_api.finalize_witness_attempt(attempt_id,
expected_state, expected_version, verification_id)`. API не принимает final
state от caller. После блокировки Attempt сравнивает expected state/version;
`matches/verified/observed/present` выводит succeeded, `currently_absent/absent`
— reconciled_absent. Иные proof-вердикты этим API не поддержаны.

Выбранный verification должен принадлежать этому Attempt и иметь текущую
записанную valid-проверку подписи. Проверяется именно выбранный proof:
сценарии специально дают A другую valid-запись, чтобы общий guard из `001`
не скрывал ошибочный допуск чужого или unverifiable proof. Для absence есть
и success proof того же Attempt: caller всё равно получает выбранный absence.

Новая append-only `pipeline_audit.witness_finalizations` связывает Attempt,
verification_id, signature_check_id, исходные state/version и терминальный
переход журнала. Сначала UPDATE создаёт journal row через `002`, затем INSERT
с немедленным FK сохраняет proof. При ошибке любого из двух INSERT весь вызов
откатывается. `SET CONSTRAINTS ALL IMMEDIATE` не ломает допустимый путь.

Прямые writer-переходы в succeeded/reconciled_absent теперь отвергаются
`23514 … Witness finalization API required`; функцию выполняет Controller
через SECURITY DEFINER `pipeline_owner`. Guard роли — SECURITY INVOKER.
Нет новых direct-write прав runtime; auditor/backup читают proof table.
Owner/superuser остаются вне границы. Остальные terminal verdicts не получили
фиктивное требование Witness и сохраняют прежние правила.

## CAS, replay и блокировки

Результаты API: `applied`, `replayed`, `conflict`, `not_found`; строка также
содержит состояние и версию. Proof UUID выводится для applied/replayed;
при not_found все три поля NULL.
`applied` внутри открытой транзакции ещё не означает COMMIT.

Для `replayed` нужны **те же исходные** expected state/version и proof UUID.
Другой proof или ожидания не меняют завершение и дают conflict. Повтор после
revoke возвращает исторический факт; он не авторизует новую мутацию и не
выпускает внешнюю аттестацию. Проверено отбрасывание полученного ответа
приложением после autocommit, затем повтор тех же аргументов. Реальный
потерянный сетевой ответ COMMIT этим не воспроизводится.

API разрешает только READ COMMITTED, иначе `22023`. Блокировки до COMMIT:

1. Attempt FOR UPDATE — CAS и повтор одного завершения.
2. Выбранное verification_evidence FOR UPDATE — существующий
   record_evidence_signature_check берёт FOR SHARE, поэтому invalid-check
   и выбор действительной проверки сериализованы.
3. trust_state, store_metadata и witness_keys FOR SHARE — смена epoch,
   bundle и статуса ключа ждёт UPDATE/FOR UPDATE либо завершается первой;
   после ожидания API проверяет актуальные данные.

Shared locks совместимы у независимых finalizers. Caller обязан завершать
транзакции и задавать ограниченные lock/statement/idle-in-transaction timeouts;
промышленный LOGIN-профиль здесь не создаётся. Ошибки и потеря ответа требуют
восстановления результата транзакции, не blind retry внешнего Effect.

## Проверки

| Набор | Результат |
|---|---|
| RED до появления 003 | 2/2: direct writer success и current absence приняты на 002 |
| Мутанты | 14/14, каждый по своему oracle и SQLSTATE; setup/timeout/другая ошибка не kill |
| GREEN | 23/23: proof selection, binding, derived verdict, CAS, replay, rollback, два INSERT faults, права, malformed/isolation, concurrent paths |
| Совместимые сценарии 001 | 12/12 без изменения исходников |
| Журнал 002 | 17/17 без изменения исходников |
| Исторические SQL | 22.09 (11 checks) и 28.09 (22 checks), исходные маркеры и exit 0 |
| Дополнительный probe | Непустая установка отвергнута без DDL, проверены owner/definer/search_path двух функций, чтение auditor/backup и два NULL UUID |

Три старых сценария `inv2_succeeded_evidence`, `inv2_absent_evidence`,
`fsm_terminal_immutable` применяли прямой writer terminal UPDATE. Они не
выданы за прошедшие после изменения протокола: их проверки перенесены в
явные API-сценарии success/absence/selected_trust/foreign. Неизменность
терминальной строки проверена после успешного API. Исходники `001`, `002`,
`check.py`, `journal.py` и исторических тестов не изменены.

**7 новых серверных lock barriers** подтверждены `pg_blocking_pids`:

- first finalizer COMMIT → второй conflict; ROLLBACK → второй применяет absence;
- key revoke, bundle rotation, epoch change и invalid-check начались первыми
  → finalizer ждёт, затем отказывает по current-valid-check;
- finalizer начался первым → revoke ждёт до COMMIT, затем исторический replay
  остаётся доступным.

Epoch меняет привилегированная fixture через существующие trust tables,
не новый SecurityOperator API. Остальные три изменения используют существующие
функции. Два разных Attempt с разными proof завершаются независимо, пока
первая транзакция открыта.

PostgreSQL **18.6 (Debian 18.6-1.pgdg12+2)** по прежнему digest
`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`.
Основной run1: **74.794 с**, probe: **5.965 с**; wall/monotonic согласованы,
host_suspended=false, cleanup=true, sources_unchanged=true. RED до миграции
сохранён отдельно. Все контейнеры без сети, портов и host mounts, удалены.

## Evidence и повтор

```sh
python3 -I -B conformance/operationstore/postgresql/finalize.py --output <новый каталог>
python3 -I -B handoff/WITNESS-FINALIZE-codex-2026-10-16-evidence/audit.py
```

- [RED](WITNESS-FINALIZE-codex-2026-10-16-evidence/red-before-migration/run.json)
  записан **до появления `003`**.
- [run1](WITNESS-FINALIZE-codex-2026-10-16-evidence/run1/run.json)
  — принятие 2/14/23/31, побайтные inputs, SQLSTATE/transcripts и mutant diffs.
- [probe.py](WITNESS-FINALIZE-codex-2026-10-16-evidence/probe.py),
  [probe/run.json](WITNESS-FINALIZE-codex-2026-10-16-evidence/probe/run.json)
  — отдельный дополнительный контейнер. Фиксированный output `probe` должен
  отсутствовать; существующие результаты скрипт не перезаписывает.
- [audit.py](WITNESS-FINALIZE-codex-2026-10-16-evidence/audit.py),
  [audit.json](WITNESS-FINALIZE-codex-2026-10-16-evidence/audit.json)
  — проверка источников против Git `62f88a4`, SQLSTATE, точного proof/check,
  семи barriers и cleanup; без Docker и нового SQL-прогона.

## Ограничения и следующий шаг

SQL valid остаётся записанной проверкой Controller, не криптографией и не
доверенной аттестацией. Сохраняется историческая семантика valid predicate;
дополнительная политика возраста evidence/истечения ключей здесь не вводится.
Отказы откатывают SQL-оператор; самостоятельный durable refusal/incident log
этим срезом не добавлен. Производственные store/scope/lease права, API для остальных вердиктов,
полная immutable ActionPlan/Effect база, Guard/PEP и внешняя DSSE остаются
TARGET. Go/CLI, gate и TLA+ не менялись; TLC и Go-тесты не запускались.

Нет испытаний PostgreSQL/host crash, WAL durability, настоящего потерянного
COMMIT reply, всех interleavings доверия, live Kubernetes или B3. В частности,
rollback родительского trust-change и взаимные гонки нескольких разных trust
changes не покрыты; перечисленные порядки не выдаются за полное доказательство.

Следующий безопасный срез — вынести из этого исторического conformance точный
контракт результатов/восстановления финализации для нового store и связать его
с operation/scope/lease CAS. Это требует собственного согласования с текущими
ключами gate; без него не превращать историческую схему в production base.
Новый коммит этого среза не создавался; `qodana.yaml` вне работы.

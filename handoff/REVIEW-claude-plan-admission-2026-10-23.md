**Ревью Claude: реализация TI-01, admission `007`**

Дата: 23.10.2026. Применён `review-a-prime`. Предмет — коммит Codex `751f617`
(база `5f8034a`):
- [`007_plan_admission.sql`](../sql/operationstore/007_plan_admission.sql);
- runner'ы `admission.py` и `admission_extra.py`;
- Go-кодек `admissioncodec`;
- обновлённый [контракт](PLAN-ADMISSION-STORE-BOUNDARY-codex-2026-10-22.md);
- [handoff](HANDOFF-codex-plan-admission-2026-10-23.md).

Файлы Codex не менялись. Прочитаны `007` целиком, триггеры `001` и базовой
схемы, на которые он опирается, исторический bootstrap ролей и runner'ы.

**Вывод.** Ядро сделано хорошо. Голова потока под lock, один Effect на item,
Guard выводится из сохранённых связей, store сам вычисляет digest. Проверки
Guard стоят и в API, и в триггере: вставку с неверным полем триггер
отклоняет даже от суперпользователя. Авторские числа воспроизводятся.
**Закрывать TI-01 пока рано.** Worker по-прежнему выпускает строку
авторизации артефакта, на которую опираются intent и Guard (AD-01). Кроме
того, он двигает глобальный fence, от которого зависят проверки сессий
(AD-02). Также найдены тупики живучести (AD-03, AD-04) и терминальный статус
Operation при неизвестном исходе (AD-05).

**Повтор авторских прогонов.** PostgreSQL 18.6,
`postgres@sha256:afc7e2d…`, контейнеры без сети; HEAD `751f617`.

| Прогон | Результат | Совпадает с handoff |
|---|---|---|
| `admission.py --mutants` | exit 0, 52/52 GREEN, 20/20 mutants killed, 127 с | да |
| `admission_extra.py` | exit 0, 10/10 GREEN, 3 отказа установки `23514` | да |
| `effect_identity.py` (профиль `001–006`) | exit 0, 1/6/5/8/4/77 | да |
| Go `admissioncodec`, контейнер `golang:1.26` (go1.26.10), без сети | `vet`, `test -race` ok, `gofmt` пусто | — |

Evidence: [repro-main](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-main/run.json),
[repro-extra](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-extra/run.json),
[repro-006](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-006/run.json).
Общий gate `check-aprime.py --live-postgres` не повторялся: Go и пять PG-модулей
`007` не меняет.

**Probe ревью.** Цепочка та же, что ставит `admission.py`: база, `001–007`,
операторский bootstrap. Каждое измерение идёт на отдельной копии шаблона
через настоящие LOGIN областей A и B. Суперпользователь используется только
там, где трасса моделирует событие платформы или ошибку definer API.

```sh
python3 -I -B handoff/REVIEW-claude-plan-admission-2026-10-23-evidence/probe.py . <новый каталог>
```

Exit 0, 23 с, cleanup — true, исходники до и после совпали
([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-run1/run.json)).

| Измерение | Результат |
|---|---|
| Сырой INSERT Guard от суперпользователя: контроль со всеми связями | `00000` |
| То же с NULL-авторизацией / чужой policy / устаревшей observation чужого ресурса / поддельными digest | `23514` во всех четырёх случаях, точные причины |
| Каталог: intake, planner, observer, guard | прямых записей в таблицы нет; EXECUTE только своих API |
| Worker выпускает `artifact_authorizations` (allow) и intent ссылается на неё | `00000`, цепочка доходит до `executing` |
| Worker A продлевает lease и переключает глобальный fence | `00000`; seal-план области B больше не создаёт Effect (`23514`) |
| Сессия плана истекла / смена эпохи до Effect | Effect `23514`; новый план той же ревизии `23505`; ревизия 2 принимается |
| Guard `deny`; reserve с истёкшим Guard | Attempt остаётся `proposed` / `reserved`, выхода через API нет (`22023`) |
| Supersede / cancel при Attempt в `executing` | Operation `superseded`/`cancelled` с `terminal_at`; `operation_status` показывает то же |
| Receipt, вставленный самим worker | `failed_no_effect`, затем вторая Attempt — `00000` |
| Второй поток intake на тот же Deployment/container | `23505`, отказ даёт historical UNIQUE `accepted_intents` |

**Статус PB.** Закрыты PB-01 (голова потока и активная Operation; см. AD-05),
PB-02 (против дублирования вызова; см. AD-06), PB-03 (связи Guard; источник
строки авторизации — AD-01), PB-04 и PB-05. Часть PB-05 о контейнере внутри
bytes остаётся за PEP. PB-06 закрыт для API; глобальный fence — AD-02.
PB-07 закрыт, но вместе с одним планом на ревизию даёт AD-03. Это следствие
и моего предложения проверять срок сессии.

**Замечания.** Формат: `ID | severity | status | место | вход | ожидание → факт | инвариант | тест | исправление`.

AD-01 | High (P1) | confirmed | `007_plan_admission.sql:752–762`
(REVOKE-список без `pipeline_security`); bootstrap 12.09
(`GRANT INSERT ON pipeline_security.artifact_authorizations,
artifact_authorization_signatures, artifact_signature_evidence TO
pipeline_writer`) @`751f617` | worker вставляет `evidence_objects` и
`artifact_authorizations` (`allow`, текущая эпоха, `sha256:forged-artifact`);
intake принимает intent с этим UUID | ожидается: worker не может создать
авторизацию → факт: `00000`. Триггер `accepted_intent_requires_current_
artifact_authorization` и `check_guard` проверяют ту же строку. Guard
записывает её, Attempt доходит до `executing` | связь «Guard ← авторизация
из intent» (PB-03) не подделывается той же capability, против которой
сделан TI-01 | `forged_authorization` | см. ниже.

Для эксплуатации нужен запрос к intake с подложным UUID, например запись в
Git/CR или пользователь CLI. Независимая проверка DSSE в production-Intake
(TARGET) такой запрос отсекла бы. Но в `007` строку авторизации проверяют
только триггер и `check_guard`, а строку может выпустить worker.

Исправление:
- отозвать у `pipeline_writer` `INSERT` на эти три таблицы и на
  `evidence_objects` вида `artifact_verification`;
- запись авторизации отдать intake/verifier-capability своей области через
  узкий API либо оставить её оператору.

Контракт: дополнить строку Worker в таблице полномочий. Тест PA-03b: worker и
прочие runtime-LOGIN → `42501` на `pipeline_security.*`; мутант возвращает
grant.

AD-02 | Medium (P2) | confirmed | `007:175–180` (`check_session` требует
`r.executor_epoch = fence.current_epoch`, `active`, lease);
bootstrap (`INSERT, UPDATE ON executor_epochs`, `UPDATE ON executor_fence TO
pipeline_writer`) | worker области A продлевает lease активной эпохи и
переключает fence на свою новую эпоху | ожидается: смену fence и lease
делает только platform → факт: оба `00000`; запечатанный план области B
отказывает `session capability, owner or lifetime mismatch` | изоляция
областей и fencing не зависят от worker | `fence_by_worker` | отозвать эти
права у runtime и сделать смену эпохи platform-capability. Если глобальный
fence остаётся только в историческом профиле, сказать в handoff, что
эпоха и lease в `check_session` управляются worker. Тест: `42501` на
`executor_epochs`/`executor_fence` для каждого runtime-LOGIN.

AD-03 | Medium (P2) | confirmed | `007:80` (`UNIQUE(intent_id,revision)`),
`007:716` (header immutable), `007:204` (`check_plan` →
`check_session(operation.kube_session_id, …)`), TTL ≤ 600 000 мс | сессия
плана истекла либо сменилась эпоха между seal и Effect | ожидается:
ревизия может продолжиться с живой сессией → факт: Effect `23514`, новая
сессия создаётся, но новый план той же ревизии `23505`. То же относится к
Attempt, Guard, reserve/marker и повтору после `failed_no_effect` | работа по
принятой ревизии не умирает от срока per-run сессии или failover | трассы
`session_expiry`, `epoch_change`; контроль: ревизия 2 принимается | см. ниже.

Безопасность здесь в порядке: dispatch-сессия должна быть живой. Проблема в
том, что план привязан к одной эфемерной сессии, а планов на ревизию может
быть только один. Восстановиться можно только новой ревизией через intake,
то есть каждый failover требует повторной приёмки по всем workload'ам.
Варианты:
1. План связывает scope, кластер и owner. Каждая Attempt связывает живую
   dispatch-сессию (admission-строка Attempt + `session_digest` Guard), а
   проверяется она при reserve/marker.
2. Перепланирование в пределах ревизии разрешено, если ни одна Attempt
   старого плана не имеет `dispatch_status <> 'not_committed'`.

Тест: истечение сессии или failover после seal → продолжение с новой
сессией допустимо, со старой — отказ.

AD-04 | Low (P3) | confirmed | `007:567` (список шагов без `denied`/
`cancelled`) | Guard записал `deny`; отдельно — reserve, затем Guard истёк |
ожидается переход `proposed → denied` / `reserved → cancelled` (FSM `001`
его допускает) → факт: `22023 unsupported admission step`; новая Attempt
отклоняется `same-effect retry requires authoritative no-effect proof`;
Effect навсегда заблокирован в этой ревизии | у недиспетчеризованной
Attempt есть терминальный выход | `deny_dead_end`, `reserved_dead_end` |
шаги `denied` (при сохранённом `deny`) и `cancelled` (при `not_committed`) в
`step_admitted_attempt` под теми же lock; тесты на оба выхода и последующую
Attempt.

AD-05 | Medium (P2) | confirmed | `007:259–263` (supersede в `admit_intent`),
`007:591–592` (`cancel_admitted_operation` без проверки состояния) |
Attempt в `executing`/`may_have_been_sent`, затем принята N+1 либо cancel |
ожидается: Operation остаётся нетерминальной до классификации → факт:
`superseded|true` / `cancelled|true`, `pipeline_api.operation_status`
показывает то же, Attempt `executing`. В авторском случае `classification`
Attempt доходит до `succeeded`, а Operation остаётся `superseded` | UNKNOWN
не выглядит как отказ или отсутствие эффекта на уровне публичного статуса
(THREAT-MODEL, строка 53) | `operation_after_supersede`,
`operation_after_cancel` | см. ниже.

Черновик контракта SecureWorkload (R3) отменяет только не dispatched
Operation. В Go-ядре `Superseded` и `CancelRequested` — флаги, отдельные от
`State`. Исправление: держать supersede/cancel признаком в admission-строке.
Терминальным делать только Operation без отправленных неразрешённых Attempt,
остальные переводить в `indeterminate` с признаком supersede. Тест: оба
порядка (marker/supersede), статус до и после классификации.

AD-06 | Low (P3) | confirmed, известное ограничение `001` | у
`pipeline_writer` остаётся `INSERT` на `pipeline_audit.effect_receipts`;
`001` R2 | worker в `executing` сам вставляет receipt `absence_proven`,
шагает в `failed_no_effect` и предлагает Attempt 2 | `00000` на всех шагах |
«нет слепого повтора» в PB-02 держится против дублирования вызова, но не
против скомпрометированного worker. Он и так держит mutate-credentials и
может отправить запрос дважды | `receipt_retry` | в handoff/README сузить
формулировку. В усиленном профиле требовать для повтора evidence Witness
`no_effect_proven` или receipt через узкий API.

**Не замечания.**
- Единственная голова на Deployment/container внутри одного owner держится
  на historical UNIQUE `accepted_intents`, в который входит revision.
  Ревизии каждого потока начинаются с 1, поэтому второй поток отказывает
  `23505`. Это побочный эффект; лучше зафиксировать явно (UNIQUE цели в
  `heads` или текст контракта). Две области разных owner на одном
  namespace по-прежнему делят Deployment через binding/absent.
- `attempt_row` при reserve/marker повторяет `check_plan`, но не
  `check_guard`. `guard_row` защищает от будущей ошибки definer API
  полнее. Для симметрии можно вызвать `check_guard` и там.
- При отсутствующем плане `actor(purpose, NULL)` пропускает любого
  principal этой purpose. Отказ приходит позже из `check_plan`, это
  безопасно, но хрупко. Лучше отказывать сразу, если план не найден.

**Допущения.** Probe и повторы — исторический metadata-профиль на одноразовом
стенде. Go-adapter, Intake с DSSE, PEP/TLS pin и общий dispatch gate не
реализованы и не проверялись. Подпись в фикстуре Witness — SQL-запись, а не
криптография.

**Решения владельца, 23.10** (переданы пользователем).
- AD-01…AD-05 исправлять; AD-01 и AD-02 — до закрытия TI-01. AD-06 остаётся
  ограничением с точной формулировкой (ниже).
- TI-01 закрывается только после повторного ревью Claude: те же трассы плюс
  отрицательный тест и мутант на каждую находку.
- Сессии (вопрос Codex, [контракт, стр. 178](PLAN-ADMISSION-STORE-BOUNDARY-codex-2026-10-22.md)):
  план привязан к устойчивой идентичности цели, а не к сессии. Сессия — это
  короткоживущее полномочие для пары (worker, claim epoch). Её выдаёт
  coordinator/platform-роль, проверка идёт при маркере и на PEP. Истёкшая
  сессия или смена epoch запрещают новую отправку, но не убивают план.
  Второй план той же ревизии отвергнут.
- AD-05: допуск (`superseded`/`cancelled` запрещает новые Attempt) отделён
  от исхода. Исход открыт, пока есть Attempt `may_have_been_sent` без
  классификации; публичный статус в это время — Progressing или
  неопределённый, не отказ.
- AD-01: запись в `pipeline_security.*` отозвать у `pipeline_writer`.
  `artifact_authorizations` создаёт только отдельная роль Authorizer через
  процедуру, которая записывает результат проверки DSSE по закреплённому
  bundle `release_authority`.
- AD-02: глобальный fence переключает только coordinator/platform. Worker
  области A не может задеть план области B.
- AD-04: `proposed → denied` при сохранённом deny; `reserved → cancelled` с
  типизированной причиной до маркера (`AuthorizationExpiredBeforeDispatch`,
  §6.2 контракта SecureWorkload).

**Уточнения ревьюера к решениям.**
1. В план записывать только устойчивую идентичность кластера (в историческом
   профиле — `cluster_identity_id` + owner/scope, в новой базе —
   `PhysicalClusterID`). `roster_version` и incarnation сверять при
   маркере/consume, как в DG-29/DG-30. Если записать их в сам план, смена
   roster снова убьёт ревизию — тот же AD-03. В цепочке operationstore
   `physical_clusters`/roster нет, они есть только в отдельном SQL-ядре gate.
2. Authorizer — отдельная роль и отдельная purpose в реестре, не
   `pipeline_writer`. В историческом профиле `pipeline_writer` и есть роль
   Controller, поэтому «Controller» из решения сюда не подходит. SQL не
   проверяет DSSE: процедура записывает результат Go-проверки по образцу
   `evidence_signature_checks`.
3. В историческом профиле fence глобальный; scoped claim/lease — TARGET новой
   базы. Минимум для `007`: отозвать у runtime запись `executor_epochs` и
   `executor_fence`, смену эпохи сделать coordinator-capability. Продление
   lease только своей области требует scoped lease: его нужно либо
   реализовать в admission, либо явно отложить.
4. Формулировка AD-06. Оговорка про UID/`resourceVersion` верна только для
   owned Update; Create условен отсутствием объекта. Предлагаемый текст:
   > Доказательство отсутствия эффекта по окончательному отказу сервера
   > доверено Executor; Witness его не подтверждает. Захваченный Executor
   > может открыть повтор того же Effect. Повтор остаётся условной записью:
   > owned Update — по UID/`resourceVersion`, Create — только при отсутствии
   > объекта. Поэтому применится не более одного из запросов, и только к
   > неизменённой цели. Полностью ограничение закрывается вместе с completion
   > proof (B09): наблюдение Witness «`resourceVersion` не изменился» само не
   > исключает позднего применения ушедшего запроса.

**Повторное ревью.** Трассы `forged_authorization`, `fence_by_worker`,
`session_expiry`, `epoch_change`, `deny_dead_end`, `reserved_dead_end` и
`operation_after_*` превращаются в оракулы с ожидаемым исходом. Проверить:
- продолжение плана новым worker с новой сессией после истечения сессии и
  после failover;
- статус Operation до и после классификации;
- мутант Codex на каждую находку.

**Следующие владельцы.** Codex — AD-01, AD-02, AD-03, AD-05, AD-04 и текст
AD-06 в handoff/README. Claude — повторное ревью по диффу.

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

---

**Повторное ревью `c9d06a2`: AD-01, AD-02 (`008`).** 23.10.2026. Прочитаны
[`008_admission_authority.sql`](../sql/operationstore/008_admission_authority.sql),
runner `admission_authority.py` и [handoff](HANDOFF-codex-admission-authority-2026-10-23.md).
Файлы Codex не менялись.

Повтор авторского runner'а на `c9d06a2` (PostgreSQL 18.6, тот же digest):
exit 0, 97 с. RED на `007` 2/2, GREEN 15/15, mutants 4/4, регрессия 55/55,
отказ установки без `007` — 1/1 (`23514`). Совпадает с handoff
([repro-008](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-008/run.json)).

```sh
python3 -I -B handoff/REVIEW-claude-plan-admission-2026-10-23-evidence/probe-008.py . <новый каталог>
```

Exit 0, 16 с, cleanup — true, исходники до и после совпали
([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-008-run1/run.json)).
Трассы AD-01/AD-02 первого ревью здесь — оракулы.

| Измерение | Результат |
|---|---|
| Worker вставляет `evidence_objects` и `artifact_authorizations` (трасса AD-01) | `42501` на обеих таблицах |
| Worker A продлевает lease и переключает fence (трасса AD-02); затем область B создаёт Effect | `42501`, `42501`; Effect B — `00000` |
| Каталог worker | `pipeline_security.*`, `evidence_objects`, `executor_*` — записи нет; остались receipts (AD-06), audit/budget/research |
| Каталог Authorizer и coordinator | прямых записей нет, EXECUTE только своего API |
| Authorizer области B записал release; intent области A ссылается на него | доходит до `executing` |
| Новый intent ссылается на авторизацию фикстуры без `release_checks` | доходит до `executing` |
| Запись со сроком 11 мин / 4 с | `23514` / `00000` |
| После истечения 4 с: reserve; повторная запись того же конверта | `23514 guard artifact authorization mismatch`; `23505` (UNIQUE `artifact_signature_evidence`) |
| Coordinator, зарегистрированный в области A, делает `advance` | `00000`; seal-план области B больше не создаёт Effect (`23514`) |

**Статус.** AD-01 исправлен в части записи: авторизацию создаёт только
Authorizer. Использование авторизации при этом не привязано к области (AU-01),
поэтому AD-01 в формулировке владельца («по закреплённому bundle») ещё не
закрыт. AD-02 для worker исправлен. Текст AD-06 в handoff принят.

AU-01 | High (P1) | confirmed | `007` `admit_intent` и `check_guard`: `008`
их не меняет; `release_checks.scope_id` при использовании не сверяется |
авторизация, записанная Authorizer области B по закреплённому bundle B,
используется intent области A; отдельно — авторизация фикстуры без
`release_checks` | ожидается: intent области A принимает только авторизацию
Authorizer A по текущему закреплённому bundle A → факт: обе трассы доходят
до `executing` | закрепление `release_authority` на область (решение
владельца по AD-01) | `cross_scope_authorization`, `legacy_authorization` |
исправление:
- `admit_intent` требует строку `release_checks` с областью intent и текущим
  закреплением bundle, `check_guard` повторяет проверку области;
- исторические авторизации без проверки отклоняются либо проходят явную
  квалификацию оператором;
- мутанты: снять проверку области; снять требование `release_checks`;
- позже записывать в `release_checks` цель из predicate (cluster, namespace,
  Deployment, container, request) и сверять её с intent — это часть
  Go-verifier.

AU-02 | Medium (P2) | confirmed | `008:95` (`not_after ≤ now + 10 мин`), intent
ссылается на одну неизменяемую авторизацию, UNIQUE
`artifact_signature_evidence(artifact_digest, signer_id,
signature_bundle_digest)` | срок записи истёк; тот же конверт DSSE проверен
повторно | ожидается: подписанный release живёт до своего `notAfter` и смены
доверия, либо перепроверка не требует новой ревизии → факт: через ≤ 10 мин
ревизия умирает. Тот же конверт больше нельзя записать (`23505` вместо
типизированного отказа). Восстановление — только новая подпись release
authority и новая ревизия intent, то есть по R5 новый запрос через Git |
живучесть, тот же класс, что AD-03: пауза gate, очередь или failover дольше
10 мин требуют перевыпуска | `authorization_lifetime` | варианты:
1. `valid_until` = проверенный `notAfter` (в пределах срока signer). Отзыв
   работает через trust epoch и lockdown, которые `check_guard` уже
   проверяет; добавить статус signer.
2. Оставить короткую свежесть проверки, но разрешить перепроверку того же
   конверта новой строкой check, а intent связывать с идентичностью
   release, а не с одной записью проверки.

AU-03 | Low (P3) | confirmed | `008:118–153`; `principals.scope_id NOT NULL` |
coordinator, зарегистрированный в области A, переключает глобальный fence |
запись в реестре выглядит как полномочие одной области, а действие
глобальное: seal-план области B отказывает. Пока не исправлен AD-03, каждое
`advance` убивает ревизии всех областей | `coordinator_scope` | оформить
coordinator как platform-principal без области (или с выделенной platform
scope) и сказать об этом в контракте. Scoped epochs — TARGET.

**Следующие владельцы.** Codex — AU-01 (до закрытия AD-01), AU-02 вместе с
AD-03, AU-03 в документации. Затем AD-03, AD-05, AD-04. Claude — повтор тех
же трасс.

---

**К вопросу Codex владельцу о `proposed → cancelled` до маркера** (WIP AD-05).
Это технический разбор для решения, а не само решение.

Трасса на `c9d06a2`: срок авторизации истёк, пока Attempt была в `proposed`.
После этого Guard не может записать даже `deny`: `record_admitted_guard`
вызывает полный `check_guard` для любого вердикта и отвечает
`23514 guard artifact authorization mismatch`. Attempt остаётся в `proposed`,
и выхода у неё нет ни в `denied`, ни в `cancelled`
([probe](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-deny-after-expiry.py),
[результат](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-deny-run1.json)).

**Безопасность.** У `proposed` `dispatch_status = 'not_committed'`, маркера и
потреблённого разрешения нет. Отмена здесь не может скрыть отправленный
запрос. Единственная граница, после которой отмена запрещена, —
`may_have_been_sent`. `001` уже допускает `reserved → cancelled` по той же
причине, а `proposed` наступает раньше. Переход безопасен, если разрешён
только при `not_committed` и с типизированной причиной
(`AuthorizationExpiredBeforeDispatch`, `SessionExpired`, `OperationSuperseded`).

**Зачем он нужен для AD-03.** Решение по сессиям связывает Guard allow с
сессией конкретного worker (`session_digest`), а `guard_decisions` уникален по
`attempt_id`. Если failover случится после записи allow, но до reserve,
reserve отклонится по сессии, а новый Guard для этой Attempt записать
нельзя. Без `proposed → cancelled` Attempt застревает, а с ним база `001`
разрешает новую Attempt после `cancelled/not_committed`, и план продолжается
с новой сессией.

**Цена.** Это изменение общего автомата: Go-диаграмма 09, триггер
`enforce_attempt_fsm` (замена функции отдельной миграцией, файл `001` не
трогать), тесты и модели, где есть FSM Attempt. Вне этой пары переходов
автомат не менять.

**Отдельно от FSM.** `deny`/`noop` должны записываться с привязкой к
Attempt и области, но без требования действующего allow-контекста
(авторизация, свежая observation, живая сессия). Эти условия нужны для
allow. Иначе отказ невозможно записать именно тогда, когда контекст
испортился.

---

**Повторное ревью `dd49417`: AU-01…AU-03 (`009`).** 26.10.2026. Прочитаны
[`009_release_authorization_scope.sql`](../sql/operationstore/009_release_authorization_scope.sql),
runner `release_scope.py` и [handoff](HANDOFF-codex-release-scope-2026-10-26.md).
По сравнению с WIP, который я проверял 25.10, переменная переименована в
`approval` и добавлена очистка фактических ACL через `aclexplode`. Этот обход
ACL Codex нашёл сам.

Повтор на `dd49417` (PostgreSQL 18.6, тот же digest): `release_scope.py` —
exit 0, 153 с: RED на `008` 3/3, GREEN 17/17, mutants 6/6, регрессия 70/70.
`install_probe.py` и `acl_probe.py … denied` — exit 0
([repro-009](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-009/run.json)).

```sh
python3 -I -B handoff/REVIEW-claude-plan-admission-2026-10-23-evidence/probe-009.py . <новый каталог>
```

Exit 0, 24 с, cleanup — true, исходники до и после совпали; все 12 оракулов
выполнены ([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-009-run1/run.json)).

| Оракул | Результат |
|---|---|
| AD-01: worker пишет `evidence_objects` / `artifact_authorizations` | `42501` / `42501` |
| AD-02: worker продлевает lease / трогает fence | `42501` / `42501` |
| AU-03: workload-coordinator области A, `advance` | `42501 global platform coordinator required` |
| Область B после этого создаёт Effect | `00000` |
| AU-01: intent A с release области B / с авторизацией фикстуры | `23514 release verification scope mismatch` / `… missing` |
| AU-01: intent A со своей записью | `00000` |
| AU-02: запись со сроком 11 мин | `00000` |
| AU-02: подписанный срок истёк, затем reserve | `23514` |
| Положительная вертикаль области A до маркера | `00000` |

**Статус.** AU-01, AU-02 и AU-03 закрыты. Вместе с ними закрыт и AD-01 в
формулировке владельца: авторизацию создаёт только Authorizer области, а
используется она только в своей области по текущему закреплению. AD-02
закрыт для worker. Глобальный fence остаётся историческим, но переключает
его только зарегистрированный platform coordinator.

Наблюдения, не блокирующие:
- **Откат закрепления.** После смены закрепления v1 → v2 → v1 записи
  v1 снова проходят reserve (`pin_aba`). Таблицу меняет только оператор,
  поэтому это его граница. Лучше сделать `bundle_version` монотонным
  (триггер на рост) либо хранить поколение закрепления.
- **Повторная запись конверта.** Тот же проверенный конверт под новым id
  даёт `23505` вместо типизированного отказа (`same_envelope`). После смены
  trust epoch или закрепления перепроверить тот же конверт нельзя: нужна
  новая подпись и новая ревизия. Codex явно отнёс этот цикл к TARGET Go;
  достаточно вернуть типизированный отказ.

**Осталось до закрытия TI-01:** AD-05 (WIP `010`), AD-03 и AD-04, а также
ответ владельца по `proposed → cancelled`.

---

**Приёмка `9a3d123`: AD-05 (`010`).** 26.10.2026. Ветка
`codex/operation-outcome-20261026`. Объём, как указан в
[handoff](HANDOFF-codex-operation-outcome-2026-10-26.md), — `git diff
f0b1b1e..9a3d123`. Прочитаны `010_operation_outcome.sql`, runner
`operation_outcome.py`, workflow и изменённые документы. По сравнению с WIP
`283a811` поведение `010` не менялось: добавлены комментарии и убрана
неиспользуемая переменная. Предварительная проверка WIP — в
[сообщении Codex](MESSAGE-claude-to-codex-operation-outcome-wip-2026-10-26.md).

Повтор шёл на дереве `9a3d123`, распакованном через `git archive`
(PostgreSQL 18.6, тот же digest). `operation_outcome.py`: exit 0, 161 с.
RED на `009` 2/2, GREEN 26/26, мутанты поведения и прав 7/7, отказы установки
3/3, мутанты установки 3/3, регрессия 85/85
([repro-010](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-010/run.json)).
actionlint 1.7.12 в контейнере — exit 0. Manifest evidence Codex — 7/7,
архив — 580/580 хешей. Current gate не повторялся: diff не меняет Go-код.

```sh
python3 -I -B handoff/REVIEW-claude-plan-admission-2026-10-23-evidence/probe-010.py <дерево 9a3d123> <новый каталог>
```

Exit 0, cleanup — true, исходники до и после совпали; все 16 оракулов
выполнены ([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-010-run1/run.json)).
Первые две строки — мои трассы AD-05 из ревью `007`.

| Оракул | Результат |
|---|---|
| Маркер, затем N+1: Operation и `operation_status` | `indeterminate`, `terminal_at` пуст, `OutcomePendingClassification` |
| Маркер, затем cancel: Operation и `operation_status` | то же |
| Новая Attempt после supersede / cancel | `23514 intent revision is not current` / `… operation is not active deploy` |
| Классификация Witness после закрытия | `succeeded`, терминальная |
| Закрытие и `failed_no_effect` | `cancelled`, терминальная; повтор `23514` |
| Без закрытия `failed_no_effect` | снова `active`; безопасный повтор `00000` |
| Ревизии 2 и 3 при отправленной ревизии 1 | ревизия 1 остаётся `indeterminate` |
| Владелец возвращает закрытую Operation в `active` | `23514 operation admission is closed` |
| Открытая финализация держит голову потока | `55P03`; после ROLLBACK статус `indeterminate` |

Оракулы проверены на пяти поведенческих мутантах Codex
([summary](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-010-mutants/summary.json)).

| Мутант | Нарушено оракулов из 16 |
|---|---|
| Нет проекции при закрытии | 8 |
| UNKNOWN без приоритета | 6 |
| Нет обновления после классификации | 4 |
| Finalizer без блокировки родителей | 1 (голова потока) |
| Закрытую можно активировать | 1 (`operation admission is closed`) |

Два ACL-мутанта ловит фикстура Codex с прямыми и default grants; это видно в
повторе выше. В моём каталоге ни у одной роли, кроме владельца, нет прямой
записи в `operations`, `effect_attempts` и `operation_closures`.

**Статус.** AD-05 закрыт в формулировке владельца. Закрытие допуска
(`superseded`/`cancelled`) запрещает новую работу и хранится отдельно от
исхода. Пока есть возможно отправленная неклассифицированная Attempt,
публичный статус — `indeterminate`, а не отказ. Классификация задаёт исход в
той же транзакции. Приёмка относится к `9a3d123` в ветке Codex; в main `010`
пока не влит.

Наблюдения, не блокирующие (переданы Codex через пользователя, подробно в
сообщении выше):
- **Защита от возврата из терминального состояния.**
  `refresh_operation_outcome` вернёт терминальную Operation в нетерминальное
  состояние, если проекция так скажет. В коде это недостижимо, но мутант без
  проекции показал `cancelled → active` и повтор. Предлагаю отказ `23514` при
  `OLD.terminal_at IS NOT NULL` и нетерминальном новом состоянии.
- Worker один доводит UNKNOWN до терминального `attention_required`; это
  стоит написать в handoff.
- Cancel после успеха записывает закрытие и увеличивает `state_version`.
- Закрытие до маркера получает код `AdmissionClosedAfterClassification`.
- Для непустого хранилища нужен backfill, либо явное ограничение.
- Проекция `succeeded` опирается на один item в плане.
- После закрытия до маркера Attempt остаётся `reserved` (это AD-04).

**Осталось до закрытия TI-01:** AD-03 и AD-04 (ждут ответа владельца по
`proposed → cancelled`), затем слияние веток Codex в main.

---

**Ревью `d20a07d`: `011` (owner `search_path` и OID ролей).** 26.10.2026.
Ветка `codex/admission-hygiene-20261026`. Объём, как указан в
[handoff](HANDOFF-codex-authority-hygiene-2026-10-26.md), — `git diff
c917036..d20a07d`. Это исправления по
[проверке внешнего разбора](CHECK-claude-external-review-2026-10-26.md).
Прочитаны `011_authority_hygiene.sql`, runner `authority_hygiene.py`, workflow
и новая таблица угроз в [модели угроз](THREAT-MODEL-2026-10-22.md).

Повтор шёл на дереве `d20a07d`, распакованном через `git archive`
(PostgreSQL 18.6, тот же digest). `authority_hygiene.py`: exit 0, 180 с.
RED на `010` 4/4, GREEN 7/7, мутанты 7/7, проверки установки 4/4,
регрессия `001–011` 111/111
([repro-011](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-011/run.json)).
actionlint 1.7.12 — exit 0. Manifest evidence Codex — 6/6, архив — 737/737
хешей.

```sh
python3 -I -B handoff/REVIEW-claude-plan-admission-2026-10-23-evidence/probe-011.py <дерево d20a07d> <новый каталог>
```

Exit 1, cleanup — true, исходники до и после совпали. Выполнены 7 из 8
оракулов ([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-011-run1/run.json)).

| Оракул | Результат |
|---|---|
| Запрос внешнего автора: SECURITY DEFINER без `pg_temp` | пусто |
| Все функции схем `pipeline_*`: `pg_catalog` первым, `pg_temp` последним | **нарушен**: 2 из 63 (HY-01) |
| TEMP у runtime LOGIN в клоне после bootstrap | нет ни у одного |
| Вертикаль: TEMP возвращён, 212 имён подменены | исход `succeeded`, cancel `00000` |
| Штатный `admit_worker_b` переименован | `42501` |
| Пересоздан под тем же именем с `pipeline_writer`: Effect / сессия | `42501` / `42501` |

Мутант Codex `actor_name_only` ломает оракул «пересозданная роль не может
создать Effect»
([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-011-mutants/actor_name_only.run.json)).

HY-01 | Low (P3) | confirmed | `011:98` (`p.proowner='pipeline_owner'`) и
`owner_paths` в runner | Две функции схем `pipeline_*` принадлежат `postgres`:
`pipeline_core.enforce_attempt_fsm()` (`001`) и
`pipeline_audit.stamp_evidence_received_at()` (база). Цикл `011` и проверка их
не обходят; у обеих осталось `search_path=pg_catalog`. | Обе — триггерные
функции без SECURITY DEFINER, к таблицам без схемы не обращаются: FSM
сравнивает только `OLD`/`NEW`. Сейчас это не эксплуатируется. Но они
срабатывают внутри definer API с правами владельца, то есть это ровно тот
класс, который закрывает `011`. | Исправление: обходить все функции схем
`pipeline_*` независимо от владельца (можно также передать эти две
`pipeline_owner`) и так же проверять в runner. Добавить мутант с нынешним
фильтром по владельцу. `011` ещё не влита и не принята, поэтому её можно
поправить на месте.

**Статус.** Находка 2 внешнего разбора (регистрация по имени) закрыта для
`pipeline_admission`: регистрация и platform registry проверяют имя и OID,
пересоздание и переименование закрывают доступ. `aprime_gate` записан как
ограничение. Находка 1 (`pg_temp`) закрыта для 61 функции `pipeline_owner`;
HY-01 остаётся открытой, исправление небольшое.

Наблюдение, не блокирующее: после явной перерегистрации оператором (новый
`role_oid`) новой роли переходят и записи, привязанные к имени: сессии, runs,
observations, release checks. Трасса это показывает. Стоит одной строкой
написать в handoff, что перерегистрация переносит эту историю.

**Повтор `6e64b8b`: HY-01.** 26.10.2026. Отдельный diff — `7423854..6e64b8b`;
`7423854` только вливает это ревью. Цикл `011` и проверка `owner_paths` теперь
обходят все функции пяти схем независимо от владельца. Добавлен мутант
`pipeline_owner_only` с прежним фильтром. Владение функциями и GRANT не
менялись. Отдельно Codex поменял stand своего runner: stderr runtime-сессий
сливается в stdout внутри контейнера. До этого Docker мог доставить текст
ошибки после маркера SQLSTATE. Такой сбой даёт ложное падение, а не ложный
успех: оракулы берут SQLSTATE и сообщение из самого маркера. Поэтому прежние
приёмки от него не зависят.

Повтор на дереве `6e64b8b`: `authority_hygiene.py` — exit 0, 166 с. RED 4/4,
GREEN 7/7, мутанты 8/8, установка 4/4, регрессия 111/111
([repro-011-hy01](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-011-hy01/run.json)).
Manifest `acceptance-hy01` — 6/6, архив — 629/629 хешей. `probe-011.py`:
exit 0, все 8 оракулов выполнены, 63 функции из 63 с `pg_catalog` первым и
`pg_temp` последним
([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-011-run2/run.json)).
Мутант с возвращённым фильтром по владельцу ломает этот оракул ровно на
`enforce_attempt_fsm()` и `stamp_evidence_received_at()`
([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-011-mutants/pipeline_owner_only.run.json)).

**Статус.** HY-01 закрыта, `011` принята на `6e64b8b`. Закрыты обе
SQL-находки внешнего разбора: `pg_temp` во всех функциях схем `pipeline_*`
(TEMP отзывается bootstrap'ом в каждой базе) и регистрация по OID в
`pipeline_admission`. Ограничения записаны в handoff: `aprime_gate` и перенос
истории при явной перерегистрации. В main `011` пока не влита.

**Осталось до закрытия TI-01:** AD-03 и AD-04 (`012` в
`codex/attempt-session-20261026`) и ответ владельца по `proposed → cancelled`,
затем слияние веток Codex в main.

---

**Решение владельца, 26.10: `proposed → cancelled` до маркера (AD-03/AD-04).**
Передано пользователем.
1. Переход разрешён, только если `dispatch_status = 'not_committed'` и у
   Attempt нет reservation, marker и use. Всё проверяется под теми же lock,
   что и reserve.
2. Причина типизирована: `SessionExpiredBeforeReserve`,
   `EpochChangedBeforeReserve`, `GuardAllowExpiredBeforeReserve`,
   `AuthorizationExpiredBeforeDispatch`, `OperationCancelled`. SQL сам
   проверяет предикат причины по часам и эпохе БД.
3. Вызывает только coordinator/platform-capability.
4. Технические причины разрешают новую Attempt со свежими сессией и Guard.
   `OperationCancelled` новые Attempt запрещает. Старый allow не
   переиспользуется.

Go FSM, `09-effect-attempt-state.mmd` и SQL FSM меняются в одном срезе;
`effect.Replay` должен принимать такой журнал. Обязательны трассы
`deny_dead_end`, `reserved_dead_end`, `allow_expired_before_reserve`,
`session_expired_before_reserve` и гонка cancel/reserve в обоих порядках.
Обязательны также отказы при маркере, при ложной причине и при устаревшей
эпохе, а ещё мутант без проверки `not_committed`.

**Сверка с WIP `d4a1d1f`.** Checkpoint Codex закоммичен в 18:02, то есть до
этого решения. В нём `proposed → cancelled` нет, отмена возможна только из
`reserved` (`012_attempt_sessions.sql`, `finish_admitted_attempt`; ветка
`codex/attempt-session-20261026`, в main ещё нет). Это предварительное чтение кода, прогонов пока
не было. Ниже то, что расходится с решением или требует уточнения.

**Уточнения ревьюера.**
1. **`RecoveryBeforeDispatch` без предиката.** В WIP для этой причины
   `justified:=TRUE`, вызывает её worker. Это противоречит п. 2. Причину
   нужно убрать или привязать к сохранённому факту. Для живучести она не
   нужна: TTL Guard и сессии не больше 600 000 мс (`record_admitted_guard`,
   `issue_admitted_session`). Поэтому у любой застрявшей неотправленной
   Attempt не позже чем через 10 минут становится истинным предикат
   `GuardAllowExpired…` или `SessionExpired…`, а failover сразу даёт
   `EpochChanged…`. Пять причин не возвращают тупик AD-04, они только
   задерживают восстановление на срок TTL.
2. **`AuthorizationExpiredBeforeDispatch` — техническая причина или
   конечная?** П. 4 запрещает новые Attempt только для `OperationCancelled`.
   Но принятый §6.2 п. 3 контракта (V3-01, а также EA-03 в
   [ревью ядра](REVIEW-claude-core-effect-2026-10-08.md)) требует другого:
   истечение до маркера завершает Operation отказом `AuthorizationExpired`,
   повтор возможен только новым request ID. WIP так и делает: пишет закрытие
   и `result_code`. На практике новая Attempt в той же ревизии allow не
   получит, ведь intent ссылается на истёкшую авторизацию, а новая
   авторизация требует новой ревизии. Предлагаю читать решение в согласии с
   контрактом. Конечные причины — `OperationCancelled` и
   `AuthorizationExpiredBeforeDispatch`; технические — Session, Epoch и
   GuardAllow. **Это нужно подтвердить у владельца.**
3. **Supersede.** В WIP есть `OperationSupersededBeforeDispatch`, в решении
   её нет. Без неё `proposed` у вытесненной Operation отменяется только после
   TTL и с технической причиной. Журнал тогда говорит «можно повторить», хотя
   `010` новые Attempt уже запрещает. Предлагаю оставить её конечной
   причиной с предикатом «закрытие с `reason='superseded'`». Тоже на
   подтверждение.
4. **Кто вызывает.** В WIP `finish_admitted_attempt` вызывает
   `actor('worker', scope)` для всех выходов, включая `reserved → cancelled`.
   Предлагаю применить п. 3 ко всем выходам в `cancelled`, из `proposed` и
   из `reserved`. `denied`/`noop` по сохранённому вердикту может оставаться
   у worker: там нет выбора. Coordinator области A не отменяет Attempt области
   B; platform может отменять в любой области, как и при выдаче сессий.
5. **Причина привязана к исходному состоянию.** `*BeforeReserve` допустимы
   только из `proposed`, `*BeforeDispatch` — только из `reserved`. Это нужно
   закрепить CHECK в `attempt_terminations`, чтобы журнал точно называл
   место остановки.
6. **«Устаревшая эпоха».** Читаю это как fencing самого вызывающего. API
   отмены принимает `expected_epoch`, как `issue_admitted_session`, и
   отказывает при несовпадении с `executor_fence` или истёкшем lease. Это не
   то же самое, что предикат `EpochChangedBeforeReserve`: тот сравнивает
   эпоху привязки Attempt.
7. **П. 1 в историческом профиле.** Условия такие: `state = 'proposed'`,
   `dispatch_status = 'not_committed'`, `dispatched_at IS NULL` и ни одной
   строки этой Attempt в `budget_reservations`, `effect_receipts` и
   `cooldowns`. Порядок lock тот же, что у reserve в
   `step_admitted_attempt`: `lock_operation_context(plan)`, затем
   `effect_attempts … FOR UPDATE`. В WIP он уже такой.
8. **Go.** В Go `GuardAllow` и есть reserve (`ReservationRef`). Поэтому
   SQL-состояние «allow записан, reserve нет» в Go остаётся `Proposed`, и
   журнал отмены выглядит так: `begin`, затем `advance(cancel_before_dispatch,
   CancellationRecord)`. `retryEligible` уже принимает `Cancelled` +
   `NotCommitted`. Различие конечных и технических причин остаётся за
   вызывающим и SQL, как сказано в комментарии `BeginAttempt`.
   `TestTransitionsMatchCanonicalDiagram` не даст поменять Go без диаграммы.

**Оракулы повторного ревью `012`.** Каждый с ожидаемым исходом; к каждой
находке нужен мутант Codex.

| Трасса | Ожидание |
|---|---|
| `deny_dead_end`: allow-контекст истёк, Guard записал deny | `denied` (`GuardDenied`), новая Attempt отклонена |
| `reserved_dead_end`: reserve, Guard истёк | маркер `23514`; отмена `GuardExpiredBeforeDispatch` → `cancelled`; новая Attempt с новыми сессией и Guard доходит до `executing` |
| `allow_expired_before_reserve` | reserve `23514`; отмена coordinator'ом → `cancelled`; новая Attempt с новыми сессией и Guard → `executing` |
| `session_expired_before_reserve`, то же после failover (`EpochChanged…`) | как выше; план и digest не меняются |
| Гонка: reserve держит lock, затем отмена | отмена ждёт (`55P03` при NOWAIT); после commit отмена с `*BeforeReserve` отклонена |
| Гонка: отмена держит lock, затем reserve | reserve ждёт; после commit отклонён, Attempt `cancelled` |
| Отмена после маркера | `23514`, Attempt не меняется |
| Ложная причина (сессия жива, allow действует, эпоха та же) | `23514` |
| Устаревшая `expected_epoch` вызывающего | отказ |
| Worker или coordinator чужой области вызывает отмену | `42501` |
| `OperationCancelled` | `cancelled`; новая Attempt отклонена |
| Старый allow | новая Attempt без своего Guard не резервируется; Guard по `cancelled` Attempt не записывается |
| Мутант без проверки `not_committed` | ловится трассой «отмена после маркера» |
| Каталог (как в `011`) | новые функции принадлежат `pipeline_owner`, `pg_catalog` первым, `pg_temp` последним; EXECUTE только у назначенных ролей; coordinator зарегистрирован по OID |
| Go | `Replay` принимает `begin, cancel(Proposed)`, затем `begin` attempt-2; отклоняет отмену после dispatch; диаграмма и таблица FSM совпадают |

**Осталось до закрытия TI-01:** Codex реализует решение в `012`.
Подтвердить у владельца уточнения 2 и 3. Затем повторное ревью по таблице и
слияние веток Codex в main.

---

**Ответ владельца на уточнения, 26.10** (передан пользователем).
- `AuthorizationExpired*` — конечная причина. Operation переходит в
  `rejected`, повтор возможен только с новым request ID (контракт §6.2 п. 3).
  В этом WIP Codex верен.
- `OperationSuperseded` остаётся конечной причиной, как и
  `OperationCancelled`. SQL проверяет, что голова действительно перешла на
  ревизию N+1.
- Уточнения ревьюера 1, 4 и 5 приняты. `RecoveryBeforeDispatch` удалить.
  Отмену из `proposed` и `reserved` вызывает только coordinator/platform.
  `denied`/`noop` по записанному вердикту Guard остаются у worker. Причина
  привязана к исходному состоянию.
- Дополнение. У `reserved` тоже есть технические причины с правом повтора:
  `SessionExpiredBeforeDispatch`, `EpochChangedBeforeDispatch`,
  `GuardAllowExpiredBeforeDispatch`. Маркер заново проверяет сессию, эпоху и
  allow, поэтому без этих причин Attempt застрянет между reserve и маркером.
  Для симметрии из `proposed` добавляется конечная причина
  `AuthorizationExpiredBeforeReserve`. Отмена из `reserved` в той же
  транзакции снимает резерв и бюджет.

**Итоговая матрица причин.**

| Исходное состояние | Технические (новая Attempt со свежими сессией и Guard) | Конечные (новых Attempt нет) |
|---|---|---|
| `proposed` | `SessionExpiredBeforeReserve`, `EpochChangedBeforeReserve`, `GuardAllowExpiredBeforeReserve` | `AuthorizationExpiredBeforeReserve`, `OperationCancelled`, `OperationSuperseded` |
| `reserved` | `SessionExpiredBeforeDispatch`, `EpochChangedBeforeDispatch`, `GuardAllowExpiredBeforeDispatch` | `AuthorizationExpiredBeforeDispatch`, `OperationCancelled`, `OperationSuperseded` |

Имена в WIP отличаются: `ExecutorEpochChangedBeforeDispatch`,
`GuardExpiredBeforeDispatch`, `OperationCancelledBeforeDispatch`,
`OperationSupersededBeforeDispatch`. Нужно взять имена владельца.

**Что учесть при реализации.**
1. **`rejected` в исторической схеме нет.** CHECK
   `pipeline_core.operations.state` допускает `proposed`, `active`,
   `succeeded`, `failed`, `indeterminate`, `denied`, `noop`, `cancelled`,
   `superseded` и `attention_required`. В Go есть `OperationRejected`
   («profile refusal such as expired authorization»). WIP сейчас пишет
   закрытие `cancelled` и `result_code='AuthorizationExpiredBeforeDispatch'`.
   Отображение нужно выбрать явно: либо новая миграция расширяет CHECK, либо
   `rejected` выводится в проекции и `pipeline_api.operation_status` из
   сохранённой причины. Выбор описать в handoff. Оракул проверяет публичный
   статус `rejected` и то, что новая Attempt отклонена.
2. **Supersede проверяется по голове.** Предикат в WIP — «есть закрытие с
   `reason='superseded'`». Владелец требует проверять
   `pipeline_admission.heads`: ревизия потока больше ревизии плана.
   Отрицательный тест: пока голова на N, причина отклоняется.
3. **В admission-профиле бюджета нет.** Ни одна функция `007–012` не
   пишет `pipeline_core.budget_reservations`/`budget_accounts`, то есть reserve
   сейчас бюджет не резервирует, и проверка «бюджет снят» прошла бы впустую.
   Варианта два. Первый: `012` вводит резерв при reserve, а отмена переводит
   его в `released` и уменьшает `reserved_value` в той же транзакции; тогда
   нужен мутант без снятия. Второй: снятие бюджета явно остаётся TARGET и
   записывается ограничением в handoff. Резерв как состояние Attempt
   (`reserved → cancelled`) снимается в любом варианте. Отдельно я измерю, у
   кого остаётся прямая запись в бюджетные таблицы: bootstrap 12.09 даёт
   `pipeline_writer` `INSERT`/`UPDATE` на них.

**Дополнительные оракулы повторного ревью `012`** (к таблице выше).

| Трасса | Ожидание |
|---|---|
| `reserved`: истекла сессия, затем новая Attempt | маркер `23514`; отмена `SessionExpiredBeforeDispatch` → `cancelled`; новая Attempt → `executing` |
| `reserved`: failover, затем новая Attempt | то же с `EpochChangedBeforeDispatch` |
| `reserved`: истёк allow, затем новая Attempt | то же с `GuardAllowExpiredBeforeDispatch` |
| `proposed`: истекла авторизация | `AuthorizationExpiredBeforeReserve` → `cancelled`; Operation `rejected`; новая Attempt отклонена |
| Причина из чужого состояния (`*BeforeReserve` из `reserved` и наоборот) | отказ, Attempt не меняется |
| `OperationSuperseded`, пока голова на N | отказ; после N+1 → `cancelled` |
| Бюджет после отмены из `reserved` | резерв `released`, `reserved_value` уменьшен (вариант 1) либо ограничение в handoff (вариант 2) |
| Мутант: причина принимается из любого состояния | ловится трассой «причина из чужого состояния» |
| Мутант: технический отказ без проверки `not_committed` | ловится трассой «отмена после маркера» |

**Осталось до закрытия TI-01:** Codex реализует матрицу в `012`, затем
повторное ревью по обеим таблицам и слияние веток Codex в main.

---

**Ревью `97e3a56`: `012` (AD-03/AD-04, первое решение владельца).** 27.10.2026.
Ветка `codex/attempt-session-20261026`. Объём, как указан в
[handoff](HANDOFF-codex-attempt-sessions-2026-10-26.md) (в ветке), — `git diff
ce202a7..97e3a56`; полный срез — `6e64b8b..97e3a56`. Прочитаны изменения
`012_attempt_sessions.sql` (новый `cancel_proposed_attempt`, замена
`enforce_attempt_fsm`, проверка `proposed` при записи Guard, UNIQUE сессии на
Attempt), Go (`attempt/state.go`, `effect/aggregate.go`, тесты), диаграмма 09
и runner. Коммит сделан до второго ответа владельца (записан выше,
`4041451`), поэтому сверяется с первым решением. Второй ответ ниже сведён
в список открытого.

**Повтор авторского прогона.** Дерево `97e3a56` распаковано через
`git archive`; PostgreSQL 18.6, тот же digest. `attempt_sessions.py`: exit 0,
344 с. RED 4/4, GREEN 57/57, мутанты 8/8, установка 3/3, регрессия `010`
21/21; cleanup и исходники не изменились
([repro-012](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-012/run.json)).
Go в `golang:1.26` (go1.26.10), без сети: `vet ./...`, `test ./...`,
`test -race` для `attempt` и `effect` — ok, `gofmt -l` пусто
([лог](REVIEW-claude-plan-admission-2026-10-23-evidence/go-012.txt)).
Go-мутант: удалить из `Transition` переход `Proposed + CancelBeforeDispatch`.
Его ловят оба теста, `TestTransitionsMatchCanonicalDiagram` и
`TestProposedCancellationReplay`. Общий gate `check-aprime.py` (Go 1.27.3) я
не запускал.

Кроме API Codex, `effect_attempts` меняют только Witness-финализация
`003`/`005` (только `succeeded`/`reconciled_absent`), `step_admitted_attempt`
(в его списке нет `cancelled`) и `finish_admitted_attempt`. Поэтому
расширение SQL FSM переходом `proposed → cancelled` старые API не открывает.
Прямой записи в `effect_attempts` у runtime-ролей нет (каталог ниже).

**Probe ревью.**

```sh
python3 -I -B handoff/REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012.py <дерево 97e3a56> <новый каталог>
```

Exit 0, 58 с, все 17 оракулов выполнены
([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012-run5/run.json)).
Прогоны 1–4 шли во время отладки probe: в run1 две Flow в одной базе
упёрлись в UNIQUE цели (ошибка fixture), run2–4 — подмножества итоговых
измерений.

| Оракул | Результат |
|---|---|
| Все 70 функций `pipeline_*`: `pg_catalog` первым, `pg_temp` последним; TEMP ни у одного runtime LOGIN | выполнен |
| `cancel_proposed_attempt`, `finish_admitted_attempt`, `issue_admitted_session` принадлежат `pipeline_owner`; EXECUTE на отмену только у `admit_coordinator_a/b` и `admit_platform` (все — `coordinator`) | выполнен |
| Нет прямой записи runtime-ролей в `attempt_terminations`, `attempt_sessions`, `session_grants`, `effect_attempts`, `kube_sessions`, `guard_decisions` | выполнен |
| allow истёк → reserve `23514 guard expired` → отмена coordinator'ом → Operation `active` → новая Attempt доходит до классифицированного `succeeded`; отменённая не меняется | выполнен |
| Причина из чужого состояния: `…BeforeDispatch` worker'ом из `proposed`, `…BeforeReserve` coordinator'ом и worker'ом из `reserved` | отказ, Attempt не меняется |
| Повтор после вытеснения ревизии; повтор после истечения авторизации | `23514` |

**Замечание.**

SE-01 | Medium (P2) | confirmed | `012`, `cancel_proposed_attempt`
(`EXISTS` по `budget_reservations` и `effect_receipts`); bootstrap 12.09
(`INSERT`, `UPDATE` на `budget_accounts`, `budget_reservations`,
`recovery_episodes`, `cooldowns` и `INSERT ON ALL TABLES IN SCHEMA
pipeline_audit` для `pipeline_writer`) @`97e3a56` | `admit_worker_a`
вставляет для `proposed` Attempt **области B** строку
`budget_reservations` (даже `released`) либо `effect_receipts`; сессия
Attempt истекает | ожидается: coordinator B отменяет её по
`SessionExpiredBeforeReserve`, и новая Attempt идёт дальше → факт: отмена
`23514 proposed cancellation has reservation/marker/use history`, новая
Attempt `23514 same-effect retry requires authoritative no-effect proof`.
Attempt остаётся `proposed`, Operation — `active`; выйти можно только новой
ревизией через intake. Собственный worker так же блокирует свою Attempt. |
решение 23.10 «worker области A не может задеть план области B» (AD-02) и
выход у недиспетчеризованной Attempt (AD-04) | `foreign_worker_blocks_cancel_*`,
`worker_blocks_cancel_*` | см. ниже.

Безопасность не нарушена: отправки нет, ложного исхода нет. Предикат
владельца «нет reservation/marker/use» верен. Проблема в том, что сами эти
факты runtime пишет напрямую. Каталог probe: `admit_worker_*` и
`opstore_writer` имеют `INSERT`/`UPDATE` на `budget_accounts`,
`budget_reservations`, `recovery_episodes`, `cooldowns` и `INSERT` на
`effect_receipts`. В `attempt_transitions` runtime не пишет. Ни одна функция
`007–012` в бюджетные таблицы не пишет, их только читает
`cancel_proposed_attempt`.

Исправление:
- отозвать у `pipeline_writer` и прочих runtime-ролей `INSERT`, `UPDATE`,
  `DELETE`, `TRUNCATE` на четыре таблицы `pipeline_core`. Если резерв бюджета
  появится (вариант 1 второго ответа), писать его через definer API;
- `effect_receipts`: AD-06 оставляет worker'у `INSERT`. Нужен `BEFORE INSERT`:
  receipt допустим только у Attempt с маркером (`dispatch_status <>
  'not_committed'`) и только от её привязанного worker
  (`attempt_sessions.login`/OID). Receipt без маркера отправка не порождает;
  её может вставить только писатель в обход PEP;
- тест: worker A и B получают `42501` на четыре таблицы, receipt по
  `proposed` или чужой Attempt — `23514`; мутанты возвращают grant и снимают
  проверку маркера.

Правка небольшая и ложится в тот же срез `012`: он ещё не принят, и второй
ответ владельца всё равно его меняет.

**Наблюдения, не блокирующие.**
- Точный replay записанной отмены после failover не возвращает версию: со
  старой эпохой `40001`, с новой `termination replay conflict`. Coordinator
  прежней эпохи огорожен, это безопасно. Стоит одной строкой упомянуть в
  handoff.
- У вытесненной Operation Attempt остаётся `proposed` (Operation уже
  `superseded|true`), пока не истечёт TTL. Затем её отменяют с технической
  причиной `SessionExpiredBeforeReserve`. Это закроет `OperationSuperseded`
  из второго ответа.
- `enforce_attempt_fsm` и `stamp_evidence_received_at` по-прежнему
  принадлежат `postgres`, как в HY-01: это invoker-триггеры, `search_path`
  у них исправлен.

**Второй ответ владельца в `97e3a56` не реализован** (ответ пришёл после
коммита). Probe фиксирует текущее поведение:

| Требование | Сейчас |
|---|---|
| Удалить `RecoveryBeforeDispatch` | другой worker той же области отменяет чужую `reserved` при живой сессии: `00000`, в доказательстве `RecoveryBeforeDispatch` |
| Отмена из `reserved` только coordinator/platform | coordinator получает `23514 cancellation requires proposed Attempt`; отменить может только worker через `finish_admitted_attempt` |
| `OperationSuperseded` по голове N+1 | `22023 unsupported` и до сдвига головы, и после |
| `AuthorizationExpiredBeforeReserve` | `22023 unsupported`; работает `…BeforeDispatch` |
| Operation `rejected` | `cancelled|true|AuthorizationExpiredBeforeDispatch` |
| Имена технических причин `reserved` | `ExecutorEpochChanged…`, `GuardExpired…` |
| Снятие бюджета при отмене `reserved` | резерв остаётся `reserved`, `reserved_value = 1` (строку вставил оператор: API бюджет не пишет) |
| CHECK «причина ↔ исходное состояние» для `reserved` | разделено только API; CHECK покрывает лишь `proposed` |

**Статус.** Первое решение владельца реализовано и воспроизведено: все
обязательные трассы, гонки в обоих порядках, отказы, мутант без
`not_committed`, Go FSM, диаграмма и Replay. AD-03 и AD-04 закрыть пока
нельзя. Открыты SE-01 и второй ответ владельца, включая выбор варианта по
бюджету. В main `012` не влита.

**Следующие владельцы.** Codex — второй ответ владельца и SE-01 одним
коммитом в той же ветке; Claude — повтор по diff, таблицам оракулов и
`probe-012.py`. Владелец — вариант по бюджету (рекомендую второй: TARGET и
ограничение в handoff).

---

**Решение владельца по бюджету, 28.10: вариант 2** (передано пользователем:
«принимаю решение 2»).
- При отмене `reserved` снятие бюджета (`budget_reservations` → `released`,
  уменьшение `reserved_value`) остаётся TARGET. Сейчас бюджет никто не
  резервирует: ни одна функция `pipeline_*` в бюджетные таблицы не пишет, а
  после SE-01 runtime-роли туда тоже не пишут.
- `012` записывает это в handoff как ограничение. Резерв как состояние
  Attempt (`reserved → cancelled`) снимается и в этом варианте.
- Если бюджет при reserve появится позже, это отдельный срез. В нём нужны
  definer API, снятие в той же транзакции, что и отмена, и мутант без снятия.

Оракул «бюджет после отмены из `reserved`» для повторного ревью: ограничение
записано в handoff, а у runtime-ролей и `PUBLIC` нет записи в четыре таблицы
use-fact. Фикстурный резерв после отмены остаётся `reserved`: это ожидаемо и
фиксируется как наблюдение (`probe-012b`, `observe_reserved_budget`).

**Предварительная проверка WIP `012`, 28.10.** См.
[сообщение](MESSAGE-claude-to-codex-attempt-sessions-wip-2026-10-28.md).
На снимке `probe-012b` даёт 26 из 26. Открыта SE-02 (Medium): истечение
авторизации без отменяемой Attempt не доводит Operation до `rejected`.

**Осталось до закрытия TI-01:** коммит Codex со вторым ответом, SE-01, SE-02
и ограничением по бюджету; повторное ревью; затем слияние веток Codex в main.

---

**Ревью `6f265ec`: checkpoint `012` (второй ответ владельца, SE-01).**
28.10.2026. Ветка `codex/attempt-session-20261026`. Handoff:
`handoff/HANDOFF-codex-cancellation-matrix-2026-10-28.md` в ветке. Объём —
`git diff 647ad1a..6f265ec`: `012_attempt_sessions.sql`, runner, комментарий
в `attempt/state.go`, заметка в диаграмме 09, `sql/operationstore/README.md`,
handoff и evidence. Исполняемые файлы байт в байт совпадают со снимком WIP
из [предварительной проверки](MESSAGE-claude-to-codex-attempt-sessions-wip-2026-10-28.md),
отличается только README. Codex сам называет коммит checkpoint'ом: SE-02 в
нём открыта.

**Повтор.** Дерево `6f265ec` распаковано через `git archive`.
- Runner `attempt_sessions.py`: exit 0, 412 с, PostgreSQL 18.6, тот же digest.
  Результат: RED 7, сценариев 72, мутантов 12, установка 4, регрессия `010`
  21. Cleanup и исходники не изменились. Всё совпадает с `latest-run.json`
  Codex ([repro](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-012-6f2/run.json);
  копии исходников из прогона не включены, их хэши — в `sources-omitted.sha256`).
- Go в `golang:1.26` (go1.26.10), без сети: `vet ./...`, `test ./...`
  (25 пакетов), `-race` для `attempt` и `effect` — ok, `gofmt -l` пуст
  ([лог](REVIEW-claude-plan-admission-2026-10-23-evidence/go-012-6f2.txt)).
  Go в коммите поменялся только в комментарии.
- `manifest.sha256` evidence Codex сходится. Общий gate `check-aprime.py` на
  этом коммите я не запускал.

**Probe ревью.**
- [`probe-012b.py`](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012b.py)
  на `6f265ec`: 26 из 26 оракулов, 54 с
  ([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012b-run1/run.json)).
  Оракулы: трассы SE-01, ACL use-fact (роли, `PUBLIC`, колонки), барьер
  receipt, CHECK причины, каталог. Таблица — в предварительной проверке.
- `probe-012.py` без изменений: выполнено 14 из 16 оракулов первого решения,
  затем остановка на `reserved_by_worker`
  ([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012-6f2-unchanged/run.json)).
  Две строки отличаются по замыслу второго ответа: worker теперь получает
  `42501 worker cannot cancel Attempt` вместо `22023`/`23514`. Остановка
  тоже ожидаема: `RecoveryBeforeDispatch` удалена, записи доказательства
  нет. Для этого коммита `probe-012.py` как оракул не используется.

**Сверка со вторым ответом** (таблица «Сейчас» из ревью `97e3a56`):

| Требование | `6f265ec` |
|---|---|
| Удалить `RecoveryBeforeDispatch` | удалена; `22023 reason does not match Attempt source state` |
| Отмена из `reserved` только coordinator/platform | `cancel_admitted_attempt`; worker `42501`, даже при случайном GRANT EXECUTE |
| `OperationSuperseded` по голове N+1 | до сдвига `23514`, после — `cancelled`, Operation `superseded` |
| `AuthorizationExpiredBeforeReserve` | есть; публичный статус `rejected` |
| Operation `rejected` | в `pipeline_api.operation_status`; хранится `cancelled` и точный `result_code`, CHECK `001` не меняется |
| Имена технических причин `reserved` | имена владельца, все шесть причин на каждое исходное состояние |
| Снятие бюджета при отмене `reserved` | вариант 2: TARGET, ограничение в handoff и README |
| CHECK «причина ↔ исходное состояние» | `termination_source_reason`; вставка владельцем в обход API — `23514` |

**SE-01 закрыта.** Запись в четыре таблицы use-fact отозвана у всех,
кроме владельцев, включая гранты на колонки. Receipt требует маркера и
текущего LOGIN/OID привязанного worker. Барьер берёт lock родителей раньше
Attempt. Других писателей `effect_receipts` в цепочке нет: в `001` и `004`
таблицу только читают. Мутанты Codex: `use_fact_grant`, `receipt_marker`,
`receipt_worker`.

**SE-02 открыта** и подтверждена на коммите тремя трассами `probe-012b`
(`observe_authorization_*`). Codex записал её в handoff как следующее
исправление в этом же срезе.

**Наблюдения, не блокирующие.**
1. SE-01 закрыта при установке. Bootstrap 12.09 выдаёт `pipeline_writer`
   `INSERT`/`UPDATE` на `budget_accounts`, `budget_reservations` и
   `cooldowns`, поэтому его перезапуск после `012` вернёт уязвимость. Так же
   устроено ужесточение `008` для записи в `pipeline_security`. Нужна одна строка в handoff или
   README: «bootstrap после `012` не перезапускать». Ещё лучше — проверка
   каталога в gate.
2. Точный replay отмены после failover я на этом коммите не перемерял. В
   `97e3a56` он давал `40001`/`termination replay conflict`; код этой ветки
   не менялся.

**Оракулы повторного ревью после исправления SE-02.**

| Трасса | Ожидание |
|---|---|
| Авторизация истекла до первой Attempt | API отказа на уровне Operation → `rejected\|true\|AuthorizationExpiredBeforeReserve`; новая Attempt отклонена |
| Техническая отмена, затем истекла авторизация | то же |
| Истекли и сессия, и авторизация; выбрана техническая причина | `23514`; конечная причина → `rejected` |
| Техническая причина при закрытии `cancelled` или при голове N+1 | `23514`, нужна конечная причина |
| Есть `proposed`/`reserved` Attempt | API Operation отклоняет; путь — `cancel_admitted_attempt` |
| Есть маркер (отправленная UNKNOWN) | API Operation отклоняет; исход не стирается |
| Worker, coordinator чужой области, устаревшая эпоха | `42501`, `42501`, `40001` |
| Мутанты: без приоритета; без проверки «нет живой Attempt»; без проверки маркера | каждый ловится своей трассой |
| Регрессия | все 72 сценария, 12 мутантов и `probe-012b` 26/26 |

**Статус.** Второй ответ владельца и SE-01 реализованы и воспроизведены.
Решение по бюджету записано. AD-03, AD-04 и TI-01 закрыть нельзя, пока
открыта SE-02. В main `012` не влита. Следующее ревью — по diff
`6f265ec..`, по таблице выше и `probe-012b` с оракулами SE-02.

---

**Ревью `8fe1d64`: SE-02 в `012`.** 28.10.2026. Ветка
`codex/attempt-session-20261026`. Handoff:
`handoff/HANDOFF-codex-operation-expiry-2026-10-28.md` в ветке. Объём —
`git diff c6c698d..8fe1d64`, где `c6c698d` — слияние документов main. В
коммите: `012_attempt_sessions.sql` (+98), runner, README, handoff и
evidence. Go и диаграмма не менялись. SQL-diff совпадает с тем, что я читал
в WIP. Исполняемые файлы байт в байт совпадают со снимком, на котором
`probe-012c` прошёл предварительно.

**Что изменилось.**
- `cancel_admitted_attempt` отказывает технической причине `23514 terminal
  cause requires final reason`, если авторизация истекла по часам БД, есть
  закрытие Operation или голова ушла на N+1.
- Новый `reject_expired_operation(op, expected_version, expected_epoch)` для
  coordinator/platform. Lock: head → Operation → plan → fence. Проверяются
  CAS, эпоха, отсутствие живой Attempt и истории отправки, истечение
  авторизации. Запись идёт в одной транзакции: неизменяемое доказательство
  `operation_rejections`, закрытие и `result_code`, публичный статус
  `rejected`.

**Повтор.** Дерево `8fe1d64` распаковано через `git archive`.
- Runner: exit 0, 546 с. RED 10, сценариев 87, мутантов 15 из 15 (каждый
  убит именованным оракулом, включая новые `terminal_priority`,
  `reject_live_attempt`, `reject_false_expiry`), установка 4, регрессия
  `010` 21. Cleanup и исходники не изменились
  ([repro](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-012-8fe/run.json)).
- Go в `golang:1.26`, без сети: `vet`, `test` (25 пакетов), `-race` для
  `attempt`/`effect`, `gofmt` — чисто
  ([лог](REVIEW-claude-plan-admission-2026-10-23-evidence/go-012-8fe.txt)).
- Общий gate `check-aprime.py` на локальном клоне `8fe1d64`: 11 из 11,
  исходники не изменились
  ([checks.json](REVIEW-claude-plan-admission-2026-10-23-evidence/gate-012-8fe/checks.json)).
- `manifest.sha256` evidence Codex сходится.

**Probe ревью.**
- [`probe-012c.py`](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012c.py)
  (новая, по таблице оракулов SE-02): 39 из 39, 78 с
  ([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012c-run2/run.json)).
- `probe-012b.py`: 26 из 26
  ([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012b-8fe/run.json)).
  В трассе одновременного истечения техническая причина теперь `23514`, а
  конечная доводит до `rejected`.

| Трасса из таблицы `6f265ec` | `8fe1d64` |
|---|---|
| Авторизация истекла до первой Attempt | `reject_expired_operation` → `rejected\|true\|AuthorizationExpiredBeforeReserve`; до истечения — `23514 authorization is not expired`; новая Attempt отклонена; точный replay возвращает ту же версию |
| Техническая отмена, затем истекла авторизация | то же; отменённая Attempt не меняется |
| Истекли сессия и авторизация, выбрана техническая причина | `23514`; `AuthorizationExpiredBeforeReserve` → `rejected` |
| Техническая причина при закрытии `cancelled` / при голове N+1 | `23514`; `OperationCancelled` / `OperationSuperseded` проходят |
| Живая `proposed` / `reserved` | `23514 requires no live Attempt`; Operation и Attempt не меняются |
| Маркер (отправленная UNKNOWN) | `23514 requires no dispatch history`; не меняется |
| Worker; coordinator области B; неверная эпоха; устаревшая версия | `42501`; `42501`; `40001`; `23514`; platform — `00000` |
| Каталог | владелец `pipeline_owner`, `pg_catalog, pg_temp`; EXECUTE только у coordinator; прямой записи в `operation_rejections` нет |
| Регрессия | 87 сценариев, 15 мутантов, `probe-012b` 26/26 |

Наблюдения, не дефекты:
- если авторизация истекла между prepare и seal, seal проходит, затем
  Operation отклоняется;
- intake-отмена после отказа ничего не меняет, статус остаётся `rejected`;
- точный replay после failover даёт `40001`, а с новой эпохой — `operation
  rejection replay conflict`, как и у отмены.

**Замечание.**

SE-03 | Low (P3) | confirmed | `012`, `reject_expired_operation` (проверка
«no dispatch history») при проекции `010`, где `failed_no_effect` без
закрытия даёт `active` | Attempt отправлена, привязанный worker пишет receipt
`absence_proven`, затем `step_admitted_attempt` → `failed_no_effect`.
Operation снова `active`, повтор допустим. Авторизация истекает → новая
Attempt `23514 scoped release authorization is not current`,
`reject_expired_operation` — `23514 Operation rejection requires no dispatch
history`. Operation остаётся `active|false|`. Единственный выход — intake, и он
даёт `cancelled|AdmissionClosedAfterClassification`, а не `rejected` |
ответ владельца «`AuthorizationExpired*` — конечная причина, Operation →
`rejected`» | `probe-012c`, `observe_no_effect_then_expiry`.

Это остаток SE-02 на более узком пути: маркер, доказанное отсутствие эффекта
и истечение до повтора. В моей таблице оракулов был только случай
отправленной UNKNOWN, этот путь я не предусмотрел. Отправки и ложного исхода
нет.

Проверка истории отправки нужна только для `failed_no_effect`. Остальные
состояния с маркером либо живые (их отсекает проверка «нет живой Attempt»),
либо уже делают Operation терминальной (`succeeded`, `reconciled_absent`,
`attention_required`; их отсекает `operation.state<>'active'`). Исправление:
- допускать отказ, если каждая Attempt с историей отправки находится в
  `failed_no_effect`;
- тест: трасса выше даёт `rejected`, а отправленная UNKNOWN по-прежнему
  `23514`;
- мутант: вернуть нынешнее «нет истории отправки». Его ловит трасса выше.
  Снять проверку истории целиком — эквивалентный мутант: живые Attempt
  отсекает проверка «нет живой Attempt», а терминальные исходы — проверка
  состояния Operation. Это стоит прямо сказать в handoff.

Если владелец считает, что Operation с отправленной Attempt нельзя
отклонять как истёкшую, нужен другой путь из `active`, например конечный
статус для `failed_no_effect` после истечения. Либо явное ограничение в
handoff. Я рекомендую исправление выше: оно согласуется с `010`, где
`failed_no_effect` считается «эффекта нет, повтор безопасен».

**Статус.** SE-02 закрыта на всех трассах таблицы. Срез `012` будет принят
после исправления SE-03 или явного решения владельца по ней. Остальное
(первое и второе решения владельца, SE-01, бюджет по варианту 2) проверено и
воспроизведено на `8fe1d64`. В main `012` не влита.

---

**Ревью `601b019`: SE-03 в `012`, приёмка `012`.** 28.10.2026. Ветка
`codex/attempt-session-20261026`. Handoff:
`handoff/HANDOFF-codex-no-effect-expiry-2026-10-28.md` в ветке. Объём —
`git diff 422e7aa..601b019`, где `422e7aa` — слияние моего ревью `582482d`.
Функционально менялись `012_attempt_sessions.sql` (+8/−6), runner и README.
Go и диаграмма не менялись.

**Что изменилось.** В `reject_expired_operation` обе ветки проверки истории
отправки пропускают Attempt в `failed_no_effect`: и поля Attempt, и журнал
`executing`/`verifying`. Любая другая Attempt с маркером или журналом
отправки по-прежнему даёт `23514 Operation rejection requires no dispatch
history except failed_no_effect`. Прочие проверки не менялись:
- нет живой Attempt;
- Operation — активная deploy без закрытия;
- авторизация истекла по часам БД;
- LOGIN/OID, область, эпоха, CAS.

История `failed_no_effect` (маркер, receipt или Witness, журнал) не
переписывается. В README добавлен запрет перезапускать исторический
bootstrap после `012` — это моё наблюдение из ревью `6f265ec`.

**Повтор.** Дерево `601b019` распаковано через `git archive`, `manifest.sha256`
evidence Codex сходится.
- Runner: exit 0, 542 с. RED 12: оба RED SE-03 на снимке `8fe1d64` падают
  именно на прежнем отказе по истории. Сценариев 90, мутантов 16 из 16,
  включая `reject_any_dispatch`. Установка 4, регрессия 21. Cleanup и
  исходники не изменились
  ([repro](REVIEW-claude-plan-admission-2026-10-23-evidence/repro-012-601/run.json)).
- Go в `golang:1.26`, без сети: `vet`, `test` (25 пакетов), `-race` для
  `attempt`/`effect`, `gofmt` — чисто
  ([лог](REVIEW-claude-plan-admission-2026-10-23-evidence/go-012-601.txt)).
- `check-aprime.py` на локальном клоне `601b019`: 11 из 11
  ([checks.json](REVIEW-claude-plan-admission-2026-10-23-evidence/gate-012-601/checks.json)).

**Probe ревью.**
- [`probe-012d.py`](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012d.py)
  (новая, по SE-03; второй шаблон — `012` без проверки истории): 63 из 63,
  118 с ([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012d-601/run.json)).
- `probe-012c.py`: 39 из 39
  ([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012c-601/run.json)).
  Трасса `observe_no_effect_then_expiry` теперь такая: новая Attempt
  `23514 scoped release authorization is not current`, отказ Operation
  `00000` → `rejected|true|AuthorizationExpiredBeforeReserve`. Intake-отмена
  после этого статус не меняет.
- `probe-012b.py`: 26 из 26
  ([run.json](REVIEW-claude-plan-admission-2026-10-23-evidence/probe-012b-601/run.json)).

| Трасса | `601b019` |
|---|---|
| Отправка → receipt `absence_proven` → `failed_no_effect` | Operation `active`. До истечения — `23514 authorization is not expired`. После истечения новая Attempt — `23514`, отказ → `rejected`, CAS и replay сходятся. Attempt, журнал и receipt не меняются, дальше `operation is not active deploy` |
| Две отправленные Attempt, обе `failed_no_effect` | `rejected`, история не меняется |
| `failed_no_effect`, затем техническая отмена новой Attempt | `rejected` |
| `failed_no_effect`, затем живая `reserved` | отказ Operation `requires no live Attempt`; `AuthorizationExpiredBeforeDispatch` по Attempt → `rejected` |
| `failed_no_effect` без receipt / с receipt `unknown` / с receipt чужого worker | `23514` / `23514` / `receipt worker binding denied`; Operation остаётся `indeterminate` |
| Отправленная Attempt → `succeeded` / `reconciled_absent` / `attention_required`, затем истечение | `23514 no dispatch history except failed_no_effect`, исход не меняется |
| То же на `012` без проверки истории | `23514 operation is not active deploy`, исход не меняется |
| Второй элемент плана: тот же workload / другой ресурс | `23505 plan_resources_plan_id_resource_id_key` / `23514 plan target/container mismatch` |

Путь через Witness и смешанную историю с отправленной UNKNOWN покрывает
runner Codex (`witness_no_effect_then_expiry`, `no_effect_then_unknown`).
Повторять их я не стал.

**Об эквивалентном мутанте.** В ревью `8fe1d64` я назвал снятие проверки
истории целиком эквивалентным мутантом, Codex повторил это в handoff.
`probe-012d` это подтверждает, но с условием: у Operation один Effect.
Если бы Effect было два, один `succeeded`, а у второго ещё нет Attempt,
проекция `010` оставила бы Operation `active` (для `succeeded` нужен успех
всех Effect). Тогда только проверка истории не даёт отклонить Operation с
применённым эффектом. Сейчас второй элемент плана невозможен: это
`UNIQUE(plan_id, resource_id)` и единственный workload в intent, и `probe-012d`
проверяет это оракулом. Если план станет многоресурсным, проверка истории
перестанет быть избыточной, и этот мутант нужно будет убивать трассой с двумя
Effect. Это стоит одной строкой записать в handoff при следующем изменении
`012`. Не блокирует.

**Наблюдение.** После отказа привязанный worker всё ещё может добавить
receipt к Attempt в `failed_no_effect` (`unknown`, `00000`). Состояние
Attempt и статус Operation не меняются. Так было и до SE-03: триггер receipt
проверяет маркер и привязку, но не состояние. Receipt — это свидетельство, а
не переход FSM, поэтому дефектом не считаю. Политика receipt после
терминального исхода понадобится, если receipt начнут использовать для
переклассификации.

**Пробное слияние.** Ветка DSSE (`b9e5404`) ответвлена от `97e3a56` — предка
`601b019`. Общий у веток только этот журнал ревью. В scratch-клоне main
`582482d` + `601b019` + `b9e5404` сливаются без конфликтов, gate на
результате — 11 из 11
([checks.json](REVIEW-claude-plan-admission-2026-10-23-evidence/gate-merge-012-dsse/checks.json),
дерево в `MERGE.txt`). Main я не менял.

**Статус.** SE-03 закрыта. Срез `012` принят на `601b019`. Проверено:
- первое и второе решения владельца (26.10) и матрица причин;
- SE-01, SE-02, SE-03;
- бюджет по варианту 2: TARGET, ограничение записано в handoff.

AD-03 и AD-04 закрыты. Со стороны ревью закрыт и TI-01 в ограниченном объёме
(AD-03/AD-04, п. 3 `CHECK-claude-external-review-2026-10-26.md`). Остаётся
слияние `codex/attempt-session-20261026` и `codex/witness-crypto-20261026` в
main — это решение lead. Приёмка касается только исторического
SQL-профиля. SQL-метаданные Witness — не криптография. Runtime
Controller/Executor/ObservationWitness, TLS/PEP и эксперимент на kind
остаются TARGET.

**Ревью Claude: граница приёма и печати плана (TI-01, TARGET)**

Дата: 23.10.2026. Применён `review-a-prime`. Предмет ревью —
[`PLAN-ADMISSION-STORE-BOUNDARY-codex-2026-10-22.md`](PLAN-ADMISSION-STORE-BOUNDARY-codex-2026-10-22.md)
на `5ce7712` (sha256 `aec720a4…cd092`). Это контракт до реализации: SQL/API
этого среза ещё нет, поэтому проверялись текст контракта, историческая схема,
на которую он ложится (`handoff/witness-signature-check-2026-09-28` +
`001–006`), и то, какие связи действующие триггеры уже обеспечивают сами.
Файлы Codex не менялись.

**Вывод.** Направление принимаю. Правильные решения: одного составного FK
недостаточно; обязателен положительный путь; `inventory_digest` вычисляет
store; seal и вставка item сериализуются через lock родителя с повторной
проверкой; исторические планы не квалифицируются автоматически; admin-фикстура
в роли Guard запрещена при приёмке. До SQL нужно закрыть PB-01 и PB-02: без
них печать плана не мешает исполнить устаревший или повторно использованный
план. PB-03…PB-05 — недостающие обязательные связи в тексте. PB-06/PB-07
дополняют матрицу.

**Стенд.** Одноразовая PostgreSQL 18.6 (`postgres@sha256:afc7e2d…`, контейнер
без сети и портов) на той же цепочке, что ставят runner'ы operationstore:
базовый исторический комплект, затем `001–006`.

```sh
python3 -I -B handoff/REVIEW-claude-plan-admission-boundary-2026-10-23-evidence/probe.py . <новый каталог>
```

Exit 0, 3,4 с, cleanup — true, исходники до и после совпали
([run.json](REVIEW-claude-plan-admission-boundary-2026-10-23-evidence/run1/run.json),
[SQL-транскрипт](REVIEW-claude-plan-admission-boundary-2026-10-23-evidence/run1/sessions.json)).
В каждой трассе цель легитимна: fixture-Effect на ресурсе плана `…403`.
Решение Guard записывает привилегированная фикстура — это честный recorder,
которому подали один неверный вход. Затем writer переводит Attempt в
`reserved` и `executing`. Это измерение AS-IS для формулировки требований,
а не способ приёмки.

| Трасса | Guard INSERT | → `executing` |
|---|---|---|
| Контроль: легитимное решение | `00000` | да |
| Контроль: чужой `session_digest` | `23514` | — |
| `artifact_authorization_id = NULL` | `00000` | да |
| Observation другого ресурса, `stale`, `stale_after` в прошлом | `00000` | да |
| Политика, не закреплённая в intent (`guard_policy_digest`) | `00000` | да |
| Произвольные `plan_digest`/`action_digest`/`target_precondition_digest` | `00000` | да |
| Operation в состоянии `superseded` | `00000` | да |
| Принята ревизия 2, Effect по плану ревизии 1 | `00000` | да |
| Контроль: Attempt 2 того же Effect при `may_have_been_sent` | `23514` | — |
| Второй Effect того же item при `may_have_been_sent` первого | `00000` | да; два Effect с маркером |

**Замечания.** Формат: `ID | severity | status | место | вход | ожидание → факт | инвариант | тест | исправление`.

PB-01 | High (P1) | confirmed: пробел в тексте + трасса AS-IS |
контракт, абзацы «Авторитетные связи» (стр. 44–48), «Создание Effect»,
«Guard»; матрица PA-01…16 @`5ce7712` | принята ревизия N+1 либо Operation
стала `superseded`/`cancelled`; worker создаёт Effect из sealed plan ревизии N,
recorder записывает allow | ожидается отказ Effect/Guard (уже отправленная
работа — только классификация) → факт: в контракте нет такого требования,
действующие триггеры доводят обе трассы до `executing` | новая работа только
для текущей ревизии и активной Operation; откат на старый авторизованный
артефакт исключён | `operation_superseded`, `newer_intent_revision_accepted` |
см. ниже.

Контракт фиксирует «изменение намерения или replanning создаёт новые immutable
записи», но нигде не требует, чтобы старые записи перестали давать новую
работу. Go-ядро это уже требует: `ProposeAttempt` отказывает при
`!Active || CancelRequested || Superseded`
(`internal/aprime/application/attempts.go:80`). Черновик контракта
SecureWorkload задаёт R3–R5: прежняя не dispatched Operation отменяется,
dispatched — только доводится до классификации. В store нет ни признака
текущей ревизии потока (`accepted_intents` хранит только пары
`(intent_id, revision)`), ни проверки состояния Operation при reserve/dispatch.
Пока `valid_until` авторизации не истёк, старый sealed plan остаётся годным.

Исправление: Effect-создание, Guard recorder и переходы reserve/marker
требуют, чтобы Operation была активна и не помечена cancel/superseded, а
ревизия плана была текущей головой потока intent. Голова потока — версия под
lock, а не `MAX(revision)` из снимка. Supersede берёт тот же lock, что и
создание Effect/запись Guard; порядок нужно внести в общую матрицу locks.
Новые строки матрицы:
- PA-17: старый sealed plan после принятия N+1 — ни Effect, ни allow;
  dispatched Attempt доводится только до классификации;
- PA-18: конкурентные supersede и создание Effect/запись Guard в обоих
  порядках; мутант без lock или повторной проверки головы.

PB-02 | High (P1) | confirmed: пробел в тексте + трасса AS-IS | контракт,
«Создание Effect» (стр. 104–109); схема `enforce_safe_retry`
(`operation-store-target.postgresql.sql:745–770`) | первый Effect item'а в
`may_have_been_sent`; worker под новым command key получает второй Effect того
же sealed item | ожидается отказ либо возврат существующего Effect → факт:
контракт дедуплицирует только повтор того же ключа; на схеме второй Effect
доходит до `executing`, хотя Attempt 2 первого Effect отклонён `23514` |
никакого слепого повтора, пока исход первого dispatch неизвестен | `same_item` |
см. ниже.

Единственная проверка «повтор только после доказанного отсутствия эффекта»
привязана к `effect_id`. Новый Effect того же item получает `attempt_no = 1`
и обходит её. Исправление: не более одного Effect на `(plan_id, ordinal)`
(UNIQUE на `effects` либо отдельная admission-таблица) и связь Operation ↔ plan
1:1. Повтор идёт только новой Attempt того же Effect. Если после каких-то
терминальных состояний (например, `reconciled_absent`) новый Effect того же
item допустим, перечислить их явно и проверять под тем же lock. PA-19: второй
command key на тот же item при первом Effect в `executing`, `indeterminate` и
`succeeded` — отказ или исторический результат, нового права dispatch нет;
мутант снимает уникальность.

PB-03 | Medium (P2) | confirmed: трасса AS-IS | контракт, «Guard»
(стр. 118–125), PA-10; схема `enforce_guard_before_reserve`/
`enforce_dispatch_context` (стр. 791, 842: `gd.artifact_authorization_id IS
NULL OR …`), `validate_guard_context` (стр. 886–917) | решение с NULL-авторизацией,
с политикой не из intent, с observation чужого и устаревшего ресурса, с
произвольными digest плана/действия/предусловий | ожидается отказ store → факт:
четыре трассы доходят до `executing`; сверяется только `session_digest`
Operation и равенство `observation_digest` строке | решение Guard выводится
из сохранённых Attempt → Effect → sealed plan → intent, а не из полей caller |
четыре трассы `guard_inputs` | см. ниже.

Контракт перечисляет plan/action/session/target/transport и пишет «сверяет
policy», но не требует, чтобы политика была закреплена в intent. Авторизацию
артефакта и observation он не называет вовсе. У writer есть `INSERT` на
`pipeline_audit.observations` (матрица в
[run2 TI-01](REVIEW-claude-target-integrity-2026-10-22-evidence/run2/run.json)),
поэтому без этой связи worker выбирает вход PDP. Исправление: для Kubernetes
Effect recorder и store выводят
- `artifact_authorization_id` из intent, NOT NULL;
- `policy_digest` из `accepted_intents.guard_policy_digest` либо по явному
  правилу смены политики;
- observation того же `resource_id` и кластера сессии, `fresh`,
  `stale_after > now`, записанную observation-capability, а не worker;
- `plan_digest`/`action_digest`/`target_precondition_digest`, вычисленные store.

PA-10 разбить на подслучаи, каждому — свой named мутант.

PB-04 | Medium (P2) | confirmed: текст + схема | контракт, «Печать плана»
(стр. 88–93); `deployment_plans.plan_digest` (стр. 277),
`guard_decisions.plan_digest` (стр. 515) | caller передаёт `plan_digest`, не
соответствующий header и inventory | ожидается: store вычисляет или
отказывает → факт: контракт делает вычисляемым только `inventory_digest` |
Guard привязан к содержимому плана, а не к ярлыку | — (SQL нет) | store
вычисляет или проверяет `plan_digest` по versioned header: intent ref и
revision, session/cluster, strategy, canonicalization, `inventory_digest`.
Golden vectors распространить на header. PA-06b: подставленный `plan_digest`
при верном inventory.

PB-05 | Medium (P2) | confirmed: схема | контракт, стр. 33–38, PA-05;
`resource_identities` (стр. 260), `plan_resources` (стр. 288), `effects`
(стр. 393) | Create при совпавшем Deployment и другом container | ожидается
отказ store → факт: container хранится только в
`accepted_intents.container_name` (стр. 242) и
`resource_bindings.container_name` (стр. 588); для Create store не с чем
сравнивать | точный container | — | указать носителя:
- item копирует `container_name` из intent при seal;
- для owned Update `binding.container_name = intent.container_name` и
  `expected_binding_digest` равен digest активной привязки;
- для Create digest шаблона связан с container через golden vector, байты
  проверяет PEP.

Если часть PA-05 про container переносится в Go/PEP, так и написать.

PB-06 | Low (P3) | пробел матрицы | PA-03, PA-10, PA-12 | worker области A
создаёт Effect из sealed item области B; planner A печатает план для intent B;
intake A принимает ревизию в B | ожидается отказ → в матрице есть только
положительный PA-12 и Guard-вариант PA-10 | изоляция областей для каждой
capability | — | PA-20 с реальными LOGIN двух областей. В историческом профиле
нет реестра LOGIN → scope. Его создание (registrar) явно включить в срез.

PB-07 | Low (P3) | plausible — needs test | «Авторитетные связи», PA-08 |
item `observe` (разрешён CHECK `plan_resources`) порождает мутирующий Effect;
Operation с `action <> 'deploy'`; сессия истекла (`valid_until`) или
относится к controller run другого owner | ожидается отказ → требования нет
в тексте | тип и срок контекста выводятся из плана | — | таблица соответствия
`create → kube_create`, `ssa_update → kube_ssa_update`, `observe` → Effect
не создаётся. Проверка `capability = 'mutate_owned'`, `valid_until` при seal,
создании Effect и Guard, `run.owner_instance_id = intent.owner_instance_id`.
Расширить PA-08.

**Не замечание, на решение владельца.** Регистрация `kube_sessions` через
registrar дорога: сессия создаётся на каждый controller run. При этом БД
всё равно не удостоверяет, что kubeconfig ведёт в этот кластер: это
проверяет Executor по TLS-пину `cluster_identities.ca_or_spki_digest`.
Возможный вариант: registrar владеет `cluster_identities`; строку сессии
создаёт worker через узкий API, который копирует кластер из intent, а
use-site проверяет пин.

**Тесты.** Наблюдал: probe выше, exit 0. Не запускались: SQL/API среза (их
нет), Go-тесты и пять nested PG baselines (код не менялся).

**Допущения.** Probe показывает только AS-IS исторической схемы. Как именно
Codex реализует recorder и API, пока неизвестно. PB-03…PB-05 сформулированы
по тексту и станут дефектами реализации, только если их не учтут в SQL.

**Следующие владельцы.** Codex — правка контракта (PB-01…PB-07) и затем
реализация TI-01; повторное ревью — Claude, по диффу и тем же трассам.
Владелец проекта — вариант регистрации сессий.

# План развития pipeline-tool в рабочий self-hosted orchestrator

<details>
<summary>На других языках</summary>

**Русский** · [English](master-architecture-plan.en.md) · [简体中文](master-architecture-plan.zh-CN.md)

</details>

<a id="план-развития-pipeline-tool-в-рабочий-self-hosted-orchestrator"></a>

Создан: 2026-09-05. Обновлён: 2026-09-09. Учтены ASTRA WORKING TOOL DELTA V3 и опубликованное обсуждение. Статус: выполняется M0; состояние отдельных подэтапов указано ниже, M0 целиком не завершён.

Основание: [архитектурный аудит](master-architecture-audit.md) и [ASTRA_WORKING_TOOL_DELTA_V3.md](astra_working_tool_update_v3/ASTRA_WORKING_TOOL_DELTA_V3.md), учтённый по запросу пользователя. Номера F01–F12 относятся к findings аудита. Его выводы о корректности и доверии сохраняются; прежнее ограничение объёма исследовательским MVP уточняется эксплуатационной целью ниже. Сроки не оцениваются до фиксации доступного стенда и объёма каждого этапа.

Дополнительный контекст — доступный текст [обсуждения архитектуры и Delta V3](https://chatgpt.com/share/6a9d9b23-b5d8-83ed-b1eb-7abf6074a3af). В нём встречается ранняя сокращённая нумерация M0–M5; здесь действует согласованный порядок M0–M6: M4 — overlays/publication, M5 — эксперименты, M6 — ML. Упомянутые в беседе вложения не считаются прочитанными только по их названиям.

Целевой продукт — **Автономная безопасная инфраструктура Orchestrator**: рабочий self-hosted инструмент с CLI-first UX, intent-driven deployment, проверенной доставкой OCI, Kubernetes execution, observability, deterministic recovery, Tor/I2P delivery и отдельной service publication. Временные среды поддерживают TTL и проверяемое автоматическое удаление.

Исследовательское ядро остаётся узким: сравнение способов выбора допустимого recovery action. Оно использует рабочий инструмент и его telemetry. К завершению M4 инструмент должен выполнять полный поддержанный lifecycle без ML; M5–M6 добавляют экспериментальную проверку и необязательного ML advisor. Это не отменяет отдельных проверок production-профиля и ограничений одного активного исполнителя.

<a id="1-решения-которые-следует-зафиксировать"></a>

## 1. Решения, которые следует зафиксировать

| Решение | Предлагаемый вариант | Почему / когда пересматривать |
|---|---|---|
| Форма продукта | Рабочий self-hosted инструмент, CLI-first; повторно используемые модули с реальными потребителями | Каждый этап завершает доступный пользователю сценарий; одноразовые research stubs не заменяют реализацию |
| Исследовательское ядро | Выбор recovery action для проверенной доставки при ограничениях политики | Измеримый action space; не требует сразу реализовывать весь security orchestration |
| Первый workload | Один stateless Deployment в выделенном пространство имён | Убирает пока не определённую семантику persistent data откат |
| граница доверия | Доверенные control plane/controller/store/execution nodes; недоверенные upstream и telemetry inputs | Позволяет проверять заявленные свойства без необоснованного обещания восстановления скомпрометированного host |
| Совместимость CI | Текущие команды и Jenkins adapter сохраняются | Эволюция работающей программы |
| Контракты | BuildPlan внутри PipelinePlan, затем ArtifactDescriptor и отдельно Signed DeploymentIntent | Recipe до сборки, дайджест после сборки, release authorization перед intent; два конкурирующих build recipe не нужны |
| Мост OCI | Существующий private registry, публикация проверенного content graph | Container runtime получает дайджест reference; не нужна собственная CRI/registry реализация |
| Первый transport | OCI по direct TLS, затем один overlay, затем второй | Каждый добавляемый adapter проходит один и тот же conformance suite |
| Жизненный цикл транспорта | Отдельный lab gateway; identities разделены по security domain | Тёплые sessions без общей identity всех workloads; не требуется host daemon |
| Первая persistence модель | Один активный controller/executor и транзакционный SQLite journal на persistent storage | Первая эксплуатационная конфигурация без HA; драйвер/версия и upgrade procedure проверяются в реализации |
| Несколько replicas/HA | Отдельный этап с общим store, CAS/fencing и контролем внешних effects | SQLite-файл не выдаётся за распределённое хранилище |
| Жизненный цикл | Persistent или TTL; manual destroy и durable automatic teardown | Удаление, его проверка и восстановление после partial cleanup входят в M3; publication cleanup подключается в M4 |
| Публикация | Отдельный ServicePublisher для Onion/I2P, рабочий к завершению M4 | Не смешивать с artifact delivery; проверять key/destination persistence, reachability и unpublish |
| Оператор UX | Status и история операций в CLI, обычный вывод и стабильный JSON | Для диагностики не требуется читать SQLite вручную |
| телеметрия | Одна normalized Observation model для status, recovery, audit, dataset и ML | Исследовательский экспорт не создаёт второй источник состояния |
| ML | Необязательный advisor; сначала tuned rules, затем learned policy и один temporal кандидат | Без модели, при тайм-аут или несовместимости остаются рабочими rules + guard |
| API/CRD | In-process contracts в MVP; CRD при необходимости Kubernetes-native API/lifecycle | Не вводить одновременно SQLite и CRD как конкурирующие источники authoritative state |

Это рабочие значения для проектирования, а не сведения о уже существующей реализации. Перед M2–M3 их оформить короткими ADR с альтернативами, trust assumptions и условиями пересмотра. Если обязательная тема магистерской работы требует именно deep learning, temporal модель становится обязательным сравниваемым вариантом, но её превосходство остаётся гипотезой.

Execution nodes входят в исходную доверенную базу, но доверие не является бессрочным свойством. Модель допускает `TRUSTED → SUSPECT → EXCLUDED` по policy и проверяемым signals; единичный alert не доказывает compromise. Service health и node trust хранятся отдельно. Pod restart, reschedule и reboot не переводят подозрительный узел обратно в TRUSTED; для re-admission требуется внешнее подтверждение по trust policy.

В M3 Guard проверяется на синтетических suspect/excluded состояниях: он запрещает новые действия, которым нужно доверие к такому target, либо переводит соответствующую операцию в Safe Mode. Это не добавляет автоматическую реализацию quarantine/reimage/миграции узлов в первый custom action set; исключение из eligible pool само по себе не является containment. Разрешённая очистка продолжает подчиняться отдельной cleanup policy.

SQLite поддерживает транзакции; пригодность конкретного journal зависит также от драйвера, настроек durability и storage. Это не транзакция вместе с удалённым Kubernetes API: после сбоя между effect и записью результата потребуется reconciliation. См. [SQLite-транзакции](https://www.sqlite.org/transactional.html).

Для этого MVP выбрать локальное persistent filesystem с корректными locking/fsync; при WAL все использующие БД процессы находятся на одном host, произвольный shared network filesystem исключён. Потеря узла не покрывается обещанием доступности controller. См. [SQLite WAL ограничения](https://www.sqlite.org/wal.html).

Единственный активный исполнитель обеспечивается блокировкой владения процессом и процедурой обновления без перекрытия исполнителей; новый не стартует до подтверждения прекращения старого. Одного `replicas: 1` недостаточно для такого вывода при RollingUpdate. См. [Kubernetes Развертывание](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/).

Профили задавать шестью независимыми axes: `environment`, `delivery_routes`, `service_publication`, `execution_restrictions`, `recovery_authority`, `lifecycle`. Поддерживаемые окружения включают demo, production, research, blue-team, sanctioned red-team и cyber-range. `onion` и `redteam-lab` не взаимоисключающие уровни одного enum. Сочетания проверяются policy; `autonomous` разрешает только заранее делегированные действия, а не произвольные полномочия.

~~~yaml
environment: research
delivery_routes: [tor, i2p]
service_publication: onion
execution_restrictions:
  profile: isolated-stateless
recovery_authority: autonomous
lifecycle:
  mode: ttl
  ttl: 8h
  destroy_after: true
~~~

Это целевая схема, а не уже поддержанный конфигурационный файл. Для sanctioned red-team/cyber-range нужны воспроизводимое создание isolated environment, short-lived credentials, extended telemetry, TTL, teardown и recreation. Авторизованный C2/adversary-emulation компонент рассматривается как workload. Infection, implant регистрация, stealth persistence, credential theft, anti-forensics и covert arbitrary tasking не входят в core платформы.

Два рабочих пути сохраняются:

~~~text
existing CLI -> Discover -> PipelinePlan(BuildPlan) -> JenkinsRenderer -> Builder/CI
Builder/CI -> ArtifactDescriptor(digest) -> Release Authorization -> Signed DeploymentIntent
Signed DeploymentIntent -> Verified Artifact -> approved OCI registry -> KubernetesExecutor
~~~

Lifecycle UX концептуально: `inspect → plan → release → deploy → status → recover → destroy`. Точные команды появляются вместе с устойчивыми contracts: M1 — inspect/plan через существующие analyze/generate; M2 — release/deploy и базовый status; M3 — recover/destroy, история и TTL; M4 — publication как отдельная capability intent. Существующие команды Jenkins CLI сохраняются; новые имена не требуют преждевременных aliases или пустых обработчиков.

<a id="2-этапы-и-критерии-завершения"></a>

## 2. Этапы и критерии завершения

Порядок сохраняется: **M0 correctness/security/measurement → M1 planning/rendering → M2 проверенное развертывание → M3 прочный recovery/lifecycle → M4 overlays/publication → эксперименты M5 → M6 ML**. Обновление плана не переключает автоматически текущий milestone.

Каждый подэтап должен показывать `command/config → observable effect → status/result → testable failure → recover/abort → audit evidence`. Для M0–M1 эффектом может быть проверенный output bundle и диагностируемый отказ; daemon не требуется раньше runtime contracts. Для M2–M4 обязательны реальные integration scenarios, инструкция повторного запуска и пользовательская диагностика. Интерфейс без первого потребителя не является завершённым milestone.

Неподдерживаемые capability/profile combinations отклоняются явно. Например, TTL нельзя принимать как действующий lifecycle до реализации M3, а Onion/I2P publication — до соответствующего M4 publisher. Отчёт об этапе различает planned, supported и verified поведение.

<a id="m0-исправить-опасную-семантику-и-измерения"></a>

### M0. Исправить опасную семантику и измерения

Работать небольшими изменениями, не объединять всё в один PR.

Текущее выполнение (2026-09-09):

- **M0.1 завершён программно**: image/command validation, раздельное shell/Groovy encoding и буквальный Helm discovery покрыты регрессиями. Реальный Groovy/Jenkins runtime ещё не запускался.
- **M0.3a завершён программно**: build/test/benchmark сохраняют exit code; scanner lifecycle различает процесс, findings, coverage, тайм-аут и cleanup. **M0.3b остаётся** для надёжного разделения Kubescape policy denial и runtime failure на закреплённой версии CLI.
- **M0.5 завершён программно после handoff Fable и приёмочных исправлений Astra**: машинные `unknown/not_run`, обязательный успешно собранный metrics preflight, owner chain Deployment → ReplicaSet → Pod, action-linked restart evidence, UID-conditioned deletion, атомарный UID+replicas patch и bounded cleanup покрыты fake-cluster регрессиями. Живой minikube/k3s и настоящий fault injection ещё не запускались.
- **M0.2, M0.4, M0.6 и M0.7 не завершены**. Следующий последовательный участок — M0.2 target scope.

Подробности и команды проверки: [отчёт Astra](coordination/ASTRA_STATUS.md), [итог M0.5](coordination/FABLE_STATUS.md), [текущее распределение](coordination/README.md).

| Подэтап | Зона изменения | Результат | Проверка |
|---|---|---|---|
| M0.1 Аргументы команд | Генератор, безопасность, проверка конфигурации | Корректные image references, раздельные argv→shell и shell→Groovy encoders; безопасные chart paths | Quotes, backslashes, whitespace, newlines, metacharacters и option-like values не меняют структуру команды; допустимые значения сохраняют смысл |
| M0.2 Целевой диапазон | генератор, интеграция, конфигурация домена, CLI | Явные cluster/context, пространство имён, workload и container; убрать пространство имён-wide image rewrite; разделить Observe/Bootstrap | Чужой workload и sidecar не меняются; ambiguous/unowned target отклоняется; наблюдение не запускает provisioning; пространство имён применяется и к deployment |
| M0.3 Исходы build/test/scan | Генератор, безопасность | Реальные failures не маскируются; scanner completion/exit/coverage различаются | Failed pytest/build, no tests, scanner timeout/error/incomplete и policy denial дают разные ожидаемые исходы |
| M0.4 Жизненный цикл | генератор, дора, домен | Реальные started/skipped/failed/succeeded события и unknown recovery, terminal report при ошибке | Branch skip не success; failed deploy не теряется; BUILD_ID не используется как дата; duplicate event не удваивает metrics |
| M0.5 Устойчивость корректность | интеграция | UID/generation-aware verification, target health, unknown/not-run, сохранение replicas, cleanup с собственным deadline | Старый healthy снимок не завершает recovery; чужой service не искажает результат; cancellation не скрывает cleanup failure; исходные 0 replicas сохраняются |
| M0.6 Выходные файлы | Издательство Generator | Явная output/overwrite policy, symlink containment, проверяемая публикация bundle | Symlink вне output не перезаписывается; ошибка публикации не возвращает ложный успешный bundle |
| M0.7 Демо-упрочнение | k8s, скрипты, Dockerfile, CI | Отдельный hardened профиль, least privilege, pinned/verifiable installs и toolchain policy | Render/schema/config проверки; live RBAC/network/storage проверки отдельным разрешённым lab прогоном |

В M0.5 сначала исправить существующую test utility; fault injector остаётся opt-in инструментом эксперимента и не переносится внутрь автономного recovery controller. Отсутствие selector/metrics или неисполненный сценарий не считается успешным экспериментом.

Критерий M0: программные tests проходят, известные F01–F07 и F10–F11 закрыты регрессиями, отчёты отражают фактические исходы. K8s hardening не объявляется проверенным в runtime по одному YAML review. F08–F09 закрыть до обработки недоверенных деревьев в сервисе, F12 — до централизованного сбора чувствительных logs; эти риски могут существовать и у локального CLI.

<a id="m1-отделить-планирование-рендеринг-и-запись"></a>

### M1. Отделить планирование, рендеринг и запись

Сохранить `GeneratePipeline` как compatibility wrapper. Извлечь нормализованный снимок: project markers, build/test targets, manifest paths и evidence. Разрешить environment-derived runtime один раз на границе CLI. Renderer не читает FS, clock и env.

Первый `PipelinePlan` описывает только реально поддержанные stages, их зависимости, execution identity, условия, typed arguments и требуемые tools. `BuildPlan` — его блок с рецептом и ожидаемыми выходами сборки, который потребляют builder/CI adapters. `DeploymentIntent` не является build recipe и не использует latest как identity. Не делать универсальную workflow DSL. Существующие составные shell scripts отделить как доверенные adapter fragments; пользовательские значения всегда передавать как данные.

Предлагаемые сигнатуры — проектный эскиз, не готовый API:

~~~text
Discover(projectFS, options) -> ProjectSnapshot, Diagnostics
Plan(snapshot, normalizedOptions) -> PipelinePlan
RenderJenkins(plan) -> OutputBundle
Publish(bundle, outputPolicy) -> PublishedFiles
~~~

Критерий M1: одинаковый snapshot/options даёт одинаковый plan/bundle; renderer работает без проектного дерева; старые CLI commands и поддерживаемые strategies сохраняются, кроме отдельно документированных security fixes. Пользователь получает читаемый plan/result и объяснимый отказ через существующий CLI. Public API versioning вводится только для хранимых/передаваемых контрактов.

<a id="m2-получить-замкнутый-verified-deployment-path"></a>

### M2. Получить замкнутый verified deployment path

Ввести artifact descriptor после сборки и signed intent после release authorization. Зафиксировать подписываемый envelope/schema, trust roots, ожидаемый signer/builder, anti-replay и правила обновления policy. Revision scoped по cluster/namespace/workload: меньшая принятой отклоняется; та же с другим payload отклоняется; та же с тем же payload допускает идемпотентную reconciliation и необходимые corrective effects внутри действующего envelope.

Реализовать direct TLS/OCI adapter, bounded карантин storage, verifier, private registry bridge и scoped Kubernetes executor. Kubeconfig/context/cluster identity — явные зависимости. Bootstrap доверенных компонентов стенда и начальных keys/images выполняется отдельным описанным процессом; контроллер не должен скачивать свои trust roots через ещё не проверенный путь.

В M2 уже нужны persistent accepted intent revisions, operation IDs и inventory созданных ресурсов: anti-replay и cleanup нельзя откладывать до M3. Одно локальное хранилище и явное ownership исполнителя образуют основу; M3 расширяет её до полного recovery journal, budgets и cooldowns.

Approved registry — существующий trusted bridge. Реализовать import/push verified content, подтверждение дайджест после переноса, scoped pull/push credentials и обработку отказа import/confirmation. Пока подтверждение не получено, deploy не разрешён. Задать cleanup/retention для карантин и импортов; общий дайджест, используемый другой средой, не удаляется при destroy одной среды.

Bootstrap procedure охватывает controller, policy store, operation store, release trust roots, approved registry, executor identity, target cluster/context и initial system images. Описать установку, pinning/verification, параметры, readiness, повторный запуск, обновление и восстановление доверенного состояния. Автоматизация допустима scripts/Ansible/Terraform/OpenTofu/cloud-init при обосновании; runtime Recovery Controller её не исполняет.

Базовый status M2 показывает accepted intent revision, artifact дайджест, target и phase/outcome с freshness. Observation одна для CLI, recovery, audit и будущего dataset. Секреты не включаются в пользовательский вывод и events.

Критерии M2:

- Запускается заранее подписанный stateless workload по дайджест.
- Не проходят wrong дайджест, wrong signer, wrong target, expired intent, revoked release, неподходящий provenance и неизвестная обязательная schema version.
- Manifest/config mutation после verify обнаруживается перед apply; все container images включены в проверку.
- При заблокированном внешнем registry новый работник с пустым cache получает образ из approved registry.
- Повтор принятого intent не создаёт дубликаты; изменение desired state требует разрешённой новой revision.
- CLI deploy path и Jenkins path приводят к сопоставимому разрешённому результату; это не означает автоматического байтового равенства всех CI steps.
- Ошибка registry import/confirmation исключает deployment; scoped credentials и cleanup импортов проверены без удаления shared content.
- Есть воспроизводимая self-hosted bootstrap procedure и реальный CLI/config сценарий release/deploy/status; restart не теряет accepted revision и inventory.

<a id="m3-deterministic-recovery-с-устойчивым-состоянием"></a>

### M3. Deterministic recovery с устойчивым состоянием

Использовать `RecoveryPlanner`, `Guard`, узкие action executors и `PostActionVerifier`. Начальный набор действий: wait, retry fetch, смена разрешённого source/route, abort/scoped freeze. Не повторять restart, уже выполняемый Kubernetes.

Журнал — обязательная часть MVP. Транзакция сохраняет operation record и резервирует budget до effect. После ambiguous тайм-аут операция становится indeterminate; после restart происходит сверка target и предыдущих результатов. Нельзя обещать exactly-once side effects через сетевой API. При утрате/повреждении budget/trust history controller не начинает «с чистого листа» автоматически.

Recovery policy включает workload/environment scope, max attempts/window, общий concurrency limit, deadline, backoff/jitter bounds, dwell/hysteresis, verification window и допустимые Safe Mode transitions. Значения 3/10m или 60s из исходного промпта — примеры, требующие настройки, не научно обоснованные constants.

После M3 работает постоянный цикл `Intent → Deploy → Observe → Detect → Plan → Guard → Execute → Verify → Continue / SafeMode`. Эксплуатация поддержанных direct routes не зависит от simulator, Python или ML модели. Для обычной диагностики CLI status/history показывает recovery state, last verified state, timestamps/freshness, операции, terminal reason и partial cleanup. Status читает authoritative state и observations; не запускает provisioning или recovery как скрытый побочный эффект.

TTL и manual destroy — обязательная часть M3, отдельная от retry/failover policy:

1. Lifecycle policy связывается с environment instance и авторизованным intent. Для TTL отсчёт начинается с первого принятия instance; сохраняются `acceptedAt` и абсолютный `expiresAt`. Для данного профиля `destroy_after: true` обязательно; противоречивые настройки отклоняются. Persistent mode не получает неявного TTL.
2. Повтор intent, recovery и restart не продлевают срок. Продление требует явно разрешённой новой revision до начала destroy; пересоздание завершённой среды использует новый instance ID. Admission expiry и lifecycle expiry имеют разные значения.
3. Сохраняются `active → destroy_requested → destroying → destroyed` и незавершённый cleanup. После destroy_requested запрещены новые effects создания/восстановления workload и publication; unpublish и остальные разрешённые cleanup actions продолжаются. In-flight operations отменяются или сверяются, их поздний результат входит в cleanup inventory. Tombstone не позволяет старому intent восстановить удалённую среду.
4. Teardown снимает publication, если она есть, удаляет только owned workload resources, отзывает принадлежащие среде временные credentials и проверяет каждую обязанность. Порядок операций учитывает, какие credentials ещё нужны для очистки. Shared gateway, registry, controller, audit и заимствованные ресурсы не уничтожаются как часть среды.
5. Полномочия cleanup, target scope и ownership evidence задаются заранее и не исчезают автоматически вместе с разрешением на новые deployments. Safe Mode допускает такой teardown при подтверждённом доверии к target; при утрате history или смене UID система сообщает блокировку, а не угадывает объекты удаления.
6. Ошибка/timeout удаления даёт `partial/UNKNOWN`, а не успех. Journal позволяет продолжить после restart. Destroyed подтверждается только после разрешения всех in-flight/UNKNOWN effects и проверки применимых cleanup obligations. Для credential provider проверяется реальная отзыв; если доступно только истечение срока, состояние остаётся pending до подтверждённой невалидности. Retention audit/evidence независима от TTL workload.
7. Сохраняются cleanup deadline, ограниченные retry и причина задержки; exhausted cleanup budget даёт видимый pending/blocked результат. При недоступном controller/API удаление точно в момент TTL не гарантируется: status показывает overdue, reconciliation продолжает после восстановления. Правила clock skew не должны молча продлевать expiresAt.

Для M3 это проверяется на private stateless environment и поддержанном credential provider. В M4 к тому же протоколу добавляются реальные Onion/I2P publication resources. Для publication=private отсутствие публикации является явным not-applicable, а не имитацией успешного unpublish.

Критерии M3:

- Успешный retry, exhausted budget, cooldown, запрещённый fallback и verification failure имеют проверенные переходы.
- Рестарт controller не сбрасывает budget/cooldown и не повторяет неидемпотентный effect вслепую.
- Два конкурентных решения не расходуют одну reservation дважды.
- Deploy/recovery с просроченным approval, stale observation или сменившимися policy/target UID отклоняются. Teardown отдельно проверяет действующее cleanup authorization и ownership согласно lifecycle policy.
- Ready старого rollout не считается проверкой нового.
- Safe Mode сохраняет наблюдение и доказательства причины; exit требует описанных preconditions.
- Healthy после restart не восстанавливает node trust: synthetic suspect/excluded target отклоняется Guard там, где требуется доверенный исполнитель.
- Post-action evidence связывает episode/operation, target UID, intent revision, artifact дайджест, observed generation и время наблюдения; свежий timestamp со старым rollout не подтверждает успех.
- Имеются end-to-end события одного recovery episode, включая timeout/abort и unknown результат.
- CLI recover/destroy/status/history работает без прямого доступа пользователя к SQLite; отображает revision/digest/target, routes, freshness и last verified state.
- TTL переживает restart без продления; manual destroy идемпотентен; stale reconciliation и поздний результат операции не воскрешают среду.
- Partial cleanup, API outage, чужой/reused UID, неотозванный credential и blocked teardown видны в status; успех требует проверки всех применимых обязанностей.
- Первый рабочий сценарий: signed stateless artifact → direct fetch → quarantine/verify → registry дайджест confirmation → Kubernetes by дайджест → observe. Затем отдельный delivery episode с новым разрешённым артефактом и недоступным источником проверяет bounded retry/permitted source switch и fresh verification; существующий здоровый workload не требуется ломать для этого теста.
- После сценария среда удаляется manual destroy и отдельным TTL прогоном, с проверенным результатом и сохранённой историей.

<a id="m4-рабочие-overlay-adapters-и-отдельная-service-publication"></a>

### M4. Рабочие overlay adapters и отдельная service publication

Реализовать последовательно M4.1 Tor delivery, M4.2 I2P delivery, M4.3 Onion ServicePublisher, M4.4 I2P ServicePublisher, M4.5 общий operational acceptance. Это отдельные capabilities и небольшие изменения; порядок M0–M6 сохраняется. Предпочтительная topology — отдельный lab gateway/transport service с warm sessions и identities по security domain.

Tor delivery использует выбранный конечная точка тип и remote hostname handling; I2P — согласованную SAM capability. Для каждого описать authentication, deadlines, reconnect, backpressure, размер ответа, redirects, source identity, measurement windows и unknown health.

Для всех delivery adapters единый conformance suite: тот же content дайджест, cancellation/deadline, size limit, partial read, wrong origin, expired evidence, unavailable route, forbidden direct fallback, unknown health, cold bootstrap и gateway outage. Если собственные chunks всё-таки понадобятся, authenticated chunk map должна связывать offsets/lengths/hashes с artifact descriptor; сначала использовать OCI blobs и стандартные возможности resume.

ServicePublisher входит в результат M4 отдельным модулем с реальным потребителем в lifecycle controller. Для каждого Onion/I2P publisher проверить scoped identity, key/destination persistence, идемпотентные publish/unpublish, reachability из соответствующей клиентской сети, restart gateway/controller и запрет accidental public exposure. Истечение TTL удаляет publication binding; сохранение/удаление identity key определяется явно её scope/retention. Транспортное переключение доставки само не меняет публичный адрес или service identity.

Teardown M3 расширяется publication inventory и verification: потеря доступа к gateway не равна успешному unpublish. Сохраняются partial cleanup и обязанности проверки, повтор возможен после восстановления; shared gateway и identities другой среды не затрагиваются.

Критерий M4: корректный route подтверждён network evidence; переключение не меняет artifact identity и обязательные policy свойства. Обе publication capabilities работают, проходят restart и teardown scenarios. Все пункты operational gate ниже выполняются без ML.

<a id="operational-gate-после-m4"></a>

#### Operational gate после M4

1. CLI/config принимает intent и показывает его accepted revision.
2. Проверяются authorization, target и policy.
3. Артефакт получается по разрешённому direct/Tor/I2P route.
4. Проверяются artifact content, trust evidence и применимые policy требования.
5. Verified content импортируется в approved registry с подтверждением дайджест.
6. Kubernetes запускает соответствующий image по дайджест.
7. Состояние проверяется свежими observations/evidence.
8. Journal сохраняет операции, исходы и причины.
9. Restart восстанавливает ownership, accepted state, UNKNOWN operations, budgets и cooldowns.
10. Retry/failover ограничены policy и бюджетом.
11. Недопустимое recovery приводит к наблюдаемому scoped Safe Mode.
12. Workload публикуется через отдельный Onion/I2P ServicePublisher согласно profile.
13. Ephemeral environment удаляется по TTL с проверкой ресурсов, publication и временных credentials; partial cleanup не считается успехом.
14. Оператор получает status/history и lifecycle outcome через CLI.

Release evidence включает воспроизводимые command/config examples, restart/failure/teardown результаты и известные ограничения deployment profile. Это критерий первой рабочей deterministic версии, до M5–M6.

<a id="m5-экспериментальный-протокол-и-сильные-baselines"></a>

### M5. Экспериментальный протокол и сильные baselines

Сначала откалибровать simulator по небольшим измерениям direct/overlay paths; окончательный testbed evaluation оставить на конец. Telemetry schema и fault harness нужны уже на M2–M3, а не после всех transports, как в §29 исходного промпта.

Dataset export использует ту же Observation/event model, что status, recovery и audit; training-only labels добавляет evaluator отдельно. Не создавать ML-only telemetry collector. Teardown/TTL и publication scenarios проверяют product lifecycle отдельно от основной гипотезы выбора delivery action.

Зафиксированные основные показатели: вероятность verified completion/recovery к горизонту H, суммарный downtime, частота policy/integrity violations и стоимость recovery actions. Completion первоначальной доставки и восстановление после наблюдаемого сбоя рассчитываются для разных совокупностей эпизодов. Условный MTTR только среди успешных recovery — вторичная статистика; неуспешные эпизоды не удаляются из выборки.

До итоговых прогонов выбрать H, stability window, минимально значимый эффект, порядок сравнений и анализ неопределённости; evaluator реализуется независимо от policy. Административное окончание наблюдения и терминальные abort/SafeMode учитываются раздельно согласно протоколу аудита. Сначала сравнить native reference, fixed retry и настроенные telemetry-aware rules. Разделить первоначальную доставку, rollout latency и service downtime. Не смешивать отказ источника, повреждение артефакта и компрометацию узла в одну неинтерпретируемую среднюю метрику.

Критерий M5: полный набор episode outcomes, no leakage splits, manifests/seeds/versions/resources, воспроизводимый анализ success-at-horizon и uncertainty. Повторные запуски не требуют редактирования данных вручную. Реальные public overlays характеризуются сохранёнными observations, а не обещанием полностью детерминированной сети.

<a id="m6-проверить-полезность-ml"></a>

### M6. Проверить полезность ML

Начать с простой модели на тех же observations и действиях; затем добавить один temporal encoder. RL включать при подтверждённой необходимости последовательных решений с отложенными эффектами. Model inference — непривилегированный advisor с тайм-аут; отсутствующая, недоступная или несовместимая с feature/policy schema модель возвращает управление rules/guard. Core lifecycle работает без установки ML runtime; fallback и причина выбора видны в status/audit.

Критерий M6: frozen test set, несколько независимых training seeds, одинаковый policy envelope, отдельные proposal violations и executed violations, latency/resource cost, encoder ablation. Model missing/timeout/incompatible проверяются как эксплуатационные сценарии с rules + guard. При отсутствии преимущества сохранить более простую политику и описать границы отрицательного результата.

<a id="3-контракты-и-их-первые-потребители"></a>

## 3. Контракты и их первые потребители

Ниже — семантика целевых contracts. Они реализуются по мере появления потребителя: build/planning в M1, admission/registry/status в M2, recovery/lifecycle в M3, publication в M4. Это не отдельный этап создания всех interfaces заранее.

| Контракт | Обязательная семантика |
|---|---|
| ProjectSnapshot | Digest/revision входов, обнаруженные capabilities с evidence, diagnostics; абсолютный локальный путь не служит artifact identity |
| BuildPlan / PipelinePlan | BuildPlan задаёт recipe и ожидаемые outputs до сборки; PipelinePlan связывает его с проверками, dependencies, execution identities и release steps. Первый потребитель — Jenkins renderer/builder |
| ArtifactDescriptor | Media type, размер, дайджест, OCI graph/platform, provenance/signature references |
| DeploymentIntent | ID/revision, environment instance ID, issuer, release дайджест, target cluster/namespace/workload, manifest дайджест, policy reference, admission validity; авторизованные lifecycle/publication specs |
| DeploymentProfile | Шесть axes: environment, delivery_routes, service_publication, execution_restrictions, recovery_authority, lifecycle; validation совместимости и доступных capabilities |
| VerificationEvidence | Subjects/digests, trust/policy version, verifier identity, проверенные условия, срок применимости и binding к episode/operation и целевому rollout |
| Наблюдение | Resource UID/version, source и receive time, sequence, units, freshness, missing/unknown, validity window; общий вход status/recovery/audit/dataset/ML |
| RecoveryPlan | Operation/incident IDs, target UID/revision, typed action/parameters, preconditions, deadline и postconditions |
| GuardDecision | Permit/deny/reason, план + политика дайджест, целевая привязка, срок действия, ссылка на резервирование бюджета |
| OperationRecord | EpisodeID/operationID, intent revision, target UID, action/state, attempt/timestamps, evidence references, outcome/indeterminate; durable transitions и reconciliation после restart |
| LifecyclePolicy / Государство | Persistent/TTL mode, authorized ttl/destroy_after, acceptedAt/expiresAt, instance ID, destroy desired state/tombstone, отдельное cleanup authorization, overdue/partial/blocked outcomes |
| OwnedResourceInventory | Target cluster/UID/instance, resource/credential/publication references, ownership и shared/borrowed scope; используется apply, recovery и teardown |
| TeardownPlan / Результат | Scope и зависимости cleanup steps, idempotent operation IDs, pre/postconditions, per-resource result/evidence, outstanding obligations и retry/deadline |
| PublicationSpec / Статус | Onion/I2P provider, target binding, identity scope/key reference и retention, desired publication, observed reachability/freshness, publish/unpublish outcome |
| OperatorStatus | Accepted revision, дайджест, target, delivery/publication routes, lifecycle/recovery state, last verified state, freshness, operation history, terminal reason и partial cleanup; человекочитаемый и JSON вывод |
| ScanResult | Scanner/ruleset version, subject/scope, coverage, completion status и findings |
| RecoveryEpisode | Вид delivery/service, artifact/workload subject, fault class, causal deployment при наличии, timestamps, terminal reason, measurement quality; service stability window там, где применимо |

`ValidatedArtifact` как экспортируемая Go struct не является границей безопасности: её можно сконструировать вручную. Между процессами передаются evidence/идентификаторы; привилегированный executor проверяет их привязку и актуальность. Внутренние opaque types помогают избежать ошибок, но не заменяют authorization.

Для rollout evidence фиксируются `episodeID, operationID, workloadID/UID, intentRevision, artifactDigest, observedGeneration, observedAt` и проверяемая связь с ожидаемым действием/desired state. Идентификатор версии ресурса и generation учитываются раздельно. Для delivery-only verification workload/generation обозначаются not-applicable; при wait/native recovery может отсутствовать собственная operation. Неприменимые поля не заполняются вымышленными значениями.

Обычный status явно различает desired state, observed state и last verified evidence. Отсутствующая capability или устаревшее наблюдение отображается как unsupported/unknown/stale, а не success. История доступна через CLI; secret values не хранятся в status/journal вместо ссылок на credential provider.

<a id="4-проверки-дающие-доказательства-архитектуры"></a>

## 4. Проверки, дающие доказательства архитектуры

| Свойство | Проверка | Что она не доказывает |
|---|---|---|
| Чистый plan/render | Golden/semantic comparisons на фиксированном снимок | Безопасность последующего проектного build script |
| Безопасность снарядов | Boundary tests и безопасный argv echo тестовые данные; отдельно Groovy/Jenkins parsing | Изоляцию CI работник от произвольного кода проекта |
| Артефакт Доверие | Отрицательный тестовые данные: digest/signature/issuer/provenance/expiry/replay | Отсутствие уязвимостей подписанного приложения |
| Безопасность восстановления | Фальшивые часы, точки крушения, события duplicate/stale, параллельные бронирования | Доступность control plane при полном отказе узлов |
| Успех после действия | UID/generation evidence плюс непрерывный service probe | Восстановление доверия к скомпрометированному kernel |
| Регистрационный мост | Import failure/digest mismatch, новый работник с пустым cache, scoped credentials и shared-content cleanup | Защиту исполнения на скомпрометированном узле |
| Жизненный цикл / Depdown | TTL/restart, повторное разрушение, несвежий примирение, поздний успех API, частичная очистка, учетные данные revocation/expiry | Удаление точно в срок при недоступном controller/API |
| Публикация | Key/destination persistence, publish/unpublish, client reachability, gateway outage, TTL cleanup и exposure checks | Полную анонимность и доступность публичной overlay сети |
| Статус/проверка | CLI human/JSON output из одной Observation model; stale/UNKNOWN/partial и redaction тестовые данные | Успех операции только по факту наличия audit записи |
| Независимость ML | Lifecycle без ML runtime; missing/timeout/incompatible model переключается на rules + guard | Превосходство выбранной learned policy |
| Сетевой маршрут | Контролируемая egress блокировка и packet/connection evidence | Абсолютную анонимность против любого наблюдателя |
| Научный эффект | Соответствующие сценарии, задержка, неопределенность, cost/latency | Универсальное превосходство ML во всех окружениях |

Для Go-изменений выполнять `go test ./...`, `go vet ./...` и проверку gofmt; build/minimum-toolchain checks закрепить в CI. Live Jenkins/Kubernetes и fault experiments — отдельный tier с явным target, проверкой исходного состояния, cleanup и isolated test resources. Текстовые integration checks не переименовывать в подтверждённое выполнение Jenkins pipeline.

<a id="5-уточнённое-задание-агенту-с-учётом-delta-v3"></a>

## 5. Уточнённое задание агенту с учётом Delta V3

Следующий текст — шаблон задания на продолжение реализации. Фактическая исходная точка определяется статусом подэтапов выше.

> Проект: существующий Go CLI pipeline-tool. Цель — рабочий self-hosted Autonomous Secure Infrastructure Orchestrator с CLI-first lifecycle и совместимым Jenkins path. Исследование выбора recovery action использует этот инструмент. К завершению M4 он работает без ML, поддерживает verified OCI delivery, Kubernetes, durable recovery, status, Tor/I2P publication и проверенный TTL teardown.
>
> Перед каждым этапом прочитай применимые AGENTS.md и актуальные architecture audit/plan. Требования Delta V3 интегрированы в план; новый документ не повод пересказывать старый prompt или перезапускать работу. Проверяй исходный код: findings и строки документа могут устареть. Отделяй подтверждённое поведение, предположения threat model и новые проектные решения.
>
> Продолжай текущий подтверждённый milestone, сохраняя M0→M6; выполняй один выбранный незавершённый подэтап. Не повторяй уже принятые M0.1, M0.3a или программную часть M0.5 без нового дефекта. Не начинай все требования delta одновременно.
>
> Для каждого изменения укажи прежний дефект/недостающий сценарий, новое поведение, compatibility impact, файлы и критерий проверки. Покажи command/config → observable effect → status/result → failure → recover/abort → audit. Модуль должен иметь первого потребителя; не закрывай milestone одними interfaces или research stubs.
>
> Общие инварианты: BuildPlan/PipelinePlan предшествуют ArtifactDescriptor и release authorization; signed intent не содержит build recipe/latest identity. Runtime получает подтверждённый registry дайджест. Bootstrap отделён от runtime recovery. Effects проходят scoped authorization; journal/budgets/cooldowns переживают restart; UNKNOWN сверяется с фактическим состоянием. Не дублируй native Kubernetes healing.
>
> Profile имеет шесть независимых axes, включая lifecycle. ArtifactTransport и ServicePublisher — разные capabilities; обе publication реализации завершаются в M4. TTL хранит абсолютный deadline, teardown подтверждает удаление owned resources/publication и невалидность временных credentials; partial cleanup виден, а stale recovery не воскрешает среду. Status и история доступны без чтения SQLite.
>
> Поддерживай sanctioned lab/cyber-range workloads как обычные policy-constrained deployments. Изоляция, short-lived credentials и reproducible recreation относятся к платформе; malware-specific behavior не включается в core.
>
> Сохраняй текущие команды и тесты, кроме явно документированных security fixes. Детерминированный слой строится раньше ML. Не добавляй dependency/protocol без первого работающего сценария и обоснования. Go dependencies допустимы при выбранной версии, проверке совместимости и воспроизводимой сборке.
>
> Одна Observation model обслуживает status/recovery/audit/dataset/ML. Модель — optional advisor; missing/timeout/incompatible сохраняют rules + guard. Научные результаты не предрешены: static telemetry-aware policy получает те же действия, telemetry, guard и budgets, что ML. Учитывай timeouts/abort, исключай data leakage, сохраняй версии и экспериментальные manifests.
>
> По завершении выбранного подэтапа сообщи, что изменилось, чем подтверждено и какие ограничения остались. Не заявляй реализованной всю магистерскую платформу по одному adapter или passing unit tests.

<a id="6-что-требует-отдельного-решения-до-соответствующего-этапа"></a>

## 6. Что требует отдельного решения до соответствующего этапа

Перед M2: release authority, защищаемые transport свойства, target cluster/namespace, existing registry/trust/scoped credentials, persistent store, механизм единственного active executor и bootstrap/upgrade procedure. До первого runtime эффекта определяются inventory и обработка частичного apply/import.

Перед M3: crash/ownership recovery, восстановление journal/trust history, выбранный credential provider с проверяемой revocation/expiry, cleanup authority, retention, clock-skew policy и поведение при просрочке TTL. Целевая точка отсчёта TTL в этом плане — первое acceptedAt instance; иной вариант требует явного ADR и обновления критериев.

Перед M4: gateway deployment, выбранные Tor/I2P endpoints, publication identity scope/key storage, способ проверки client reachability/unpublish и правила очистки. Перед M5: горизонт H и совокупности эпизодов для зафиксированных показателей, критерии verified success, порядок статистических сравнений, доступность контролируемых overlay endpoints и границы переносимости результатов.

Эти решения не мешают исправлять подтверждённые дефекты и выделять чистое планирование. Они становятся обязательными входами именно тех этапов, на чью корректность влияют.

<a id="7-где-учтены-требования-astra-working-tool-delta-v3"></a>

## 7. Где учтены требования ASTRA WORKING TOOL DELTA V3

| Разделы delta | Изменение общего плана |
|---|---|
| 1–4 | Self-hosted product goal, рабочий Jenkins compatibility path, lifecycle UX; порядок M0–M6 сохраняется |
| 5 | BuildPlan в PipelinePlan → ArtifactDescriptor → Release Authorization → Signed DeploymentIntent, M1–M2 |
| 6–8 | Реальный registry bridge, дайджест confirmation, scoped credentials/cleanup и отдельный bootstrap, M2 |
| 9–10, 23 | Шесть profile axes, sanctioned red-team/cyber-range как рабочие окружения, границы core |
| 11–12 | Durable operational recovery и ограниченный custom action set, M3 |
| 13–15 | Tor/I2P conformance suite и gateway; отдельные рабочие Onion/I2P publishers, M4 |
| 16 | Persistent TTL, verified teardown, partial cleanup и защита от воскрешения, M3 + publication cleanup M4 |
| 17–20 | CLI status/history, explicit operation fields, ownership/fencing и единая Observation, M2–M3 |
| 21 | Полная работа без ML до M6; missing/timeout/incompatible fallback проверяется |
| 22 | Direct TLS/OCI vertical slice с новым delivery episode и отказом источника, M2–M3 |
| 24–25 | Общий критерий рабочего milestone и 14-пунктовый operational gate после M4 |
| 26 | Обновлён будущий agent prompt: продолжать текущий этап, не начинать massive rewrite |

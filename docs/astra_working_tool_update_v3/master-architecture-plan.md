# План эволюции pipeline-tool после архитектурного аудита

<details>
<summary>На других языках</summary>

**Русский** · [English](master-architecture-plan.en.md) · [简体中文](master-architecture-plan.zh-CN.md)

</details>

<a id="план-эволюции-pipeline-tool-после-архитектурного-аудита"></a>

Дата: 2026-09-05. Статус: предложенный план, без изменений реализации.

Основание: [архитектурный аудит](../master-architecture-audit.md). Номера F01–F12 относятся к findings аудита. Этапы ниже имеют проверяемый результат; сроки не оцениваются до фиксации доступного стенда и исследовательского объёма.

<a id="1-решения-которые-следует-зафиксировать"></a>

## 1. Решения, которые следует зафиксировать

| Решение | Предлагаемый вариант | Почему / когда пересматривать |
|---|---|---|
| Исследовательское ядро | Выбор recovery action для проверенной доставки при ограничениях политики | Измеримый action space; не требует сразу реализовывать весь security orchestration |
| Первый workload | Один stateless Deployment в выделенном пространство имён | Убирает пока не определённую семантику persistent data откат |
| граница доверия | Доверенные control plane/controller/store/execution nodes; недоверенные upstream и telemetry inputs | Позволяет проверять заявленные свойства без необоснованного обещания восстановления скомпрометированного host |
| Совместимость CI | Текущие команды и Jenkins adapter сохраняются | Эволюция работающей программы |
| Контракты | PipelinePlan отдельно от immutable artifact descriptor и DeploymentIntent | дайджест появляется после build; release authorization — отдельное полномочие |
| Мост OCI | Существующий private registry, публикация проверенного content graph | Container runtime получает дайджест reference; не нужна собственная CRI/registry реализация |
| Первый transport | OCI по direct TLS, затем один overlay, затем второй | Каждый добавляемый adapter проходит один и тот же conformance suite |
| Жизненный цикл транспорта | Отдельный lab gateway; identities разделены по security domain | Тёплые sessions без общей identity всех workloads; не требуется host daemon |
| Первая persistence модель | Один активный controller и транзакционный SQLite journal на persistent storage | Простой локальный прототип; HA не заявляется. Драйвер/версия выбираются и проверяются в реализации |
| Несколько replicas/HA | Отдельный этап с общим store, CAS/fencing и контролем внешних effects | SQLite-файл не выдаётся за распределённое хранилище |
| ML | Сначала tuned rules, затем простая learned policy, один temporal кандидат | Нужность RL определяется результатом сравнения |
| API/CRD | In-process contracts в MVP; CRD при необходимости Kubernetes-native API/lifecycle | Не вводить одновременно SQLite и CRD как конкурирующие источники authoritative state |

Это рабочие значения для проектирования, а не сведения о уже существующей реализации. Перед M2–M3 их оформить короткими ADR с альтернативами, trust assumptions и условиями пересмотра. Если обязательная тема магистерской работы требует именно deep learning, temporal модель становится обязательным сравниваемым вариантом, но её превосходство остаётся гипотезой.

SQLite поддерживает транзакции; пригодность конкретного journal зависит также от драйвера, настроек durability и storage. Это не транзакция вместе с удалённым Kubernetes API: после сбоя между effect и записью результата потребуется reconciliation. См. [SQLite-транзакции](https://www.sqlite.org/transactional.html).

Для этого MVP выбрать локальное persistent filesystem с корректными locking/fsync; при WAL все использующие БД процессы находятся на одном host, произвольный shared network filesystem исключён. Потеря узла не покрывается обещанием доступности controller. См. [SQLite WAL ограничения](https://www.sqlite.org/wal.html).

Единственный активный исполнитель обеспечивается блокировкой владения процессом и процедурой обновления без перекрытия исполнителей; новый не стартует до подтверждения прекращения старого. Одного `replicas: 1` недостаточно для такого вывода при RollingUpdate. См. [Kubernetes Развертывание](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/).

Профили задавать ортогонально: environment (`demo/research/production`), delivery routes, service publication, execution restrictions и recovery authority. `onion` и `redteam-lab` не взаимоисключающие уровни одного enum. Сочетания проверяются policy; lab label сам по себе не расширяет полномочия.

<a id="2-этапы-и-критерии-завершения"></a>

## 2. Этапы и критерии завершения

<a id="m0-исправить-опасную-семантику-и-измерения"></a>

### M0. Исправить опасную семантику и измерения

Работать небольшими изменениями, не объединять всё в один PR.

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

Первый `PipelinePlan` описывает только реально поддержанные stages, их зависимости, execution identity, условия, typed arguments и требуемые tools. Не делать универсальную workflow DSL. Существующие составные shell scripts отделить как доверенные adapter fragments; пользовательские значения всегда передавать как данные.

Предлагаемые сигнатуры — проектный эскиз, не готовый API:

~~~text
Discover(projectFS, options) -> ProjectSnapshot, Diagnostics
Plan(snapshot, normalizedOptions) -> PipelinePlan
RenderJenkins(plan) -> OutputBundle
Publish(bundle, outputPolicy) -> PublishedFiles
~~~

Критерий M1: одинаковый snapshot/options даёт одинаковый plan/bundle; renderer работает без проектного дерева; старые CLI commands и поддерживаемые strategies сохраняются, кроме отдельно документированных security fixes. Public API versioning вводится только для хранимых/передаваемых контрактов.

<a id="m2-получить-замкнутый-verified-deployment-path"></a>

### M2. Получить замкнутый verified deployment path

Ввести artifact descriptor после сборки и signed intent после release authorization. Зафиксировать подписываемый envelope/schema, trust roots, ожидаемый signer/builder, anti-replay и правила обновления policy. Revision scoped по cluster/namespace/workload: меньшая принятой отклоняется; та же с другим payload отклоняется; та же с тем же payload допускает идемпотентную reconciliation и необходимые corrective effects внутри действующего envelope.

Реализовать direct TLS/OCI adapter, bounded карантин storage, verifier, private registry bridge и scoped Kubernetes executor. Kubeconfig/context/cluster identity — явные зависимости. Bootstrap доверенных компонентов стенда и начальных keys/images выполняется отдельным описанным процессом; контроллер не должен скачивать свои trust roots через ещё не проверенный путь.

Критерии M2:

- Запускается заранее подписанный stateless workload по дайджест.
- Не проходят wrong дайджест, wrong signer, wrong target, expired intent, revoked release, неподходящий provenance и неизвестная обязательная schema version.
- Manifest/config mutation после verify обнаруживается перед apply; все container images включены в проверку.
- При заблокированном внешнем registry новый работник с пустым cache получает образ из approved registry.
- Повтор принятого intent не создаёт дубликаты; изменение desired state требует разрешённой новой revision.
- CLI deploy path и Jenkins path приводят к сопоставимому разрешённому результату; это не означает автоматического байтового равенства всех CI steps.

<a id="m3-deterministic-recovery-с-устойчивым-состоянием"></a>

### M3. Deterministic recovery с устойчивым состоянием

Использовать `RecoveryPlanner`, `Guard`, узкие action executors и `PostActionVerifier`. Начальный набор действий: wait, retry fetch, смена разрешённого source/route, abort/scoped freeze. Не повторять restart, уже выполняемый Kubernetes.

Журнал — обязательная часть MVP. Транзакция сохраняет operation record и резервирует budget до effect. После ambiguous тайм-аут операция становится indeterminate; после restart происходит сверка target и предыдущих результатов. Нельзя обещать exactly-once side effects через сетевой API. При утрате/повреждении budget/trust history controller не начинает «с чистого листа» автоматически.

Recovery policy включает workload/environment scope, max attempts/window, общий concurrency limit, deadline, backoff/jitter bounds, dwell/hysteresis, verification window и допустимые Safe Mode transitions. Значения 3/10m или 60s из исходного промпта — примеры, требующие настройки, не научно обоснованные constants.

Критерии M3:

- Успешный retry, exhausted budget, cooldown, запрещённый fallback и verification failure имеют проверенные переходы.
- Рестарт controller не сбрасывает budget/cooldown и не повторяет неидемпотентный effect вслепую.
- Два конкурентных решения не расходуют одну reservation дважды.
- Expired approval, stale observation и сменившиеся policy/target UID отклоняются.
- Ready старого rollout не считается проверкой нового.
- Safe Mode сохраняет наблюдение и доказательства причины; exit требует описанных preconditions.
- Имеются end-to-end события одного recovery episode, включая timeout/abort и unknown результат.

<a id="m4-добавить-overlay-adapters-по-одному"></a>

### M4. Добавить overlay adapters по одному

Первым реализовать Tor delivery adapter с выбранным конечная точка типом и remote hostname handling; затем I2P через согласованную SAM capability. Для каждого описать authentication, deadlines, reconnect, backpressure, размер ответа, redirects, source identity, measurement windows и unknown health.

Для всех adapters единый conformance suite: тот же content дайджест, cancellation, limit exceeded, partial read, wrong origin, expired evidence, недоступный source, forbidden direct fallback. Если собственные chunks всё-таки понадобятся, authenticated chunk map должна связывать offsets/lengths/hashes с artifact descriptor; сначала использовать OCI blobs и стандартные возможности resume.

ServicePublisher не входит в эту вертикаль. Onion/I2P publication имеет отдельные acceptance criteria для key persistence, client reachability, lifecycle и запрета accidental public exposure.

Критерий M4: корректный маршрут проверяется network evidence, а не только enum в конфигурации; переключение не меняет artifact identity и обязательные policy свойства. Gateway outage и cold bootstrap включены в fault scenarios.

<a id="m5-экспериментальный-протокол-и-сильные-baselines"></a>

### M5. Экспериментальный протокол и сильные baselines

Сначала откалибровать simulator по небольшим измерениям direct/overlay paths; окончательный testbed evaluation оставить на конец. Telemetry schema и fault harness нужны уже на M2–M3, а не после всех transports, как в §29 исходного промпта.

Зафиксировать primary конечная точка и независимую evaluator implementation. Сначала сравнить native reference, fixed retry и настроенные telemetry-aware rules. Разделить первоначальную доставку, rollout latency и service downtime. Не смешивать отказ источника, повреждение артефакта и компрометацию узла в одну неинтерпретируемую среднюю метрику.

Критерий M5: полный набор episode outcomes, no leakage splits, manifests/seeds/versions/resources, воспроизводимый анализ success-at-horizon и uncertainty. Повторные запуски не требуют редактирования данных вручную. Реальные public overlays характеризуются сохранёнными observations, а не обещанием полностью детерминированной сети.

<a id="m6-проверить-полезность-ml"></a>

### M6. Проверить полезность ML

Начать с простой модели на тех же observations и действиях; затем добавить один temporal encoder. RL включать при подтверждённой необходимости последовательных решений с отложенными эффектами. Model inference — непривилегированный advisor с тайм-аут; недоступная модель возвращает управление rules/guard.

Критерий M6: frozen test set, несколько независимых training seeds, одинаковый policy envelope, отдельные proposal violations и executed violations, latency/resource cost, encoder ablation. При отсутствии преимущества сохранить более простую политику и описать границы отрицательного результата.

<a id="3-минимальные-контракты-до-реализации-recovery"></a>

## 3. Минимальные контракты до реализации recovery

| Контракт | Обязательная семантика |
|---|---|
| ProjectSnapshot | Digest/revision входов, обнаруженные capabilities с evidence, diagnostics; абсолютный локальный путь не служит artifact identity |
| PipelinePlan | Версия схемы, deterministic steps, dependencies, execution identity, typed args, expected outputs |
| ArtifactDescriptor | Media type, размер, дайджест, OCI graph/platform, provenance/signature references |
| DeploymentIntent | ID/revision, эмитент, выпуск дайджест, целевой cluster/namespace/workload, манифест дайджест, ссылка на политику, валидность |
| VerificationEvidence | Точные subjects/digests, trust/policy version, verifier identity, проверенные условия и срок применимости |
| Наблюдение | Resource UID/version, source и receive time, sequence, units, freshness, missing/unknown, validity window |
| RecoveryPlan | Operation/incident IDs, target UID/revision, typed action/parameters, preconditions, deadline и postconditions |
| GuardDecision | Permit/deny/reason, план + политика дайджест, целевая привязка, срок действия, ссылка на резервирование бюджета |
| OperationRecord | Durable transitions, attempt, indeterminate outcome, execution/verification evidence и recovery после restart |
| ScanResult | Scanner/ruleset version, subject/scope, coverage, completion status и findings |
| RecoveryEpisode | Вид delivery/service, artifact/workload subject, fault class, causal deployment при наличии, timestamps, terminal reason, measurement quality; service stability window там, где применимо |

`ValidatedArtifact` как экспортируемая Go struct не является границей безопасности: её можно сконструировать вручную. Между процессами передаются evidence/идентификаторы; привилегированный executor проверяет их привязку и актуальность. Внутренние opaque types помогают избежать ошибок, но не заменяют authorization.

<a id="4-проверки-дающие-доказательства-архитектуры"></a>

## 4. Проверки, дающие доказательства архитектуры

| Свойство | Проверка | Что она не доказывает |
|---|---|---|
| Чистый plan/render | Golden/semantic comparisons на фиксированном снимок | Безопасность последующего проектного build script |
| Безопасность снарядов | Boundary tests и безопасный argv echo тестовые данные; отдельно Groovy/Jenkins parsing | Изоляцию CI работник от произвольного кода проекта |
| Артефакт Доверие | Отрицательный тестовые данные: digest/signature/issuer/provenance/expiry/replay | Отсутствие уязвимостей подписанного приложения |
| Безопасность восстановления | Фальшивые часы, точки крушения, события duplicate/stale, параллельные бронирования | Доступность control plane при полном отказе узлов |
| Успех после действия | UID/generation evidence плюс непрерывный service probe | Восстановление доверия к скомпрометированному kernel |
| Сетевой маршрут | Контролируемая egress блокировка и packet/connection evidence | Абсолютную анонимность против любого наблюдателя |
| Научный эффект | Соответствующие сценарии, задержка, неопределенность, cost/latency | Универсальное превосходство ML во всех окружениях |

Для Go-изменений выполнять `go test ./...`, `go vet ./...` и проверку gofmt; build/minimum-toolchain checks закрепить в CI. Live Jenkins/Kubernetes и fault experiments — отдельный tier с явным target, проверкой исходного состояния, cleanup и isolated test resources. Текстовые integration checks не переименовывать в подтверждённое выполнение Jenkins pipeline.

<a id="5-уточнённое-задание-агенту-вместо-исходного-мастер-промпта"></a>

## 5. Уточнённое задание агенту вместо исходного мастер-промпта

Следующий текст — предлагаемый шаблон будущего задания, а не действие, выполняемое этим аудитом.

> Проект: существующий Go CLI pipeline-tool. Цель развития — экспериментально исследовать выбор допустимого recovery action при отказах доставки подписанного OCI артефакта, сохранив работающий Jenkins CLI.
>
> Перед каждым этапом прочитай применимые AGENTS.md и актуальные architecture audit/plan. Проверяй исходный код: findings и строки документа могут устареть. Отделяй подтверждённое поведение, предположения threat model и новые проектные решения.
>
> Выполняй один явно выбранный подэтап. Для начала выбери M0.1: validation и сохранение аргументов на пути Config → shell → Groovy. Затрагивай generator/security, минимально необходимую validation и focused tests. Не начинай одновременно новый core, transports, controller и ML.
>
> Для каждого изменения укажи конкретный прежний дефект, новое поведение, compatibility impact, файлы и критерий проверки. Нужен проверяемый результат, а не интерфейс без потребителя или общая декларация безопасности.
>
> Общие инварианты будущей архитектуры: build plan отличается от post-build deployment intent; digest/trust policy не зависит от маршрута; Kubernetes получает проверенный дайджест через определённый registry bridge; любой effect проходит scoped authorization; recovery budget и журнал переживают restart; unknown результат не повторяется вслепую; успех подтверждается postconditions.
>
> Сохраняй текущие команды и тесты, кроме явно документированных security fixes. Детерминированный слой строится раньше ML. Не добавляй dependency/protocol без первого работающего сценария и обоснования. Go dependencies допустимы при выбранной версии, проверке совместимости и воспроизводимой сборке.
>
> Научные результаты не предрешены: static telemetry-aware policy получает те же действия, telemetry, guard и budgets, что ML. Учитывай timeouts/abort, исключай data leakage, сохраняй версии и экспериментальные manifests.
>
> По завершении выбранного подэтапа сообщи, что изменилось, чем подтверждено и какие ограничения остались. Не заявляй реализованной всю магистерскую платформу по одному adapter или passing unit tests.

<a id="6-что-требует-отдельного-решения-до-соответствующего-этапа"></a>

## 6. Что требует отдельного решения до соответствующего этапа

Перед M2: кто имеет право авторизовать release, что именно скрывает transport policy, какой кластер/namespace является test target и какой existing registry будет bridge. Перед M3: где физически хранится journal и как восстанавливается доверенное состояние после его потери. Перед M5: первичная исследовательская гипотеза и конечная точка, доступность контролируемых overlay endpoints и границы переносимости результатов.

Эти решения не мешают исправлять подтверждённые дефекты и выделять чистое планирование. Они становятся обязательными входами именно тех этапов, на чью корректность влияют.

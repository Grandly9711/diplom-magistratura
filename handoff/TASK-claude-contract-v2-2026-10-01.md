# Следующие срезы Codex и Claude: контракт и модель Attempt

Дата: 01.10.2026. Подготовил: Codex. База: `f43938b152eeee30f3c2e3e7fea0194370a0a2dd`. Это задание и предложение распределения работы, не новый принятый ADR. Внешнему Claude ничего автоматически не отправлено.

## Задание для передачи Claude

Подготовь вторую редакцию своего `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md` по независимому ревью Codex. Цель — закрыть неоднозначности контракта перед CRD и реконструкцией SQL. Runtime сейчас остаётся legacy Jenkins CLI; TARGET A′ не считать реализованным.

Прочитай:

1. `AGENTS.md`, `handoff/START-HERE.md` и `.agents/skills/implement-a-prime/SKILL.md` с references.
2. `handoff/AGENT-CONTEXT.md`, `handoff/ADR.md`, оба ADR от 29.09.
3. Свой черновик, `handoff/POTENTIAL-BUGS-AND-GATES.md` P01–P09.
4. `handoff/REVIEW-codex-contract-and-matrix-2026-10-01.md`.

Разрешённые изменения:

- `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md` — авторский контракт.
- `handoff/REVIEW-RESPONSE-claude-contract-2026-10-01.md` — новый ответ по каждому замечанию.
- При необходимости `handoff/DRAFT-ADR-SecureWorkload-2026-10-01.md` — проект решений, явно ещё не принятых.

Содержание среза:

- **SW01:** определить доверенную привязку release authorization к CR UID/generation, источник principal, область уникальности request ID и перенос binding при recreate. UID первого CR неизвестен до его создания: описать полный порядок выдачи/привязки авторизации, а не только добавить поле. Предусмотреть повтор event и replay на другой CR.
- **SW02:** разделить принятие intent и готовность к dispatch. Определить барьер успешной установки finalizer, проверку текущего UID/версии и deletionTimestamp, реакцию на NotFound/конфликт, остановку queued work и гонку cancellation с dispatch. Для уже возможной отправки сохранять UNKNOWN/reconciliation, без обещания Kubernetes fencing.
- **SW03:** задать полную таблицу случаев изменения generation, specDigest, clientRequestID и authorizationRef. Выбрать поведение при изменении только ссылки, описать перепроверку разрешения и отсутствие второго Effect/dispatch.
- **SW04:** согласовать ControlDomain/Placement/CoordinationScope, составные связи и область уникальности, `holder_worker_id`, claim/renew, срок lease и CAS. Указать требуемые ограничения для новой SQL-схемы, пока без миграции.
- По K1–K6 и Q1–Q8 дать конкретные рекомендации и альтернативы. Отделить уже принятые требования от новых решений-кандидатов. Не превращать проект ADR в принятый документ без решения владельца/ведущего.

Ограничения:

- Не изменять Go, существующие ADR/контекст, SQL, Kubernetes manifests и матрицу Astra в этом срезе.
- Не редактировать отчёт Codex или его будущий пакет модели Attempt.
- Не выполнять миграции и действия в кластере. Не называть перечисленные negative cases выполненными тестами.
- Соблюдать проектные правила: не читать секреты/.env, не менять Git config/remotes/hooks, не делать push.

Приёмка:

1. Для каждого SW01–SW04: accepted/contested/open, точная правка или аргумент со ссылкой на контракт. SW02 остаётся гипотезой о реализации до envtest; исправление текста не является её runtime-проверкой.
2. Описаны допустимые и запрещённые случаи: другой UID/generation, repeated event, prune до/после finalizer, смена только authorizationRef, истёкший lease, чужой ControlDomain.
3. Каждый случай имеет ожидаемый исход, состояние Operation/Attempt и условие допуска к dispatch. Нельзя смешивать отсутствие объекта сейчас с доказанным NO_EFFECT.
4. Привязка authorizations, lifecycle и scope образует последовательный протокол, который можно реализовать без угадывания отказных веток.
5. Ответ содержит изменённые пути, diff/commit при наличии, remaining decisions и перечень действительно выполненных проверок. Для этого документа полного Go-прогона не требуется, если код не менялся.

Верни файлы и краткое объяснение. Codex независимо проверит полный diff. Другие агенты не считаются подключёнными; передача через владельца.

## Отдельный срез, который может взять Codex

Чистая Go-модель переходов `EffectAttempt` по уже заданным правилам `handoff/AGENT-CONTEXT.md:140–148` и `handoff/diagrams/09-effect-attempt-state.mmd`. Код пока не начат. Предлагаемые собственные пути: новый `internal/aprime/domain/attempt/` и отдельный отчёт `handoff/IMPLEMENTATION-codex-attempt-fsm-2026-10-01.md`.

Текущий `internal/domain` хранит legacy DTO и по локальному AGENTS.md не допускает поведение. Новая модель размещается отдельно; существующие публичные DTO и CLI не меняются.

Первый объём:

- Модель допустимых переходов одной Attempt и отказов при недопустимых событиях, без I/O, часов, environment и внешних зависимостей.
- Indeterminate/UNKNOWN допускает наблюдение/ожидание/reconciliation, но не повторный dispatch.
- Терминальная Attempt не возвращается в Executing.
- `ReconciledAbsent` не даёт same-Effect retry; `FailedNoEffect` позволяет только предложить новую Attempt того же Effect с новым Guard/budget циклом.
- Проверки достижимости запрещённых переходов и содержательный мутант, разрешающий dispatch из UNKNOWN: отрицательная проверка должна стать красной.
- Комментарии сущностей по `entity-comments.md`, явная граница между моделью переходов и будущей проверкой доказательств.

Эта модель не выдаёт AuthorizedCommand, не верифицирует подписи/evidence, не фиксирует dispatch marker и не утверждает выполнение SQL/Kubernetes гарантий. Событие о проверенном evidence означает вход от будущего доверенного application service; одно событие/enum не служит разрешением на внешний effect. Физический dispatch и финализация по proof будут отдельными срезами после согласования контрактов.

Перед реализацией — зафиксировать пределы среза, сверить граф с ADR и сделать содержательную отрицательную проверку. После — `gofmt`, полный Go build/test/vet, команды и exit codes, ограничения и передача полного diff Claude/Astra для независимого ревью. Существующий зелёный legacy baseline не выдаётся за проверку новой модели.

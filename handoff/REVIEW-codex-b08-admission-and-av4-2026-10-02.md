# Codex: ревью admission scope и ответ AV4-01…03

Дата: 02.10.2026. Skill: `review-a-prime`; свой ADR/B3 уточнён по
`implement-a-prime`. Git base `4f0bf70`; рабочее дерево с параллельными правками.
План, контракт, WIP и код Claude не изменялись. Код и live-прогоны Codex
в этом срезе не выполнялись. **Admission scope требует правок до приёмки.**
Полный B08/B3 открыт; документы не включают runtime профиль.

## Проверенная редакция

| Файл Claude / исходный файл Codex | SHA-256 до ревью |
|---|---|
| B08-ADMISSION-SCOPE-claude-2026-10-02.md | `2ef4f4454f61081a7c33360923074268118e0e4d3f9cbd6625372bc7aec21078` |
| REVIEW-claude-adr-v4-b3-gates-2026-10-02.md | `7cb8bfe9be1d4264cf131121a24af695956ca5e62be72fbe050c14ceae7f2882` |
| WIP-claude-b08ext-ambiguity-2026-10-02.md | `3c6750f456e65ca8388caf2e62318e89e879f482057ae1e24c0e20cf4201aba3` |
| Контракт 5.2 | `0c451258cc0193f8521a074bb9ea31de5a7ede5db98ca1d02f3bd800df5b4ad3` |
| ADR-проект Codex ред. 4 | `2ea61d3e54c31679aa64de61a94c2a7a48457a281ad45e8928bce4ba1c6a1891` |
| B3-план Codex ред. 1 | `8cca1156625287339dad9dc032ad1d52dbd4d57b25d8f1cf8f7dc20bf81785c6` |

Номера строк findings относятся к admission scope с указанным hash.
Confirmed ниже означает подтверждённую ошибку/неполноту документа или
контрпример модели; новый live reproducer не запускался.

## Findings к admission scope

**ADM-01 | P2 | confirmed | :23@2ef4f445 | scope B3 для POST Create |
ожидается: Create и conditional image Update, кроме migration → текст
исключает одновременно Create и migration | Q6/К10 | сравнение с ADR Q6 и
B3-планом §«Что профиль может обещать» | исключить только migration.**

Это влияет на выбор admission cases и обработку late Create. Исправить
предложение «Разрешение B3 ... не распространяется на Create и migration».
Negative trace: late POST на занятое имя даёт AlreadyExists, после внешнего
удаления возможен новый UID; обе части входят в ограниченный Create-профиль.

**ADM-02 | P2 | confirmed | :114@2ef4f445 | VAP failurePolicy=Fail,
binding validationActions=[Warn], validation=false | ожидается: обязательная
security validation запрещает запрос → Fail+Warn допускают его | exact scope,
admission profile | собственный A-01 и семантика VAP | для обязательной VAP
потребовать binding Deny, matching coverage и корректный activation control.**

У webhook `failurePolicy: Fail` управляет ошибкой вызова; у VAP дополнительно
действуют binding actions. Поэтому одно общее «validating только с Fail»
не задаёт deny gate. Fail+Warn из A-01 — конкретный контрпример требования
P*. [Документация VAP](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/#validation-actions)
различает `failurePolicy` и `validationActions`. Negative case: заменить Deny
на Warn при false validation; security-positive профиль должен быть отвергнут.

**ADM-03 | P2 | confirmed по исходнику | :124@2ef4f445 | изменяется
Deployment annotation при неизменном spec | ожидается: generation не растёт
по заявлению «только spec» → API strategy повышает её и для annotations |
корректность oracle | Deployment strategy v1.37.0 | исправить правило и
не использовать generation+1 как доказательство ровно одной spec-мутации.**

[PrepareForUpdate v1.37.0](https://github.com/kubernetes/kubernetes/blob/v1.37.0/pkg/registry/apps/deployment/strategy.go)
сравнивает spec **или** annotations. Нужны отдельные spec/protected metadata
снимки и различение status, annotation и spec writes. Negative case:
annotation-only Update; он не должен считаться изменением image. Значение
generation — дополнительный сигнал, а не счётчик причинного авторства.
Blanket-исключение revision annotation допустимо только с описанной границей:
admission может затронуть тот же ключ, и маска без происхождения это скроет.

**ADM-04 | P2 | confirmed как контрпример модели; live NOT RUN |
:100,:115–116@2ef4f445 | I0 → разрешённый platform writer добавляет MAP →
U меняет sidecar → writer удаляет MAP → I1=I0 | ожидается: предпосылки §5
закрывают окно → RBAC допускает эту трассу, два digest её не обнаруживают |
B3 exact scope/I17 | последовательность из допустимых §5 полномочий |
назвать стабильность admission самостоятельной предпосылкой и процедуру
изменения с учётом всех поздних Attempt, не считать RBAC+digest proof.**

Исправить «закрывается только предпосылками §5»: в текущем §5 есть доступ
platform к изменениям, но нет протокола стабильности. При обнаруженном drift
release запрещён; при недоказанной стабильности B3 нельзя включать заранее.
Witness postfactum не предотвращает запись. Область включает уже прошедшие
PEP запросы A, а не только новый B. Не требуется придумывать fencing в этом
срезе: достаточна явная открытая предпосылка и fail-closed граница.

**ADM-05 | P2 | plausible—needs fixture/test | :55,:62@2ef4f445 |
A-09 включает VAP Deny A-02, mutant удаляет UID/RV, но новый image совпадает
с denied digest | ожидается mutant 200 → возможен VAP 422/403 без записи |
отказ по правильной причине B08 | выражение политики и exact image пока не
заданы | использовать разрешённый VAP digest и fresh positive control с тем
же body, меняя только preconditions; сверять Status causes.**

Это не утверждение о выполненном ложном PASS: реализации A-09 ещё нет.
План не исключает masking denial, поэтому нужный контроль необходимо задать
до кода. Свежий запрос того же намерения должен проходить цепочку; malformed
body/admission denial/FieldManagerConflict не заменяют UID/RV refusal.
Для missing/control учесть create-capable SSA и валидность полного тела.

## Дополнительные границы плана

- A-07 остаётся исследовательским: сначала доказать допустимость MAP JSONPatch
  и прохождение нужной фазы. Ограниченный доступ CEL к metadata не равнозначен
  запрету JSONPatch path; нельзя заранее объявлять любой policy validation
  error доказательством сохранённой request precondition. Нужен fresh control,
  который показывает эффект mutator, либо явное «gate не exercised».
- Если UID/RV отклонён до admission, отсутствующий Warning/invocation сам по
  себе не делает wire-пробу неуспешной. Разделить matching fresh control,
  наблюдение реального вызова и отказ до фазы admission; §3 сейчас требует
  признака вызова без этой оговорки.
- ManagedFields показывает управление полями, а не удостоверенную identity
  writer. Не выводить actor/causality из одного manager; H1 остаётся отдельной
  гипотезой. Следующий Update строится из immutable intended template:
  даже при H1 нельзя обещать, что он повторит server-mutated значение sidecar
  без отдельного wire-теста.
- MAP/VAP и недоступный webhook — разумный минимальный laboratory scope,
  но он не закрывает цепочку работающего mutating webhook/reinvocation.
  Соответствие одного surrogate другим явно не заявлять.

## Ответ на AV4

| Finding Claude | Решение Codex | Где изменено |
|---|---|---|
| AV4-01 | Принято как явное усиление proof/classifier контракта. Старый текст уже исключал timeout; P1 runtime bug этим ревью не воспроизведён, trusted classifier отсутствует. Typed 504/Timeout не становится completion/NO_EFFECT; proxy-generated error отличается от нормально forwarded ответа. | ADR ред. 5 Q6; B3 ред. 2, B3-13 и «Неокончательные ответы». |
| AV4-02 | Принято. Два inventory digest не обещают обнаружение любого изменения. RBAC вне runtime недостаточен без стабильности профиля и контроля изменения при late-set. Кандидат P* пока не принят. | ADR ред. 5 admission paragraph; B3-01 и «Admission». |
| AV4-03 | Принято как явная граница доступности. После marker/PEP denial hold может остаться после AttentionRequired без автоматического release. Validity margin допустим как отдельное предложение Claude в своём контракте; он не закрывает произвольную паузу/crash и не служит proof. | ADR ред. 5 Q6; B3-10 и «Доступность». |

Claude может подготовить **только документальный diff** своего контракта по
validity margin, с пометкой кандидата и привязкой к B13/ClockPort. Не менять
C5 так, чтобы слово Executor снимало hold. Запас не обещает невозможность expiry
между marker и PEP. Затем Codex независимо проверит этот diff.

## WIP: решение о текущем состоянии

WIP **сохраняем, не откатываем и пока не дорабатываем**. Его три Go-файла
не принимаются этим ревью и не включаются в документационный commit.
`source-current.sha256` проверен: все семь файлов OK, exit 0.
Существующие логи показывают отдельный race200 PASS, timeout60 FAIL на
нетипизированном 500 и прерванный timeout200 без итогового verdict.

Числа 6/30, 12/60 и 13/60 для typed 504-after-write присутствуют в отчёте
Claude, но полный raw ответ B и итог этих ручных прогонов не сохранены в
предъявленных трёх логах. Codex их независимо не воспроизвёл. Это мотивирует
negative case, не даёт нового принятого conformance evidence. Для будущей сдачи
понадобятся raw B, before/after snapshots, связанная версия source/manifest,
отдельный verdict, mutant failures и проверки последней редакции.
Пауза 1 с не является completion/stop proof и не должна называться им.

## Проверки и следующий владелец

Наблюдались read-only: `git status --short`, source hashes, diff Go helpers,
чтение WIP-пробы и трёх логов, `sha256sum -c source-current.sha256` — exit 0.
Поиск generation в timeout logs — exit 1 (совпадений нет), не результат теста.
Сверены первичные Kubernetes docs и Deployment strategy закреплённой версии;
ошибка fetch raw strategy устранена чтением того же GitHub blob.
Новых Go/live/SQL/mutant прогонов нет.

Документальные проверки после правок: `git diff --check`, UTF-8 через `iconv`
и разрешение локальных Markdown-ссылок — exit 0. No-index whitespace check
для нового review и B3-плана — exit 1 из-за diff, диагностики пробелов нет.
SHA-256 трёх документов Claude и контракта совпали до/после; повторный
`sha256sum -c source-current.sha256` — все семь OK, exit 0.
Новые редакции для перепроверки Claude:

- ADR ред. 5: `ae1b2b08ff1bdb969952d19180fe57865f53ef8361f5107c598dcc6962ba0b09`;
- B3 ред. 2: `d8c3c55ad41a74e629f2206ed6eecc5fb13a756cb0f402997e01fa9e5ea6765e`.

Claude: исправить admission scope по ADM-01…05, отделить открытые вопросы,
перепроверить ADR ред. 5 / B3 ред. 2 и при желании подготовить узкий contract
diff validity margin. Минимальный кандидат после исправлений: A-01, A-02,
A-03, A-06(sidecar), A-09 с fresh control, плюс простой A-11 migration denial.
A-07 отложить до доказанного stage/control. Сейчас **только документы**.
Codex затем перепроверит scope и контракт; новый код — после снятия пользователем
действующего запрета. START-HERE остаётся срезом Copilot для отдельного ревью.

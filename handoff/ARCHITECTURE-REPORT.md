# pipeline-tool A′ — согласованный архитектурный отчёт

Версия сводной редакции: 28 сентября 2026 года (дополнение по Witness signature check)  
Формат: один Markdown-файл для Obsidian со встроенными Mermaid-диаграммами 01–24  
Статус: **проект синхронизации** целевой модели. Решения владельца в §12 приняты; перечисленные там вопросы реализации и эксплуатации ещё требуют проверки до объявления runtime-гарантий.

**Дополнение 29.09.2026 о продукте:** `ADR-2026-09-29-GITOPS-SCALE.md` меняет статус Argo CD/CRD и горизонтального масштабирования на **обязательную цель продукта после диплома**. Этот исторический отчёт и его 24 диаграммы остаются моделью, а не свидетельством реализации. Одноузловой THESIS-профиль не должен превращаться в singleton-инвариант схемы. §10 ниже содержит устаревший пункт о слиянии с v1 от 13.09: она безвозвратно утрачена; актуальный порядок дан в [`AGENT-KICKOFF.md`](ARCHIVE.md#agent-kickoff.md).

**Дополнение 29.09.2026 об аттестации:** `ADR-2026-09-29-ATTESTATION-INTEROP.md` принимает in-toto Statement/v1 + DSSE как внешний формат `VerifiedOutcomeAttestation` и имя `ObservationWitness`. Во встроенных исторических Mermaid-схемах `Witness` означает наш независимый Kubernetes-наблюдатель, а не одноимённый инструмент in-toto; они не были механически переименованы. Формат не доказывает автоматической поддержки произвольного predicate в сторонних продуктах. Подписанный коммит и tracking-метка Argo не заменяют проверку release authorization.

> [!important] Как читать статусы
> `[П]` — утверждение проверено чтением приложенного файла, но не запуском кода; `[В]` — вывод из документов, отдельно не проверенный; `[О]` — оценка. `TARGET` описывает требование, `AS-IS` — лишь подтверждённое состояние артефактов, `FUTURE/OUT` — за пределами дипломного профиля. Диаграмма, SQL-файл и написанный тест не доказывают runtime-гарантию.

## 1. Источники и пределы синхронизации

[П] Сопоставлены `FINAL-ARCHITECTURE-REPORT-OBSIDIAN(1).md` (13.09), архив `architecture-model-2026-09-22(1).zip` (`README.md`, `AGENT-CONTEXT.md`, `ALL-DIAGRAMS.md`, Mermaid-исходники), `DELTA-BRIEF-FOR-SECOND-AGENT.md`, `AGENT-ONBOARDING-PROMPT.md` и архив `witness-signature-check-2026-09-28(2).zip` с SQL, тестами и кратким логом прогона. Рабочая v1 от 13.09 и исходники Go не предоставлены. Этот отчёт отличает требования от исполнения на старом SQL-снимке и от непроверенной Go-реализации.

[П] Для диаграмм 01–21 и 24 использованы исходники архива. Схемы 22 и 23 взяты из отчёта 13.09, где имели статус **FUTURE/OUT**, поскольку в архиве нет их исходников; решение 29.09 перевело их содержание в PRODUCT TARGET. Внесённые при сборке смысловые правки и все нерешённые вопросы перечислены ниже; встроенные диаграммы являются редакцией этого отчёта, а не побайтовой копией архива.

## 2. Резюме и границы тезиса

Цель A′ — безопасно доставлять подписанный OCI-артефакт по digest в один точно определённый namespaced Kubernetes Deployment/container при выборочных сбоях сети, потере ответа и перезапуске компонентов. После отправки запроса timeout не говорит, применил ли Kubernetes изменение. Система должна сохранить неопределённость, получить независимое наблюдение и только затем решить, подтверждён ли результат, либо нужен новый план. Она не обещает exactly-once effect, причинное доказательство авторства изменения и fencing Kubernetes API.

Архитектура следует Ports and Adapters с циклом MAPE-K. Guard — чистый PDP, Executor — PEP. PostgreSQL хранит authoritative operation state, бюджеты, epochs и связи с доказательствами. Большие трассы и модели допускается вынести в content-addressed storage с digest и ссылкой в БД. Протокол целевого действия:

```text
TargetSpec → KubeSession → TargetResolution → ActionPlan
  → GuardDecision → AuthorizedCommand → ExecutionReceipt
  → ObservationRequest → VerificationEvidence → Reconciler → BoundTarget

Operation → Effect(immutable ActionPlan) → EffectAttempt → Receipt / Evidence
```

### Гипотезы и заявка на новизну

- **H1, безопасность:** при заданных доверенных предпосылках сохраняются ownership, exact-target authorization и запрет blind redispatch при сетевых и процессных сбоях, даже если Advisor предлагает произвольное действие. Формальная проверка целевого свойства `NoBlindRedispatch` должна включать мутантную модель, для которой TLC находит контрпример.
- **H2, полезность обучения:** обученная политика выбора времени и допустимого профиля наблюдения повышает `verified_desired_state_by_H` в общем бюджете контактов по сравнению прежде всего с `TunedRulesPolicy`. Отрицательный результат также допустим, если эксперимент корректен.
- [В] Возможная научная заявка относится к **сочетанию** независимого свидетельствования состояния, явной эпистемической классификации внешнего эффекта, проверяемого запрета слепого повтора и ограниченного выбора момента наблюдения моделью. Она требует систематического поиска публикаций и патентов; наличие отдельных механизмов не доказывает новизну.
- [П] В переданном onboarding Kapsel назван ближайшим аналогом: `UNKNOWN`, запрет blind retry и подписанная квитанция сами по себе не новы. Не считать отдельной новизной GitOps, SSA, подписи образов, Tor/I2P, PostgreSQL, разделение ролей или применение ИИ в Kubernetes. Сравнение с Kapsel пока является заявлением контекстного документа, не независимым аудитом его кода.

Обученный Advisor и эксперимент H2 — обязательный **результат диплома**. В работающей системе Advisor не является обязательной зависимостью безопасности: при `ABSTAIN`, ошибке или отсутствии модели действует детерминированная `RulesPolicy`.

## 3. Что создано и что ещё не доказано

| Уровень | Наблюдаемое состояние |
|---|---|
| `[П]` Артефакты | В архиве 22 отдельных Mermaid-исходника (01–21, 24), core DDL, role bootstrap, research extension, Witness migration и SQL-test. Отчёт 13.09 содержит схемы 22/23 и пять более поздних текстовых уточнений. |
| `[В]` Старый SQL-прогон | В отчёте 13.09 описан успешный прогон core DDL v1, role bootstrap и research extension на PostgreSQL 18.6 с исправлением owner identity-sequence. Машиночитаемого лога в предоставленных файлах нет; это **сообщённый результат**, а не повторно проверенный факт. |
| `[П]` Witness migrations | Архив 28.09 содержит лог: PostgreSQL 16.13, миграции 22.09 и 28.09 применены к **снимку 12.09**, ревизия 2 миграции 28.09 прогнана строгим `run-all-strict.sh` (без подавления ошибок, полный лог): 11/11 и 22/22; три мутанта (без binding-gate, без карантина при отзыве ключа, без окончательности `invalid`) убиты ожидаемыми проверками. Рабочая v1 от 13.09 не проверена; Ed25519 и Executor PEP в SQL не проверяются. Прежний `run-all.sh` с `|| true` из комплекта удалён. |
| `[П]` I23/I24 | В `README.md` отмечены как спроектированные, но не реализованные в DDL. Caller в v1 ещё может передать терминальное состояние; целевой `finalize_attempt(attempt_id, proof_ref)` и scope-keyed lease относятся к следующей миграции. |
| `[П]` Не реализовано в приложенных файлах | TLA+-модель и её мутант, лабораторное подтверждение условного SSA, криптографическая проверка Ed25519 в Go, независимая проверка Executor PEP, исполняемый Witness/Advisor, материальные трассы и golden episode, исходные Go-сервисы и runtime-проверки Tor. SQL-тесты проверяют записи и права, но не подпись на байтах. |

PostgreSQL 18.6 — версия **описанного** прогона v1, не минимальное требование платформы. Указание «15+» в старых схемах означало заявленную совместимость, которая не подтверждена испытанием всех версий. На диаграммах ниже написано «PostgreSQL — v1 сообщённый прогон: 18.6».

## 4. Дипломный профиль, возможности и доверие

В границе THESIS: один ControlDomain, один проверенный cluster identity, один LogicalWorkload/Placement, один CoordinationScope и один активный mutation writer; только один namespaced Deployment с одним заданным контейнером; pin образа по digest; Kubernetes Create для отсутствующего объекта и owned conditional SSA update. Delete, adoption, произвольный Kubernetes resource и скрытый route fallback не входят в профиль. Kubelet получает образ собственным сетевым путём: путь Controller к Registry сам по себе не подтверждает успешность pull на узле.

| Процесс | Полномочия и запреты | Доказательная граница |
|---|---|---|
| Controller | Intent, Guard, plan, challenge, Reconciler и terminalization; чтение Kubernetes, отдельная DB-роль | Не должен выдавать свидетельство вместо Witness; подпись проверяет до окончательного решения |
| Executor | Получает только `AuthorizedCommand`, отдельный MutateOwned credential и роль для marker/receipt | Не создаёт разрешающие authorization/GuardDecision и не свидетельствует свой результат (I28) |
| Witness | Отдельный процесс, ключ, read-only Kubernetes credential, роль `pipeline_witness` с правом на `submit_evidence` | Подписывает **наблюдение** состояния; не доказывает причинность изменения и не выбирает `SUCCEEDED` |
| Advisor | Изолированный процесс, только очищенные признаки и замаскированные кандидаты; без DB/Kubernetes credentials | Его произвольное поведение не должно нарушать safety (I30) |

Проверка OCI-подписи и выпуск `ArtifactAuthorization` логически принадлежат контролируемому пути авторизации до выдачи команды, а не Executor. **Authorizer — логический компонент Controller** (ADR-2026-09-28-outcome-trust, решение 4); вынос в отдельный процесс — FUTURE, интерфейсы должны это допускать. Такое размещение не защищает от полного захвата Controller. Если процессы размещены на одном узле, разные credentials не образуют независимую границу против компрометации всего узла.

Независимые `ObserveSession`, `MutateOwnedSession` и `Bootstrap` имеют разные credentials/RBAC, но привязаны к одной проверенной identity кластера. Имя kubeconfig context — диагностический атрибут, не доказательство identity. Существующий объект нельзя усыновить по одной owner annotation. Первоначальный `ResourceBinding` появляется **только после собственного Create и свежего post-effect evidence**; для Update требуются прежний binding, fresh UID/RV/owner/container match, server-enforced precondition, выделенный field manager и `force=false`. `AlreadyExists` ведёт к повторному чтению и новому плану, не к SSA-upsert.

### Транспорт

Последний вводный контекст требует `direct_mtls` и один из `tor_exit_tls` / `tor_onion_mtls` для дипломного профиля. `i2p_destination_tls` — только демонстрация расширяемости порта для I2P-native endpoint. Профиль задаёт пользователь в разрешении на конкретное действие; Advisor его не выбирает, адаптер не переключает маршрут и не делает скрытый retry. **Подпись пользовательского намерения — FUTURE/OUT** (решение 3 ADR): входной API аутентифицирует и авторизует отправителя и записывает principal, точную ревизию и digest намерения, транспортный профиль и область цели. Tor-профиль сам по себе не меняет источник и путь загрузки образа kubelet.

## 5. Эффект, неопределённость и свидетельство

`Operation` — дедуплицируемый логический запрос; `Effect` — одно намеренное внешнее действие, связанное с immutable `ActionPlan`; `EffectAttempt` — одна физическая попытка dispatch. `operation_id`, `idempotency_key` и `attempt_id` не взаимозаменяемы. Retry того же Effect возможен только после достаточного протокольного `NO_EFFECT`; re-plan создаёт новый Effect в рамках Operation.

В первой транзакции сохраняются план, решение Guard, attempt и резервация бюджетов. Перед I/O в отдельной транзакции Executor повторно проверяет lease/epoch, trust epoch, время, capability, cluster identity и preconditions, затем фиксирует консервативное `may_have_been_sent`. Только после commit выполняется ровно одна внешняя попытка. Crash между marker и фактической отправкой сохраняет неопределённость. БД и Kubernetes не образуют общую транзакцию.

`ExecutionReceipt` свидетельствует об ответе, полученном Executor, но не доказывает итоговое состояние. Controller выдаёт `ObservationRequest` с nonce и серверным `expires_at`, Witness своим read-only credential выполняет точное чтение и отправляет подписанное наблюдение в БД. `received_at` ставит БД; `witness_observed_at` информативно. Принимающая процедура проверяет роль, ключевой статус, nonce, окно, связь с попыткой/целью и digest объекта. **PostgreSQL не проверяет Ed25519 в предоставленных миграциях.** Controller должен проверить канонические подписанные байты по закреплённому вне БД trust bundle и вызвать `pipeline_api.record_evidence_signature_check`. Миграция 28.09 не даёт сделать binding активным без соответствующей записи `valid`; целевой `finalize_attempt(attempt_id, proof_ref)` обязан применять тот же предикат для исходов на основе Witness evidence (`succeeded`, наблюдённый `reconciled_absent`); для `failed_no_effect`, `denied`, `cancelled` и `attention_required` он проверяет типизированное основание, которое может существовать без Witness verification (ADR, уточнение 5). Отдельный Executor PEP должен повторно проверить подпись и статус ключа в точке последующей мутации по binding. Эти Go-проверки в архиве отсутствуют; аудитор выполняет независимую проверку офлайн.

Поскольку nonce расходуется при приёме evidence до криптографической проверки Controller, поддельный ответ может потребовать нового challenge и исчерпать бюджет наблюдений. Это отдельный риск доступности. Запись `valid` является утверждением Controller, а не криптографической проверкой БД; украденная учётная запись Controller в сочетании с подложным evidence способна создать ложный terminal/binding state, если независимые use-site проверки отсутствуют. Executor PEP должен отказать **до dispatch**, даже при подложной строке `valid`. Ревизия 2 миграции 28.09: `pipeline_security.revoke_witness_key` атомарно переводит зависимые `active` bindings в quarantine и пишет событие; плановая `rotate_witness_trust_bundle` карантина не вызывает — старые проверки теряют силу, bindings попадают в очередь `bindings_pending_signature_reverification`, до перепроверки Executor PEP мутаций по ним не выполняет. `unverifiable` больше не окончателен; `invalid` окончателен навсегда. [П] только на снимке 12.09.

Три оси `VerificationEvidence`:

| Ось | Возможные значения | Вопрос |
|---|---|---|
| `desired_state_status` | verified / not_verified / conflict / unavailable | Выполнен ли desired predicate сейчас? |
| `effect_history_status` | observed / no_effect_proven / unknown | Что известно об истории именно этого Effect? |
| `resource_presence` | present / absent / unknown / not_applicable | Есть ли ресурс сейчас? |

Текущий `NotFound` доказывает только `CURRENTLY_ABSENT`: объект мог быть создан, а затем удалён. Он не разрешает повторить прежний Effect. `NO_EFFECT_PROVEN` требует доказательства, специфичного к эффекту (например, локальной отмены **до** dispatch или документированной окончательной ошибки API); исчерпывающая таблица источников evidence пока не согласована. Reconciler классифицирует **принятое** evidence. Целевой `finalize_attempt(attempt_id, proof_ref)` сам выводит терминальное состояние из неизменяемого типизированного основания. Для Witness-наблюдения `proof_ref` указывает на `verification_id`; окончательный protocol proof или отказ до dispatch имеют другой тип основания. Caller не передаёт `succeeded` как аргумент. Пока DDL v2 не реализована, I23 — только TARGET.

## 6. Криптография, PostgreSQL и восстановление

OCI-артефакт задаётся `repository@digest`. Проверяются подпись, signer identity, policy version, срок, trust epoch и требуемые политикой attestations. При подозрении на компрометацию подписанта блокируются новые deploy, повышается соответствующий TrustDomain epoch, ещё не отправленные решения старого epoch отклоняются PEP, активные bindings помещаются в quarantine; rollback требует отдельного разрешения известного digest. Подпись после утечки закрытого ключа не отличает владельца от злоумышленника.

PostgreSQL — отдельная authoritative граница: `store_uuid`, процедурный API, ограниченные роли, mTLS/private endpoint, блокировки и CAS. Целевая модель не выдаёт lease за Kubernetes fencing. Runtime roles не должны получать DDL/DELETE/TRUNCATE. Ревизия 2 SQL Witness migration содержит гранты Witness-контура; права по остальным таблицам и совместимость с рабочей v1 ещё нужно согласовать и проверить. Одного объявления роли на схеме недостаточно.

После PITR Kubernetes не откатывается. `continuity anchor` — независимый якорь внешней истории, который сверяется при restore; это **не Witness**, наблюдающий Kubernetes. Предусмотрены новый `ContinuityEpoch`, запрет mutation до повторной проверки target и карантин спорных bindings. Независимый WORM export и рабочий PITR — TARGET, не подтверждённый runtime в предоставленных материалах.

## 7. Advisor и исследовательские данные

Advisor выбирает только `ObserveAfter(Δ, observationProfile)` из сформированного и до вызова модели замаскированного множества; допустим `ABSTAIN` с записью причины и fallback на `RulesPolicy`. `Wait` содержится в Δ. `Reconcile` — детерминированная классификация evidence; `ESCALATE` и `ABORT` — решения детерминированной политики Controller. Replan, retry, mutation и выбор transport profile не являются действиями модели. Δ подбирается по квантилям пилота, а не произвольным перебором. Авторизация точного решения повторяется после выбора.

Основная метка — `y_goal`, связанная с конечной метрикой:

```text
Q_H(s, a; π_ref) =
  P(verified_desired_state_by_H = 1 |
    начальное состояние s, сначала выбран a,
    затем действует фиксированная политика π_ref)
```

`π_ref`, feature schema, horizon H, simulator, trace set, правила censoring и версия метки фиксируются в `DatasetManifest`. `y_informative` — вспомогательная характеристика наблюдения. Метод обучает одношаговое отклонение с продолжением по `π_ref`; жадное многократное применение не гарантирует глобальную оптимальность и должно проверяться отдельно в closed-loop experiment.

До накопления данных нужен `record_planner_decision`, который сохраняет полный упорядоченный набор кандидатов, маску и причины, полное распределение вероятностей, идентификатор выбранного действия или ABSTAIN, digest множества, model artifact, lineage и исход. Материализованная трасса отказов позволяет парное сравнение политик с ветвлением состояния; один общий seed не гарантирует одинакового потока случайных событий после разных решений. **Золотой эпизод** должен целиком восстанавливаться из журнала до сбора dataset v0.

Baselines: `FixedRulesPolicy`, `RandomPolicy`, `TunedRulesPolicy`, `LearnedRecoveryPolicy`, `LearnedRecoveryPolicy + Abstain`. Основное заранее зарегистрированное сравнение — Learned против TunedRules при одном бюджете и H. Статистически неразличимый результат не означает «без ручной настройки»; такой вывод возможен только при отдельной проверке переноса A→B без перенастройки на B. Единица независимости — эпизод/трасса; выборка и мощность уточняются по пилоту. Для simulator заранее фиксируются fidelity gate и допустимое отклонение от лабораторных измерений; полный контрфактический ranking на обычном holdout непосредственно не наблюдается.

## 8. Инварианты и доказательства

| ID | Инвариант |
|---|---|
| I01 | Мутация касается только точного namespaced Deployment/container |
| I02 | Foreign или Ambiguous target не изменяется |
| I03 | Ownership проверяется до эффекта по binding и свежему snapshot |
| I04 | Create race/AlreadyExists не превращается в update |
| I05 | Update связан с UID/resourceVersion и owner ID серверной precondition |
| I06 | Имя kubeconfig context не считается cluster identity |
| I07 | Cluster identity повторно проверяется перед каждой mutation-фазой |
| I08 | Observe, MutateOwned и Bootstrap разделены capability и credentials |
| I09 | Артефакт принимается только по digest и актуальному ArtifactAuthorization |
| I10 | GuardDecision связан с точными plan/policy/session/target digests и сроком |
| I11 | Executor принимает только AuthorizedCommand |
| I12 | Каждый внешний effect резервируется и журналируется до I/O |
| I13 | `operation_id` и `idempotency_key` не смешиваются |
| I14 | Unknown outcome не разрешает blind retry |
| I15 | Budgets/cooldowns переживают restart и резервируются атомарно |
| I16 | Пустой или подменённый store не считается первым запуском |
| I17 | Single writer не объявляется exactly-once или Kubernetes fencing |
| I18 | Receipt без свежего evidence не создаёт BoundTarget |
| I19 | Каждый Kubernetes Effect связан с точным immutable Plan |
| I20 | Pre-effect resolution и post-effect binding не смешиваются |
| I21 | Компрометация signer отзывает ещё не отправленные authorization старого epoch |
| I22 | Затронутый workload не удаляется автоматически после компрометации |
| I23 | Caller не объявляет evidence-зависимый терминальный исход |
| I24 | Reassignment scope не даёт одновременного права мутации старому и новому scope |
| I25–I27 | Номера намеренно не назначены |
| I28 | Исполнитель не авторизует и не свидетельствует свой Effect |
| I29 | Свежесть определяется окном challenge и серверным `received_at`, а не часами Witness |
| I30 | Safety не зависит от поведения Advisor |

**I31 (принят, ADR-2026-09-28-outcome-trust):** создание активного binding и завершение попытки как `succeeded` требуют действительной подписи Witness над evidence той же попытки и цели; последующая мутация по binding требует повторной проверки его evidence по актуальному закреплённому bundle. При отзыве ключа binding помещается в карантин, при плановой смене bundle остаётся записанным, но до перепроверки непригоден для мутации. Другие терминальные исходы требуют доказательства своего типа. БД подтверждает наличие записи о проверке подписи Witness и её связей, но не вычисляет Ed25519.

Все перечисленные инварианты являются требованиями TARGET, а не одновременно проверенными гарантиями. **I23** требует DDL v2 (`finalize_attempt(attempt_id, proof_ref)` с типизированным доказательством); **I24** требует scope-keyed lease и протокола переназначения. I25–I27 остаются пустыми. Миграции I28/I29 и SQL-части I31 испытаны лишь на снимке SQL от 12.09; I30 требует модель и adversarial tests. Лабораторный conditional SSA необходим для I05, а SQL-прогон сам по себе не доказывает end-to-end.

`NoBlindRedispatch` в TLA+ задаёт запрет повторной отправки того же Effect до достаточного протокольного `NO_EFFECT` при произвольном поведении Advisor. TLC должен подтвердить инвариант модели и найти контрпример на специально ослабленной mutant-модели. Модель, тесты и трассируемость к DDL/Go — разные виды свидетельства; ноль наблюдаемых нарушений в опыте не является формальным доказательством всех реализаций.

## 9. Расширение без расширения дипломного объёма

Для однокластерного **THESIS-профиля испытания** кардинальности ControlDomain / Placement / CoordinationScope / worker могут равняться 1; схема и порты с самого начала допускают независимые области и версии EffectProtocol. Целевой продукт включает версионированный `SecureWorkload` CRD как вход Argo CD, один A′ writer для принадлежащего ему Deployment и горизонтальное масштабирование Controller/worker по scope с эпохой/CAS и восстановлением UNKNOWN после сбоя. CRD, Argo-вертикаль и HA — **PRODUCT TARGET, пока не реализованы**; дипломная вертикаль и production gate разделены в ADR от 29.09. Flux, multi-cluster runtime, shared tenancy/RLS, Helm, adoption, промышленное WORM и I2P production transport требуют отдельных решений и проверок. Схемы 22/23 ниже отражают перспективную структуру, а не готовый runtime.

## 10. Порядок работы и критерии готовности

1. Параллельно к коду провести систематический поиск литературы и патентов с протоколом запросов и критериев; проверить близость Kapsel.
2. После M0.2 и нового Git baseline **создать новую базовую схему** из сохранившегося снимка 12.09 и контрактов; прежней рабочей v1 от 13.09 нет. До фиксации схемы учесть scope keys, epoch/CAS и границу `SecureWorkload` из ADR от 29.09, затем адаптировать миграции Witness 22/28.09, grants, `advance_dispatch` / `finalize_attempt(attempt_id, proof_ref)`. Отдельно проверить `statement_timestamp()` относительно ClockPort.
3. Прогнать **строгий** новый полный набор conformance + Witness tests на одноразовой PostgreSQL с полным логом. В архивном тесте 22.09 уже добавлен истёкший challenge, но прогон был на старом снимке. Скрипт с `grep ... || true` не является достаточным gate для миграций.
4. Реализовать процессы и общую библиотеку канонизации/Ed25519 с golden vectors; Controller записывает check, Executor независимо проверяет подпись, ключ, epoch и bundle перед мутацией. Инъецировать подложную строку `valid` и доказать отказ до dispatch. SQL-часть карантина при отзыве и перепроверки при ротации сделана (ревизия 2), нужен перенос в v1 и e2e-тест вместе с PEP.
5. Записать полный журнал решений, восстановить golden episode, собрать TLA+ модель и мутант. Провести лабораторный тест conditional SSA по поддерживаемым версиям Kubernetes.
6. Сделать минимальные direct и Tor профили с явным выбором, измерить пилотные задержки и бюджеты; только затем фиксировать H, Δ, dataset и проверять H2.

Защита архитектуры как **целевой модели** и доверенный runtime-прогон — разные вехи. Перед передачей текста кодовому агенту нужно устранить не только старые противоречия, но и вопросы §12 ниже.

## 11. Что изменено относительно отчёта 13 сентября

| Место | Изменение в этой редакции |
|---|---|
| Граница evidence | Executor больше не вызывает собственную проверку; Witness подписывает отдельное наблюдение; Reconciler классифицирует. В схеме 05 подачу evidence перенесено на Witness. |
| Advisor | Только ObserveAfter/ABSTAIN; ESCALATE/ABORT отданы правилам Controller; route не является кандидатом. В схеме 08 это выражено раздельно. |
| Runtime | Четыре процесса и разные credentials; Witness показан в своей логической зоне на схеме 11. Advisor — обязательный дипломный результат, но необязательная runtime-зависимость. |
| Данные и инварианты | Добавлены I28–I30 и схема 24; I25–I27 пусты, I23/I24 помечены как не реализованные в DDL. |
| Исследование | Основное сравнение Learned/TunedRules, вариант Learned+Abstain, ограничение одношагового Q_H; утверждение «без настройки» удалено без A→B. |
| Старые уникальные уточнения | Сохранены сообщённый PG 18.6 прогон v1 с оговоркой о логе, первоначальное владение после собственного Create, `y_goal`, формула Q_H, ограничение one-step и I23/I24 на схеме 15. |
| Термины | `WORM witness` переименован в `continuity anchor`; PostgreSQL 18.6 указан как версия сообщённого теста, не как проверка всего диапазона 15+. |
| Проверка подписи | Миграция 28.09 добавляет запись `evidence_signature_checks` и binding gate. Выбранный позднее профиль требует также ключи вне БД и независимую повторную проверку Executor PEP; это пока TARGET без Go-кода. |

## 12. Решения владельца и оставшиеся расхождения

Принято 28.09 (`ADR-2026-09-28-outcome-trust.md`):

1. **I31.** Активная привязка и `SUCCEEDED` требуют проверенной подписи Witness. Каждая следующая мутация по привязке требует повторной проверки по актуальному bundle. Плановая ротация блокирует мутации по привязке до перепроверки, отзыв ключа отправляет её в карантин.
2. **`VerifiedOutcomeAttestation`.** Внешний доверенный результат — подписанная ключом KMS аттестация. Для успеха Controller заново проверяет подпись Witness и достаточность evidence; `ExecutionReceipt` остаётся только ответом API, а строка `SUCCEEDED` в БД сама по себе доверенным результатом не является. CI сверяет подписанный `client_request_id` или заранее полученный `operation_id` с ожидаемым: один principal и digest намерения не различают одинаковые запросы. Для иных терминальных вердиктов аттестация указывает тип соответствующего доказательства; `attention_required` подтверждает только эскалацию, без вывода об отсутствии эффекта. Требование `evidence_signature_valid` применяется к Witness-зависимым исходам, а не безусловно ко всем отказам.
3. **Подпись пользовательского намерения — FUTURE/OUT.** Обязательны аутентификация, авторизация и запись principal, ревизии и digest.
4. **Authorizer — компонент Controller.**

Граница гарантии: кража только DB-учётной записи Controller не даёт выпустить доверенную аттестацию и не проходит Executor PEP. Полный захват Controller вместе с правом `kms:Sign` остаётся вне модели угроз.

Остаются открытыми:

- **Статус канонических файлов.** Архивные `README`, `ALL-DIAGRAMS` и диаграммы нужно синхронизировать с этим отчётом и ADR.
- **Протокол эксплуатации:**
  - путь образа до kubelet;
  - политика безопасного `DeploymentSpec`;
  - доказательства `NO_EFFECT` для каждого EffectProtocol;
  - действия человека после `ATTENTION_REQUIRED`;
  - Cancel до и после dispatch;
  - conditional SSA на реальном API server;
  - соотношение ClockPort и времени БД;
  - retention и PITR.
- **Расход challenge.** Поддельная подача сжигает nonce и расходует бюджет контактов. Это риск доступности, а не безопасности.
- **Реализация и испытания:**
  - Go-проверка подписи и общая канонизация;
  - Executor PEP;
  - выпуск аттестации и таблица `outcome_attestations` с проверкой доказательства по виду вердикта;
  - слияние SQL с рабочей v1.

## 13. Маршрут защиты и атлас

Основной маршрут: **20 → 21 → 03 → 04 → 06 → 14 → 24 → 09 → 18 → 13 → 15**. На защите отдельно различать TARGET, прогон старого SQL-снимка без проверки утраченной v1 и отсутствующие runtime/формальные свидетельства. Ниже встроены 24 диаграммы; схемы 22/23 — цель продукта согласно ADR от 29.09, а не реализованное масштабирование.


### Диаграмма 01 — Контекст и границы доверия

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"15px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart TB
  subgraph actors["Actors"]
    direction LR
    operator["Оператор / исследователь<br/>intent · policy · status"]:::actor
    ci["CI / Jenkins<br/>те же application use cases"]:::actor
    reviewer["Преподаватель / reviewer<br/>читает evidence export"]:::actor
    gitops["Argo CD / Flux<br/>driving adapter: desired state"]:::actor
    secop["SecurityOperator<br/>объявляет компрометацию, запускает quarantine"]:::actor
    auditor["IndependentAuditor<br/>read-only проверка evidence bundle"]:::actor
  end

  subgraph trusted["TRUST BOUNDARY A — controller runtime"]
    direction LR
    system["pipeline-tool A′<br/>Guarded delivery & recovery"]:::system
    credentials["Credential Provider<br/>separate Observe / Mutate / Bootstrap handles"]:::external
    credentials --> system
  end
  subgraph advisorBoundary["UNTRUSTED — отдельный процесс Advisor"]
    advisor["Learned Advisor<br/>результат диплома, runtime fallback<br/>нет credentials"]:::research
  end
  system -. sanitized features .-> advisor
  advisor -. scores only .-> system

  subgraph witnessBoundary["TRUST BOUNDARY B1 — независимый Witness"]
    direction LR
    witness["WitnessService<br/>own signing key · read-only cluster credential"]:::system
    wnote["Подтверждает наблюдение состояния в момент времени.<br/>Не доказывает причинность изменения"]:::note
    witness --- wnote
  end

  subgraph storeBoundary["TRUST BOUNDARY B — изолированный operation store"]
    direction LR
    store[("PostgreSQL<br/>v1: сообщённый прогон 18.6<br/>private endpoint · store_uuid · trust_epoch")]:::target
    evidence[("Independent WORM evidence export<br/>digest + durable reference")]:::target
    store --> evidence
  end

  subgraph networkBoundary["TRUST BOUNDARY C — ненадёжная и наблюдаемая сеть"]
    direction LR
    fault["Fault Harness<br/>research profile only"]:::research
    network(("drop · delay · disconnect<br/>response loss")):::untrusted
    registry["OCI Registry<br/>artifact addressed by digest"]:::external
    trust["Artifact Trust Service<br/>signature / policy evidence"]:::external
    fault -. injects declared faults .-> network
    network --> registry
    network --> trust
  end

  subgraph managed["TRUST BOUNDARY D — managed Kubernetes cluster"]
    direction LR
    api["Kubernetes API<br/>pinned identity + conditional mutation"]:::external
    target["Exact namespaced Deployment/container<br/>owned or fail closed"]:::external
    api --> target
  end

  operator -->|DeploymentIntent / PolicyProfile| system
  ci -->|commands| system
  system -->|status / history| operator
  system <-->|mTLS · least-privilege DB role| store
  evidence -->|experiment manifest + evidence| reviewer
  system -->|guarded network effects| network
  system -->|Observe or conditional MutateOwned| api
  gitops -->|SecureWorkload / desired spec| system
  secop -->|declare compromise · advance trust epoch| system
  system -->|challenge-bound ObservationRequest| witness
  witness -->|read-only exact GET| api
  witness -->|signed VerificationEvidence| store
  evidence -->|offline-verifiable bundle| auditor

  classDef actor fill:#fff4cc,stroke:#8a6d1d,color:#222,stroke-width:1.5px;
  classDef system fill:#dceeff,stroke:#245b85,color:#14212b,stroke-width:2px;
  classDef target fill:#e6f1fb,stroke:#3a6b8f,color:#14212b;
  classDef external fill:#f5f5f5,stroke:#666,color:#222;
  classDef untrusted fill:#ffe0e0,stroke:#9b2c2c,color:#3b1111,stroke-width:2px;
  classDef research fill:#e8ddff,stroke:#6844a3,color:#24143b;
  classDef future fill:#eeeeee,stroke:#888,color:#333,stroke-dasharray: 5 5;
  classDef note fill:#fff8dc,stroke:#9a7a1f,color:#382e0d;
  style actors fill:#ffffff,stroke:#aaaaaa
  style trusted fill:#e7efff,stroke:#3e63a8,stroke-width:2px
  style networkBoundary fill:#fff3f3,stroke:#a33a3a
  style managed fill:#e6f7ef,stroke:#207a55
  style witnessBoundary fill:#f0e8ff,stroke:#6844a3,stroke-width:2px
  style advisorBoundary fill:#eeeeee,stroke:#888,stroke-dasharray: 5 5
```


### Диаграмма 02 — Компоненты, порты и адаптеры

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  subgraph driving["Driving adapters"]
    cli[CLIAdapter]
    jenkins[JenkinsAdapter]
    loop[ControllerLoop]
  end

  subgraph app["Application services"]
    intentUC[AcceptIntentUseCase]
    deployUC[DeployUseCase]
    artifactUC[GuardedArtifactAcquisitionUseCase]
    recoverUC[RecoveryUseCase]
    statusUC[StatusHistoryUseCase]
    compromiseUC[DeclareKeyCompromiseUseCase]
    bootstrapUC["BootstrapUseCase<br/><b>явный вызов</b>"]
    coord[OperationCoordinator]
  end

  subgraph core["Pure domain core — без IO / env / системных часов"]
    admission[IntentAdmission]
    resolver[TargetResolver]
    canonical[PlanCanonicalizer]
    detector[IncidentDetector]
    candidates[CandidateGenerator]
    planner{{"RecoveryPolicy<br/>&lt;&lt;Strategy&gt;&gt;"}}
    guard["GuardPDP<br/>pure policy decision"]
    fsm[EffectAttemptFSM]
    matcher[EvidenceMatcher]
    budget[BudgetPolicy]
  end

  subgraph shell["Application shell / Policy Enforcement"]
    observer[Observer]
    sessions[KubeSessionFactory]
    executor["CommandExecutor<br/>&lt;&lt;PEP&gt;&gt;"]
    reconciler["Reconciler<br/>классифицирует принятое evidence"]
  end

  subgraph witnessProcess["Separate Witness process — read-only"]
    witnessSvc["WitnessService<br/>own key, DB role pipeline_witness"]
  end

  subgraph ports["Consumer-owned ports"]
    storeP[[OperationStorePort]]
    trustStateP[[TrustStatePort]]
    observeP[[KubeObservePort]]
    mutateP[[KubeMutateOwnedPort]]
    bootP[[KubeBootstrapPort]]
    transportP[[TransportPort]]
    verifyP[[ArtifactVerifierPort]]
    clockP[[ClockPort]]
    advisorP[[AdvisorPort]]
    evidenceP[[EvidenceSinkPort]]
    identityP[[KubeIdentityPort]]
    credentialP[[CredentialProviderPort]]
    witnessP[[WitnessEvidencePort]]
    challengeP[[EvidenceChallengePort]]
  end

  subgraph adapters["Driven adapters"]
    postgres[(PostgreSQLOperationStore<br/>mTLS · scoped role)]
    kubeRead[KubernetesObserveAdapter]
    kubeWrite[KubernetesOwnedMutationAdapter]
    kubeBoot[KubernetesBootstrapAdapter]
    direct[DirectTransport]
    tor["TorTransport<br/>обязательный второй профиль диплома"]
    signature[SignatureVerifierAdapter]
    clock[SystemClock / FakeClock]
    ml["MLAdvisorIPC<br/>обязательный результат, runtime fallback"]
    localEv[(LocalEvidenceSink)]
    kubeIdentity[KubeconfigSnapshot / ClusterIdentityAdapter]
    credentials[ScopedCredentialProvider]
    witnessAdapter["WitnessEvidenceAdapter<br/>DB: nonce, role, server-side expiry<br/>Controller: signature before finalize"]
    witnessKube["WitnessObserveAdapter<br/>own read-only credentials"]
  end

  cli & jenkins & loop --> intentUC
  cli & jenkins & loop --> deployUC
  deployUC --> artifactUC
  loop --> recoverUC
  cli --> statusUC
  cli --> compromiseUC
  cli --> bootstrapUC

  intentUC --> admission
  deployUC --> resolver --> canonical
  deployUC --> guard
  recoverUC --> detector --> candidates --> planner
  recoverUC --> guard
  artifactUC --> guard
  deployUC & recoverUC & artifactUC --> coord
  coord --> fsm
  coord --> executor
  coord --> reconciler
  statusUC --> storeP
  compromiseUC --> trustStateP
  bootstrapUC --> bootP
  deployUC & recoverUC --> observer
  deployUC & recoverUC --> sessions
  observer --> observeP
  coord --> challengeP
  coord --> witnessP
  reconciler --> matcher
  witnessSvc --> witnessKube
  executor --> mutateP
  executor --> transportP
  artifactUC --> verifyP
  coord --> storeP
  executor --> trustStateP
  coord --> clockP
  coord --> evidenceP
  sessions --> identityP
  sessions --> credentialP
  planner -. scoring, runtime fallback .-> advisorP
  guard --> budget

  postgres -. implements .-> storeP
  postgres -. implements .-> trustStateP
  kubeRead -. implements .-> observeP
  kubeWrite -. implements .-> mutateP
  kubeBoot -. implements .-> bootP
  direct & tor -. implement .-> transportP
  signature -. implements .-> verifyP
  clock -. implements .-> clockP
  ml -. implements .-> advisorP
  localEv -. implements .-> evidenceP
  kubeIdentity -. implements .-> identityP
  credentials -. implements .-> credentialP
  witnessAdapter -. implements .-> witnessP
  postgres -. implements .-> challengeP

  forbidden1["ЗАПРЕЩЕНО:<br/>Planner → Executor"]:::forbidden
  forbidden2["ЗАПРЕЩЕНО:<br/>Observe → Bootstrap"]:::forbidden
  forbidden3["ЗАПРЕЩЕНО:<br/>внутренний retry/fallback транспорта"]:::forbidden
  forbidden4["ЗАПРЕЩЕНО:<br/>Executor → производство VerificationEvidence"]:::forbidden
  forbidden5["ЗАПРЕЩЕНО:<br/>Witness → mutate/bootstrap порты"]:::forbidden
  planner -. запрещённая зависимость .-> forbidden1
  observer -. запрещённая зависимость .-> forbidden2
  transportP -. запрещённое поведение .-> forbidden3
  executor -. запрещённая зависимость .-> forbidden4
  witnessSvc -. запрещённая зависимость .-> forbidden5

  classDef forbidden fill:#ffe0e0,stroke:#a12626,color:#4d0c0c,stroke-dasharray: 4 3;
  style core fill:#e6f7ef,stroke:#207a55,stroke-width:2px
  style app fill:#e7efff,stroke:#3e63a8
  style ports fill:#fff8dc,stroke:#9a7a1f
  style adapters fill:#f3f3f3,stroke:#777
  style shell fill:#f0e8ff,stroke:#6844a3
  style witnessProcess fill:#f0e8ff,stroke:#6844a3
```


### Диаграмма 03 — Доменная модель Kubernetes target

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"}}}%%
classDiagram
  direction LR

  class DeploymentIntent {
    <<aggregate root>>
    +IntentID intentID
    +int64 revision
    +Digest payloadDigest
    +OwnerID ownerID
    +GuardPolicyRef policyRef
    +acceptedAt Time
  }
  class TargetSpec {
    <<value object>>
    +ContextRef contextRef
    +string namespace
    +GVK workloadGVK
    +string workloadName
    +string containerName
    +Digest expectedClusterFingerprint
  }
  class ArtifactRef {
    <<value object>>
    +string repository
    +Digest artifactDigest
    +ArtifactAuthorizationID authorizationID
    +TrustEpoch trustEpoch
  }
  class KubeconfigSnapshot {
    <<immutable value object>>
    +Digest snapshotDigest
    +Time capturedAt
    +string credentialRef
  }
  class ClusterIdentity {
    <<value object>>
    +Digest endpointDigest
    +Digest caOrSPKIDigest
    +string kubeSystemUID
    +fingerprint() Digest
  }
  class KubeSession {
    <<sealed runtime handle>>
    +SessionID sessionID
    +string contextLabel
    +Time openedAt
    +Time validUntil
    +assertIdentity(expected) bool
  }
  class ObserveSession
  class MutateOwnedSession
  class BootstrapSession

  class TargetResolution {
    <<sealed>>
  }
  class AbsentTarget {
    +ResourceRef exactRef
    +Freshness freshness
  }
  class OwnedTargetSnapshot {
    <<pre-effect resolution>>
    +Digest clusterFingerprint
    +GVK gvk
    +string namespace
    +string name
    +string uid
    +string resourceVersion
    +OwnerID actualOwnerID
    +string fieldManager
    +string containerName
    +Digest priorBindingDigest
    +Time observedAt
  }
  class BoundTarget {
    <<post-verification projection>>
    +BindingID bindingID
    +ResourceRef exactRef
    +Digest clusterFingerprint
    +string uid
    +string resourceVersion
    +OwnerID ownerID
    +string containerName
    +string fieldManager
    +Digest bindingDigest
    +ArtifactAuthorizationID authorizationID
    +VerificationID lastVerificationID
    +Time verifiedAt
  }
  class ForeignTarget {
    +OwnerID actualOwnerID
    +string reason
  }
  class AmbiguousTarget {
    +string reason
  }
  class UnsupportedTarget {
    +string reason
  }
  class ResourcePrecondition {
    <<sealed>>
  }
  class MustBeAbsent
  class MustBeOwned {
    +OwnerID ownerID
    +string uid
    +string resourceVersion
  }
  class MutationScope {
    <<value object>>
    +FieldPath[] allowedFields
  }
  class OwnershipProof {
    +OwnerID expectedOwnerID
    +OwnerID actualOwnerID
    +BindingID priorBindingID
    +Digest priorBindingDigest
    +string uid
    +string resourceVersion
    +Time observedAt
  }
  class MatchingVerificationEvidenceRef {
    +VerificationID verificationID
    +Digest evidenceDigest
    +ArtifactAuthorizationID authorizationID
  }

  DeploymentIntent *-- TargetSpec
  DeploymentIntent *-- ArtifactRef
  KubeSession *-- KubeconfigSnapshot
  KubeSession *-- ClusterIdentity
  KubeSession <|-- ObserveSession
  KubeSession <|-- MutateOwnedSession
  KubeSession <|-- BootstrapSession
  TargetResolution <|-- AbsentTarget
  TargetResolution <|-- OwnedTargetSnapshot
  TargetResolution <|-- ForeignTarget
  TargetResolution <|-- AmbiguousTarget
  TargetResolution <|-- UnsupportedTarget
  ResourcePrecondition <|-- MustBeAbsent
  ResourcePrecondition <|-- MustBeOwned
  OwnedTargetSnapshot *-- OwnershipProof
  OwnedTargetSnapshot --> MutationScope
  AbsentTarget --> MustBeAbsent : produces
  OwnedTargetSnapshot --> MustBeOwned : produces
  MatchingVerificationEvidenceRef --> BoundTarget : permits projection

  note for TargetSpec "Желаемая цель, не доказательство существования или ownership."
  note for ClusterIdentity "Context name — только диагностическая метка. Identity = endpoint + CA/SPKI + дополнительный сигнал кластера."
  note for KubeSession "Observe, MutateOwned и Bootstrap — разные типы handle; совпадение ClusterIdentity обязательно."
  note for OwnedTargetSnapshot "Owner marker недостаточен: требуется prior active ResourceBinding плюс fresh match cluster/resource/UID/owner/container."
  note for BoundTarget "Создаётся только после fresh VerificationEvidence(matches); не является вариантом pre-effect TargetResolution."
  note for MutationScope "В A′: точный контейнер Deployment; SSA не является доказательством ownership."
  note for OwnershipProof "Тип существует только для успешного proof; противоречивых boolean-флагов нет."
```


### Диаграмма 04 — Operation, Effect, Attempt

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
classDiagram
  direction LR

  class RecoveryEpisode {
    <<aggregate root>>
    +EpisodeID episodeID
    +IntentID intentID
    +int64 intentRevision
    +EpisodeState state
    +Time startedAt
    +Time deadlineAt
  }
  class Observation {
    +ObservationID observationID
    +Freshness freshness
    +TargetSnapshot target
    +TransportSnapshot transport
    +BudgetSnapshot budgets
    +ClockStatus clockStatus
    +Time observedAt
  }
  class RecoveryCandidate {
    <<value object>>
    +ActionType action
    +TransportRequirement route
    +int64 expectedCost
    +BudgetDelta budgetDelta
  }
  class RecoveryPolicy {
    <<Strategy>>
    +propose(observation, candidates) ActionProposal
  }
  class FixedRetryPolicy
  class TunedRulesPolicy
  class AdvisorPolicy {
    <<optional>>
  }

  class Operation {
    <<aggregate root>>
    +OperationID operationID
    +string idempotencyVersion
    +string idempotencyKey
    +IntentID intentID
    +int64 intentRevision
    +Digest desiredEffectDigest
    +OperationState state
  }
  class Effect {
    +EffectID effectID
    +int effectNo
    +EffectType type
    +Digest effectFingerprint
    +EffectState state
  }
  class EffectAttempt {
    <<State context>>
    +AttemptID attemptID
    +int attemptNo
    +AttemptState state
    +DispatchStatus dispatchStatus
    +ObservedEffectStatus effectStatus
    +int64 executorEpoch
  }
  class ActionPlan {
    <<immutable value object>>
    +PlanID planID
    +Digest planDigest
    +ResourcePrecondition precondition
    +Digest clusterFingerprint
    +Digest artifactDigest
    +ArtifactAuthorizationID artifactAuthorizationID
    +int64 trustEpoch
    +MutationScope mutationScope
    +BudgetDelta budgetDelta
    +Time deadline
  }
  class GuardDecision {
    +DecisionID decisionID
    +Verdict verdict
    +ReasonCode[] reasons
    +Digest planDigest
    +Digest policyDigest
    +int64 executorEpoch
    +int64 trustEpoch
    +ArtifactAuthorizationID artifactAuthorizationID
    +Time validUntil
  }
  class AuthorizedCommand {
    <<Command / opaque capability>>
    -AuthorizedCommand()
    +ActionPlan plan
    +GuardDecision decision
  }
  class ExecutionReceipt {
    +ReceiptID receiptID
    +AttemptID attemptID
    +Outcome outcome
    +DispatchStatus requestStatus
    +ObservedEffectStatus effectStatus
    +string responseClass
    +string evidenceRef
  }
  class VerificationEvidence {
    +EvidenceID evidenceID
    +EvidenceVerdict verdict
    +Digest expectedDigest
    +Digest actualDigest
    +string uid
    +string resourceVersion
    +Time observedAt
  }
  class ReconciliationResult {
    +Conclusion effectObserved_currentlyAbsent_noEffectProven_unknown_conflict
    +NextAction nextAction
    +EvidenceID evidenceID
  }
  class OperationTransition {
    <<append-only>>
    +int seq
    +State from
    +State to
    +ReasonCode reason
    +int64 actorEpoch
    +Time at
  }

  RecoveryEpisode "1" *-- "0..*" Observation
  RecoveryEpisode "1" o-- "1..*" Operation
  RecoveryPolicy <|.. FixedRetryPolicy
  RecoveryPolicy <|.. TunedRulesPolicy
  RecoveryPolicy <|.. AdvisorPolicy
  RecoveryPolicy ..> RecoveryCandidate : evaluates
  Observation --> RecoveryCandidate : input to generation
  Operation "1" *-- "1..*" Effect
  Effect "1" *-- "1..*" EffectAttempt
  Effect "1" *-- "1" ActionPlan
  EffectAttempt "1" *-- "0..1" GuardDecision
  GuardDecision "1" --> "0..1" AuthorizedCommand : allow creates
  EffectAttempt "1" --> "0..*" ExecutionReceipt
  ExecutionReceipt "1" --> "0..*" VerificationEvidence
  EffectAttempt --> ReconciliationResult
  Operation "1" *-- "1..*" OperationTransition

  note for AuthorizedCommand "Executor принимает только этот тип, а не произвольный ActionPlan."
  note for GuardDecision "Перед dispatch PEP требует текущие executor lease/epoch и trust epoch; старое разрешение отзывается без mutation."
  note for EffectAttempt "Retry того же Effect разрешён только после доказанного NO_EFFECT. Current absence требует нового plan/effect и Guard, а не blind retry."
  note for ExecutionReceipt "Receipt фиксирует наблюдение, но не доказывает desired state без VerificationEvidence."
```


### Диаграмма 05 — Основной deploy и независимое свидетельство

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":true}}}%%
sequenceDiagram
  autonumber
  actor O as Operator / CI
  participant U as DeployUseCase
  participant IA as IntentAdmission
  participant S as OperationStore
  participant AF as GuardedArtifactAcquisition
  participant KSF as KubeSessionFactory
  participant KO as ObserveSession / Port
  participant TR as TargetResolver
  participant PB as PlanBuilder
  participant G as GuardPDP
  participant C as OperationCoordinator
  participant E as ExecutorPEP
  participant KM as MutateOwnedSession / Port
  participant W as IndependentWitness
  participant RC as Reconciler

  O->>U: submit DeploymentIntent
  U->>IA: validate syntax, thesis scope, pinned digest
  IA-->>U: admitted intent
  U->>S: acceptRevision(intentID, revision, payloadDigest)
  alt stale revision or same revision with different digest
    S-->>U: conflict / stale
    U-->>O: fail closed, no external effect
  else accepted or idempotent replay
    S-->>U: AcceptedIntent plus optional matching Operation
    alt matching terminal Operation exists
      U-->>O: return recorded result and evidence reference
    else start or resume workflow
      U->>AF: obtain ArtifactAuthorization for artifact digest
      Note over U,AF: Any outbound fetch is its own Guarded effect<br/>reserved before network contact, see diagram 18
      AF-->>U: immutable authorization(identity, policy version, trust epoch, evidence)

      U->>KSF: open capability-scoped Observe session
      KSF->>KSF: snapshot kubeconfig and derive cluster identity
      KSF-->>U: ObserveSession(identity, sessionDigest)
      U->>KO: exact GET apps/v1 Deployment/ns/name
      KO-->>U: fresh snapshot or NotFound
      U->>S: load prior active ResourceBinding for exact resource
      S-->>U: trusted binding or none
      U->>TR: classify(spec, snapshot, priorBinding)
      alt Foreign, Ambiguous or Unsupported
        TR-->>U: denied resolution
        U->>S: persist rejection reason
        U-->>O: denied before mutation
      else AbsentTarget or OwnedTargetSnapshot
        TR-->>U: resolution plus server precondition
        U->>KSF: open MutateOwned session for the same cluster identity
        KSF-->>U: MutateOwnedSession(identity, sessionDigest)
        U->>PB: canonicalPlan(intent, resolution, artifactAuthorization, mutateSession)
        PB-->>U: immutable ActionPlan plus planDigest
        U->>G: decide exact plan, policy, budgets, clock and observation
        alt Guard denies or returns NoOp
          G-->>U: Deny or NoOp
          U->>C: persistTerminalDecision(plan, decision)
          C->>S: atomic Operation + Effect + terminal Attempt + decision
          U-->>O: no mutation and no budget reservation
        else Guard allows
          G-->>U: Allow(planDigest, sessionDigest, trustEpoch, validUntil)
          U->>C: reserve(plan, decision)
          C->>S: atomic Operation + Effect(planID) + Attempt + budgets
          S-->>C: RESERVED attempt
          C->>E: execute AuthorizedCommand
          E->>E: on owned update, reverify binding evidence signature with external pinned key
          E->>KM: revalidate lease/epoch, trust epoch, expiry, clock, capability and cluster identity
          KM-->>E: valid or mismatch
          alt any PEP recheck fails
            E->>S: terminal refusal before dispatch
            E-->>U: denied / attention required
          else all PEP checks pass
            E->>S: persist EXECUTING plus may-have-been-sent marker
            E->>KM: one conditional Create or SSA request
            Note over E,KM: Update carries server-enforced UID and resourceVersion<br/>Create and update are distinct operations
            alt definitive API response
              KM-->>E: success, conflict or rejection
              E->>S: persist immutable receipt
              Note over E,S: Receipt фиксирует, что Executor наблюдал ответ API.<br/>Сам по себе он не является доказательством эффекта
              E->>C: hand over to independent verification
              C->>W: challenge-bound ObservationRequest, протокол на схеме 24
              W->>S: submit_evidence(signed VerificationEvidence)
              Note over W,S: БД проверяет роль, ключ, nonce, срок и привязку,<br/>Ed25519 в приложенной SQL migration не проверяется
              alt evidence rejected or insufficient
                S-->>C: rejected
                C->>S: remain INDETERMINATE, escalate on terminal conflict or deadline
                C-->>U: attention required
              else evidence accepted
                S-->>C: stored VerificationEvidence
                C->>C: verify Witness signature over canonical evidence
                alt invalid or unverifiable signature
                  C->>S: record invalid or unverifiable check, security incident
                  C-->>U: INDETERMINATE / ATTENTION_REQUIRED, no finalization
                else valid signature against pinned bundle
                  C->>S: record_evidence_signature_check(valid, pinned bundle digest)
                  C->>RC: classify signature-checked evidence against plan, owner and predicate
                RC-->>C: verdict
                alt verdict proves expected effect on owned object
                  C->>S: finalize_attempt(attempt_id, Witness proof_ref) plus ResourceBinding
                  C-->>U: verified success
                else current absence, conflict or unavailable evidence
                  C->>S: persist exact verdict, never infer historical no-effect from GET alone
                  C-->>U: re-plan, reconcile or attention required
                end
                end
              end
            else timeout or disconnect after dispatch marker
              KM--xE: response unknown
              E->>S: INDETERMINATE, consumed contact budget retained
              E-->>U: no redispatch, Controller schedules observation or escalation
            end
          end
          U-->>O: status, receipt and evidence reference
        end
      end
    end
  end
```


### Диаграмма 06 — Ownership при Create/Update

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":true}}}%%
sequenceDiagram
  autonumber
  participant U as DeployUseCase
  participant R as TargetResolver
  participant G as GuardPDP
  participant E as ExecutorPEP
  participant K as Kubernetes API
  participant V as Verifier
  participant S as OperationStore

  Note over U,S: TARGET A′<br/>Ownership проверяется до эффекта<br/>Create и Update имеют разные протоколы
  U->>K: exact GET apps/v1 Deployment/ns/name
  alt target отсутствует
    K-->>U: 404 NotFound
    U->>R: classify as AbsentTarget
    R-->>U: MustBeAbsent
    U->>G: authorize CreatePlan(ownerID, MustBeAbsent)
    G-->>U: Allow
    U->>S: reserve attempt + decision + budget
    U->>E: AuthorizedCreateCommand
    E->>K: CREATE object with stable owner marker
    alt created atomically
      K-->>E: 201 Created + UID/resourceVersion
      E->>S: persist immutable API receipt
      E->>V: verify expected resource, owner and artifact digests
      V->>K: fresh exact GET
      K-->>V: authoritative snapshot
      V-->>E: VerificationEvidence(matches)
      E->>S: atomic evidence + active ResourceBinding projection
    else race: another actor created same name
      K-->>E: 409 AlreadyExists
      E->>S: mark no mutation by this attempt
      E->>K: exact GET current object
      K-->>E: current owner/UID/resourceVersion
      E->>S: load prior binding and operation markers
      alt exact UID/owner/operation evidence matches trusted store
        E->>S: persist evidence and require new plan/effect plus Guard decision
      else marker-only, foreign or ambiguous
        E->>S: DENIED / ATTENTION_REQUIRED
        Note over E,K: Owner marker без trusted binding недостаточен<br/>CREATE conflict никогда не превращается в SSA-upsert
      end
    end
  else target существует и принадлежит системе
    K-->>U: object + ownerID + UID + resourceVersion
    U->>S: load prior active ResourceBinding
    S-->>U: binding for same cluster/resource/UID
    U->>R: classify as OwnedTargetSnapshot
    R-->>U: MustBeOwned(ownerID, UID, resourceVersion)
    U->>G: authorize UpdatePlan(exact mutation scope)
    G-->>U: Allow
    U->>S: reserve attempt + decision + budget
    U->>E: AuthorizedUpdateCommand
    E->>K: conditional SSA with UID + resourceVersion in request, allowed fields only, force=false
    alt API accepts the exact conditional mutation
      K-->>E: success response
      E->>S: persist immutable API receipt
      E->>V: verify desired effect
      V->>K: fresh exact GET
      K-->>V: authoritative snapshot
      V-->>E: VerificationEvidence(matches/conflict)
      alt evidence matches
        E->>S: atomic evidence + refreshed ResourceBinding
      else mismatch
        E->>S: ATTENTION_REQUIRED, no binding update
      end
    else server precondition, field conflict, missing object or wrong UID
      K-->>E: 404 / 409 / 422
      E->>S: persist receipt, no mutation claim only when API semantics prove it
    else timeout or disconnect
      K--xE: response unknown
      E->>S: INDETERMINATE, reconciliation before any next effect
    end
  else target foreign / ambiguous / cluster-scoped
    K-->>U: snapshot proving unsupported ownership/scope
    U->>S: persist rejection reason
    Note over U,K: 0 mutating requests
  end
```


### Диаграмма 07 — Неизвестный исход и reconciliation

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":true}}}%%
sequenceDiagram
  autonumber
  participant ST as Controller Startup / Tick
  participant P as PostgreSQL private endpoint
  participant S as OperationStore / TrustState
  participant KS as KubeSessionFactory
  participant R as Reconciler
  participant W as IndependentWitness
  participant M as EvidenceMatcher
  actor O as Operator

  ST->>P: mTLS connect, verify-full, certificate-mapped role
  P-->>ST: authenticated scoped session
  ST->>S: проверить store UUID, schema/canonicalization version и trust state
  alt store uninitialized, UUID mismatch or emergency lockdown
    S-->>ST: fail closed
    ST-->>O: startup blocked, explicit init/runbook required
  else valid store
    S-->>ST: metadata valid
    ST->>S: lock fence row and acquire lease with new executor epoch
    S-->>ST: current epoch, lease expiry and current trust epoch
    ST->>S: LoadOpenAttempts()
    S-->>ST: PROPOSED / RESERVED / EXECUTING / VERIFYING / INDETERMINATE / RECONCILING
    loop each open attempt
      alt PROPOSED without completed decision
        ST->>S: CANCELLED, require fresh observation and Guard cycle
      else RESERVED and dispatch marker absent
        ST->>S: CANCELLED / NOT_SENT
      else dispatch may have occurred
        ST->>S: transition to INDETERMINATE
        alt authoritative protocol proof excludes effect
          ST->>S: persist immutable protocol proof for this Attempt
          ST->>S: finalize_attempt(attempt_id, protocol proof_ref) derives FAILED_NO_EFFECT
          Note over ST,S: Только этот исход разрешает новый Attempt того же Effect
        else observation required
        ST->>KS: reopen typed ObserveSession from saved binding
        KS->>KS: derive and compare cluster fingerprint
        alt cluster identity mismatch or clock untrusted
          KS-->>ST: mismatch / uncertain
          ST->>S: ATTENTION_REQUIRED
          ST-->>O: mutation and retry prohibited
        else identity matches
          KS-->>W: cluster identity confirmed for the witness session
          ST->>S: issue ObservationRequest with nonce and server-side expiry
          S-->>ST: challenge(nonce, expires_at by DB clock)
          ST->>W: ObservationRequest(attempt, exact target, nonce, predicate version)
          W->>W: exact read-only GET under its own credentials
          W-->>S: signed VerificationEvidence(nonce, snapshot, witness key id)
          alt DB role, nonce, expiry or epoch check fails
            S-->>ST: evidence rejected
            ST->>S: remain INDETERMINATE, escalate if budget or deadline exhausted
            ST-->>O: replayed, stale or misbound evidence never finalizes an attempt
          else evidence accepted
          S-->>ST: accepted VerificationEvidence
          ST->>ST: verify Witness signature before finalization
          ST->>S: record_evidence_signature_check(valid, pinned bundle)
          ST->>R: signature-checked evidence
          R->>M: compare accepted evidence with prior binding, owner, UID, operation marker, plan and artifact digests
          alt expected effect proven
            M-->>R: APPLIED
            R->>S: reconciliation receipt + finalize_attempt(attempt_id, Witness proof_ref)
          else current exact read is NotFound
            M-->>R: CURRENTLY_ABSENT, historical outcome unknown
            R->>S: RECONCILED_ABSENT
            Note over R,S: Допустим только новый plan/effect после Guard<br/>Это не retry прежнего Effect
          else foreign owner / new UID / contradictory evidence
            M-->>R: CONFLICT
            R->>S: ATTENTION_REQUIRED
          else observation stale or insufficient
            M-->>R: STILL_UNKNOWN
            R->>S: remain INDETERMINATE, allow observation/wait, Reconciler classifies evidence
          end
          end
          Note over R,S: Reconciler классифицирует принятое evidence,<br/>но не производит его сам
        end
        end
      end
    end
    ST-->>O: readiness only after open attempts are classified
  end
```


### Диаграмма 08 — Ограниченное действие Advisor в MAPE-K

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
sequenceDiagram
  autonumber
  participant L as ControllerLoop
  participant S as OperationStore
  participant O as Observer
  participant C as CandidateGenerator
  participant G as GuardPDP
  participant P as RulesPolicy
  participant A as LearnedAdvisor
  participant W as Witness
  participant R as Reconciler

  L->>S: load episode, budgets, authorized transport
  L->>O: request current observation
  O-->>L: status / freshness
  L->>C: generate ObserveAfter(delta, allowedProfile) variants
  C-->>L: typed candidate set, transport fixed by authorization
  L->>G: mask candidates before Advisor call
  G-->>L: admissible set
  alt empty set or deterministic escalation condition
    L->>S: ESCALATE or ABORT by Controller policy
  else admissible candidates
    alt one admissible candidate
      L->>L: choose without model call
    else several candidates
      L->>A: sanitized state, masked set
      alt valid candidate
        A-->>L: ObserveAfter id, scores, full distribution
      else ABSTAIN / unavailable / invalid response
        A-->>L: ABSTAIN or rejected response
        L->>P: select deterministic fallback candidate
        P-->>L: admissible ObserveAfter id
      end
    end
    L->>S: record set, mask, scores, choice and fallback reason
    L->>G: authorize exact selected observation plan
    alt denied or changed state
      G-->>L: Deny / RequireReobserve
      L->>S: no external effect
    else allowed
      G-->>L: AuthorizedCommand
      L->>S: reserve contact budget and observation request
      L->>W: challenge-bound ObservationRequest
      W->>W: one read-only exact observation
      W-->>S: signed independent observation
      L->>R: classify accepted, signature-checked evidence
      R-->>L: state / next deterministic cycle
    end
  end
```


### Диаграмма 09 — Автомат состояний EffectAttempt

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"}}}%%
stateDiagram-v2
  direction LR
  [*] --> Proposed

  Proposed --> Denied: GuardDeny / persist reasons, no effect
  Proposed --> NoOp: GuardNoOp / persist decision
  Proposed --> Reserved: GuardAllow [all invariants] / atomic reserve attempt + budgets

  Reserved --> Cancelled: CancelBeforeDispatch [dispatch=not_committed]
  Reserved --> Executing: Dispatch [decision valid && epoch current && clock trusted && cluster matches] / persist may-have-been-sent marker before I/O

  Executing --> Verifying: DefinitiveResponse
  Executing --> FailedNoEffect: DefinitiveRejection [protocol proves no effect]
  Executing --> Indeterminate: Timeout | Disconnect | CrashAfterDispatch

  Verifying --> Succeeded: EvidenceMatches [effect observed]
  Verifying --> FailedNoEffect: ProtocolNoEffectProof
  Verifying --> ReconciledAbsent: CurrentAbsenceObserved [historical outcome unknown]
  Verifying --> Indeterminate: EvidenceStale | EvidenceUnavailable

  Indeterminate --> Reconciling: FreshReadPossible
  Indeterminate --> Indeterminate: Observe or Wait [no dispatch]
  Reconciling --> Succeeded: EffectProven
  Reconciling --> FailedNoEffect: AuthoritativeNoEffectProof
  Reconciling --> ReconciledAbsent: CurrentAbsenceObserved [historical outcome unknown]
  Reconciling --> Indeterminate: StillUnknown [before deadline]
  Reconciling --> AttentionRequired: IdentityMismatch | ForeignOwner | UIDConflict | ClockUncertain | DeadlineExceeded

  Denied --> [*]
  NoOp --> [*]
  Cancelled --> [*]
  Succeeded --> [*]
  FailedNoEffect --> [*]
  ReconciledAbsent --> [*]
  AttentionRequired --> [*]

  note right of FailedNoEffect
    Только authoritative NO_EFFECT
    разрешает новый Attempt того же Effect.
  end note
  note right of ReconciledAbsent
    Текущая цель отсутствует, но исторический effect неизвестен.
    Разрешён только новый Plan и Effect после Guard.
  end note
  note right of Indeterminate
    Blind retry запрещён.
    Допустимы только Observe / Wait / Reconcile.
  end note
  note left of Proposed
    Guard — stateless PDP.
    Это FSM EffectAttempt,
    управляемый решениями Guard.
  end note
```


### Диаграмма 10 — Последовательность действий deploy

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TD
  start([Start]) --> validate[Validate and accept exact intent revision]
  validate --> store{Store UUID, schema<br/>and clock trusted?}
  store -- no --> blocked[Fail closed / operator attention] --> finish([End])
  store -- yes --> session[Capture kubeconfig snapshot, derive cluster identity<br/>and open Observe capability session]
  session --> identity{Expected identity matches?}
  identity -- no --> blocked
  identity -- yes --> artifact[Obtain VerifiedArtifactEvidence<br/>through guarded acquisition subflow]
  artifact --> preread[Exact pre-read target]
  preread --> target{Target classification}
  target -- Foreign / Ambiguous / Unsupported --> scopedeny[Persist target rejection, zero mutation] --> finish
  target -- Absent --> createplan[CreatePlan + MustBeAbsent]
  target -- OwnedTargetSnapshot --> updateplan[UpdatePlan + prior binding + MustBeOwned UID/RV/owner]
  createplan & updateplan --> mutatesession[Open separate MutateOwned session for same cluster identity]
  mutatesession --> plan[Canonical ActionPlan + plan/session digest]
  plan --> guard{Guard allows exact plan?}
  guard -- no --> guarddeny[Atomic terminal Attempt + GuardDecision<br/>without budget reservation] --> finish
  guard -- reconcile --> reconcile[Read-only reconciliation] --> verifyclass{Evidence conclusion}
  guard -- yes --> reserve[Atomic: operation/effect/attempt/decision/budgets]
  reserve --> pep{PEP rechecks epoch, expiry,<br/>clock, capability and cluster identity}
  pep -- fail --> noeffect[Terminal without effect] --> finish
  pep -- pass --> marker[Persist EXECUTING + may-have-been-sent marker]
  marker --> execute[Execute one conditional Create or SSA effect<br/>with server-enforced UID/resourceVersion for update]
  execute --> response{Response class}
  response -- rejection that proves no effect --> noeffect
  response -- timeout / disconnect --> indeterminate[Persist INDETERMINATE] --> reconcile
  response -- definitive response --> verify[Fresh exact verification read]
  verify --> verifyclass
  verifyclass -- desired effect proven --> success[Atomic receipt + evidence + ResourceBinding + SUCCEEDED] --> finish
  verifyclass -- authoritative no-effect proof --> failed[FAILED_NO_EFFECT<br/>same-Effect retry may be proposed] --> finish
  verifyclass -- currently absent only --> absent[RECONCILED_ABSENT<br/>historical outcome unknown, new plan/effect required] --> finish
  verifyclass -- conflict --> blocked
  verifyclass -- unavailable / stale --> indeterminate

  classDef safe fill:#dff3e7,stroke:#29734a,color:#163b28;
  classDef decision fill:#fff2c7,stroke:#8f7118,color:#3c300b;
  classDef danger fill:#ffe0e0,stroke:#9b2c2c,color:#471414;
  classDef target fill:#dceeff,stroke:#245b85,color:#14212b;
  class validate,session,artifact,preread,mutatesession,plan,reserve,marker,execute,verify,reconcile target;
  class store,identity,target,guard,pep,response,verifyclass decision;
  class blocked,scopedeny,guarddeny,indeterminate danger;
  class success,failed,noeffect,absent safe;
```


### Диаграмма 11 — Физическое развёртывание и отдельные credentials

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  subgraph workstation["node: Operator workstation"]
    cli["artifact: CLI"]
  end

  subgraph ci["node: CI server"]
    jenkins["artifact: Jenkins job / generated pipeline"]
  end

  subgraph management["security zone: Controller runtime"]
    subgraph pod["process: pipeline-controller — DB role pipeline_controller"]
      controller["ControllerLoop + UseCases"]
      core["GuardPDP + Planner + FSM"]
      reconciler["Reconciler — классифицирует принятое evidence"]
      controller --> core
      controller --> reconciler
    end

    subgraph execpod["process: pipeline-executor — DB role pipeline_executor"]
      executor["ExecutorPEP + adapters<br/>MutateOwned credential<br/>reverify Witness signature before binding-based mutation"]
    end

    subgraph bootbox["job: Bootstrap — explicit only"]
      bootstrap["separate RBAC / capability"]
    end

    tor["execution environment: Tor gateway<br/>required minimal second transport profile"]:::thesis
  end

  subgraph witnesszone["separate Witness runtime / credentials"]
    subgraph witnesspod["process: pipeline-witness — DB role pipeline_witness"]
      witness["WitnessService<br/>own signing key<br/>read-only cluster credential<br/>право только на submit_evidence"]
    end
  end

  subgraph advisorzone["untrusted Advisor runtime — no credentials"]
    subgraph mlbox["process: Learned Advisor — thesis output"]
      ml["no ServiceAccount<br/>no kubeconfig<br/>no DB role<br/>sanitized features and masked candidate set only"]:::thesis
    end
  end

  subgraph dbzone["security zone: PostgreSQL operation store — isolated"]
    db[("PostgreSQL<br/>v1: сообщённый прогон 18.6<br/>store_uuid · lease/epoch · trust_epoch")]
    volume[("encrypted data volume")]
    wal[("encrypted WAL archive + PITR backup")]
    db --- volume
    db --> wal
  end

  worm[("independent append-only / WORM evidence sink")]

  subgraph target["node: Managed Kubernetes cluster — identity pinned"]
    api["Kubernetes API server"]
    ns["namespace: target"]
    deploy["artifact: exact owned Deployment/container"]
    api --> ns --> deploy
  end

  witnessBundle["signed Witness trust bundle<br/>pinned outside PostgreSQL"]
  registry["node: OCI registry<br/>artifact@digest"]
  trust["node: Artifact trust service"]

  cli -->|intent / status| controller
  jenkins -->|same application API| controller
  controller <-->|private endpoint · mTLS verify-full<br/>separate certificate-mapped roles| db
  db -->|hash-chained audit export| worm
  core -. sanitized request .-> ml
  core -->|AuthorizedCommand| executor
  controller -->|challenge-bound ObservationRequest| witness
  witness -->|read-only credentials| api
  witness -->|signed evidence via submit_evidence| db
  executor -->|Observe credentials| api
  executor -->|MutateOwned credentials| api
  executor -->|receipt and dispatch marker only| db
  bootstrap -->|Bootstrap credentials| api
  executor -->|direct or explicitly selected Tor| registry
  controller -->|authorization / signature verification| trust
  witnessBundle -->|verify and record| controller
  witnessBundle -->|independent use-site check| executor
  witnessBundle -. digest pinned .-> db
  executor -. explicitly selected SOCKS .-> tor -.-> registry

  note["Deployment constraints:<br/>DB has no public IP/Ingress · default deny · separate admin/backup paths<br/>controller replicas=1 in thesis profile · DB lease/epoch under row lock<br/><b>THESIS profile:</b> процессы могут работать на одном узле;<br/>в этом случае разделение ролей защищает от ошибки SQL и утечки одной учётной записи,<br/>но <b>не образует независимых доменов доверия</b><br/><b>Guarantee:</b> one active coordinator to available store under stated assumptions;<br/><b>not:</b> Kubernetes API fencing or exactly-once external effect"]:::note
  management --- note

  classDef future fill:#eeeeee,stroke:#888,color:#333,stroke-dasharray: 5 5;
  classDef optional fill:#eee7ff,stroke:#6c4aa0,color:#2a1640,stroke-dasharray: 5 4;
  classDef note fill:#fff8dc,stroke:#9a7a1f,color:#382e0d;
  style management fill:#e8f2ff,stroke:#245b85,stroke-width:2px
  style dbzone fill:#fff8dc,stroke:#9a7a1f,stroke-width:2px
  style target fill:#e6f7ef,stroke:#207a55,stroke-width:2px
  classDef thesis fill:#dff3e7,stroke:#29734a,color:#163b28;
  style witnesszone fill:#f0e8ff,stroke:#6844a3,stroke-width:2px
  style advisorzone fill:#eeeeee,stroke:#888,stroke-dasharray: 5 5
```


### Диаграмма 12 — Ядро данных

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  OWNER_INSTANCES {
    UUID owner_instance_id PK
    INTEGER marker_version
    TIMESTAMPTZ created_at
    TIMESTAMPTZ retired_at
  }
  STORE_METADATA {
    BOOLEAN singleton_id PK
    UUID store_uuid UK
    UUID owner_instance_id FK
    INTEGER schema_version
    TEXT canonicalization_version
    TIMESTAMPTZ initialized_at
  }
  EXECUTOR_EPOCHS {
    BIGINT epoch PK
    TEXT holder_id
    TIMESTAMPTZ acquired_at
    TIMESTAMPTZ lease_expires_at
    TIMESTAMPTZ released_at
    TEXT state
  }
  EXECUTOR_FENCE {
    BOOLEAN singleton_id PK
    BIGINT current_epoch FK
    TIMESTAMPTZ updated_at
  }
  CONTROLLER_RUNS {
    UUID run_id PK
    UUID owner_instance_id FK
    BIGINT executor_epoch FK
    TIMESTAMPTZ started_at
    TIMESTAMPTZ ended_at
    TEXT state
  }
  CLUSTER_IDENTITIES {
    UUID cluster_identity_id PK
    TEXT identity_scheme
    TEXT identity_digest
    TEXT endpoint_digest
    TEXT ca_or_spki_digest
    TEXT kube_system_uid
    TIMESTAMPTZ first_seen_at
  }
  KUBE_SESSIONS {
    UUID kube_session_id PK
    UUID run_id FK
    UUID cluster_identity_id FK
    TEXT kubeconfig_digest
    TEXT context_label
    TEXT capability
    TEXT credential_ref
    TEXT session_digest UK
    TIMESTAMPTZ captured_at
    TIMESTAMPTZ valid_until
  }
  TRUST_EPOCHS {
    BIGINT trust_epoch PK
    BIGINT previous_epoch FK
    TEXT policy_digest
    TEXT cause
    TIMESTAMPTZ created_at
  }
  TRUST_STATE {
    BOOLEAN singleton_id PK
    BIGINT current_epoch FK
    BOOLEAN emergency_lockdown
    TIMESTAMPTZ updated_at
  }
  ARTIFACT_AUTHORIZATIONS {
    UUID artifact_authorization_id PK
    TEXT artifact_digest
    UUID trust_policy_id
    BIGINT trust_policy_version
    BIGINT trust_epoch FK
    TEXT verdict
    TIMESTAMPTZ valid_until
    TEXT authorization_digest UK
  }
  ACCEPTED_INTENTS {
    UUID intent_id PK
    BIGINT revision PK
    TEXT intent_stream_key
    UUID owner_instance_id FK
    UUID cluster_identity_id FK
    TEXT namespace
    TEXT workload_api_group
    TEXT workload_resource
    TEXT workload_name
    TEXT container_name
    TEXT payload_digest
    TEXT artifact_digest
    UUID artifact_authorization_id FK
    TEXT guard_policy_digest
    TIMESTAMPTZ accepted_at
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
    UUID cluster_identity_id FK
    TEXT api_group
    TEXT api_resource
    TEXT namespace
    TEXT name
  }
  DEPLOYMENT_PLANS {
    UUID plan_id PK
    UUID intent_id FK
    BIGINT intent_revision FK
    UUID kube_session_id FK
    TEXT strategy
    TEXT canonicalization_version
    TEXT plan_digest
    TEXT inventory_digest
    TIMESTAMPTZ created_at
  }
  PLAN_RESOURCES {
    UUID plan_id PK,FK
    INTEGER ordinal PK
    UUID resource_id FK
    TEXT intended_effect
    TEXT manifest_digest
    UUID requested_owner_id FK
    TEXT field_manager
    TEXT preflight_status
    TEXT expected_uid
    TEXT expected_resource_version
    TEXT mutation_scope_digest
  }

  OWNER_INSTANCES ||--o| STORE_METADATA : identifies
  OWNER_INSTANCES ||--o{ CONTROLLER_RUNS : starts
  EXECUTOR_EPOCHS ||--o{ CONTROLLER_RUNS : fences
  EXECUTOR_EPOCHS ||--o| EXECUTOR_FENCE : current
  CONTROLLER_RUNS ||--o{ KUBE_SESSIONS : captures
  CLUSTER_IDENTITIES ||--o{ KUBE_SESSIONS : verifies
  TRUST_EPOCHS ||--o| TRUST_STATE : current
  TRUST_EPOCHS ||--o{ ARTIFACT_AUTHORIZATIONS : authorizes_at
  OWNER_INSTANCES ||--o{ ACCEPTED_INTENTS : accepts
  CLUSTER_IDENTITIES ||--o{ ACCEPTED_INTENTS : targets
  ARTIFACT_AUTHORIZATIONS ||--o{ ACCEPTED_INTENTS : authorizes_artifact
  CLUSTER_IDENTITIES ||--o{ RESOURCE_IDENTITIES : contains
  ACCEPTED_INTENTS ||--o{ DEPLOYMENT_PLANS : exact_revision
  KUBE_SESSIONS ||--o{ DEPLOYMENT_PLANS : binds_session
  DEPLOYMENT_PLANS ||--o{ PLAN_RESOURCES : inventories
  RESOURCE_IDENTITIES ||--o{ PLAN_RESOURCES : addresses
  OWNER_INSTANCES ||--o{ PLAN_RESOURCES : requested_owner
```


### Диаграмма 13 — Данные эксперимента

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  RECOVERY_EPISODES {
    UUID episode_id PK
  }
  OBSERVATIONS {
    UUID observation_id PK
    UUID episode_id FK
    TEXT observation_digest UK
  }
  GUARD_DECISIONS {
    UUID guard_decision_id PK
    UUID attempt_id FK,UK
    UUID observation_id FK
    TEXT action_digest
    TEXT decision_digest UK
  }
  OPERATIONS {
    UUID operation_id PK
    UUID episode_id FK
  }
  EVIDENCE_OBJECTS {
    UUID evidence_id PK
    TEXT schema_version
    TEXT content_digest
  }
  EXPERIMENT_MANIFESTS {
    UUID experiment_manifest_id PK
    UUID episode_id FK,UK
    TEXT controller_build_digest
    TEXT policy_assignment_digest
    TEXT fault_scenario_digest
    TEXT environment_digest
    TEXT kubernetes_version
    TEXT cohort_id
    UUID evidence_id FK
    TIMESTAMPTZ created_at
  }
  PLANNER_DECISIONS {
    UUID planner_decision_id PK
    UUID episode_id FK
    UUID observation_id FK
    BIGINT decision_no
    TEXT requested_planner_kind
    TEXT effective_planner_kind
    TEXT fallback_reason
    TEXT planner_digest
    TEXT feature_extractor_digest
    TEXT feature_vector_digest
    TEXT candidate_generator_digest
    TEXT behavior_policy_digest
    BIGINT random_seed
    TEXT rng_algorithm
    BIGINT rng_counter
    TIMESTAMPTZ decided_at
  }
  PLANNER_CANDIDATES {
    UUID planner_decision_id PK,FK
    UUID candidate_id PK
    INTEGER ordinal
    TEXT action
    TEXT action_digest
    TEXT route
    BOOLEAN is_masked
    TEXT mask_policy_digest
    TEXT mask_reason
    UUID mask_evidence_id FK
    INTEGER behavior_probability_ppm
    INTEGER expected_success_ppm
    BIGINT expected_cost_microunits
    BIGINT score_microunits
  }
  PLANNER_CHOICES {
    UUID planner_decision_id PK,FK
    UUID candidate_id FK
    TEXT candidate_set_digest
    INTEGER candidate_count
    TEXT probability_semantics
    TEXT choice_reason
    TIMESTAMPTZ chosen_at
  }
  GUARD_PLANNER_BINDINGS {
    UUID guard_decision_id PK,FK
    UUID planner_decision_id FK,UK
    UUID candidate_id FK
    TIMESTAMPTZ bound_at
  }
  PLANNER_OUTCOMES {
    UUID planner_decision_id PK,FK
    UUID candidate_id FK
    UUID operation_id FK,UK
    TEXT terminal_outcome
    BOOLEAN success
    BIGINT latency_ms
    BIGINT observed_cost_microunits
    BIGINT contacts_count
    BIGINT leakage_units
    TEXT reward_schema_version
    BIGINT reward_microunits
    BIGINT horizon_ms
    BOOLEAN is_censored
    UUID evidence_id FK
    TIMESTAMPTZ recorded_at
  }

  RECOVERY_EPISODES ||--o| EXPERIMENT_MANIFESTS : fixes_experiment
  EVIDENCE_OBJECTS ||--o{ EXPERIMENT_MANIFESTS : manifest_payload
  RECOVERY_EPISODES ||--o{ OBSERVATIONS : knowledge
  RECOVERY_EPISODES ||--o{ PLANNER_DECISIONS : decision_points
  OBSERVATIONS ||--o{ PLANNER_DECISIONS : exact_input
  PLANNER_DECISIONS ||--o{ PLANNER_CANDIDATES : full_distribution
  EVIDENCE_OBJECTS o|--o{ PLANNER_CANDIDATES : mask_evidence
  PLANNER_DECISIONS ||--o| PLANNER_CHOICES : finalizes_once
  PLANNER_CANDIDATES ||--o| PLANNER_CHOICES : chosen_candidate
  GUARD_DECISIONS ||--o| GUARD_PLANNER_BINDINGS : final_check
  PLANNER_CHOICES ||--o| GUARD_PLANNER_BINDINGS : binds_exact_choice
  PLANNER_CHOICES ||--o| PLANNER_OUTCOMES : observed_result
  OPERATIONS ||--o| PLANNER_OUTCOMES : execution
  EVIDENCE_OBJECTS ||--o{ PLANNER_OUTCOMES : outcome_evidence
```


### Диаграмма 14 — Write-ahead граница

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":true}}}%%
sequenceDiagram
  autonumber
  participant C as OperationCoordinator
  participant W as PostgreSQL transaction
  participant F as Executor Fence
  participant O as operations/effects
  participant A as effect_attempts
  participant G as guard_decisions
  participant B as budgets
  participant E as ExecutorPEP
  participant R as Clock / Session / Precondition Ports
  participant X as External API

  C->>W: Begin transaction and lock aggregate/fence rows FOR UPDATE
  W->>F: assert current executor lease/epoch and trust epoch
  F-->>W: current / conflict
  W->>O: lookup by (idempotency_version, idempotency_key)
  alt existing operation + same request_digest
    O-->>W: return existing operation, no new effect
    W-->>C: COMMIT idempotent result
  else existing key + different request_digest
    O-->>W: IdempotencyConflict
    W-->>C: ROLLBACK, fail closed
  else new logical request
    W->>O: insert operation + canonical effect linked to exact plan
    W->>A: assert no unresolved attempt, insert PROPOSED attempt
    W->>G: insert immutable GuardDecision bound to exact digests
    W->>B: reserve all budget dimensions conditionally
    alt any budget or epoch check fails
      B-->>W: constraint/conflict
      W-->>C: ROLLBACK, no external effect
    else all checks pass
      W->>A: transition PROPOSED → RESERVED
      W->>O: transition operation PROPOSED → ACTIVE
      W-->>C: COMMIT
      C->>E: prepare AuthorizedCommand
      E->>R: revalidate clock, decision expiry, capability,<br/>cluster identity and exact server precondition
      alt any PEP input changed
        R-->>E: mismatch / expired / uncertain
        E->>W: terminal refusal before dispatch
      else all PEP checks pass
        R-->>E: valid
        E->>W: Begin transaction and lock attempt/fence rows FOR UPDATE
        W->>F: recheck lease/epoch + current trust epoch
        W->>A: RESERVED → EXECUTING,<br/>dispatch_status=may_have_been_sent
        W-->>E: COMMIT conservative dispatch marker
        E->>X: external request only after both commits
        alt crash before external request
          Note over E,X: Store says may have been sent<br/>Outcome conservatively INDETERMINATE
        else response received
          X-->>E: response
          E->>W: persist receipt + VERIFYING/terminal transition
        else timeout/disconnect
          E->>W: persist INDETERMINATE, budget remains consumed/reserved
        end
      end
    end
  end
```


### Диаграмма 15 — Трассируемость H1/H2

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart LR
  h1["H1: Guarded policy preserves<br/>safety invariants under selective failures"]:::hyp
  h2["H2: learned observation policy improves success-at-H<br/>(primary), time/cost/contacts are secondary"]:::hyp

  subgraph mechanisms["Architecture mechanisms"]
    owner["Prior trusted binding + fresh pre-read<br/>conditional create/update split"]
    cluster["Pinned cluster identity<br/>revalidated before mutation"]
    guard["Guard PDP + typed<br/>AuthorizedCommand"]
    fsm["EffectAttempt FSM<br/>current absence ≠ historical no-effect"]
    store["Write-ahead journal<br/>store_uuid + epoch"]
    budget["Persistent attempt/cost/contact budgets"]
    planner["Fixed / random / tuned rules / learned advisor<br/>same Guard and masked candidate set"]
    witness["Independent Witness<br/>ExecutorCannotAttestOwnEffect"]
    challenge["Challenge-bound evidence<br/>nonce + server-side expiry"]
  end

  subgraph evidence["Evidence and tests"]
    tOwn["Ownership/race tests<br/>foreign workload unchanged"]
    tID["Cluster substitution tests"]
    tCrash["Crash-window + reconciliation tests"]
    tBudget["Concurrent budget reservation tests"]
    model["TLA+ NoBlindRedispatch<br/>при произвольном поведении Advisor"]
    mutant["Mutant-модель с ослабленным инвариантом:<br/>TLC обязан найти контрпример"]
    tWitness["SQL metadata tests 11/11 + 22/22 on 12.09 snapshot;<br/>Go Ed25519 vectors + forged-check PEP test pending"]
    tPEP["I31: verify at use site · revocation quarantine ·<br/>rotation blocks mutation · attestation offline check (Go pending)"]
    experiment["Paired scenarios, preregistered horizon H,<br/>episode = independent unit, seeds + ablations"]
    metrics["PRIMARY: success-at-H<br/>SECONDARY: downtime · cost · contacts · latency"]
  end

  h1 --> owner & cluster & guard & fsm & store & budget & witness & challenge
  h2 --> planner & budget & store
  owner --> tOwn
  cluster --> tID
  fsm & store --> tCrash
  budget --> tBudget
  guard & fsm --> model --> mutant
  witness & challenge --> tWitness --> tPEP
  planner & store --> experiment --> metrics

  inv["Invariants: I01-I22 · I23 caller cannot declare terminal outcome<br/>I24 scope reassignment exclusivity · I28 executor cannot authorize or attest its own effect<br/>I29 freshness by challenge window, not by presenter clock<br/>I30 safety independent of Advisor behaviour<br/>I31 signed evidence at use site<br/>NoBlindRedispatch · EvidenceRequiredForSuccess"]:::inv
  h1 --> inv
  inv --> owner & guard & fsm & witness & challenge & planner
  h1 --> claim1["Claim from stated assumptions + invariant argument and model checking<br/>zero observed violations are empirical support, not proof;<br/>refinement between TLA+, DDL and Go is asserted by traceability, not proved"]:::result
  h2 --> claim2["Claim from measured effect size + CI;<br/>negative result remains valid"]:::result
  metrics --> claim2
  tOwn & tID & tCrash & tBudget & model & mutant & tWitness --> claim1

  classDef hyp fill:#e8ddff,stroke:#6844a3,color:#24143b,stroke-width:2px;
  classDef result fill:#dff3e7,stroke:#29734a,color:#163b28,stroke-width:2px;
  classDef inv fill:#fff8dc,stroke:#9a7a1f,color:#382e0d,stroke-width:2px;
```


### Диаграмма 16 — Execution и audit ER

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  ACCEPTED_INTENTS {
    UUID intent_id PK
    BIGINT revision PK
  }
  KUBE_SESSIONS {
    UUID kube_session_id PK
  }
  DEPLOYMENT_PLANS {
    UUID plan_id PK
  }
  RECOVERY_EPISODES {
    UUID episode_id PK
  }
  EXECUTOR_EPOCHS {
    BIGINT epoch PK
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
  }
  OBSERVATIONS {
    UUID observation_id PK
  }
  GUARD_POLICY_ARTIFACTS {
    UUID policy_id PK
    TEXT policy_digest UK
  }
  EVIDENCE_OBJECTS {
    UUID evidence_id PK
    TEXT schema_version
    TEXT content_digest
  }
  TRUST_EPOCHS {
    BIGINT trust_epoch PK
  }
  ARTIFACT_AUTHORIZATIONS {
    UUID artifact_authorization_id PK
    BIGINT trust_epoch FK
    TEXT verdict
    TIMESTAMPTZ valid_until
  }
  OPERATIONS {
    UUID operation_id PK
    TEXT idempotency_version
    TEXT idempotency_key
    UUID intent_id FK
    BIGINT intent_revision FK
    UUID kube_session_id FK
    UUID episode_id FK
    TEXT action
    TEXT request_digest
    TEXT desired_effect_digest
    TEXT state
    BIGINT created_epoch FK
  }
  OPERATION_TRANSITIONS {
    UUID operation_id PK,FK
    BIGINT seq PK
    TEXT from_state
    TEXT to_state
    TEXT event_code
    TEXT reason_code
    BIGINT actor_epoch FK
    UUID evidence_id FK
  }
  EFFECTS {
    UUID effect_id PK
    UUID operation_id FK
    UUID plan_id FK
    INTEGER effect_no
    TEXT effect_type
    UUID resource_id FK
    TEXT fingerprint_version
    TEXT effect_fingerprint
    TEXT expected_binding_digest
    TEXT expected_uid
    TEXT expected_resource_version
    TEXT state
  }
  EFFECT_ATTEMPTS {
    UUID attempt_id PK
    UUID effect_id FK
    INTEGER attempt_no
    BIGINT executor_epoch FK
    TEXT state
    TEXT dispatch_status
    TEXT observed_effect_status
  }
  ATTEMPT_TRANSITIONS {
    UUID attempt_id PK,FK
    BIGINT seq PK
    TEXT from_state
    TEXT to_state
    TEXT event_code
    TEXT reason_code
    BIGINT actor_epoch FK
  }
  GUARD_DECISIONS {
    UUID guard_decision_id PK
    UUID attempt_id FK,UK
    UUID observation_id FK
    UUID policy_id FK
    BIGINT trust_epoch FK
    UUID artifact_authorization_id FK
    TEXT decision
    TEXT plan_digest
    TEXT action_digest
    TEXT session_digest
    TEXT target_precondition_digest
    TEXT decision_digest UK
    BIGINT executor_epoch FK
    TIMESTAMPTZ valid_until
  }
  EFFECT_RECEIPTS {
    UUID receipt_id PK
    UUID attempt_id FK
    INTEGER ordinal
    TEXT receipt_kind
    TEXT outcome
    TEXT observed_effect_status
    TEXT target_uid
    TEXT target_resource_version
    TEXT schema_version
    TEXT envelope_digest
    UUID evidence_id FK
  }

  ACCEPTED_INTENTS ||--o{ OPERATIONS : exact_revision
  KUBE_SESSIONS ||--o{ OPERATIONS : scopes
  RECOVERY_EPISODES ||--o{ OPERATIONS : groups
  EXECUTOR_EPOCHS ||--o{ OPERATIONS : creates
  OPERATIONS ||--o{ OPERATION_TRANSITIONS : history
  EXECUTOR_EPOCHS ||--o{ OPERATION_TRANSITIONS : records
  EVIDENCE_OBJECTS o|--o{ OPERATION_TRANSITIONS : supports
  OPERATIONS ||--o{ EFFECTS : consists_of
  DEPLOYMENT_PLANS ||--o{ EFFECTS : exact_plan
  RESOURCE_IDENTITIES ||--o{ EFFECTS : target
  EFFECTS ||--o{ EFFECT_ATTEMPTS : retries_as_attempts
  EXECUTOR_EPOCHS ||--o{ EFFECT_ATTEMPTS : dispatches
  EFFECT_ATTEMPTS ||--o{ ATTEMPT_TRANSITIONS : history
  EXECUTOR_EPOCHS ||--o{ ATTEMPT_TRANSITIONS : records
  EFFECT_ATTEMPTS ||--o| GUARD_DECISIONS : requires_before_reserve
  OBSERVATIONS ||--o{ GUARD_DECISIONS : exact_input
  GUARD_POLICY_ARTIFACTS ||--o{ GUARD_DECISIONS : evaluates_with
  TRUST_EPOCHS ||--o{ ARTIFACT_AUTHORIZATIONS : scopes
  TRUST_EPOCHS ||--o{ GUARD_DECISIONS : rechecked_before_dispatch
  ARTIFACT_AUTHORIZATIONS o|--o{ GUARD_DECISIONS : authorizes_artifact
  EXECUTOR_EPOCHS ||--o{ GUARD_DECISIONS : fences
  EFFECT_ATTEMPTS ||--o{ EFFECT_RECEIPTS : observations
  EVIDENCE_OBJECTS o|--o{ EFFECT_RECEIPTS : payload
```


### Диаграмма 17 — Recovery и evidence ER

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  ACCEPTED_INTENTS {
    UUID intent_id PK
    BIGINT revision PK
  }
  KUBE_SESSIONS {
    UUID kube_session_id PK
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
  }
  OWNER_INSTANCES {
    UUID owner_instance_id PK
  }
  OPERATIONS {
    UUID operation_id PK
    UUID episode_id FK
  }
  EFFECT_ATTEMPTS {
    UUID attempt_id PK
  }
  EFFECT_RECEIPTS {
    UUID receipt_id PK
    UUID attempt_id FK
    UUID evidence_id FK
  }
  RECOVERY_EPISODES {
    UUID episode_id PK
    UUID intent_id FK
    BIGINT intent_revision FK
    UUID kube_session_id FK
    TIMESTAMPTZ started_at
    TIMESTAMPTZ deadline_at
    TIMESTAMPTZ ended_at
    TEXT state
    BIGINT random_seed
  }
  EVIDENCE_OBJECTS {
    UUID evidence_id PK
    TEXT evidence_kind
    TEXT schema_version
    TEXT content_digest
    TEXT storage_ref
    TIMESTAMPTZ created_at
    TIMESTAMPTZ retain_until
  }
  OBSERVATIONS {
    UUID observation_id PK
    UUID episode_id FK
    UUID kube_session_id FK
    UUID resource_id FK
    BIGINT sequence_no
    TEXT observation_digest UK
    TEXT freshness
    TEXT target_health
    TEXT clock_status
    UUID evidence_id FK
    TIMESTAMPTZ observed_at
    TIMESTAMPTZ stale_after
  }
  BUDGET_ACCOUNTS {
    UUID budget_id PK
    UUID episode_id FK
    TEXT budget_kind
    BIGINT limit_value
    BIGINT reserved_value
    BIGINT consumed_value
    BIGINT version
  }
  BUDGET_RESERVATIONS {
    UUID budget_reservation_id PK
    UUID budget_id FK
    UUID attempt_id FK
    BIGINT amount
    TEXT state
    TIMESTAMPTZ reserved_at
    TIMESTAMPTZ finalized_at
  }
  COOLDOWNS {
    UUID episode_id PK,FK
    TEXT action_key PK
    TIMESTAMPTZ until_at
    UUID set_by_attempt_id FK
    TEXT policy_digest
  }
  WITNESS_KEYS {
    UUID witness_key_id PK
    TEXT public_material_digest UK
    TEXT status
    BIGINT trust_epoch FK
    TIMESTAMPTZ not_before
    TIMESTAMPTZ not_after
  }
  OBSERVATION_REQUESTS {
    UUID observation_request_id PK
    UUID attempt_id FK
    UUID resource_id FK
    TEXT nonce UK
    TEXT observation_profile
    TEXT predicate_version
    BIGINT trust_epoch FK
    BIGINT continuity_epoch
    TIMESTAMPTZ issued_at
    TIMESTAMPTZ expires_at
    TEXT state
  }
  VERIFICATION_EVIDENCE {
    UUID verification_id PK
    UUID operation_id FK
    UUID receipt_id FK
    UUID resource_id FK
    UUID artifact_authorization_id FK
    UUID observation_request_id FK
    UUID witness_key_id FK
    TEXT nonce
    TEXT witness_signature_digest UK
    TEXT desired_state_status
    TEXT effect_history_status
    TEXT resource_presence
    TEXT verdict
    TEXT predicate_version
    TEXT expected_digest
    TEXT actual_digest
    TEXT target_uid
    TEXT target_resource_version
    UUID evidence_id FK
    TIMESTAMPTZ witness_observed_at
    TIMESTAMPTZ received_at
  }
  EVIDENCE_SIGNATURE_CHECKS {
    UUID verification_id PK
    UUID witness_key_id FK
    TEXT checked_content_digest
    TEXT checked_key_material_digest
    TEXT result
    TEXT canonicalization_version
    TEXT trust_bundle_digest
    BIGINT trust_epoch FK
    TIMESTAMPTZ checked_at
  }
  ARTIFACT_AUTHORIZATIONS {
    UUID artifact_authorization_id PK
    BIGINT trust_epoch FK
    TEXT verdict
  }
  RESOURCE_BINDINGS {
    UUID binding_id PK
    UUID resource_id FK
    UUID owner_instance_id FK
    UUID artifact_authorization_id FK
    TEXT uid
    TEXT resource_version
    BIGINT generation
    TEXT container_name
    TEXT owner_marker
    TEXT field_manager
    TEXT binding_digest UK
    UUID established_by_operation FK
    UUID last_verification_id FK
    TEXT state
  }

  ACCEPTED_INTENTS ||--o{ RECOVERY_EPISODES : exact_revision
  KUBE_SESSIONS ||--o{ RECOVERY_EPISODES : scopes
  RECOVERY_EPISODES o|--o{ OPERATIONS : groups
  RECOVERY_EPISODES o|--o{ OBSERVATIONS : knowledge
  KUBE_SESSIONS ||--o{ OBSERVATIONS : captures
  RESOURCE_IDENTITIES o|--o{ OBSERVATIONS : describes
  EVIDENCE_OBJECTS o|--o{ OBSERVATIONS : payload
  RECOVERY_EPISODES ||--o{ BUDGET_ACCOUNTS : limits
  BUDGET_ACCOUNTS ||--o{ BUDGET_RESERVATIONS : ledger
  EFFECT_ATTEMPTS ||--o{ BUDGET_RESERVATIONS : consumes
  RECOVERY_EPISODES ||--o{ COOLDOWNS : persists
  EFFECT_ATTEMPTS ||--o{ COOLDOWNS : sets
  EFFECT_ATTEMPTS ||--o{ EFFECT_RECEIPTS : yields
  EVIDENCE_OBJECTS o|--o{ EFFECT_RECEIPTS : payload
  OPERATIONS ||--o{ VERIFICATION_EVIDENCE : proves
  EFFECT_RECEIPTS o|--o{ VERIFICATION_EVIDENCE : source
  RESOURCE_IDENTITIES o|--o{ VERIFICATION_EVIDENCE : verifies
  EVIDENCE_OBJECTS ||--o{ VERIFICATION_EVIDENCE : durable_proof
  ARTIFACT_AUTHORIZATIONS ||--o{ VERIFICATION_EVIDENCE : authorizes
  EFFECT_ATTEMPTS ||--o{ OBSERVATION_REQUESTS : challenges
  RESOURCE_IDENTITIES ||--o{ OBSERVATION_REQUESTS : targets
  OBSERVATION_REQUESTS ||--|| VERIFICATION_EVIDENCE : answered_once
  WITNESS_KEYS ||--o{ VERIFICATION_EVIDENCE : signs
  VERIFICATION_EVIDENCE ||--o| EVIDENCE_SIGNATURE_CHECKS : checked_once
  WITNESS_KEYS ||--o{ EVIDENCE_SIGNATURE_CHECKS : checked_key
  RESOURCE_IDENTITIES ||--o{ RESOURCE_BINDINGS : current_projection
  OWNER_INSTANCES ||--o{ RESOURCE_BINDINGS : owns
  ARTIFACT_AUTHORIZATIONS ||--o{ RESOURCE_BINDINGS : authorizes_artifact
  OPERATIONS ||--o{ RESOURCE_BINDINGS : establishes
  VERIFICATION_EVIDENCE ||--o{ RESOURCE_BINDINGS : last_proof
```


### Диаграмма 18 — Guarded artifact acquisition

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":true}}}%%
sequenceDiagram
  autonumber
  participant D as DeployUseCase
  participant A as ArtifactAcquisitionUseCase
  participant O as Observer
  participant P as PlanBuilder
  participant G as GuardPDP
  participant C as OperationCoordinator
  participant S as OperationStore
  participant E as ExecutorPEP
  participant T as TransportPort
  participant R as OCI Registry / Trust Service
  participant V as ArtifactVerifier

  D->>A: obtain evidence for repository@digest
  A->>O: observe route, clock, budgets and cached evidence
  O-->>A: fresh Observation
  A->>P: build ArtifactFetchPlan for one endpoint/route
  P-->>A: canonical plan, actionDigest and contact budget delta
  A->>G: decide exact fetch plan
  alt Deny or NoOp
    G-->>A: terminal decision
    A->>C: recordTerminalDecision
    C->>S: atomic Operation + Effect + terminal Attempt + decision
    A-->>D: denied or cache-only evidence
  else Allow
    G-->>A: Allow with session/route/expiry digests
    A->>C: reserve exact effect
    C->>S: atomic Operation + artifact_fetch Effect + Attempt + budgets + decision
    S-->>C: RESERVED
    C->>E: AuthorizedCommand
    E->>E: recheck lease/epoch, trust epoch, expiry, clock and allowed route
    alt recheck fails
      E->>S: terminal refusal before contact
      E-->>A: no network effect
    else valid
      E->>S: persist may-have-been-sent marker and consume contact budget
      E->>T: exactly one GET for pinned digest
      T->>R: one network attempt
      alt response with bytes/proof
        R-->>T: response
        T-->>E: response envelope
        E->>S: immutable receipt
        E->>V: verify digest, signer identity, issuer, policy version and transparency proof
        V-->>E: ArtifactAuthorization(allow/deny, trustEpoch, validUntil, evidence)
        E->>S: terminal transition plus immutable authorization/evidence
        E-->>A: current ArtifactAuthorization or rejection
      else timeout or disconnect
        R--xT: response unknown
        T--xE: unknown
        E->>S: INDETERMINATE, contact budget remains consumed
        E-->>A: only Observe, Wait or Reconcile
      end
    end
    A-->>D: immutable ArtifactAuthorization or non-success status
  end

  Note over E,T: Transport performs one attempt only<br/>A route change, trust-service lookup or retry is a new Guarded Effect
```


### Диаграмма 19 — GoF State

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"}}}%%
classDiagram
  direction LR

  class EffectAttemptContext {
    <<Context>>
    +AttemptID id
    +AttemptState state
    +DispatchStatus dispatchStatus
    +ObservedEffectStatus effectStatus
    +handle(Event, Facts) TransitionResult
  }
  class AttemptState {
    <<interface State>>
    +code() AttemptStateCode
    +handle(Event, Facts) TransitionResult
  }
  class ProposedState
  class ReservedState
  class ExecutingState
  class VerifyingState
  class IndeterminateState
  class ReconcilingState
  class TerminalState
  class TransitionResult {
    <<value object>>
    +AttemptStateCode next
    +StoreMutation[] mutations
    +bool externalEffectAllowed
    +ReasonCode reason
  }
  class Event {
    <<sealed value>>
    GuardAllow
    GuardDeny
    DispatchCommitted
    ResponseReceived
    Timeout
    EvidenceMatched
    CurrentAbsenceObserved
    NoEffectProven
  }
  class TransitionTable {
    <<domain invariant>>
    +validate(from, event, facts, to) bool
  }

  EffectAttemptContext *-- AttemptState : current
  EffectAttemptContext --> Event : receives
  AttemptState --> TransitionResult : returns
  EffectAttemptContext --> TransitionTable : validates and persists atomically
  AttemptState <|.. ProposedState
  AttemptState <|.. ReservedState
  AttemptState <|.. ExecutingState
  AttemptState <|.. VerifyingState
  AttemptState <|.. IndeterminateState
  AttemptState <|.. ReconcilingState
  AttemptState <|.. TerminalState

  note for EffectAttemptContext "GoF State отвечает только за допустимые переходы и команды записи. Guard остаётся stateless PDP."
  note for AttemptState "В Go concrete states могут быть неизменяемыми singleton-значениями; persisted state code остаётся каноническим."
  note for TransitionResult "externalEffectAllowed=true возможно только после Allow, atomic reserve и PEP rechecks."
```


### Диаграмма 20 — Компактная архитектура

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"15px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart TB
  input["CLI / Jenkins / Argo CD / Flux / ControllerLoop<br/>driving adapters"]

  subgraph application["Application layer — orchestration"]
    usecases["Deploy · Recover · Guarded Artifact Acquisition"]
    coordinator["OperationCoordinator<br/>write-ahead transactions"]
  end

  subgraph domain["Pure domain core"]
    target["TargetResolver<br/>Absent · OwnedSnapshot · Deny"]
    plan["ActionPlan + RecoveryPolicy<br/>&lt;&lt;Strategy&gt;&gt;"]
    guard["GuardPDP<br/>exact decision, stateless"]
    fsm["EffectAttemptContext<br/>&lt;&lt;State&gt;&gt;"]
  end

  subgraph enforcement["Policy enforcement"]
    command["AuthorizedCommand<br/>&lt;&lt;Command&gt;&gt;"]
    pep["ExecutorPEP<br/>lease/epoch · trust epoch · expiry · identity<br/>не производит evidence"]
  end

  subgraph attestation["Independent attestation"]
    witness["WitnessService<br/>own key · read-only credential"]
    reconciler["Reconciler<br/>классифицирует принятое evidence"]
    witness --> reconciler
  end

  subgraph ports["Consumer-owned ports"]
    store[[OperationStore]]
    trustState[[TrustState]]
    observe[[Observe capability]]
    mutate[[MutateOwned capability]]
    transport[[Single-attempt Transport]]
    evidence[[ArtifactVerifier]]
    witnessP[[WitnessEvidence]]
  end

  subgraph adapters["Driven adapters"]
    postgres[("Isolated PostgreSQL<br/>private endpoint · mTLS · scoped roles")]
    kube["Kubernetes API adapters<br/>separate RBAC handles"]
    networkAdapter["User-selected direct/Tor adapter<br/>no hidden fallback"]
  end

  input --> usecases
  usecases --> target --> plan --> guard
  usecases --> coordinator --> fsm
  guard --> command --> pep
  coordinator --> store
  pep --> observe & mutate & transport & trustState
  usecases --> evidence
  coordinator --> witnessP --> witness
  reconciler --> coordinator
  kube -. read-only .-> witness
  postgres -. implements .-> store & trustState
  kube -. implements .-> observe & mutate
  networkAdapter -. implements .-> transport

  deny["No direct Planner→Executor<br/>No Observe→Bootstrap<br/>No hidden retry/fallback<br/>No Executor-produced evidence"]:::deny
  domain -. forbidden shortcuts .-> deny

  classDef deny fill:#ffe0e0,stroke:#9b2c2c,color:#471414,stroke-dasharray: 5 4;
  style application fill:#e7efff,stroke:#3e63a8
  style domain fill:#e6f7ef,stroke:#207a55,stroke-width:2px
  style enforcement fill:#f0e8ff,stroke:#6844a3
  style ports fill:#fff8dc,stroke:#9a7a1f
  style adapters fill:#f3f3f3,stroke:#777
  style attestation fill:#f0e8ff,stroke:#6844a3,stroke-width:2px
```


### Диаграмма 21 — Модель угроз и отказов

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart LR
  subgraph assumptions["Trusted assumptions"]
    host["Controller runtime and expected<br/>store_uuid are trusted"]
    database["Isolated PostgreSQL host, mTLS identity<br/>and least-privilege role behave as specified"]
    crypto["Initial trust roots and verification<br/>implementation are trusted"]
    api["Kubernetes authentication, RBAC<br/>and API-server preconditions work as specified"]
  end

  system["pipeline-tool A′<br/>safety boundary"]:::system

  subgraph faults["In scope — must fail safely"]
    net["Network drop · delay · disconnect<br/>and lost response"]
    crash["Process crash in every<br/>write-ahead / dispatch window"]
    target["Concurrent change, delete or recreate<br/>same name with new UID"]
    config["Kubeconfig context remapped<br/>to another endpoint/CA"]
    stale["Stale/unknown observation<br/>or uncertain clock"]
    artifact["Wrong digest, invalid signature<br/>or malformed artifact"]
    key["Detected signer-key compromise<br/>or signer identity revocation"]
    advisor["Advisor предлагает произвольное,<br/>ошибочное или враждебное действие"]
    evstale["Evidence устарело, воспроизведено повторно<br/>или привязано к другой попытке/цели"]
    nonceburn["Поддельная подача может израсходовать nonce<br/>и бюджет повторного наблюдения"]
    wcred["Утечка DB credential Witness<br/>ложное evidence без valid-check не допускает binding"]
    cdb["Подложная строка valid через DB credential Controller<br/>PEP обязан отказать до мутации, ложный статус остаётся риском"]
  end

  subgraph adversary["Competing actor model"]
    writer["May change/delete/recreate workload<br/>and may copy visible owner marker"]
    protection["Marker alone never proves ownership<br/>prior trusted binding + UID/RV + fresh evidence required"]
    writer --> protection
  end

  subgraph shielded["Untrusted components inside the boundary"]
    adv2["Learned Advisor<br/>произвольное поведение допускается моделью угроз"]
    shield["Кандидаты маскируются до вызова, решение перепроверяется Guard,<br/>терминальный переход требует принятого evidence"]
    exec2["Executor<br/>не может засвидетельствовать собственный эффект"]
    adv2 --> shield
    exec2 --> shield
  end

  subgraph out["Explicitly out of scope"]
    compromise["Compromised controller host, DB host/superuser<br/>or active Kubernetes credential"]
    controlplane["Compromised Kubernetes control plane<br/>or broken RBAC/admission guarantees"]
    breakcrypto["Cryptographic primitive break<br/>or compromise of every independent trust root"]
    ha["Multi-writer HA, node-loss recovery<br/>and exactly-once external effects"]
  end

  assumptions --> system
  faults --> system
  protection --> system
  shield --> system
  system --> safety["Required result<br/>foreign/replaced workload is never mutated<br/>unknown outcome is never blindly retried<br/>safety holds for any Advisor behaviour"]:::result
  out -. limits the claim .-> safety

  classDef system fill:#dceeff,stroke:#245b85,color:#14212b,stroke-width:2px;
  classDef result fill:#dff3e7,stroke:#29734a,color:#163b28,stroke-width:2px;
  style assumptions fill:#e6f7ef,stroke:#207a55
  style faults fill:#fff2c7,stroke:#8f7118
  style adversary fill:#ffe0e0,stroke:#9b2c2c
  style out fill:#eeeeee,stroke:#777,stroke-dasharray: 5 4
  style shielded fill:#f0e8ff,stroke:#6844a3
```


### Диаграмма 22 — Масштабируемый control plane — PRODUCT TARGET

Источник: отчёт 13.09; статус изменён ADR от 29.09 на PRODUCT TARGET. Схема не является проверенной реализацией.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  clients["CLI · CI · UI"]

  subgraph edge["Versioned application boundary"]
    api["Command API<br/>ControlDomainID · WorkloadID · API version"]
    auth["Identity / domain context"]
  end

  subgraph control["Stateless control plane"]
    controller["Controller / Reconciler<br/>Rollout → Placement Operations"]
    planner["CandidateGenerator + Guard + Recovery Agent<br/>typed candidates · ABSTAIN"]
    dispatcher["Scoped Dispatcher<br/>LeasePort(scopeID)"]
  end

  subgraph data["Authoritative metadata plane"]
    postgres[("PostgreSQL<br/>domain-scoped state · scoped leases<br/>versioned effects · lineage")]
    replica[("Export / read replica<br/>research and reporting")]
  end

  subgraph payload["Content-addressed evidence plane"]
    objects[("Object storage<br/>receipts · traces · features · models")]
    worm[("Independent WORM<br/>audit anchors · continuity witness")]
  end

  subgraph workers["Horizontally scalable execution plane"]
    w1["Executor worker A<br/>advertised protocol versions"]
    w2["Executor worker B<br/>advertised protocol versions"]
    wn["Executor worker N<br/>advertised protocol versions"]
  end

  subgraph targets["Placements"]
    c1["Kubernetes cluster A<br/>scoped credentials"]
    c2["Kubernetes cluster B<br/>scoped credentials"]
    cn["Kubernetes cluster N<br/>scoped credentials"]
  end

  clients --> api
  auth --> api --> controller
  controller --> planner --> dispatcher
  controller <-->|small transactional rows| postgres
  dispatcher <-->|acquire scope lease + write-ahead| postgres
  postgres --> replica
  postgres -->|digests + refs| objects
  postgres -->|hash-chain checkpoint| worm
  dispatcher -->|AuthorizedCommand<br/>one placement + one scope| w1 & w2 & wn
  w1 --> c1
  w2 --> c2
  wn --> cn
  w1 & w2 & wn -->|receipt/evidence payload| objects
  w1 & w2 & wn -->|receipt metadata only| postgres
  w1 & w2 & wn -->|result + evidence reference| controller
  controller -->|VerificationEvidence + finalize_attempt| postgres

  thesis["THESIS profile<br/>1 domain · 1 placement · 1 scope · 1 worker"]:::thesis
  product["PRODUCT profile<br/>N domains · N placements · N scopes · N workers"]:::product
  thesis -. same contracts .-> control
  product -. same contracts .-> control

  limit["No global transaction across clusters<br/>No model-to-executor shortcut<br/>No exactly-once claim"]:::limit
  control --- limit

  classDef thesis fill:#e8f2ff,stroke:#245b85,color:#14212b;
  classDef product fill:#e6f7ef,stroke:#207a55,color:#143b29;
  classDef limit fill:#fff2c7,stroke:#8f7118,color:#382e0d;
  style control fill:#e7efff,stroke:#3e63a8,stroke-width:2px
  style data fill:#fff8dc,stroke:#9a7a1f
  style payload fill:#f3f3f3,stroke:#777
  style workers fill:#f0e8ff,stroke:#6844a3
  style targets fill:#e6f7ef,stroke:#207a55
```


### Диаграмма 23 — ER-основа масштабирования — PRODUCT TARGET

Источник: отчёт 13.09; статус изменён ADR от 29.09 на PRODUCT TARGET. Схема не является готовой миграцией.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  CONTROL_DOMAINS {
    UUID control_domain_id PK
    TEXT domain_key UK
    TEXT isolation_profile
    TEXT state
  }
  TRUST_DOMAINS {
    UUID trust_domain_id PK
    UUID control_domain_id FK
    TEXT purpose
    TEXT policy_digest
  }
  TRUST_EPOCHS {
    UUID trust_domain_id PK,FK
    BIGINT epoch PK
    TEXT cause
    UUID evidence_id FK
  }
  OWNER_INSTANCES {
    UUID owner_instance_id PK
    UUID control_domain_id FK
    INTEGER marker_version
  }
  LOGICAL_WORKLOADS {
    UUID logical_workload_id PK
    UUID control_domain_id FK
    TEXT workload_key
    BIGINT desired_revision
  }
  CLUSTER_IDENTITIES {
    UUID cluster_identity_id PK
    TEXT identity_digest UK
  }
  PLACEMENTS {
    UUID placement_id PK
    UUID logical_workload_id FK
    UUID cluster_identity_id FK
    TEXT namespace
    TEXT placement_key
    TEXT desired_state_digest
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
    UUID placement_id FK
    TEXT api_group
    TEXT api_resource
    TEXT namespace
    TEXT name
  }
  COORDINATION_SCOPES {
    UUID coordination_scope_id PK
    UUID control_domain_id FK
    UUID cluster_identity_id FK
    TEXT shard_key
    TEXT state
  }
  EXECUTOR_LEASES {
    UUID coordination_scope_id PK,FK
    BIGINT epoch
    TEXT holder_id
    TIMESTAMPTZ lease_expires_at
    TEXT state
  }
  CONTINUITY_EPOCHS {
    UUID control_domain_id PK,FK
    BIGINT continuity_epoch PK
    TEXT checkpoint_digest
    UUID witness_evidence_id FK
  }
  ROLLOUTS {
    UUID rollout_id PK
    UUID logical_workload_id FK
    BIGINT desired_revision
    TEXT state
  }
  OPERATIONS {
    UUID operation_id PK
    UUID rollout_id FK
    UUID placement_id FK
    UUID coordination_scope_id FK
    BIGINT continuity_epoch
    TEXT state
  }
  EFFECT_PROTOCOLS {
    TEXT effect_kind PK
    TEXT protocol_version PK
    TEXT desired_state_schema
    TEXT evidence_schema
    TEXT capability
    TEXT state
  }
  EFFECTS {
    UUID effect_id PK
    UUID operation_id FK
    TEXT effect_kind FK
    TEXT protocol_version FK
    TEXT desired_predicate_digest
    TEXT request_digest
  }
  EFFECT_ATTEMPTS {
    UUID attempt_id PK
    UUID effect_id FK
    UUID coordination_scope_id FK
    BIGINT executor_epoch
    TEXT state
  }
  VERIFICATION_EVIDENCE {
    UUID verification_id PK
    UUID attempt_id FK
    TEXT desired_state_status
    TEXT effect_history_status
    TEXT resource_presence
    TEXT evidence_schema
    UUID payload_evidence_id FK
  }
  RETENTION_RECORDS {
    UUID record_id PK
    UUID control_domain_id FK
    TIMESTAMPTZ recorded_at PK
    TEXT retention_class
    TEXT content_digest
    TEXT archive_ref
  }

  CONTROL_DOMAINS ||--o{ TRUST_DOMAINS : separates_trust_purpose
  TRUST_DOMAINS ||--o{ TRUST_EPOCHS : versions_trust
  CONTROL_DOMAINS ||--o{ OWNER_INSTANCES : owns_identity
  CONTROL_DOMAINS ||--o{ LOGICAL_WORKLOADS : contains
  LOGICAL_WORKLOADS ||--o{ PLACEMENTS : desired_locations
  CLUSTER_IDENTITIES ||--o{ PLACEMENTS : targets
  PLACEMENTS ||--o{ RESOURCE_IDENTITIES : exact_resources
  CONTROL_DOMAINS ||--o{ COORDINATION_SCOPES : shards_writes
  CLUSTER_IDENTITIES ||--o{ COORDINATION_SCOPES : scopes_cluster
  COORDINATION_SCOPES ||--o| EXECUTOR_LEASES : one_current_lease
  CONTROL_DOMAINS ||--o{ CONTINUITY_EPOCHS : restore_generations
  LOGICAL_WORKLOADS ||--o{ ROLLOUTS : revisions
  ROLLOUTS ||--o{ OPERATIONS : placement_saga
  PLACEMENTS ||--o{ OPERATIONS : one_target
  COORDINATION_SCOPES ||--o{ OPERATIONS : serialized_within
  EFFECT_PROTOCOLS ||--o{ EFFECTS : interprets
  OPERATIONS ||--o{ EFFECTS : consists_of
  EFFECTS ||--o{ EFFECT_ATTEMPTS : dispatches
  COORDINATION_SCOPES ||--o{ EFFECT_ATTEMPTS : fenced_by_scope
  EFFECT_ATTEMPTS ||--o{ VERIFICATION_EVIDENCE : terminalizes_from
  CONTROL_DOMAINS ||--o{ RETENTION_RECORDS : partitions_and_archives
```


### Диаграмма 24 — Challenge-bound Witness protocol

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":true}}}%%
sequenceDiagram
  autonumber
  participant C as Controller
  participant S as OperationStore / pipeline_api
  participant W as WitnessService
  participant K as Kubernetes API
  participant RC as Reconciler

  Note over C,RC: Свежесть подтверждается окном между выдачей challenge и приёмом ответа,<br/>а не часами Witness. Поле witness_observed_at остаётся информационным

  C->>S: issue_observation_request(attempt, exact target, profile, predicate version)
  S->>S: nonce, expires_at и trust/continuity epoch по серверным часам
  S-->>C: ObservationRequest(nonce, expires_at)
  C->>W: ObservationRequest

  W->>W: проверить адресата и локально отказаться от явно просроченного запроса,<br/>серверное время остаётся решающим
  W->>K: exact read-only GET под собственными credentials
  alt read succeeds
    K-->>W: snapshot(uid, resourceVersion, generation, container image)
  else NotFound or unavailable
    K--xW: NotFound / unavailable
  end
  W->>W: подписать канонизированное наблюдение вместе с nonce и predicate version
  W->>S: submit_evidence(signed VerificationEvidence)

  S->>S: received_at по серверным часам
  alt любая проверка не проходит
    Note over S: DB: неверный ключ/роль, nonce, received_at >= expires_at,<br/>привязка или epoch, Ed25519 проверяет Controller
    S-->>W: rejected
    S-->>C: evidence rejected
    C->>S: remain INDETERMINATE, escalate on terminal conflict or deadline
  else все проверки проходят
    S->>S: пометить ObservationRequest использованным, сохранить evidence
    S-->>C: accepted VerificationEvidence
    C->>C: cryptographically verify Witness signature over canonical evidence
    alt signature invalid or unverifiable
      C->>S: record invalid/unverifiable check and security incident
      C->>S: invalid cannot yield success, record incident and apply escalation policy
    else valid signature
      C->>S: record_evidence_signature_check(valid, pinned bundle digest)
      S-->>C: recorded check linked to verification_id
      C->>RC: classify(desired_state_status, effect_history_status, resource_presence)
      RC-->>C: verdict по версии EffectProtocol
      alt verdict достаточен для терминального состояния
        C->>S: finalize_attempt(attempt_id, Witness proof_ref)
        Note over C,S: Caller не передаёт терминальное состояние, БД выводит его из proof
      else verdict недостаточен
        C->>S: остаться в INDETERMINATE, наблюдение/ожидание/эскалация
      end
    end
  end

  Note over W,K: Witness подтверждает, что отдельный субъект наблюдал<br/>определённое состояние Kubernetes API в определённый момент.<br/>Он не доказывает причинность изменения
```

# pipeline-tool A′ — согласованный архитектурный отчёт

<details>
<summary>На других языках</summary>

**Русский** · [English](ARCHITECTURE-REPORT.en.md) · [简体中文](ARCHITECTURE-REPORT.zh-CN.md)

</details>

<a id="pipeline-tool-a--согласованный-архитектурный-отчёт"></a>

Версия сводной редакции: 28 сентября 2026 года (дополнение по Witness signature check)<br>
Формат: один Markdown-файл для Obsidian со встроенными Mermaid-диаграммами 01–24<br>
Статус: **проект синхронизации** целевой модели. Решения владельца в §12 приняты; перечисленные там вопросы реализации и эксплуатации ещё требуют проверки до объявления runtime-гарантий.

**Дополнение 29.09.2026 о продукте:** `ADR-2026-09-29-GITOPS-SCALE.md` меняет статус Argo CD/CRD и горизонтального масштабирования на **обязательную цель продукта после диплома**. Этот исторический отчёт и его 24 диаграммы остаются моделью, а не свидетельством реализации. Одноузловой THESIS-профиль не должен превращаться в singleton-инвариант схемы. §10 ниже содержит устаревший пункт о слиянии с v1 от 13.09: она безвозвратно утрачена; актуальный порядок дан в [`AGENT-KICKOFF.md`](ARCHIVE.md#agent-kickoff.md).

**Дополнение 29.09.2026 об аттестации:** `ADR-2026-09-29-ATTESTATION-INTEROP.md` принимает in-toto Statement/v1 + DSSE как внешний формат `VerifiedOutcomeAttestation` и имя `ObservationWitness`. Во встроенных исторических Mermaid-схемах `Witness` означает наш независимый Kubernetes-наблюдатель, а не одноимённый инструмент in-toto; они не были механически переименованы. Формат не доказывает автоматической поддержки произвольного predicate в сторонних продуктах. Подписанный коммит и tracking-метка Argo не заменяют проверку release authorization.

> [!important] Как читать статусы
> `[П]` — утверждение проверено чтением приложенного файла, но не запуском кода; `[В]` — вывод из документов, отдельно не проверенный; `[О]` — оценка. `TARGET` описывает требование, `AS-IS` — лишь подтверждённое состояние артефактов, `FUTURE/OUT` — за пределами дипломного профиля. Диаграмма, SQL-файл и написанный тест не доказывают runtime-гарантию.

<a id="1-источники-и-пределы-синхронизации"></a>

## 1. Источники и пределы синхронизации

[П] Сопоставлены `FINAL-ARCHITECTURE-REPORT-OBSIDIAN(1).md` (13.09), архив `architecture-model-2026-09-22(1).zip` (`README.md`, `AGENT-CONTEXT.md`, `ALL-DIAGRAMS.md`, Mermaid-исходники), `DELTA-BRIEF-FOR-SECOND-AGENT.md`, `AGENT-ONBOARDING-PROMPT.md` и архив `witness-signature-check-2026-09-28(2).zip` с SQL, тестами и кратким логом прогона. Рабочая v1 от 13.09 и исходники Go не предоставлены. Этот отчёт отличает требования от исполнения на старом SQL-снимке и от непроверенной Go-реализации.

[П] Для диаграмм 01–21 и 24 использованы исходники архива. Схемы 22 и 23 взяты из отчёта 13.09, где имели статус **FUTURE/OUT**, поскольку в архиве нет их исходников; решение 29.09 перевело их содержание в PRODUCT TARGET. Внесённые при сборке смысловые правки и все нерешённые вопросы перечислены ниже; встроенные диаграммы являются редакцией этого отчёта, а не побайтовой копией архива.

<a id="2-резюме-и-границы-тезиса"></a>

## 2. Резюме и границы тезиса

Цель A′ — безопасно доставлять подписанный OCI-артефакт по дайджест в один точно определённый namespaced Kubernetes Deployment/container при выборочных сбоях сети, потере ответа и перезапуске компонентов. После отправки запроса тайм-аут не говорит, применил ли Kubernetes изменение. Система должна сохранить неопределённость, получить независимое наблюдение и только затем решить, подтверждён ли результат, либо нужен новый план. Она не обещает exactly-once effect, причинное доказательство авторства изменения и fencing Kubernetes API.

Архитектура следует Ports and Adapters с циклом MAPE-K. Guard — чистый PDP, Executor — PEP. PostgreSQL хранит authoritative operation state, бюджеты, epochs и связи с доказательствами. Большие трассы и модели допускается вынести в content-addressed storage с дайджест и ссылкой в БД. Протокол целевого действия:

```text
TargetSpec → KubeSession → TargetResolution → ActionPlan
  → GuardDecision → AuthorizedCommand → ExecutionReceipt
  → ObservationRequest → VerificationEvidence → Reconciler → BoundTarget

Operation → Effect(immutable ActionPlan) → EffectAttempt → Receipt / Evidence
```

<a id="гипотезы-и-заявка-на-новизну"></a>

### Гипотезы и заявка на новизну

- **H1, безопасность:** при заданных доверенных предпосылках сохраняются ownership, exact-target authorization и запрет слепой повтор при сетевых и процессных сбоях, даже если Advisor предлагает произвольное действие. Формальная проверка целевого свойства `NoBlindRedispatch` должна включать мутантную модель, для которой TLC находит контрпример.
- **H2, полезность обучения:** обученная политика выбора времени и допустимого профиля наблюдения повышает `verified_desired_state_by_H` в общем бюджете контактов по сравнению прежде всего с `TunedRulesPolicy`. Отрицательный результат также допустим, если эксперимент корректен.
- [В] Возможная научная заявка относится к **сочетанию** независимого свидетельствования состояния, явной эпистемической классификации внешнего эффекта, проверяемого запрета слепого повтора и ограниченного выбора момента наблюдения моделью. Она требует систематического поиска публикаций и патентов; наличие отдельных механизмов не доказывает новизну.
- [П] В переданном onboarding Kapsel назван ближайшим аналогом: `UNKNOWN`, запрет слепой повтор и подписанная квитанция сами по себе не новы. Не считать отдельной новизной GitOps, SSA, подписи образов, Tor/I2P, PostgreSQL, разделение ролей или применение ИИ в Kubernetes. Сравнение с Kapsel пока является заявлением контекстного документа, не независимым аудитом его кода.

Обученный Advisor и эксперимент H2 — обязательный **результат диплома**. В работающей системе Advisor не является обязательной зависимостью безопасности: при `ABSTAIN`, ошибке или отсутствии модели действует детерминированная `RulesPolicy`.

<a id="3-что-создано-и-что-ещё-не-доказано"></a>

## 3. Что создано и что ещё не доказано

| Уровень | Наблюдаемое состояние |
|---|---|
| `[П]` Артефакты | В архиве 22 отдельных Mermaid-исходника (01–21, 24), core DDL, role bootstrap, research extension, Witness migration и SQL-test. Отчёт 13.09 содержит схемы 22/23 и пять более поздних текстовых уточнений. |
| `[В]` Старый SQL-прогон | В отчёте 13.09 описан успешный прогон core DDL v1, role bootstrap и research extension на PostgreSQL 18.6 с исправлением owner identity-sequence. Машиночитаемого лога в предоставленных файлах нет; это **сообщённый результат**, а не повторно проверенный факт. |
| Миграция `[П]` Witness | Архив 28.09 содержит лог: PostgreSQL 16.13, миграции 22.09 и 28.09 применены к **снимку 12.09**, ревизия 2 миграции 28.09 прогнана строгим `run-all-strict.sh` (без подавления ошибок, полный лог): 11/11 и 22/22; три мутанта (без binding-gate, без карантина при отзыве ключа, без окончательности `invalid`) убиты ожидаемыми проверками. Рабочая v1 от 13.09 не проверена; Ed25519 и Executor PEP в SQL не проверяются. Прежний `run-all.sh` с `\|\| true` из комплекта удалён. |
| `[П]` I23/I24 | В `README.md` отмечены как спроектированные, но не реализованные в DDL. Caller в v1 ещё может передать терминальное состояние; целевой `finalize_attempt(attempt_id, proof_ref)` и scope-keyed аренда относятся к следующей миграции. |
| `[П]` Не реализовано в приложенных файлах | TLA+-модель и её мутант, лабораторное подтверждение условного SSA, криптографическая проверка Ed25519 в Go, независимая проверка Executor PEP, исполняемый Witness/Advisor, материальные трассы и golden episode, исходные Go-сервисы и runtime-проверки Tor. SQL-тесты проверяют записи и права, но не подпись на байтах. |

PostgreSQL 18.6 — версия **описанного** прогона v1, не минимальное требование платформы. Указание «15+» в старых схемах означало заявленную совместимость, которая не подтверждена испытанием всех версий. На диаграммах ниже написано «PostgreSQL — v1 сообщённый прогон: 18.6».

<a id="4-дипломный-профиль-возможности-и-доверие"></a>

## 4. Дипломный профиль, возможности и доверие

В границе THESIS: один ControlDomain, один проверенный cluster identity, один LogicalWorkload/Placement, один CoordinationScope и один активный mutation writer; только один namespaced Deployment с одним заданным контейнером; pin образа по дайджест; Kubernetes Create для отсутствующего объекта и owned conditional SSA update. Delete, adoption, произвольный Kubernetes resource и скрытый route fallback не входят в профиль. Kubelet получает образ собственным сетевым путём: путь Controller к Registry сам по себе не подтверждает успешность pull на узле.

| Процесс | Полномочия и запреты | Доказательная граница |
|---|---|---|
| Controller | Intent, Guard, plan, challenge, Reconciler и terminalization; чтение Kubernetes, отдельная DB-роль | Не должен выдавать свидетельство вместо Witness; подпись проверяет до окончательного решения |
| исполнитель | Получает только `AuthorizedCommand`, отдельный MutateOwned credential и роль для marker/receipt | Не создаёт разрешающие authorization/GuardDecision и не свидетельствует свой результат (I28) |
| Witness | Отдельный процесс, ключ, только для чтения Kubernetes credential, роль `pipeline_witness` с правом на `submit_evidence` | Подписывает **наблюдение** состояния; не доказывает причинность изменения и не выбирает `SUCCEEDED` |
| Advisor | Изолированный процесс, только очищенные признаки и замаскированные кандидаты; без DB/Kubernetes credentials | Его произвольное поведение не должно нарушать safety (I30) |

Проверка OCI-подписи и выпуск `ArtifactAuthorization` логически принадлежат контролируемому пути авторизации до выдачи команды, а не Executor. **Authorizer — логический компонент Controller** (ADR-2026-09-28-outcome-trust, решение 4); вынос в отдельный процесс — FUTURE, интерфейсы должны это допускать. Такое размещение не защищает от полного захвата Controller. Если процессы размещены на одном узле, разные credentials не образуют независимую границу против компрометации всего узла.

Независимые `ObserveSession`, `MutateOwnedSession` и `Bootstrap` имеют разные credentials/RBAC, но привязаны к одной проверенной identity кластера. Имя kubeconfig context — диагностический атрибут, не доказательство identity. Существующий объект нельзя усыновить по одной owner annotation. Первоначальный `ResourceBinding` появляется **только после собственного Create и свежего post-effect evidence**; для Update требуются прежний binding, fresh UID/RV/owner/container match, server-enforced precondition, выделенный field manager и `force=false`. `AlreadyExists` ведёт к повторному чтению и новому плану, не к SSA-upsert.

<a id="транспорт"></a>

### Транспорт

Последний вводный контекст требует `direct_mtls` и один из `tor_exit_tls` / `tor_onion_mtls` для дипломного профиля. `i2p_destination_tls` — только демонстрация расширяемости порта для I2P-native конечная точка. Профиль задаёт пользователь в разрешении на конкретное действие; Advisor его не выбирает, адаптер не переключает маршрут и не делает скрытый retry. **Подпись пользовательского намерения — FUTURE/OUT** (решение 3 ADR): входной API аутентифицирует и авторизует отправителя и записывает principal, точную ревизию и дайджест намерения, транспортный профиль и область цели. Tor-профиль сам по себе не меняет источник и путь загрузки образа kubelet.

<a id="5-эффект-неопределённость-и-свидетельство"></a>

## 5. Эффект, неопределённость и свидетельство

`Operation` — дедуплицируемый логический запрос; `Effect` — одно намеренное внешнее действие, связанное с immutable `ActionPlan`; `EffectAttempt` — одна физическая попытка dispatch. `operation_id`, `idempotency_key` и `attempt_id` не взаимозаменяемы. Retry того же Effect возможен только после достаточного протокольного `NO_EFFECT`; re-plan создаёт новый Effect в рамках Operation.

В первой транзакции сохраняются план, решение Guard, attempt и резервация бюджетов. Перед I/O в отдельной транзакции Executor повторно проверяет lease/epoch, эпоха доверия, время, capability, cluster identity и preconditions, затем фиксирует консервативное `may_have_been_sent`. Только после commit выполняется ровно одна внешняя попытка. Crash между marker и фактической отправкой сохраняет неопределённость. БД и Kubernetes не образуют общую транзакцию.

`ExecutionReceipt` свидетельствует об ответе, полученном Executor, но не доказывает итоговое состояние. Controller выдаёт `ObservationRequest` с nonce и серверным `expires_at`, Witness своим только для чтения credential выполняет точное чтение и отправляет подписанное наблюдение в БД. `received_at` ставит БД; `witness_observed_at` информативно. Принимающая процедура проверяет роль, ключевой статус, nonce, окно, связь с попыткой/целью и дайджест объекта. **PostgreSQL не проверяет Ed25519 в предоставленных миграциях.** Controller должен проверить канонические подписанные байты по закреплённому вне БД trust bundle и вызвать `pipeline_api.record_evidence_signature_check`. Миграция 28.09 не даёт сделать binding активным без соответствующей записи `valid`; целевой `finalize_attempt(attempt_id, proof_ref)` обязан применять тот же предикат для исходов на основе Witness evidence (`succeeded`, наблюдённый `reconciled_absent`); для `failed_no_effect`, `denied`, `cancelled` и `attention_required` он проверяет типизированное основание, которое может существовать без Witness verification (ADR, уточнение 5). Отдельный Executor PEP должен повторно проверить подпись и статус ключа в точке последующей мутации по binding. Эти Go-проверки в архиве отсутствуют; аудитор выполняет независимую проверку офлайн.

Поскольку nonce расходуется при приёме evidence до криптографической проверки Controller, поддельный ответ может потребовать нового challenge и исчерпать бюджет наблюдений. Это отдельный риск доступности. Запись `valid` является утверждением Controller, а не криптографической проверкой БД; украденная учётная запись Controller в сочетании с подложным evidence способна создать ложный terminal/binding state, если независимые use-site проверки отсутствуют. Executor PEP должен отказать **до dispatch**, даже при подложной строке `valid`. Ревизия 2 миграции 28.09: `pipeline_security.revoke_witness_key` атомарно переводит зависимые `active` bindings в карантин и пишет событие; плановая `rotate_witness_trust_bundle` карантина не вызывает — старые проверки теряют силу, bindings попадают в очередь `bindings_pending_signature_reverification`, до перепроверки Executor PEP мутаций по ним не выполняет. `unverifiable` больше не окончателен; `invalid` окончателен навсегда. [П] только на снимке 12.09.

Три оси `VerificationEvidence`:

| Ось | Возможные значения | Вопрос |
|---|---|---|
| `desired_state_status` | Проверено / not_verified / Конфликт / Недоступно | Выполнен ли desired predicate сейчас? |
| `effect_history_status` | Наблюдаемый / no_effect_proven / Неизвестный | Что известно об истории именно этого Effect? |
| `resource_presence` | Настоящее / отсутствующее / неизвестное / not_applicable | Есть ли ресурс сейчас? |

Текущий `NotFound` доказывает только `CURRENTLY_ABSENT`: объект мог быть создан, а затем удалён. Он не разрешает повторить прежний Effect. `NO_EFFECT_PROVEN` требует доказательства, специфичного к эффекту (например, локальной отмены **до** dispatch или документированной окончательной ошибки API); исчерпывающая таблица источников evidence пока не согласована. Reconciler классифицирует **принятое** evidence. Целевой `finalize_attempt(attempt_id, proof_ref)` сам выводит терминальное состояние из неизменяемого типизированного основания. Для Witness-наблюдения `proof_ref` указывает на `verification_id`; окончательный protocol proof или отказ до dispatch имеют другой тип основания. Caller не передаёт `succeeded` как аргумент. Пока DDL v2 не реализована, I23 — только TARGET.

<a id="6-криптография-postgresql-и-восстановление"></a>

## 6. Криптография, PostgreSQL и восстановление

OCI-артефакт задаётся `repository@digest`. Проверяются подпись, signer identity, policy version, срок, эпоха доверия и требуемые политикой attestations. При подозрении на компрометацию подписанта блокируются новые deploy, повышается соответствующий TrustDomain epoch, ещё не отправленные решения старого epoch отклоняются PEP, активные bindings помещаются в карантин; откат требует отдельного разрешения известного дайджест. Подпись после утечки закрытого ключа не отличает владельца от злоумышленника.

PostgreSQL — отдельная authoritative граница: `store_uuid`, процедурный API, ограниченные роли, mTLS/private конечная точка, блокировки и CAS. Целевая модель не выдаёт аренда за Kubernetes fencing. Runtime roles не должны получать DDL/DELETE/TRUNCATE. Ревизия 2 SQL Witness migration содержит гранты Witness-контура; права по остальным таблицам и совместимость с рабочей v1 ещё нужно согласовать и проверить. Одного объявления роли на схеме недостаточно.

После PITR Kubernetes не откатывается. `continuity anchor` — независимый якорь внешней истории, который сверяется при restore; это **не Witness**, наблюдающий Kubernetes. Предусмотрены новый `ContinuityEpoch`, запрет mutation до повторной проверки target и карантин спорных bindings. Независимый WORM export и рабочий PITR — TARGET, не подтверждённый runtime в предоставленных материалах.

<a id="7-advisor-и-исследовательские-данные"></a>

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

До накопления данных нужен `record_planner_decision`, который сохраняет полный упорядоченный набор кандидатов, маску и причины, полное распределение вероятностей, идентификатор выбранного действия или ABSTAIN, дайджест множества, model artifact, lineage и исход. Материализованная трасса отказов позволяет парное сравнение политик с ветвлением состояния; один общий seed не гарантирует одинакового потока случайных событий после разных решений. **Золотой эпизод** должен целиком восстанавливаться из журнала до сбора dataset v0.

Базовые линии: `FixedRulesPolicy`, `RandomPolicy`, `TunedRulesPolicy`, `LearnedRecoveryPolicy`, `LearnedRecoveryPolicy + Abstain`. Основное заранее зарегистрированное сравнение — Learned против TunedRules при одном бюджете и H. Статистически неразличимый результат не означает «без ручной настройки»; такой вывод возможен только при отдельной проверке переноса A→B без перенастройки на B. Единица независимости — эпизод/трасса; выборка и мощность уточняются по пилоту. Для simulator заранее фиксируются fidelity gate и допустимое отклонение от лабораторных измерений; полный контрфактический ranking на обычном holdout непосредственно не наблюдается.

<a id="8-инварианты-и-доказательства"></a>

## 8. Инварианты и доказательства

| ID | Инвариант |
|---|---|
| I01 | Мутация касается только точного namespaced Deployment/container |
| I02 | Foreign или Ambiguous target не изменяется |
| I03 | Ownership проверяется до эффекта по binding и свежему снимок |
| I04 | Create race/AlreadyExists не превращается в update |
| I05 | Update связан с UID/resourceVersion и owner ID серверной precondition |
| I06 | Имя kubeconfig context не считается cluster identity |
| I07 | Cluster identity повторно проверяется перед каждой mutation-фазой |
| I08 | Observe, MutateOwned и Bootstrap разделены capability и credentials |
| I09 | Артефакт принимается только по дайджест и актуальному ArtifactAuthorization |
| I10 | GuardDecision связан с точными plan/policy/session/target дайджест и сроком |
| I11 | Executor принимает только AuthorizedCommand |
| I12 | Каждый внешний effect резервируется и журналируется до I/O |
| I13 | `operation_id` и `idempotency_key` не смешиваются |
| I14 | Unknown outcome не разрешает слепой повтор |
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

Все перечисленные инварианты являются требованиями TARGET, а не одновременно проверенными гарантиями. **I23** требует DDL v2 (`finalize_attempt(attempt_id, proof_ref)` с типизированным доказательством); **I24** требует scope-keyed аренда и протокола переназначения. I25–I27 остаются пустыми. Миграции I28/I29 и SQL-части I31 испытаны лишь на снимке SQL от 12.09; I30 требует модель и adversarial tests. Лабораторный conditional SSA необходим для I05, а SQL-прогон сам по себе не доказывает end-to-end.

`NoBlindRedispatch` в TLA+ задаёт запрет повторной отправки того же Effect до достаточного протокольного `NO_EFFECT` при произвольном поведении Advisor. TLC должен подтвердить инвариант модели и найти контрпример на специально ослабленной mutant-модели. Модель, тесты и трассируемость к DDL/Go — разные виды свидетельства; ноль наблюдаемых нарушений в опыте не является формальным доказательством всех реализаций.

<a id="9-расширение-без-расширения-дипломного-объёма"></a>

## 9. Расширение без расширения дипломного объёма

Для однокластерного **THESIS-профиля испытания** кардинальности ControlDomain / Placement / CoordinationScope / работник могут равняться 1; схема и порты с самого начала допускают независимые области и версии EffectProtocol. Целевой продукт включает версионированный `SecureWorkload` CRD как вход Argo CD, один A′ writer для принадлежащего ему Deployment и горизонтальное масштабирование Controller/worker по scope с эпохой/CAS и восстановлением UNKNOWN после сбоя. CRD, Argo-вертикаль и HA — **PRODUCT TARGET, пока не реализованы**; дипломная вертикаль и production gate разделены в ADR от 29.09. Flux, multi-cluster runtime, shared tenancy/RLS, Helm, adoption, промышленное WORM и I2P production transport требуют отдельных решений и проверок. Схемы 22/23 ниже отражают перспективную структуру, а не готовый runtime.

<a id="10-порядок-работы-и-критерии-готовности"></a>

## 10. Порядок работы и критерии готовности

1. Параллельно к коду провести систематический поиск литературы и патентов с протоколом запросов и критериев; проверить близость Kapsel.
2. После M0.2 и нового Git baseline **создать новую базовую схему** из сохранившегося снимка 12.09 и контрактов; прежней рабочей v1 от 13.09 нет. До фиксации схемы учесть scope keys, epoch/CAS и границу `SecureWorkload` из ADR от 29.09, затем адаптировать миграции Witness 22/28.09, grants, `advance_dispatch` / `finalize_attempt(attempt_id, proof_ref)`. Отдельно проверить `statement_timestamp()` относительно ClockPort.
3. Прогнать **строгий** новый полный набор conformance + Witness tests на одноразовой PostgreSQL с полным логом. В архивном тесте 22.09 уже добавлен истёкший challenge, но прогон был на старом снимке. Скрипт с `grep ... || true` не является достаточным gate для миграций.
4. Реализовать процессы и общую библиотеку канонизации/Ed25519 с golden vectors; Controller записывает check, Executor независимо проверяет подпись, ключ, epoch и bundle перед мутацией. Инъецировать подложную строку `valid` и доказать отказ до dispatch. SQL-часть карантина при отзыве и перепроверки при ротации сделана (ревизия 2), нужен перенос в v1 и e2e-тест вместе с PEP.
5. Записать полный журнал решений, восстановить golden episode, собрать TLA+ модель и мутант. Провести лабораторный тест conditional SSA по поддерживаемым версиям Kubernetes.
6. Сделать минимальные direct и Tor профили с явным выбором, измерить пилотные задержки и бюджеты; только затем фиксировать H, Δ, dataset и проверять H2.

Защита архитектуры как **целевой модели** и доверенный runtime-прогон — разные вехи. Перед передачей текста кодовому агенту нужно устранить не только старые противоречия, но и вопросы §12 ниже.

<a id="11-что-изменено-относительно-отчёта-13-сентября"></a>

## 11. Что изменено относительно отчёта 13 сентября

| Место | Изменение в этой редакции |
|---|---|
| Граница evidence | Executor больше не вызывает собственную проверку; Witness подписывает отдельное наблюдение; Reconciler классифицирует. В схеме 05 подачу evidence перенесено на Witness. |
| Advisor | Только ObserveAfter/ABSTAIN; ESCALATE/ABORT отданы правилам Controller; route не является кандидатом. В схеме 08 это выражено раздельно. |
| Время выполнения | Четыре процесса и разные credentials; Witness показан в своей логической зоне на схеме 11. Advisor — обязательный дипломный результат, но необязательная runtime-зависимость. |
| Данные и инварианты | Добавлены I28–I30 и схема 24; I25–I27 пусты, I23/I24 помечены как не реализованные в DDL. |
| Исследование | Основное сравнение Learned/TunedRules, вариант Learned+Abstain, ограничение одношагового Q_H; утверждение «без настройки» удалено без A→B. |
| Старые уникальные уточнения | Сохранены сообщённый PG 18.6 прогон v1 с оговоркой о логе, первоначальное владение после собственного Create, `y_goal`, формула Q_H, ограничение one-step и I23/I24 на схеме 15. |
| Термины | `WORM witness` переименован в `continuity anchor`; PostgreSQL 18.6 указан как версия сообщённого теста, не как проверка всего диапазона 15+. |
| Проверка подписи | Миграция 28.09 добавляет запись `evidence_signature_checks` и binding gate. Выбранный позднее профиль требует также ключи вне БД и независимую повторную проверку Executor PEP; это пока TARGET без Go-кода. |

<a id="12-решения-владельца-и-оставшиеся-расхождения"></a>

## 12. Решения владельца и оставшиеся расхождения

Принято 28.09 (`ADR-2026-09-28-outcome-trust.md`):

1. **I31.** Активная привязка и `SUCCEEDED` требуют проверенной подписи Witness. Каждая следующая мутация по привязке требует повторной проверки по актуальному bundle. Плановая ротация блокирует мутации по привязке до перепроверки, отзыв ключа отправляет её в карантин.
2. **`VerifiedOutcomeAttestation`.** Внешний доверенный результат — подписанная ключом KMS аттестация. Для успеха Controller заново проверяет подпись Witness и достаточность evidence; `ExecutionReceipt` остаётся только ответом API, а строка `SUCCEEDED` в БД сама по себе доверенным результатом не является. CI сверяет подписанный `client_request_id` или заранее полученный `operation_id` с ожидаемым: один principal и дайджест намерения не различают одинаковые запросы. Для иных терминальных вердиктов аттестация указывает тип соответствующего доказательства; `attention_required` подтверждает только эскалацию, без вывода об отсутствии эффекта. Требование `evidence_signature_valid` применяется к Witness-зависимым исходам, а не безусловно ко всем отказам.
3. **Подпись пользовательского намерения — FUTURE/OUT.** Обязательны аутентификация, авторизация и запись principal, ревизии и дайджест.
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
  - Исполнитель PEP;
  - выпуск аттестации и таблица `outcome_attestations` с проверкой доказательства по виду вердикта;
  - слияние SQL с рабочей v1.

<a id="13-маршрут-защиты-и-атлас"></a>

## 13. Маршрут защиты и атлас

Основной маршрут: **20 → 21 → 03 → 04 → 06 → 14 → 24 → 09 → 18 → 13 → 15**. На защите отдельно различать TARGET, прогон старого SQL-снимка без проверки утраченной v1 и отсутствующие runtime/формальные свидетельства. Ниже встроены 24 диаграммы; схемы 22/23 — цель продукта согласно ADR от 29.09, а не реализованное масштабирование.


<a id="диаграмма-01--контекст-и-границы-доверия"></a>

### Диаграмма 01 — Контекст и границы доверия

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"15px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart TB
  subgraph actors["Актеры"]
    direction LR
    operator["Оператор / исследователь<br/>intent · policy · status"]:::actor
    ci["CI / Jenkins<br/>те же application use cases"]:::actor
    reviewer["Преподаватель / reviewer<br/>читает evidence export"]:::actor
    gitops["Argo CD / Flux <br/> адаптер для вождения: желаемое состояние"]:::actor
    secop["SecurityOperator<br/>объявляет компрометацию, запускает карантин"]:::actor
    auditor["IndependentAuditor<br/>только для чтения проверка evidence bundle"]:::actor
  end

  subgraph trusted["TRUST BOUNDARY A — время выполнения контроллера"]
    direction LR
    system["трубопроводный инструмент A′ <br/> Охраняемая доставка и восстановление"]:::system
    credentials["Credential Provider <br/> отдельные ручки Observe / Mutate / Bootstrap"]:::external
    credentials --> system
  end
  subgraph advisorBoundary["UNTRUSTED — отдельный процесс Advisor"]
    advisor["Learned Advisor<br/>результат диплома, runtime fallback<br/>нет credentials"]:::research
  end
  system -. дезинфицированные особенности .-> advisor
  advisor -. только баллы .-> system

  subgraph witnessBoundary["TRUST BOUNDARY B1 — независимый Witness"]
    direction LR
    witness["WitnessService <br/> собственный закрытый ключ · только для чтения кластерный учет"]:::system
    wnote["Подтверждает наблюдение состояния в момент времени.<br/>Не доказывает причинность изменения"]:::note
    witness --- wnote
  end

  subgraph storeBoundary["TRUST BOUNDARY B — изолированный operation store"]
    direction LR
    store[("PostgreSQL<br/>v1: сообщённый прогон 18.6<br/>private конечная точка · store_uuid · trust_epoch")]:::target
    evidence[("Независимый экспорт доказательств WORM <br/> дайджест + долговечная ссылка")]:::target
    store --> evidence
  end

  subgraph networkBoundary["TRUST BOUNDARY C — ненадёжная и наблюдаемая сеть"]
    direction LR
    fault["Профиль исследования по ошибке Harness <br/>"]:::research
    network(("drop · delay · отключение <br/>")):::untrusted
    registry["OCI Реестр <br/> Артефакт, адресованный дайджест"]:::external
    trust["Артефакт Доверительная Служба <br/> подпись/доказательства политики"]:::external
    fault -. Инъекции объявленные неисправности .-> network
    network --> registry
    network --> trust
  end

  subgraph managed["TRUST BOUNDARY D — управляемый кластер Kubernetes"]
    direction LR
    api["Kubernetes API <br/> прикрепленная идентичность + условная мутация"]:::external
    target["Deployment /container <br/> принадлежит или закрыт"]:::external
    api --> target
  end

  operator -->|DeploymentIntent / PolicyProfile| system
  ci -->|командовать| system
  system -->|Статус / История| operator
  system <-->|mTLS · роль DB с наименьшими привилегиями| store
  evidence -->|Результаты эксперимента + доказательства| reviewer
  system -->|Охраняемые сетевые эффекты| network
  system -->|Условный или наблюдательный MutateOwned| api
  gitops -->|SecureWorkload / желательный спецификатор| system
  secop -->|Объявить компромисс; продвинуть эпоха доверия| system
  system -->|Связанный с вызовом ObservationRequest| witness
  witness -->|только для чтения — это GET| api
  witness -->|Подписано VerificationEvidence| store
  evidence -->|оффлайн-проверяемый пакет| auditor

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


<a id="диаграмма-02--компоненты-порты-и-адаптеры"></a>

### Диаграмма 02 — Компоненты, порты и адаптеры

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  subgraph driving["Адаптеры для вождения"]
    cli[CLIAdapter]
    jenkins[JenkinsAdapter]
    loop[ControllerLoop]
  end

  subgraph app["Услуги по применению"]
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
    planner{{"RecoveryPolicy <br/> &lt;&lt;Стратегия&gt;&gt;"}}
    guard["GuardPDP <br/> Чистое политическое решение"]
    fsm[EffectAttemptFSM]
    matcher[EvidenceMatcher]
    budget[BudgetPolicy]
  end

  subgraph shell["Оболочка применения / Политика исполнения"]
    observer[Observer]
    sessions[KubeSessionFactory]
    executor["CommandExecutor <br/> &lt;&lt; PEP &gt;&gt"]
    reconciler["Reconciler<br/>классифицирует принятое evidence"]
  end

  subgraph witnessProcess["Отдельный процесс Witness — только для чтения"]
    witnessSvc["WitnessService <br/> собственный ключ, DB роль pipeline_witness"]
  end

  subgraph ports["Порты определённый потребителем"]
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

  subgraph adapters["Движущиеся адаптеры"]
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
    witnessAdapter["WitnessEvidenceAdapter <br/> DB: nonce, role, истечение срока действия на стороне сервера <br/> Controller: подпись перед завершением"]
    witnessKube["WitnessObserveAdapter <br/> собственные учетные данные только для чтения"]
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
  planner -. Забивающий, откат во время выполнения .-> advisorP
  guard --> budget

  postgres -. воплощать .-> storeP
  postgres -. воплощать .-> trustStateP
  kubeRead -. воплощать .-> observeP
  kubeWrite -. воплощать .-> mutateP
  kubeBoot -. воплощать .-> bootP
  direct & tor -. осуществлять .-> transportP
  signature -. воплощать .-> verifyP
  clock -. воплощать .-> clockP
  ml -. воплощать .-> advisorP
  localEv -. воплощать .-> evidenceP
  kubeIdentity -. воплощать .-> identityP
  credentials -. воплощать .-> credentialP
  witnessAdapter -. воплощать .-> witnessP
  postgres -. воплощать .-> challengeP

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


<a id="диаграмма-03--доменная-модель-kubernetes-target"></a>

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
  AbsentTarget --> MustBeAbsent : производить
  OwnedTargetSnapshot --> MustBeOwned : производить
  MatchingVerificationEvidenceRef --> BoundTarget : позволяет прогнозировать

  note for TargetSpec "Желаемая цель, не доказательство существования или ownership."
  note for ClusterIdentity "Context name — только диагностическая метка. Identity = конечная точка + CA/SPKI + дополнительный сигнал кластера."
  note for KubeSession "Observe, MutateOwned и Bootstrap — разные типы handle; совпадение ClusterIdentity обязательно."
  note for OwnedTargetSnapshot "Owner marker недостаточен: требуется prior active ResourceBinding плюс fresh match cluster/resource/UID/owner/container."
  note for BoundTarget "Создаётся только после fresh VerificationEvidence(matches); не является вариантом pre-effect TargetResolution."
  note for MutationScope "В A′: точный контейнер Deployment; SSA не является доказательством ownership."
  note for OwnershipProof "Тип существует только для успешного proof; противоречивых boolean-флагов нет."
```


<a id="диаграмма-04--operation-effect-attempt"></a>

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
  RecoveryPolicy ..> RecoveryCandidate : оценивать
  Observation --> RecoveryCandidate : Вклад в генерацию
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
  note for GuardDecision "Перед dispatch PEP требует текущие executor lease/epoch и эпоха доверия; старое разрешение отзывается без mutation."
  note for EffectAttempt "Retry того же Effect разрешён только после доказанного NO_EFFECT. Current absence требует нового plan/effect и Guard, а не слепой повтор."
  note for ExecutionReceipt "Receipt фиксирует наблюдение, но не доказывает desired state без VerificationEvidence."
```


<a id="диаграмма-05--основной-deploy-и-независимое-свидетельство"></a>

### Диаграмма 05 — Основной deploy и независимое свидетельство

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  actor O as Оператор / CI
  participant U as DeployUseCase
  participant IA as IntentAdmission
  participant S as OperationStore
  participant AF as GuardedArtifactAcquisition
  participant KSF as KubeSessionFactory
  participant KO as ObserveSession / Порт
  participant TR as TargetResolver
  participant PB as PlanBuilder
  participant G as GuardPDP
  participant C as OperationCoordinator
  participant E as ExecutorPEP
  participant KM as MutateOwnedSession / Порт
  participant W as IndependentWitness
  participant RC as примиритель

  O->>U: Показать DeploymentIntent
  U->>IA: проверить синтаксис, область диссертации, прикрепленный дайджест
  IA-->>U: Признанный умысел
  U->>S: acceptRevision (intentID, ревизия, payloadDigest)
  alt Несвежий пересмотр или тот же пересмотр с разными дайджест
    S-->>U: Конфликт / Stale
    U-->>O: Закрытая неисправность внешний эффект
  else Принятый или идемпотентный повтор
    S-->>U: AcceptedIntent плюс дополнительное соответствие Operation
    alt Терминал Operation существует
      U-->>O: возврат зарегистрированного результата и ссылки на доказательства
    else Начать или возобновить рабочий процесс
      U->>AF: Купить ArtifactAuthorization для артефакта дайджест
      Note over U,AF: Любой исходящий результат - это собственный охраняемый эффект<br/>, зарезервированный перед контактом с сетью, см. диаграмму 18
      AF-->>U: Неизменная авторизация (идентификация, версия политики, эпоха доверия, доказательства)

      U->>KSF: Открытая сессия Observe
      KSF->>KSF: снимок kubeconfig и идентификация кластера
      KSF-->>U: ObserveSession (идентификация, sessionDigest)
      U->>KO: GET apps/v1 Deployment /ns/name
      KO-->>U: свежий снимок или NotFound
      U->>S: Загрузка до активного ResourceBinding для точного ресурса
      S-->>U: Доверенное связывание или нет
      U->>TR: Классификация (специальность, снимок, priorBinding)
      alt Иностранный, двусмысленный или неподдерживаемый
        TR-->>U: отклонение резолюции
        U->>S: Постоянная причина отказа
        U-->>O: Отрицание до мутации
      else AbsentTarget или OwnedTargetSnapshot
        TR-->>U: разрешение плюс предварительное условие сервера
        U->>KSF: Открытая сессия MutateOwned для одной и той же кластерной идентичности
        KSF-->>U: MutateOwnedSession (идентификация, sessionDigest)
        U->>PB: canonicalPlan (намерение, разрешение, artifactAuthorization, mutateSession)
        PB-->>U: Неизменяемый ActionPlan плюс planDigest
        U->>G: определить точный план, политику, бюджеты, часы и наблюдения;
        alt Гвардия отрицает или возвращает NoOp
          G-->>U: Отказ или NoOp
          U->>C: persistTerminalDecision (план, решение)
          C->>S: атомный Operation + Effect + терминал Attempt + решение
          U-->>O: Никаких мутаций и никаких бюджетных оговорок
        else Охрана позволяет
          G-->>U: Разрешить (planDigest, sessionDigest, trustEpoch, validUntil)
          U->>C: Резерв (план, решение)
          C->>S: атомный Operation + Effect (planID) + Attempt + бюджеты
          S-->>C: Попытка RESERVED
          C->>E: Исполнитель: AuthorizedCommand
          E->>E: на собственном обновлении, проверить обязательную подпись доказательства с внешним закреплённый ключ
          E->>KM: повторное подтверждение lease/epoch, эпоха доверия, истечения срока действия, часов, возможностей и кластерной идентичности
          KM-->>E: действительный или несоответствие
          alt Проверка PEP не удаётся
            E->>S: Терминальный отказ перед отправкой
            E-->>U: Отказано / Внимание требуется
          else Все чеки PEP проходят
            E->>S: сохраняются маркеры EXECUTING plus may-have-been
            E->>KM: Условный запрос на создание или SSA
            Note over E,KM: Обновление выполняет серверные UID и resourceVersion<br/>Создание и обновление являются отдельными операциями.
            alt Окончательный ответ API
              KM-->>E: успех, конфликт или отказ
              E->>S: Неизменяемый квитанция
              Note over E,S: Receipt фиксирует, что Executor наблюдал ответ API.<br/>Сам по себе он не является доказательством эффекта
              E->>C: передавать на независимую проверку
              C->>W: challenge-bound ObservationRequest, протокол на схеме 24
              W->>S: submit_evidence (подпись VerificationEvidence)
              Note over W,S: БД проверяет роль, ключ, nonce, срок и привязку,<br/>Ed25519 в приложенной SQL migration не проверяется
              alt доказательства отклонены или недостаточны
                S-->>C: отвергнутый
                C->>S: Остаться INDETERMINATE, обостриться в терминальном конфликте или сроке
                C-->>U: Необходимое внимание
              else Доказательства приняты
                S-->>C: Сохраненный VerificationEvidence
                C->>C: Проверка подписи Witness на канонические доказательства
                alt недействительная или непроверяемая подпись
                  C->>S: запись недействительной или непроверяемой проверки, инцидент безопасности
                  C-->>U: INDETERMINATE / ATTENTION_REQUIRED, без финализация
                else действительная подпись против прикрепленного пучка
                  C->>S: record_evidence_signature_check (действительный, прикрепленный пакет дайджест)
                  C->>RC: классифицировать проверенные подписью доказательства против плана, владельца и предиката;
                RC-->>C: приговор
                alt вердикт доказывает ожидаемый эффект на принадлежащий объект
                  C->>S: finalize_attempt (attempt_id, Witness proof_ref) плюс ResourceBinding
                  C-->>U: Проверенный успех
                else отсутствие, конфликт или недоступное доказательство
                  C->>S: Непреклонный точный вердикт, никогда не делайте вывод об историческом отсутствии эффекта только от GET.
                  C-->>U: перепланировать, примирить или привлечь внимание
                end
                end
              end
            else тайм-аут или отключение после отправки маркера
              KM--xE: Ответ неизвестен
              E->>S: INDETERMINATE, потребленный контактный бюджет сохранен
              E-->>U: нет переадресации, Controller планирует наблюдение или эскалацию
            end
          end
          U-->>O: статус, квитанция и ссылка на доказательства
        end
      end
    end
  end
```


<a id="диаграмма-06--ownership-при-createupdate"></a>

### Диаграмма 06 — Ownership при Create/Update

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant U as DeployUseCase
  participant R as TargetResolver
  participant G as GuardPDP
  participant E as ExecutorPEP
  participant K as Kubernetes API
  participant V as Проверяющий
  participant S as OperationStore

  Note over U,S: TARGET A′<br/>Ownership проверяется до эффекта<br/>Create и Update имеют разные протоколы
  U->>K: GET apps/v1 Deployment /ns/name
  alt target отсутствует
    K-->>U: 404 NotFound
    U->>R: Классификация AbsentTarget
    R-->>U: MustBeAbsent
    U->>G: авторизовать CreatePlan (ownerID, MustBeAbsent)
    G-->>U: Разрешить
    U->>S: Резервная попытка + решение + бюджет
    U->>E: AuthorizedCreateCommand
    E->>K: Объект CREATE со стабильным маркером владельца
    alt Создан атомарно
      K-->>E: 201 Created + UID/resourceVersion
      E->>S: Неизменяемый API квитанция
      E->>V: проверить ожидаемый ресурс, владельца и артефакт дайджест
      V->>K: Точный GET
      K-->>V: Авторитетный снимок
      V-->>E: VerificationEvidence (матчи)
      E->>S: Атомные доказательства + активная проекция ResourceBinding
    else Раса: другой актер создал одно имя
      K-->>E: 409 AlreadyExists
      E->>S: Не мутировать с помощью этой попытки
      E->>K: Точный текущий объект GET
      K-->>E: Текущий owner/UID/resourceVersion
      E->>S: нагрузочные предварительные маркеры связывания и работы
      alt Точные доказательства UID/owner/operation соответствуют доверенному магазину
        E->>S: Непрерывные доказательства требуют принятия нового решения plan/effect плюс Guard.
      else Маркер только, иностранный или двусмысленный
        E->>S: DENIED / ATTENTION_REQUIRED
        Note over E,K: Owner marker без trusted binding недостаточен<br/>CREATE conflict никогда не превращается в SSA-upsert
      end
    end
  else target существует и принадлежит системе
    K-->>U: объект + ownerID + UID + resourceVersion
    U->>S: Загрузка до активного ResourceBinding
    S-->>U: Связывание с тем же cluster/resource/UID
    U->>R: Классификация OwnedTargetSnapshot
    R-->>U: MustBeOwned(ownerID, UID, resourceVersion)
    U->>G: UpdatePlan (точный диапазон мутаций)
    G-->>U: Разрешить
    U->>S: Резервная попытка + решение + бюджет
    U->>E: AuthorizedUpdateCommand
    E->>K: Условный SSA с UID + resourceVersion в запросе, разрешенные поля, сила = ложь
    alt API принимает условную мутацию
      K-->>E: Реакция на успех
      E->>S: Неизменяемый API квитанция
      E->>V: Проверить желаемый эффект
      V->>K: Точный GET
      K-->>V: Авторитетный снимок
      V-->>E: VerificationEvidence(matches/conflict)
      alt Доказательные матчи
        E->>S: Атомные доказательства + обновленный ResourceBinding
      else несоответствие
        E->>S: ATTENTION_REQUIRED, без обновления
      end
    else Предпосылка сервера, полевой конфликт, недостающий объект или неправильный UID
      K-->>E: 404 / 409 / 422
      E->>S: квитанция сохраняется, мутация не утверждается только тогда, когда семантика API доказывает это.
    else тайм-аут или отключение
      K--xE: Ответ неизвестен
      E->>S: INDETERMINATE, согласование перед любым следующим эффектом
    end
  else целевой иностранный / двусмысленный / кластерный
    K-->>U: снимок не поддерживается ownership/scope
    U->>S: Постоянная причина отказа
    Note over U,K: 0 мутирует запросы
  end
```


<a id="диаграмма-07--неизвестный-исход-и-reconciliation"></a>

### Диаграмма 07 — Неизвестный исход и reconciliation

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant ST as Controller Startup / Tick
  participant P as PostgreSQL Private конечная точка
  participant S as OperationStore / TrustState
  participant KS as KubeSessionFactory
  participant R as примиритель
  participant W as IndependentWitness
  participant M as EvidenceMatcher
  actor O as оператор

  ST->>P: mTLS соединить, проверить-полный, сертификат-карта роль
  P-->>ST: аутентифицированная сессия
  ST->>S: проверить store UUID, schema/canonicalization version и trust state
  alt неинициализированный магазин, несоответствие UUID или аварийная блокировка
    S-->>ST: неисправный закрыт
    ST-->>O: Запуск заблокирован, требуется явный init/runbook
  else действительный магазин
    S-->>ST: метаданные действителен
    ST->>S: Замкните ряд забора и приобретите аренда с новой эпохой исполнителя
    S-->>ST: Текущая эпоха, конец аренда и эпоха текущее доверие
    ST->>S: LoadOpenAttempts()
    S-->>ST: PROPOSED / RESERVED / EXECUTING / VERIFYING / INDETERMINATE / RECONCILING
    loop Каждая открытая попытка
      alt PROPOSED без решения суда
        ST->>S: CANCELLED, требуется новый цикл наблюдения и охраны
      else RESERVED и диспетчерский маркер отсутствуют
        ST->>S: CANCELLED / NOT_SENT
      else Возможно, произошла депеша
        ST->>S: Переход на INDETERMINATE
        alt Авторитетное доказательство протокола исключает эффект
          ST->>S: Неизменяемое доказательство протокола для этого Attempt
          ST->>S: finalize_attempt (attempt_id, протокол proof_ref) выводится из FAILED_NO_EFFECT
          Note over ST,S: Только этот исход разрешает новый Attempt того же Effect
        else наблюдение необходимое
        ST->>KS: повторно открыть ObserveSession из сохраненного связывания
        KS->>KS: Вычислить и сравнить кластер отпечаток
        alt несоответствие кластерной идентичности или часы ненадежные
          KS-->>ST: несоответствие/неопределенность
          ST->>S: ATTENTION_REQUIRED
          ST-->>O: Мутация и повторная мутация запрещены
        else Идентификационные матчи
          KS-->>W: Идентификатор группы, подтвержденный для сессии свидетеля
          ST->>S: Выпуск ObservationRequest с истечением срока действия nonce и server-side
          S-->>ST: вызов (ненонс, expires_at по часам DB)
          ST->>W: ObservationRequest (покушение, точная цель, nonce, предикатная версия)
          W->>W: только для чтения GET под собственными учетными данными
          W-->>S: подписанный VerificationEvidence (nonce, снимок, идентификатор ключа свидетеля)
          alt DB роль, nonce, истечение срока действия или проверка эпохи
            S-->>ST: Доказательства отклонены
            ST->>S: INDETERMINATE, если бюджет или срок исчерпаны
            ST-->>O: Переигранные, устаревшие или ошибочные доказательства никогда не завершают попытку
          else Доказательства приняты
          S-->>ST: Прием VerificationEvidence
          ST->>ST: Проверить подпись Witness перед финализация
          ST->>S: record_evidence_signature_check (действительный, прикрепленный пакет)
          ST->>R: проверенные подписью доказательства
          R->>M: Сравните принятые доказательства с предыдущим связыванием, владельцем, UID, операционным маркером, планом и артефактом дайджест
          alt Ожидаемый эффект доказан
            M-->>R: APPLIED
            R->>S: сверка квитанция + finalize_attempt (attempt_id, Witness proof_ref)
          else Текущее точное чтение NotFound
            M-->>R: CURRENTLY_ABSENT, исторический результат неизвестен
            R->>S: RECONCILED_ABSENT
            Note over R,S: Допустим только новый plan/effect после Guard<br/>Это не retry прежнего Effect
          else Иностранный владелец / новый UID / противоречивые доказательства
            M-->>R: CONFLICT
            R->>S: ATTENTION_REQUIRED
          else наблюдение застойное или недостаточное
            M-->>R: STILL_UNKNOWN
            R->>S: INDETERMINATE, разрешить observation/wait, Reconciler классифицирует доказательства
          end
          end
          Note over R,S: Reconciler классифицирует принятое evidence,<br/>но не производит его сам
        end
        end
      end
    end
    ST-->>O: готовность только после открытых попыток классифицируется
  end
```


<a id="диаграмма-08--ограниченное-действие-advisor-в-mape-k"></a>

### Диаграмма 08 — Ограниченное действие Advisor в MAPE-K

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
sequenceDiagram
  autonumber
  participant L as ControllerLoop
  participant S as OperationStore
  participant O as наблюдатель
  participant C as CandidateGenerator
  participant G as GuardPDP
  participant P as RulesPolicy
  participant A as LearnedAdvisor
  participant W as Witness
  participant R as примиритель

  L->>S: эпизод нагрузки, бюджеты, разрешенный транспорт
  L->>O: запросить текущее наблюдение
  O-->>L: Статус / свежесть
  L->>C: генерировать варианты ObserveAfter (дельта, allowedProfile)
  C-->>L: набор типовых кандидатов, перевозка, фиксированная разрешением
  L->>G: Кандидаты в маски перед вызовом Advisor
  G-->>L: допустимый набор
  alt пустые или детерминированные условия эскалации
    L->>S: ESCALATE или ABORT по политике Controller
  else Допустимые кандидаты
    alt один приемлемый кандидат
      L->>L: Выбор без модельного звонка
    else Несколько кандидатов
      L->>A: Санитарное состояние, маскировка
      alt действительный кандидат
        A-->>L: ObserveAfter id, баллы, полное распределение
      else ABSTAIN / Недоступный / Недействительный ответ
        A-->>L: ABSTAIN или отклоненный ответ
        L->>P: выберите детерминированного кандидата на откат
        P-->>L: Допустимые ObserveAfter id
      end
    end
    L->>S: рекордный набор, маска, баллы, выбор и обратная причина
    L->>G: Разрешить точно выбранный план наблюдения
    alt Отказ или изменение государства
      G-->>L: Отрицание / RequireReobserve
      L->>S: Нет внешний эффект
    else разрешенный
      G-->>L: AuthorizedCommand
      L->>S: Резервный контактный бюджет и запрос на наблюдение
      L->>W: Связанный с вызовом ObservationRequest
      W->>W: Одно точное наблюдение только для чтения
      W-->>S: подписанное независимое наблюдение
      L->>R: классифицировать принятые, проверенные подписью доказательства
      R-->>L: Состояние / следующий детерминированный цикл
    end
  end
```


<a id="диаграмма-09--автомат-состояний-effectattempt"></a>

### Диаграмма 09 — Автомат состояний EffectAttempt

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"}}}%%
stateDiagram-v2
  direction LR
  [*] --> Proposed

  Proposed --> Denied: GuardDeny / постоянные причины, отсутствие эффекта
  Proposed --> NoOp: GuardNoOp/Постоянное решение
  Proposed --> Reserved: GuardAllow [все инварианты] / Попытка создания атомного резерва + бюджеты

  Reserved --> Cancelled: CancelBeforeDispatch [dispatch=not_committed]
  Reserved --> Executing: Dispatch [действительный выбор & & эпоха текущие & & часы доверенные & & кластерные матчи] / сохраняются мая-были отправлены маркер перед I/O

  Executing --> Verifying: DefinitiveResponse
  Executing --> FailedNoEffect: DefinitiveRejection (протокол не дает эффекта)
  Executing --> Indeterminate: тайм-аут | Отключение | CrashAfterDispatch

  Verifying --> Succeeded: EvidenceMatches [наблюдаемый эффект]
  Verifying --> FailedNoEffect: ProtocolNoEffectProof
  Verifying --> ReconciledAbsent: CurrentAbsenceObserved [Исторический исход неизвестен]
  Verifying --> Indeterminate: EvidenceStale | EvidenceUnavailable

  Indeterminate --> Reconciling: FreshReadPossible
  Indeterminate --> Indeterminate: Наблюдать или ждать (не отсылать)
  Reconciling --> Succeeded: EffectProven
  Reconciling --> FailedNoEffect: AuthoritativeNoEffectProof
  Reconciling --> ReconciledAbsent: CurrentAbsenceObserved [Исторический исход неизвестен]
  Reconciling --> Indeterminate: StillUnknown (до истечения срока)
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


<a id="диаграмма-10--последовательность-действий-deploy"></a>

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


<a id="диаграмма-11--физическое-развёртывание-и-отдельные-credentials"></a>

### Диаграмма 11 — Физическое развёртывание и отдельные credentials

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  subgraph workstation["Узел: рабочая станция оператора"]
    cli["Исполнитель: CLI"]
  end

  subgraph ci["Узел: сервер CI"]
    jenkins["Артефакт: работа Jenkins / сгенерированный трубопровод"]
  end

  subgraph management["Зона безопасности: время выполнения Controller"]
    subgraph pod["Процесс: контроллер трубопровода — DB роль pipeline_controller"]
      controller["ControllerLoop + UseCases"]
      core["GuardPDP + Planner + FSM"]
      reconciler["Reconciler — классифицирует принятое evidence"]
      controller --> core
      controller --> reconciler
    end

    subgraph execpod["процесс: трубопровод-исполнитель — DB роль pipeline_executor"]
      executor["ExecutorPEP + адаптеры <br/> MutateOwned учетные данные <br/> проверяют подпись Witness перед мутацией на основе связывания"]
    end

    subgraph bootbox["Оригинальное название: Bootstrap - Exactly Only"]
      bootstrap["Отдельный RBAC/возможность"]
    end

    tor["Среда выполнения Tor шлюз <br/> требует минимального второго транспортного профиля"]:::thesis
  end

  subgraph witnesszone["Отдельный Witness Runtime / учетные данные"]
    subgraph witnesspod["Процесс: свидетель трубопровода — DB роль pipeline_witness"]
      witness["WitnessService<br/>own закрытый ключ<br/>только для чтения cluster credential<br/>право только на submit_evidence"]
    end
  end

  subgraph advisorzone["Ненадежная среда выполнения Advisor — нет учетных данных"]
    subgraph mlbox["Процесс: Изученный Advisor - выход тезиса"]
      ml["No ServiceAccount <br/> no kubeconfig <br/> no DB роль <br/> дезинфицированные функции и замаскированный кандидат"]:::thesis
    end
  end

  subgraph dbzone["охранная зона: операционный магазин PostgreSQL — изолированный"]
    db[("PostgreSQL<br/>v1: сообщённый прогон 18.6<br/>store_uuid · lease/epoch · trust_epoch")]
    volume[("Объем зашифрованных данных")]
    wal[("Зашифрованный архив WAL + PITR резервная копия")]
    db --- volume
    db --> wal
  end

  worm[("Независимый источник / WORM evidence sink")]

  subgraph target["Узел: управляемый кластер Kubernetes — идентичность прикреплена"]
    api["Сервер Kubernetes API"]
    ns["пространство имён: цель"]
    deploy["Артефакт: точное владение Deployment /container"]
    api --> ns --> deploy
  end

  witnessBundle["Подписанный трастовый пакет Witness <br/> прикреплен за пределами PostgreSQL"]
  registry["Узел: реестр OCI <br/> artifact@ дайджест"]
  trust["Узел: доверительное обслуживание Artifact"]

  cli -->|намерение/статус| controller
  jenkins -->|То же самое приложение API| controller
  controller <-->|частная конечная точка · mTLS верифицирует полные <br/> отдельные роли| db
  db -->|экспорт хеш-цепей аудита| worm
  core -. дезинфицированный запрос .-> ml
  core -->|AuthorizedCommand| executor
  controller -->|Связанный с вызовом ObservationRequest| witness
  witness -->|Удостоверения только для чтения| api
  witness -->|Подписанные доказательства через submit_evidence| db
  executor -->|Следите за полномочиями| api
  executor -->|Удостоверения MutateOwned| api
  executor -->|квитанция и только диспетчерский маркер| db
  bootstrap -->|Удостоверения Bootstrap| api
  executor -->|Прямой или явно выбранный Tor| registry
  controller -->|Разрешение / проверка подписи| trust
  witnessBundle -->|Проверка и запись| controller
  witnessBundle -->|независимая проверка сайта| executor
  witnessBundle -. дайджест прикреплен .-> db
  executor -. явно выбранный SOCKS .-> tor -.-> registry

  note["Deployment constraints:<br/>DB has no public IP/Ingress · default deny · separate admin/backup paths<br/>controller replicas=1 in thesis profile · DB lease/epoch under row lock<br/><b>THESIS profile:</b> процессы могут работать на одном узле;<br/>в этом случае разделение ролей защищает от ошибки SQL и утечки одной учётной записи,<br/>но <b>не образует независимых доменов доверия</b><br/><b>Guarantee:</b> one active coordinator to available store under stated assumptions;<br/><b>not:</b> Kubernetes API fencing or exactly-once внешний эффект"]:::note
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


<a id="диаграмма-12--ядро-данных"></a>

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

  OWNER_INSTANCES ||--o| STORE_METADATA : "идентифицирует"
  OWNER_INSTANCES ||--o{ CONTROLLER_RUNS : "начинать"
  EXECUTOR_EPOCHS ||--o{ CONTROLLER_RUNS : "заборы"
  EXECUTOR_EPOCHS ||--o| EXECUTOR_FENCE : "текущий"
  CONTROLLER_RUNS ||--o{ KUBE_SESSIONS : "захват"
  CLUSTER_IDENTITIES ||--o{ KUBE_SESSIONS : "проверять"
  TRUST_EPOCHS ||--o| TRUST_STATE : "текущий"
  TRUST_EPOCHS ||--o{ ARTIFACT_AUTHORIZATIONS : "authorizes_at"
  OWNER_INSTANCES ||--o{ ACCEPTED_INTENTS : "принимать"
  CLUSTER_IDENTITIES ||--o{ ACCEPTED_INTENTS : "цели"
  ARTIFACT_AUTHORIZATIONS ||--o{ ACCEPTED_INTENTS : "authorizes_artifact"
  CLUSTER_IDENTITIES ||--o{ RESOURCE_IDENTITIES : "содержит"
  ACCEPTED_INTENTS ||--o{ DEPLOYMENT_PLANS : "exact_revision"
  KUBE_SESSIONS ||--o{ DEPLOYMENT_PLANS : "binds_session"
  DEPLOYMENT_PLANS ||--o{ PLAN_RESOURCES : "кадастры"
  RESOURCE_IDENTITIES ||--o{ PLAN_RESOURCES : "адрес"
  OWNER_INSTANCES ||--o{ PLAN_RESOURCES : "requested_owner"
```


<a id="диаграмма-13--данные-эксперимента"></a>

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

  RECOVERY_EPISODES ||--o| EXPERIMENT_MANIFESTS : "fixes_experiment"
  EVIDENCE_OBJECTS ||--o{ EXPERIMENT_MANIFESTS : "manifest_payload"
  RECOVERY_EPISODES ||--o{ OBSERVATIONS : "знание"
  RECOVERY_EPISODES ||--o{ PLANNER_DECISIONS : "decision_points"
  OBSERVATIONS ||--o{ PLANNER_DECISIONS : "exact_input"
  PLANNER_DECISIONS ||--o{ PLANNER_CANDIDATES : "full_distribution"
  EVIDENCE_OBJECTS o|--o{ PLANNER_CANDIDATES : "mask_evidence"
  PLANNER_DECISIONS ||--o| PLANNER_CHOICES : "finalizes_once"
  PLANNER_CANDIDATES ||--o| PLANNER_CHOICES : "chosen_candidate"
  GUARD_DECISIONS ||--o| GUARD_PLANNER_BINDINGS : "final_check"
  PLANNER_CHOICES ||--o| GUARD_PLANNER_BINDINGS : "binds_exact_choice"
  PLANNER_CHOICES ||--o| PLANNER_OUTCOMES : "observed_result"
  OPERATIONS ||--o| PLANNER_OUTCOMES : "исполнение"
  EVIDENCE_OBJECTS ||--o{ PLANNER_OUTCOMES : "outcome_evidence"
```


<a id="диаграмма-14--write-ahead-граница"></a>

### Диаграмма 14 — Write-ahead граница

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant C as OperationCoordinator
  participant W as Сделка PostgreSQL
  participant F as Исполнитель Fence
  participant O as operations/effects
  participant A as effect_attempts
  participant G as guard_decisions
  participant B as бюджеты
  participant E as ExecutorPEP
  participant R as Часы / Сессия / Порты предварительного обслуживания
  participant X as Внешний API

  C->>W: Начните транзакцию и заблокируйте строки aggregate/fence FOR UPDATE
  W->>F: Утвердить действующего исполнителя lease/epoch и эпоха доверия
  F-->>W: Текущий / конфликт
  W->>O: Поиск по (idempotency_version, idempotency_key)
  alt Действующий режим + тот же request_digest
    O-->>W: Возврат существующей операции, отсутствие нового эффекта
    W-->>C: Идемпотентный результат COMMIT
  else существующий ключ + разные request_digest
    O-->>W: IdempotencyConflict
    W-->>C: ROLLBACK, провал закрыт
  else Новый логический запрос
    W->>O: вставить операцию + канонический эффект, связанный с точным планом
    W->>A: не предпринимать нерешенных попыток, вставить попытку PROPOSED;
    W->>G: вставить неизменяемый GuardDecision, связанный с точным дайджест
    W->>B: Резервировать все размеры бюджета условно
    alt Любой бюджет или эпохальный чек проваливается.
      B-->>W: constraint/conflict
      W-->>C: ROLLBACK, без внешний эффект
    else Все чеки проходят
      W->>A: Переход PROPOSED в RESERVED
      W->>O: Операция перехода PROPOSED/ACTIVE
      W-->>C: COMMIT
      C->>E: Подготовить AuthorizedCommand
      E->>R: проверка времени, истечения срока действия решения, возможностей, идентификации кластера<br/>и точного предварительного условия сервера;
      alt Все PEP-входные данные изменены
        R-->>E: Несоответствие / просроченный / неопределенный
        E->>W: Терминальный отказ перед отправкой
      else Все чеки PEP проходят
        R-->>E: действительный
        E->>W: Начните транзакцию и заблокируйте строки attempt/fence FOR UPDATE
        W->>F: Перепроверить эпоху lease/epoch + текущее доверие
        W->>A: RESERVED → EXECUTING,<br/>dispatch_status=may_have_been_sent
        W-->>E: COMMIT консервативный диспетчерский маркер
        E->>X: Внешний запрос только после того, как оба
        alt Сбой перед внешним запросом
          Note over E,X: В магазине заявили, что, возможно, был отправлен результат<br/>консервативно INDETERMINATE
        else Полученный ответ
          X-->>E: ответ
          E->>W: сохраняются переходы квитанция + VERIFYING/terminal
        else timeout/disconnect
          E->>W: Сохраняются INDETERMINATE, бюджет остается consumed/reserved
        end
      end
    end
  end
```


<a id="диаграмма-15--трассируемость-h1h2"></a>

### Диаграмма 15 — Трассируемость H1/H2

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart LR
  h1["H1: Охраняемая политика сохраняет инварианты безопасности <br/> при селективных отказах"]:::hyp
  h2["H2: политика наблюдения улучшает успех в H <br/> (первичный), time/cost/contacts является вторичным."]:::hyp

  subgraph mechanisms["Архитектурные механизмы"]
    owner["Предыдущая доверенная привязка + свежий предварительно прочитанный <br/> условный create/update-раздел"]
    cluster["Идентичность кластера <br/> подтверждена до мутации"]
    guard["Охрана PDP + тип <br/> AuthorizedCommand"]
    fsm["EffectAttempt FSM <br/> текущее отсутствие ≠ историческое отсутствие эффекта"]
    store["Написание журнала <br/> store_uuid + эпоха"]
    budget["Постоянные бюджеты attempt/cost/contact"]
    planner["Фиксированные/случайные/настроенные правила/ученый советник <br/> того же Гвардейского и замаскированного кандидата"]
    witness["независимый свидетель<br/>ExecutorCannotAttestOwnEffect"]
    challenge["Доказательства, связанные с вызовом, <br/> nonce + истечение срока действия сервера"]
  end

  subgraph evidence["Evidence и тесты"]
    tOwn["Ownership/race тестирует загрузку <br/> без изменений"]
    tID["Испытания на замену кластеров"]
    tCrash["Краш-окно + тесты сверки"]
    tBudget["Параллельные испытания на резервирование бюджета"]
    model["TLA+ NoBlindRedispatch<br/>при произвольном поведении Advisor"]
    mutant["Mutant-модель с ослабленным инвариантом:<br/>TLC обязан найти контрпример"]
    tWitness["SQL метаданные тесты 11/11 + 22/22 на 12.09 снимок; <br/> Go Ed25519 векторы + кованая проверка тест PEP в ожидании"]
    tPEP["I31: проверка на месте использования · отзыв карантин · мутация блоков вращения <br/> · проверка аттестации в автономном режиме (Go находится на рассмотрении)"]
    experiment["Парные сценарии, предварительно зарегистрированный горизонт H, эпизод <br/> = независимая единица, семена + абляции"]
    metrics["PRIMARY: успешный в H <br/> SECONDARY: простои · стоимость · контакты · задержка"]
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

  inv["Инварианты: Абонент I01-I22 · I23 не может объявить конечный результат <br/> I24 эксклюзивность назначения области применения · Исполнитель I28 не может санкционировать или заверять свой собственный эффект свежести <br/> I29 через окно вызова, а не по часам <br/> I30 безопасности, независимо от поведения Advisor <br/> I31 подписанные доказательства на сайте использования <br/> NoBlindRedispatch · EvidenceRequiredForSuccess"]:::inv
  h1 --> inv
  inv --> owner & guard & fsm & witness & challenge & planner
  h1 --> claim1["Claim из заявленных предположений + инвариантный аргумент и проверка модели <br/> 0 наблюдаемых нарушений являются эмпирической поддержкой, а не доказательством; уточнение <br/> между TLA +, DDL и Go утверждается прослеживаемостью, не доказано"]:::result
  h2 --> claim2["Claim от измеренного размера эффекта + CI; отрицательный результат <br/> остается в силе"]:::result
  metrics --> claim2
  tOwn & tID & tCrash & tBudget & model & mutant & tWitness --> claim1

  classDef hyp fill:#e8ddff,stroke:#6844a3,color:#24143b,stroke-width:2px;
  classDef result fill:#dff3e7,stroke:#29734a,color:#163b28,stroke-width:2px;
  classDef inv fill:#fff8dc,stroke:#9a7a1f,color:#382e0d,stroke-width:2px;
```


<a id="диаграмма-16--execution-и-audit-er"></a>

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

  ACCEPTED_INTENTS ||--o{ OPERATIONS : "exact_revision"
  KUBE_SESSIONS ||--o{ OPERATIONS : "область применения"
  RECOVERY_EPISODES ||--o{ OPERATIONS : "группы"
  EXECUTOR_EPOCHS ||--o{ OPERATIONS : "создавать"
  OPERATIONS ||--o{ OPERATION_TRANSITIONS : "история"
  EXECUTOR_EPOCHS ||--o{ OPERATION_TRANSITIONS : "рекорды"
  EVIDENCE_OBJECTS o|--o{ OPERATION_TRANSITIONS : "поддержка"
  OPERATIONS ||--o{ EFFECTS : "consists_of"
  DEPLOYMENT_PLANS ||--o{ EFFECTS : "exact_plan"
  RESOURCE_IDENTITIES ||--o{ EFFECTS : "цель"
  EFFECTS ||--o{ EFFECT_ATTEMPTS : "retries_as_attempts"
  EXECUTOR_EPOCHS ||--o{ EFFECT_ATTEMPTS : "диспетчеры"
  EFFECT_ATTEMPTS ||--o{ ATTEMPT_TRANSITIONS : "история"
  EXECUTOR_EPOCHS ||--o{ ATTEMPT_TRANSITIONS : "рекорды"
  EFFECT_ATTEMPTS ||--o| GUARD_DECISIONS : "requires_before_reserve"
  OBSERVATIONS ||--o{ GUARD_DECISIONS : "exact_input"
  GUARD_POLICY_ARTIFACTS ||--o{ GUARD_DECISIONS : "evaluates_with"
  TRUST_EPOCHS ||--o{ ARTIFACT_AUTHORIZATIONS : "область применения"
  TRUST_EPOCHS ||--o{ GUARD_DECISIONS : "rechecked_before_dispatch"
  ARTIFACT_AUTHORIZATIONS o|--o{ GUARD_DECISIONS : "authorizes_artifact"
  EXECUTOR_EPOCHS ||--o{ GUARD_DECISIONS : "заборы"
  EFFECT_ATTEMPTS ||--o{ EFFECT_RECEIPTS : "наблюдения"
  EVIDENCE_OBJECTS o|--o{ EFFECT_RECEIPTS : "грузоподъемность"
```


<a id="диаграмма-17--recovery-и-evidence-er"></a>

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

  ACCEPTED_INTENTS ||--o{ RECOVERY_EPISODES : "exact_revision"
  KUBE_SESSIONS ||--o{ RECOVERY_EPISODES : "область применения"
  RECOVERY_EPISODES o|--o{ OPERATIONS : "группы"
  RECOVERY_EPISODES o|--o{ OBSERVATIONS : "знание"
  KUBE_SESSIONS ||--o{ OBSERVATIONS : "захват"
  RESOURCE_IDENTITIES o|--o{ OBSERVATIONS : "описание"
  EVIDENCE_OBJECTS o|--o{ OBSERVATIONS : "грузоподъемность"
  RECOVERY_EPISODES ||--o{ BUDGET_ACCOUNTS : "пределы"
  BUDGET_ACCOUNTS ||--o{ BUDGET_RESERVATIONS : "бухгалтерия"
  EFFECT_ATTEMPTS ||--o{ BUDGET_RESERVATIONS : "потреблять"
  RECOVERY_EPISODES ||--o{ COOLDOWNS : "упорствовать"
  EFFECT_ATTEMPTS ||--o{ COOLDOWNS : "набор"
  EFFECT_ATTEMPTS ||--o{ EFFECT_RECEIPTS : "доходность"
  EVIDENCE_OBJECTS o|--o{ EFFECT_RECEIPTS : "грузоподъемность"
  OPERATIONS ||--o{ VERIFICATION_EVIDENCE : "доказывать"
  EFFECT_RECEIPTS o|--o{ VERIFICATION_EVIDENCE : "источник"
  RESOURCE_IDENTITIES o|--o{ VERIFICATION_EVIDENCE : "проверять"
  EVIDENCE_OBJECTS ||--o{ VERIFICATION_EVIDENCE : "durable_proof"
  ARTIFACT_AUTHORIZATIONS ||--o{ VERIFICATION_EVIDENCE : "санкционировать"
  EFFECT_ATTEMPTS ||--o{ OBSERVATION_REQUESTS : "проблемы"
  RESOURCE_IDENTITIES ||--o{ OBSERVATION_REQUESTS : "цели"
  OBSERVATION_REQUESTS ||--|| VERIFICATION_EVIDENCE : "answered_once"
  WITNESS_KEYS ||--o{ VERIFICATION_EVIDENCE : "знаки"
  VERIFICATION_EVIDENCE ||--o| EVIDENCE_SIGNATURE_CHECKS : "checked_once"
  WITNESS_KEYS ||--o{ EVIDENCE_SIGNATURE_CHECKS : "checked_key"
  RESOURCE_IDENTITIES ||--o{ RESOURCE_BINDINGS : "current_projection"
  OWNER_INSTANCES ||--o{ RESOURCE_BINDINGS : "владелец"
  ARTIFACT_AUTHORIZATIONS ||--o{ RESOURCE_BINDINGS : "authorizes_artifact"
  OPERATIONS ||--o{ RESOURCE_BINDINGS : "устанавливать"
  VERIFICATION_EVIDENCE ||--o{ RESOURCE_BINDINGS : "last_proof"
```


<a id="диаграмма-18--guarded-artifact-acquisition"></a>

### Диаграмма 18 — Guarded artifact acquisition

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant D as DeployUseCase
  participant A as ArtifactAcquisitionUseCase
  participant O as наблюдатель
  participant P as PlanBuilder
  participant G as GuardPDP
  participant C as OperationCoordinator
  participant S as OperationStore
  participant E as ExecutorPEP
  participant T as TransportPort
  participant R as OCI Реестр / Доверительное обслуживание
  participant V as ArtifactVerifier

  D->>A: Получить доказательства для repository@ дайджест
  A->>O: наблюдать маршрут, часы, бюджеты и кэшированные доказательства
  O-->>A: Свежее наблюдение
  A->>P: Сборка ArtifactFetchPlan для одного endpoint/route
  P-->>A: Канонический план, actionDigest и контактный бюджет
  A->>G: Определите точный план
  alt Отказ или NoOp
    G-->>A: окончательное решение
    A->>C: recordTerminalDecision
    C->>S: атомный Operation + Effect + терминал Attempt + решение
    A-->>D: Отрицание или только кэш-доказательства
  else Разрешить
    G-->>A: Разрешить с session/route/expiry дайджест
    A->>C: Резервный точный эффект
    C->>S: атомный Operation + artifact_fetch Effect + Attempt + бюджеты + решение
    S-->>C: RESERVED
    C->>E: AuthorizedCommand
    E->>E: Перепроверить lease/epoch, эпоха доверия, срок годности, часы и разрешенный маршрут
    alt перепроверка провалилась
      E->>S: Терминальный отказ перед контактом
      E-->>A: Нет сетевого эффекта
    else действительный
      E->>S: сохраняют маркер «может быть отправлено» и потребляют контактный бюджет
      E->>T: Один GET для прикрепленного дайджест
      T->>R: Одна сетевая попытка
      alt Ответ с помощью bytes/proof
        R-->>T: ответ
        T-->>E: ответный конверт
        E->>S: Неизменяемый квитанция
        E->>V: проверить дайджест, личность подписавшего, эмитента, версию политики и доказательство прозрачности
        V-->>E: ArtifactAuthorization (allow/deny, trustEpoch, validUntil, доказательства)
        E->>S: Терминальный переход плюс неизменяемый authorization/evidence
        E-->>A: текущий ArtifactAuthorization или отказ
      else тайм-аут или отключение
        R--xT: Ответ неизвестен
        T--xE: неизвестный
        E->>S: INDETERMINATE, контактный бюджет остается потребленным
        E-->>A: Смотреть, ждать или Reconcile
      end
    end
    A-->>D: Неизменяемый статус ArtifactAuthorization или неуспешный статус
  end

  Note over E,T: Транспорт выполняет только одну попытку<br/>Изменение маршрута, поиск доверия или повторная проверка - это новый Охраняемый Effect
```


<a id="диаграмма-19--gof-state"></a>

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
  EffectAttemptContext --> Event : получающие
  AttemptState --> TransitionResult : возвращение
  EffectAttemptContext --> TransitionTable : Проверяется и сохраняется атомарно.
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


<a id="диаграмма-20--компактная-архитектура"></a>

### Диаграмма 20 — Компактная архитектура

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"15px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart TB
  input["CLI / Jenkins / Argo CD / Flux / ControllerLoop <br/> приводные адаптеры"]

  subgraph application["Прикладной уровень — оркестровка"]
    usecases["Развертывание · Восстановление · Охраняемое приобретение артефактов"]
    coordinator["OperationCoordinator <br/> транзакции в режиме «письменный»"]
  end

  subgraph domain["Чистое доменное ядро"]
    target["TargetResolver <br/> Отсутствует · OwnedSnapshot · Отрицание"]
    plan["ActionPlan + RecoveryPolicy <br/> &lt;&lt;Стратегия&gt;&gt"]
    guard["GuardPDP <br/> точное решение, без гражданства"]
    fsm["EffectAttemptContext <br/> &lt;&lt;State&gt;&gt"]
  end

  subgraph enforcement["Политика обеспечения соблюдения"]
    command["AuthorizedCommand <br/> &lt;&lt;Command&gt;&gt"]
    pep["ExecutorPEP<br/>lease/epoch · эпоха доверия · expiry · identity<br/>не производит evidence"]
  end

  subgraph attestation["Независимые аттестации"]
    witness["WitnessService <br/> собственный ключ · только для чтения учетные данные"]
    reconciler["Reconciler<br/>классифицирует принятое evidence"]
    witness --> reconciler
  end

  subgraph ports["Порты определённый потребителем"]
    store[[OperationStore]]
    trustState[[TrustState]]
    observe[[Observe capability]]
    mutate[[MutateOwned capability]]
    transport[[Single-attempt Transport]]
    evidence[[ArtifactVerifier]]
    witnessP[[WitnessEvidence]]
  end

  subgraph adapters["Движущиеся адаптеры"]
    postgres[("Изолированный PostgreSQL <br/> приватный конечная точка · mTLS · масштабируемые роли")]
    kube["Адаптеры Kubernetes API <br/> отдельные ручки RBAC"]
    networkAdapter["Выбранный пользователем адаптер direct/Tor <br/> не имеет скрытого резервного копирования"]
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
  kube -. только для чтения .-> witness
  postgres -. воплощать .-> store & trustState
  kube -. воплощать .-> observe & mutate
  networkAdapter -. воплощать .-> transport

  deny["No direct Planner→Executor <br/> No Observe→Bootstrap <br/> No hidden retry/fallback <br/> No Executor produced evidence"]:::deny
  domain -. Запрещенные ярлыки .-> deny

  classDef deny fill:#ffe0e0,stroke:#9b2c2c,color:#471414,stroke-dasharray: 5 4;
  style application fill:#e7efff,stroke:#3e63a8
  style domain fill:#e6f7ef,stroke:#207a55,stroke-width:2px
  style enforcement fill:#f0e8ff,stroke:#6844a3
  style ports fill:#fff8dc,stroke:#9a7a1f
  style adapters fill:#f3f3f3,stroke:#777
  style attestation fill:#f0e8ff,stroke:#6844a3,stroke-width:2px
```


<a id="диаграмма-21--модель-угроз-и-отказов"></a>

### Диаграмма 21 — Модель угроз и отказов

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart LR
  subgraph assumptions["Доверенные предположения"]
    host["Controller и ожидаемый <br/> store_uuid являются надежными."]
    database["Изолированный хост PostgreSQL, mTLS-идентификация <br/> и роль наименее привилегий ведут себя как указано"]
    crypto["Первоначальным корням доверия и проверке реализации <br/> доверяют."]
    api["Kubernetes аутентификация, RBAC <br/> и API-server предварительные условия работают как указано"]
  end

  system["Конструкция трубопровода A′ <br/> границы безопасности"]:::system

  subgraph faults["Сфера применения — должны безопасно проваливаться"]
    net["Отключение сети · задержка · отключение <br/> и потеря ответа"]
    crash["Крах процесса в каждом окне записи / отправки <br/>"]
    target["Одновременное изменение, удаление или воссоздание имени <br/> с новым UID"]
    config["Контекст Kubeconfig перенаправил <br/> на другой endpoint/CA"]
    stale["Наблюдение Stale/unknown <br/> или неопределенные часы"]
    artifact["Неправильный дайджест, недействительная подпись <br/> или дефектный артефакт"]
    key["Обнаружено лицо, подписавшее компрометация ключа <br/> или отзыв"]
    advisor["Advisor предлагает произвольное,<br/>ошибочное или враждебное действие"]
    evstale["Evidence устарело, воспроизведено повторно<br/>или привязано к другой попытке/цели"]
    nonceburn["Поддельная подача может израсходовать nonce<br/>и бюджет повторного наблюдения"]
    wcred["Утечка DB credential Witness<br/>ложное evidence без valid-check не допускает binding"]
    cdb["Подложная строка valid через DB credential Controller<br/>PEP обязан отказать до мутации, ложный статус остаётся риском"]
  end

  subgraph adversary["Соперничающая модель актера"]
    writer["Может change/delete/recreate загружать <br/> и может копировать видимый маркер владельца"]
    protection["Маркер сам по себе никогда не доказывает право собственности <br/> доверенное связывание + UID/RV + свежие доказательства"]
    writer --> protection
  end

  subgraph shielded["Недоверенные компоненты внутри границы"]
    adv2["Learned Advisor<br/>произвольное поведение допускается моделью угроз"]
    shield["Кандидаты маскируются до вызова, решение перепроверяется Guard,<br/>терминальный переход требует принятого evidence"]
    exec2["Executor<br/>не может засвидетельствовать собственный эффект"]
    adv2 --> shield
    exec2 --> shield
  end

  subgraph out["явно вне сферы действия"]
    compromise["Компрометированный хост контроллера, DB host/superuser <br/> или активные учетные данные Kubernetes"]
    controlplane["Компромиссный самолет управления Kubernetes <br/> или нарушенные гарантии RBAC/admission"]
    breakcrypto["Криптографический примитивный взлом <br/> или компромисс каждого независимого корня доверия"]
    ha["Мульти-писатель HA, восстановление узел-потеря <br/> и точно один раз внешний эффект"]
  end

  assumptions --> system
  faults --> system
  protection --> system
  shield --> system
  system --> safety["Необходимый результат: рабочая нагрузка <br/> foreign/replaced никогда не мутирует <br/> Неизвестный результат никогда слепо не проверяет безопасность <br/> для любого поведения Advisor"]:::result
  out -. Ограничить претензию .-> safety

  classDef system fill:#dceeff,stroke:#245b85,color:#14212b,stroke-width:2px;
  classDef result fill:#dff3e7,stroke:#29734a,color:#163b28,stroke-width:2px;
  style assumptions fill:#e6f7ef,stroke:#207a55
  style faults fill:#fff2c7,stroke:#8f7118
  style adversary fill:#ffe0e0,stroke:#9b2c2c
  style out fill:#eeeeee,stroke:#777,stroke-dasharray: 5 4
  style shielded fill:#f0e8ff,stroke:#6844a3
```


<a id="диаграмма-22--масштабируемый-control-plane--product-target"></a>

### Диаграмма 22 — Масштабируемый control plane — PRODUCT TARGET

Источник: отчёт 13.09; статус изменён ADR от 29.09 на PRODUCT TARGET. Схема не является проверенной реализацией.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  clients["CLI · CI · UI"]

  subgraph edge["Версионная граница приложения"]
    api["Командный API <br/> ControlDomainID · WorkloadID · API версия"]
    auth["Идентичность / доменный контекст"]
  end

  subgraph control["Самолет управления Stateless"]
    controller["Controller / Reconciler <br/> Rollout → Операции по размещению"]
    planner["CandidateGenerator + Guard + Recovery Agent <br/> Typed Candidates · ABSTAIN"]
    dispatcher["Диспетчер <br/> LeasePort (scopeID)"]
  end

  subgraph data["Авторитетный самолет метаданные"]
    postgres[("PostgreSQL <br/> доменное государство · масштабируемая аренда <br/> версии эффектов · родословная")]
    replica[("Экспорт / читать реплику <br/> исследования и отчетность")]
  end

  subgraph payload["Плоскость доказательств с адресом"]
    objects[("Объектное хранилище <br/> квитанция · следы · особенности · модели")]
    worm[("Независимые аудиторские якоря WORM <br/> · свидетель непрерывности")]
  end

  subgraph workers["Горизонтально масштабируемая плоскость исполнения"]
    w1["Исполнитель работник A <br/> рекламирует версии протоколов"]
    w2["Исполнитель работник B <br/> анонсировал версии протокола"]
    wn["Исполнитель работник N <br/> анонсировал версии протокола"]
  end

  subgraph targets["места размещения"]
    c1["Кластер Kubernetes A <br/> scoped credentials"]
    c2["Kubernetes Кластер B <br/> Охватываемые учетные данные"]
    cn["Kubernetes кластер N <br/> сферические учетные данные"]
  end

  clients --> api
  auth --> api --> controller
  controller --> planner --> dispatcher
  controller <-->|Маленькие транзакционные ряды| postgres
  dispatcher <-->|Оборудование аренда + write-ahead| postgres
  postgres --> replica
  postgres -->|дайджест + refs| objects
  postgres -->|хеш-цепь контрольная точка| worm
  dispatcher -->|AuthorizedCommand <br/> одно размещение + одна область| w1 & w2 & wn
  w1 --> c1
  w2 --> c2
  wn --> cn
  w1 & w2 & wn -->|Полезная нагрузка receipt/evidence| objects
  w1 & w2 & wn -->|квитанция метаданные только| postgres
  w1 & w2 & wn -->|Результат + доказательство| controller
  controller -->|VerificationEvidence + finalize_attempt| postgres

  thesis["THESIS профиль <br/> 1 домен · размещение 1 · область 1 область 1 работник"]:::thesis
  product["PRODUCT профиль <br/> N домены · N размещения · N объемы · N работник"]:::product
  thesis -. те же самые контракты .-> control
  product -. те же самые контракты .-> control

  limit["Нет глобальной транзакции по кластерам <br/> Нет модели-исполнителю ярлык <br/> Нет точно-один раз претензии"]:::limit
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


<a id="диаграмма-23--er-основа-масштабирования--product-target"></a>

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

  CONTROL_DOMAINS ||--o{ TRUST_DOMAINS : "separates_trust_purpose"
  TRUST_DOMAINS ||--o{ TRUST_EPOCHS : "versions_trust"
  CONTROL_DOMAINS ||--o{ OWNER_INSTANCES : "owns_identity"
  CONTROL_DOMAINS ||--o{ LOGICAL_WORKLOADS : "содержит"
  LOGICAL_WORKLOADS ||--o{ PLACEMENTS : "desired_locations"
  CLUSTER_IDENTITIES ||--o{ PLACEMENTS : "цели"
  PLACEMENTS ||--o{ RESOURCE_IDENTITIES : "exact_resources"
  CONTROL_DOMAINS ||--o{ COORDINATION_SCOPES : "shards_writes"
  CLUSTER_IDENTITIES ||--o{ COORDINATION_SCOPES : "scopes_cluster"
  COORDINATION_SCOPES ||--o| EXECUTOR_LEASES : "one_current_lease"
  CONTROL_DOMAINS ||--o{ CONTINUITY_EPOCHS : "restore_generations"
  LOGICAL_WORKLOADS ||--o{ ROLLOUTS : "пересмотр"
  ROLLOUTS ||--o{ OPERATIONS : "placement_saga"
  PLACEMENTS ||--o{ OPERATIONS : "one_target"
  COORDINATION_SCOPES ||--o{ OPERATIONS : "serialized_within"
  EFFECT_PROTOCOLS ||--o{ EFFECTS : "толковать"
  OPERATIONS ||--o{ EFFECTS : "consists_of"
  EFFECTS ||--o{ EFFECT_ATTEMPTS : "диспетчеры"
  COORDINATION_SCOPES ||--o{ EFFECT_ATTEMPTS : "fenced_by_scope"
  EFFECT_ATTEMPTS ||--o{ VERIFICATION_EVIDENCE : "terminalizes_from"
  CONTROL_DOMAINS ||--o{ RETENTION_RECORDS : "partitions_and_archives"
```


<a id="диаграмма-24--challenge-bound-witness-protocol"></a>

### Диаграмма 24 — Challenge-bound Witness protocol

Источник: архив 22.09, редакция 28.09. Статус: TARGET, если не указано FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant C as Controller
  participant S as OperationStore / pipeline_api
  participant W as WitnessService
  participant K as Kubernetes API
  participant RC as примиритель

  Note over C,RC: Свежесть подтверждается окном между выдачей challenge и приёмом ответа,<br/>а не часами Witness. Поле witness_observed_at остаётся информационным

  C->>S: issue_observation_request (покушение, точная цель, профиль, предикатная версия)
  S->>S: nonce, expires_at и trust/continuity epoch по серверным часам
  S-->>C: ObservationRequest (ненонс, expires_at)
  C->>W: ObservationRequest

  W->>W: проверить адресата и локально отказаться от явно просроченного запроса,<br/>серверное время остаётся решающим
  W->>K: exact только для чтения GET под собственными credentials
  alt Читать успешно
    K-->>W: снимок (uid, resourceVersion, генерация, изображение контейнера)
  else NotFound или недоступен
    K--xW: NotFound / Недоступно
  end
  W->>W: подписать канонизированное наблюдение вместе с nonce и predicate version
  W->>S: submit_evidence (подпись VerificationEvidence)

  S->>S: received_at по серверным часам
  alt любая проверка не проходит
    Note over S: DB: неверный ключ/роль, nonce, received_at >= expires_at,<br/>привязка или epoch, Ed25519 проверяет Controller
    S-->>W: отвергнутый
    S-->>C: Доказательства отклонены
    C->>S: Остаться INDETERMINATE, обостриться в терминальном конфликте или сроке
  else все проверки проходят
    S->>S: пометить ObservationRequest использованным, сохранить evidence
    S-->>C: Прием VerificationEvidence
    C->>C: Криптографическая проверка подписи Witness над каноническими доказательствами
    alt подпись недействительная или непроверяемая
      C->>S: Проверка invalid/unverifiable и инцидент с безопасностью
      C->>S: Недействительный не может привести к успеху, зафиксировать инциденты и применить политику эскалации.
    else действительная подпись
      C->>S: record_evidence_signature_check (действительный, прикрепленный пакет дайджест)
      S-->>C: Проверка, связанная с verification_id
      C->>RC: Классификация (desired_state_status, effect_history_status, resource_presence)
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

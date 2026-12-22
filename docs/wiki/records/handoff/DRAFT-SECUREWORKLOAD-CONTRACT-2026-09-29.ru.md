# Черновик контракта `SecureWorkload` v1alpha1, владения полями и scope/epoch

<details>
<summary>На других языках</summary>

**Русский** · [English](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) · [简体中文](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md)

</details>

<a id="черновик-контракта-secureworkload-v1alpha1-владения-полями-и-scopeepoch"></a>

Дата: 29.09.2026; редакция 2 — 01.10.2026; редакция 3 — 01.10.2026 (с точечными правками по [`REVIEW-implementation-contract-v3-2026-10-01.md`](../../../../handoff/ARCHIVE.md#review-implementation-contract-v3-2026-10-01.md)); редакция 4 — 01.10.2026, только §7 C5 `ReconciledAbsent` и строка §8 по вопросу ([`REVIEW-RESPONSE-implementation-adr-draft-v2-2026-10-01.md`](../../../../handoff/ARCHIVE.md#review-response-implementation-adr-draft-v2-2026-10-01.md)), обоснование — [`REVIEW-reviewer-adr-draft-implementation-v3-2026-10-01.md`](../../../../handoff/ARCHIVE.md#review-reviewer-adr-draft-implementation-v3-2026-10-01.md); редакция 5 — 01.10.2026, только протокол записи К1 (§1), новое К13, строка `workload.replicas` §2.1, строки Create/managedFields/image/replicas/прочие поля §3, проверки P01, строки §9 и §10 по live-наблюдениям B08 ([`REVIEW-reviewer-b08-d1-d5-2026-10-01.md`](../../../../handoff/ARCHIVE.md#review-reviewer-b08-d1-d5-2026-10-01.md)); редакция 5.1 — 01.10.2026, только V5-01 ([`REVIEW-implementation-contract-v5-2026-10-01.md`](../../../../handoff/ARCHIVE.md#review-implementation-contract-v5-2026-10-01.md)): условное снятие владения replicas, выбор записи managedFields и критерий успеха миграции в §1 п.2 и строках §3; редакция 5.2 — 02.10.2026, только ячейка «Отказ / конфликт» строки `spec.replicas` §3 по KST-02 ([`REVIEW-implementation-b08-kind-2026-10-02.md`](../../../../handoff/ARCHIVE.md#review-implementation-b08-kind-2026-10-02.md)): серверный конфликт не обещается, запрет `replicas` в Update проверяется до dispatch; редакция 5.3 — 02.10.2026, **кандидат К14, не принят**: только запас срока действия в §6.2 п.3 и строка К14 §9, по AV4-03 ([`REVIEW-reviewer-adr-v4-b3-gates-2026-10-02.md`](../../../../handoff/ARCHIVE.md#review-reviewer-adr-v4-b3-gates-2026-10-02.md), [`REVIEW-implementation-b08-admission-and-av4-2026-10-02.md`](../../../../handoff/ARCHIVE.md#review-implementation-b08-admission-and-av4-2026-10-02.md)); C5 не меняется; редакция 5.4 — 08.10.2026, только **К15** (admission-предпосылка протокола записи) в §1 и строка К15 §9, по A-06 и H-MF ([`B08-ADMISSION-reviewer-2026-10-08.md`](../../../../handoff/ARCHIVE.md#b08-admission-reviewer-2026-10-08.md)); редакция 5.5 — 14.10.2026, **кандидат К16, не принят**: только второе основание К15 и абзац К16 в §1, строки К15 и К16 §9, по A-07 и A-13 ([`B08-ADMISSION-4-reviewer-2026-10-14.md`](../../../../handoff/ARCHIVE.md#b08-admission-4-reviewer-2026-10-14.md), [`B08-ADMISSION-5-reviewer-2026-10-14.md`](../../../../handoff/ARCHIVE.md#b08-admission-5-reviewer-2026-10-14.md)); решение К15 не меняется; редакция 5.6 — 15.10.2026, только решение владельца: **К16 принят** (§1, строка К16 §9). редакция 5.7 — 15.10.2026, только решения владельца по непрерывности admission-профиля после взаимного ревью ([требования AR-01…10](../../../../handoff/ARCHIVE.md#admission-continuity-reviewer-2026-10-15.md), [протокол](../../../../handoff/ARCHIVE.md#b3-admission-change-protocol-implementation-2026-10-15.md)): правило проверки К15, **К18** и **К19** в §1 и строки §9; кандидат К17 отложен. редакция 5.8 — 15.10.2026, только решение владельца **К20** (процедура смены admission) в §1 и строка §9. Редакция 5.9 — 15.10.2026, только ссылка К20 на [ADR](ADR-2026-10-15-ADMISSION-CHANGE-GATE.ru.md) с тем же решением и механизмом паузы. Редакция 5.10 — 15.10.2026, только смысл `target.clusterIdentity` в §2.1 и строка `Placement` в §7: идентичность **физического** кластера вместо отпечатка одного конечная точка, по DGR-03 ([ревью](../../../../handoff/ARCHIVE.md#review-reviewer-dispatch-gate-store-boundary-2026-10-15.md), [спецификация gate/store](../../../../handoff/ARCHIVE.md#dispatch-gate-store-boundary-implementation-2026-10-15.md) §2); принятые К не меняются; [ревью](../../../../handoff/ARCHIVE.md#review-implementation-contract510-2026-10-15.md) без блокирующих замечаний. Редакция 5.11 — 16.10.2026: только эскиз таблиц §7 — `placements` ссылается на регистрацию физического кластера (`physical_clusters`, UUID) вместо строки `cluster_identity`, C3 по этому UUID, как в [SQL-ядре gate](../../../../handoff/ARCHIVE.md#handoff-implementation-dispatch-gate-sql-2026-10-16.md) и п.4.2 [карты SQL-приёмки](../../../../handoff/ARCHIVE.md#sql-gate-acceptance-reviewer-2026-10-15.md); смысл полей §2.1 и принятые К не меняются; [ревью](../../../../handoff/ARCHIVE.md#review-implementation-contract511-2026-10-16.md) без блокирующих замечаний. Редакция 5.12 — 16.10.2026, только решения владельца **К21–К23** (регистрация физического кластера) в §1 и строки §9, по [требованиям регистрации](../../../../handoff/ARCHIVE.md#cluster-registration-reviewer-2026-10-16.md) ред. 3; приняты 16.10.2026 с уточнениями владельца; [ревью](../../../../handoff/ARCHIVE.md#review-implementation-contract512-registration-2026-10-16.md) без блокирующих замечаний. Редакция 5.13 — 16.10.2026, [рассмотрена автором протокола без блокирующих замечаний](../../../../handoff/ARCHIVE.md#review-implementation-contract513-registration4-2026-10-16.md): только каноническая форма `target.clusterIdentity` в §2.1 (RG-02), эскиз `physical_clusters` и C3 в §7 (строка идентичности, состояние регистрации, место `roster_version`/`cluster_generation`), граница К21–К23 в §1 и абзац §11 после [SQL-ядра gate](../../../../handoff/ARCHIVE.md#handoff-implementation-dispatch-gate-roster-2026-10-16.md) (`0e9b83d`); решения владельца 16.10: **К24** (приостановка gate компонентом A′, SR-01) в §1 и §9, уточнение К15 о подресурсах `deployments/scale` и `deployments/status`; по §6 [требований регистрации](../../../../handoff/ARCHIVE.md#cluster-registration-reviewer-2026-10-16.md) ред. 4; принятые К не меняются. К13 принят владельцем 01.10.2026, К15 — 08.10.2026, К16 — 15.10.2026, правило проверки К15, К18, К19 и К20 — 15.10.2026, К21–К24 — 16.10.2026; внесение в ADR — за владельцем ADR. Статус: **ЧЕРНОВИК; TARGET, не реализовано, не проверено.** Редакция 2 отвечает на ревью [`REVIEW-implementation-contract-and-matrix-2026-10-01.md`](../../../../handoff/ARCHIVE.md#review-implementation-contract-and-matrix-2026-10-01.md) (SW01–SW04), редакция 3 — на [`REVIEW-implementation-contract-v2-2026-10-01.md`](../../../../handoff/ARCHIVE.md#review-implementation-contract-v2-2026-10-01.md) (V2-01–V2-04, Q9); ответ по пунктам — [`REVIEW-RESPONSE-reviewer-contract-2026-10-01.md`](../../../../handoff/ARCHIVE.md#review-response-reviewer-contract-2026-10-01.md). Основание: `ADR-2026-09-29-GITOPS-SCALE.md` (далее ADR-G), `ADR-2026-09-29-ATTESTATION-INTEROP.md` (ADR-A), `ADR.md` (28.09), `AGENT-CONTEXT.md`, инварианты `README.md` I01–I24, I28–I31, ворота P01–P09 (`POTENTIAL-BUGS-AND-GATES.md`). Документ ничего не меняет в ADR. Где он делает выбор, выбор помечен **[Решение-кандидат Kn]** и требует принятия владельцем/ведущим. Уже принятые требования помечены ссылкой на ADR/инвариант. Вопросы — в §9, таблица случаев — в §8.

Цель вехи ADR-G «Schema/contract review»: версионированный CRD, таблица владельцев полей, scope keys + epoch/CAS с тестами конкурентного claim, явная семантика prune — **до** фиксации новой SQL-базы.

<a id="1-граница-и-следствие-из-adr-g"></a>

## 1. Граница и следствие из ADR-G

ADR-G §1: Argo CD применяет **только CR**; Deployment не получает Argo tracking-метку и не является каскадно удаляемым ребёнком CR (§3). Следствие: Argo не создаёт Deployment вовсе, значит **A′ — единственный writer всего защищаемого Deployment**, а исходные данные для Create должны приходить из самого CR.

**[Решение-кандидат К1]** CR несёт ограниченный шаблон Deployment (§2.1 `spec.workload`). A′ создаёт Deployment целиком (Create, I04) и после этого обновляет **только** образ точного контейнера (owned conditional SSA, I05). Любое иное изменение шаблона в новой generation CR → `Rejected` с причиной `TemplateChangeUnsupported` (v1alpha1). Отдельный Effect `UpdateTemplate` — FUTURE.

**[ред. 5] Протокол записи первого профиля (вариант D1(а), выбран для B08).** Наблюдения сделаны на одном стенде: kube-apiserver v1.37.0 без controllers. Это кандидат, а не закрытый gate.

1. **создавать** — Kubernetes POST под manager `a-prime-executor`. Занятое имя → `AlreadyExists` без записи (I04). Это касается и запоздалого Create A после появления B. SSA Apply для Create **запрещён**: на занятом имени Apply меняет существующий объект, а `resourceVersion` в теле Apply на отсутствующем объекте сервер игнорирует и создаёт объект.
2. **Миграция владения [Решение-кандидат К13]** — сразу после Create, отдельным Effect с собственным Attempt и Guard. Это мутация цели; неопределённый исход классифицируется (I17), а не повторяется вслепую. Тело — JSON Patch:
   - `test` на `metadata.uid`, `metadata.resourceVersion` и **всю** собственную запись managedFields **[ред. 5.1]**. Запись выбирается как единственная с `manager=a-prime-executor`, `operation=Update`, `apiVersion=apps/v1`, `fieldsType=FieldsV1` и без `subresource`; фиксированный индекс не используется. Ни одной или несколько таких записей → отказ Plan до I/O;
   - `replace` этой `operation` на `Apply`;
   - `remove` её `f:spec/f:replicas` — **только если** проверенная запись это поле содержит **[ред. 5.1]**. Если владение уже перешло к другому manager (например, scale до миграции), `remove` не включается: безусловный `remove` отсутствующего пути даёт 422 и блокирует К13 (live, V5-01). Владение replicas не возвращается A′, чужие записи не меняются.

   Иных изменений нет. Без миграции POST оставляет владельца `a-prime-executor/Update`, и любой последующий Apply того же manager получает FieldManagerConflict с самим собой (D1). Явный `managedFields` в теле POST сервер переписывает обратно на `Update`, поэтому это не обход. Отказ `test` → 422 без записи → `Foreign`/re-plan. До успешной миграции Update не планируется. **[ред. 5.1]** «Успешной» — по FSM 09, а не по HTTP 200: Attempt миграции проходит Verifying, и `Succeeded` требует независимого Witness evidence. Это прежние UID, spec и защищённая метаданные, собственная запись с `operation=Apply` без `f:spec/f:replicas` и сохранённые чужие записи. Неопределённый исход оставляет hold C5; same-Effect retry — только после протокольного NO_EFFECT.
3. **Обновление** — SSA Apply **полного** шаблона из CR (§2.1) с подставленным дайджест, без `spec.replicas`; UID+RV в теле, `force=false` (§3).

**[ред. 5.4, К15 — принят владельцем 08.10.2026] Admission-предпосылка протокола.** В целевых пространство имён нет ни одной mutating admission-политики (mutating webhook или MutatingAdmissionPolicy), matching `apps/v1 deployments` CREATE или UPDATE. Это п.1 профиля P\* из [admission-плана](../../../../handoff/ARCHIVE.md#b08-admission-scope-reviewer-2026-10-02.md) §5. Профиль, где условие нарушено, не поддерживается: точная область мутации (I01/I02) в нём не утверждается. **[ред. 5.13, уточнение владельца 16.10.2026]** Условие касается и подресурсов `deployments/scale` и `deployments/status`: на них пишут HPA и deployment controller. Admission применяется к запросам всех пользователей, включая `system:`-учётки и controller-manager (документация Kubernetes; live-проба не проводилась), поэтому исключения по отправителю нет.

- **Основание — A-06** (kind v0.33.0 / Kubernetes v1.37.0, один узел). MAP с JSONPatch на sidecar изменил сохранённый объект и при POST Create (201), и при SSA Update (200). Разница с намерением — ровно образ sidecar. HTTP 2xx поэтому не доказывает, что записано намерение.
- **H-MF.** Внедрённое admission значение записано в managedFields как поле менеджера запроса: `a-prime-executor/Update` после POST и `a-prime-executor/Apply` после SSA Update. По managedFields мутацию admission не обнаружить. Обнаружение возможно только сравнением сохранённого объекта с неизменным intended template.
- **[ред. 5.5] Основание 2 — A-07 (MutatingAdmissionPolicy) и A-13 (mutating webhook)**, тот же профиль kind v1.37.0. Мутация, которая удаляет `metadata.resourceVersion` или подставляет `metadata.uid` из `oldObject`, превращает Update п.3 со stale RV, чужим UID или UID/RV удалённой и пересозданной цели в запись поверх текущего объекта. Для пересозданной цели запись идёт в объект с другим UID. Preconditions тела SSA проверяются после mutating admission. Значит, при нарушении К15 не утверждается и fencing Update по UID/RV (G-ADM п.3 admission-плана; привязка к `boundTarget.uid`, I18). Конфигурация webhook не показывает, какие пути он меняет, поэтому «безвредный» mutating webhook нельзя сделать исключением из К15. Операции `test` JSON Patch с теми же UID/RV вычисляются до admission и отказывают при обеих мутациях; в A-13 такой запрос до webhook не дошёл. Это данные для выбора wire-протокола: протокол К13 не меняется.
- **Граница.** К15 — предпосылка поддерживаемого профиля, а не enforcement: A′ её не реализует и не проверяет. Пп.2–6 P\* (обязательная validation, RBAC, стабильность профиля для late-set, детекторы, dry-run) остаются кандидатами. Поведение следующего Update после серверной мутации не проверялось.


**[ред. 5.5; К16 — принят владельцем 15.10.2026, ред. 5.6] Право на admission-объекты.** Создавать, менять и удалять `mutatingwebhookconfigurations`, `mutatingadmissionpolicies`, `mutatingadmissionpolicybindings`, а также validating-объекты п.2 P\*, может только принципал вне runtime A′. Ни одна идентичность A′ (Controller, Executor, Authorizer) такого права не имеет. Это п.3 P\* admission-плана §5.

- **Основание.** К15 — условие на состояние кластера, которое A′ не контролирует, а inventory видит его только в моменты снимков (ADM-04, A-08). По A-07/A-13 нарушение К15 снимает fencing Update, поэтому право на такие объекты входит в доверенную базу наравне с правом на запись Deployment.
- **Граница.** К16 сужает круг writer, но не исключает трассу A-08 разрешённым platform writer. Стабильность профиля (п.4 P\*) остаётся открытой, и B3 без неё не включается. A′ К16 не проверяет и не реализует.


**[ред. 5.7, принято владельцем 15.10.2026] Правило проверки К15 (AR-02).** Mutating-объект, чьи rules покрывают Deployment CREATE/UPDATE (с учётом всех rules и bindings, `*` и эквивалентных API при `matchPolicy: Equivalent`), считается matching целевые пространство имён, пока не исключён устойчиво: `namespaceSelector` по метке `kubernetes.io/metadata.name` либо rules без `apps`/`deployments`. **[ред. 5.13]** Rules с `deployments/scale`, `deployments/status` или `deployments/*` — тоже matching. Изменяемые метки пространство имён, `objectSelector` и выражения по identity, авторизации или полям объекта и пространство имён исключением не считаются. Без этого правила профиль не квалифицируется (протокол, BC-08).

**[ред. 5.7, К18 — принят владельцем 15.10.2026] Первый профиль без трудноудерживаемых зависимостей.** Admission-политики и webhook, действующие на запросы K13, в первом профиле не используют CEL `authorizer`, `namespaceObject` и параметры (`paramKind`/`paramRef`) ([AR-04 в](../../../../handoff/ARCHIVE.md#admission-continuity-reviewer-2026-10-15.md)). Профиль с такими политиками не поддерживается.

- **Основание.** Их результат меняется от RoleBinding, полей пространство имён или содержимого param-ресурсов при прежнем admission inventory (ARV-02, CT-06/07, NOT RUN). Удержать эти зависимости неизменными на интервале late-set первый профиль не берётся.
- **Граница.** К18 сужает профиль, но не обеспечивает непрерывность остальных зависимостей. Кандидат **К17** (права на влияющие зависимости — у принципала К16) отложен.

**[ред. 5.7, К19 — принят владельцем 15.10.2026] Внеплановая смена профиля — incident.** Смена эффективного admission-профиля без `change_id` и действующего drain certificate, замеченная A′ (несовпадение отпечаток, ошибка чтения, неизвестный backend или зависимость, утраченное доверие к аттестации), переводит область в SuspendedUntrusted ([AR-05, AR-08](../../../../handoff/ARCHIVE.md#admission-continuity-reviewer-2026-10-15.md); протокол):

- dispatch и B3 остановлены; durable incident; прежние certificates затронутого epoch не принимаются;
- hold сохраняются, retry не разрешается; терминальные verdict и markers не переписываются; exact scope и fencing для затронутых интервалов не утверждаются;
- автоматического возобновления нет: готовность нового профиля сама по себе Open не возвращает. Нужна отдельная recovery-процедура (C5/Q6), которой пока нет; до неё область остаётся закрытой.

Граница: К19 — реакция A′, а не запрет платформе. Совпадение отпечаток не гарантирует обнаружения смены (A-08), поэтому непрерывность остаётся предпосылкой доверия (AR-04).


**[ред. 5.8, К20 — принят владельцем 15.10.2026] Смена admission-профиля — только после завершения late-set.** В первом профиле эффективный admission-профиль меняется только по [процедуре](../../../../handoff/ARCHIVE.md#b3-admission-change-protocol-implementation-2026-10-15.md) (ред. 3):

- gate закрывает новые dispatch и B3 release во всех областях A′ проверенного кластера;
- для каждого возможного позднего запроса есть B09-proof завершения (completion manifest);
- есть continuity statement для P0 от раннего marker late-set до Drained;
- готовность P1 подтверждена по удостоверенному roster и по каждому экземпляру; старые команды под P1 не переиспользуются.

Принятая цена: пока хоть один поздний запрос UNKNOWN, плановая смена admission в кластере невозможна. Экстренная смена платформой — incident по К19.

**[ред. 5.9]** Автор протокола зафиксировал то же решение владельца («давай по-твоему» в его канале) в [ADR-2026-10-15-ADMISSION-CHANGE-GATE](ADR-2026-10-15-ADMISSION-CHANGE-GATE.ru.md) вместе с механизмом паузы: dispatch gate в authoritative PostgreSQL store проверяется в транзакции записи marker и повторно перед I/O. Ред. 4–5 протокола только синхронизируют решения владельца ([ревью](../../../../handoff/ARCHIVE.md#review-reviewer-adr-admission-change-gate-2026-10-15.md)). По механизму и порядку источник — ADR, по контракту — К20.

- **Граница.** К20 — проектное решение, а не реализация. Store, verifier drain certificate, interlock платформы и recovery (C5/Q6) не созданы; AC-01…15 и CT-01…07 — NOT RUN. Основание стабильности для B3 будет принято только после их реализации и приёмки; до этого B3 выключен.

**[ред. 5.12, К21–К23 — приняты владельцем 16.10.2026] Регистрация физического кластера.** `target.clusterIdentity` (§2.1) разрешается через удостоверенную регистрацию; подробности, требования RG-01…08 и проверки RG-T1…T14 — в [требованиях регистрации](../../../../handoff/ARCHIVE.md#cluster-registration-reviewer-2026-10-16.md).

- **К21.** В первом профиле roster удостоверяется записью в store под отдельной платформенной ролью через `SECURITY DEFINER`, без подписи, с журналом только на добавление (кто, основание, дайджест roster, версия) под блокировкой gate. Платформенная роль не совпадает ни с одной рабочей ролью A′ и не выдаётся им даже на вызов процедуры (К16). Роль-владелец и платформенная роль — доверенные; подписанный roster — кандидат следующего профиля.
- **К22.** Несовпадение UID `kube-system`, TLS или поколения с регистрацией — incident (`SuspendUntrusted`, К19). Объявленное платформой новое поколение (восстановление etcd, клонирование) — gate закрыт, нужна новая квалификация, а не resume; все активные привязки кластера уходят на перепроверку, неиспользованные marker старого поколения получают отказ, потреблённые — неизвестный исход на классификацию. Необъявленное восстановление etcd в первом профиле не обнаруживается.
- **К23.** Смена roster при удостоверенных платформой тех же экземплярах apiserver и без их перезапуска — CAS под gate lock с повышением `roster_version`; marker с прежней версией не потребляются и оформляются отказом как инвалидированное поколение; `ConsumeDispatchUse` сверяет `roster_version` под тем же lock. При перезапуске, смене набора экземпляров или неподтверждённом тождестве — процедура К20, а при перезапуске без доказанной непрерывности — К19.
- **Граница.** К21–К23 — проектные решения. **[ред. 5.13]** Изолированное [SQL-ядро gate](../../../../handoff/ARCHIVE.md#handoff-implementation-dispatch-gate-roster-2026-10-16.md) (`0e9b83d`, [ревью](../../../../handoff/ARCHIVE.md#review-reviewer-dispatch-gate-roster-sql-2026-10-16.md)) хранит `roster_version` и `cluster_generation` в подготовке и marker, сверяет их при consume под gate lock и проходит RG-T13/RG-T14 на PostgreSQL 18.6 — на синтетических предпосылках, без runtime. Реестра регистраций, выдачи UUID и строки, удостоверения roster/TLS, detector несовпадения, Retired и interlock адресов (RG-05) нет; RG-T1…T12 — NOT RUN. К24 принят владельцем; suspend-only роль и типизированное наблюдение реализованы в отдельном conformance-срезе `cc170b2` ([саморевью по поручению владельца](../../../../handoff/ARCHIVE.md#self-review-implementation-dispatch-gate-suspender-2026-10-16.md)). В базовом `0e9b83d` права совмещены; после additive 002 platform не вызывает suspend. Detector/PEP и полная регистрация не реализованы.

**[ред. 5.13, К24 — принят владельцем 16.10.2026] Приостановка gate компонентом A′ (SR-01).** Компонент A′, увидевший несовпадение кластера (К22), может перевести gate в `SuspendedUntrusted`, но не открыть его. Ошибочная остановка стоит только доступности, а не безопасности. Основание — [ревью SQL-ядра](../../../../handoff/ARCHIVE.md#review-reviewer-dispatch-gate-roster-sql-2026-10-16.md) SR-01: несовпадение первым видит компонент, который открывает сессию к кластеру.

- **Роль.** Отдельная роль (например, `pipeline_gate_suspender`) с одной процедурой `SECURITY DEFINER` `suspend_untrusted`. Прямого DML нет. Нет прав на roster, membership, `AbortChange`, `Resume`, `admission_epoch` и `roster_version`. Процедура только повышает `gate_version` и дописывает запись `Incident` (только на добавление).
- **Вход — типизированное наблюдение:** PhysicalClusterID, конечная точка, ожидаемые и наблюдённые UID `kube-system`, SPKI и incarnation, время, ссылка на сессию. Голый флаг «suspend» без наблюдения отклоняется.
- **Без CAS по `gate_version`.** Устаревший снимок детектора не отбрасывает свидетельство; при неопределённости gate остаётся закрытым. Повторный вызов на закрытом gate только дописывает incident.
- **Открывает только platform-роль** после повторной квалификации (К19, К21). Право закрыть и право открыть не сходятся ни в одной роли.
- **PEP Executor отказывает локально** при несовпадении, не дожидаясь успешного suspend. Suspend — сигнал для всего кластера, а не условие этого отказа.
- **Принятый риск.** Захваченный runtime может держать gate закрытым (DoS); то же он может, просто перестав отправлять запросы. Последствия ограничивает журнал incident, разбор ручной.
- **Обязательные отрицательные SQL-тесты:** роль не меняет roster и не открывает gate; вызов без наблюдения отклоняется; suspend при устаревшей `gate_version` всё равно закрывает gate.
- **Граница.** В SQL-ядре `0e9b83d` `suspend_untrusted` пока доступна только роли `platform` вместе со сменой roster и поколения, а наблюдение проверяется лишь по полю `mismatch`. Additive SQL-срез `cc170b2` реализует отдельную suspend-only роль и типизированное наблюдение, проверен саморевью по поручению владельца; это не независимое review. Detector и PEP не реализованы.

Альтернатива К1′: Deployment создаёт Argo из Git, A′ владеет только `image`. Отвергается: Argo self-heal и A′ пишут один объект, create без `image` невозможен, а tracking-метка на Deployment прямо запрещена ADR-G §3.

<a id="2-спецификация-crd"></a>

## 2. Спецификация CRD

Группа `aprime.pipeline-tool.dev` (плейсхолдер, выбрать владельцу, §9-Q8), kind `SecureWorkload`, scope `Namespaced`, одна served/storage версия `v1alpha1` (ADR-G «Незакрытое»: conversion webhook не нужен до несовместимой миграции). Статус — субресурс.

**[Решение-кандидат К2]** CR находится в том же пространство имён, что и целевой Deployment; поля `target.namespace` нет. Это даёт RBAC по пространство имён и исключает указание чужого пространство имён из CR (I01/I02). Кросс-пространство имён цель — FUTURE.

<a id="21-spec"></a>

### 2.1 `spec`

| Поле | Тип | Обяз. | Изменяемость | Смысл и проверка |
|---|---|---|---|---|
| `target.clusterIdentity` | струна (`sha256:<hex>`) | да | неизменный | **[ред. 5.10, DGR-03]** Стабильный отпечаток зарегистрированной **физической** identity кластера (`PhysicalClusterID` из удостоверенной платформой регистрации, I06), а не одного конечная точка. Регистрация связывает её с полным удостоверенным roster допустимых endpoint/backend/route и их TLS identity (CA/SPKI), AR-06 (а). Controller сравнивает её с identity, к которой привязаны его Observe/MutateOwned сессии: конечная точка сессии должен входить в roster этой регистрации с точной TLS-привязкой. конечная точка вне roster, неоднозначная привязка или несовпадение → `Rejected/ClusterMismatch`. Два адреса одного кластера дают одно значение; один адрес не создаёт второй кластер. Имя kubeconfig context, URL и UID, прочитанный с непроверенного конечная точка, сюда не входят. Ред. ≤5.9: «конечная точка + CA/SPKI дайджест» — по нему алиасы одного кластера дали бы разные значения, разные gate и Placement. **[ред. 5.12]** Выдача, каноническая строка и смена roster — К21–К23 и [требования регистрации](../../../../handoff/ARCHIVE.md#cluster-registration-reviewer-2026-10-16.md) RG-01…08. **[ред. 5.13]** Каноническая форма — RG-02: `sha256:` + 64 hex-символа в нижнем регистре от SHA-256(`"a-prime/physical-cluster/v1\n" + store_uuid + "\n" + physical_cluster_id`), UUID в нижнем регистре с дефисами. Строка вычисляется один раз при регистрации и хранится рядом с UUID (§7). Controller разрешает CR-значение в UUID точным поиском в реестре, а не пересчётом из того, что видно в сети; другое написание (например, hex в верхнем регистре) не разрешается. Смена roster, сертификатов или адресов строку не меняет. |
| `target.deploymentName` | Имя DNS-1123 | да | неизменный | Точное имя apps/v1 Deployment в пространство имён CR. |
| `target.container` | Маркировка DNS-1123 | да | неизменный | Точный контейнер; должен присутствовать в `workload.template`. |
| `artifact.image` | string без tag | да | изменчивый | Репозиторий OCI. |
| `artifact.digest` | `sha256:<64 hex>` | да | изменчивый | Pin по дайджест (I09). Tag запрещён схемой. |
| `workload.replicas` | int32 ≥1 | нет | immutable в v1alpha1 | Только для Create (тело POST). Если в пространство имён есть HPA на этот Deployment, поле игнорируется при Create. **[ред. 5]** Миграция К13 снимает с A′ владение `spec.replicas`, если оно ещё есть (ред. 5.1), Update его не содержит (см. §3). |
| `workload.selector` | labelSelector (только matchLabels) | да | неизменный | Селектор Deployment (Kubernetes и так делает его immutable). |
| `workload.template` | ограниченный PodTemplate | да | immutable в v1alpha1 | Разрешённое подмножество по allowlist §9-Q3. `image` целевого контейнера подставляет A′ из `artifact`; образы прочих контейнеров обязаны быть pinned по дайджест (иначе I09 обходится через sidecar). |
| `request.clientRequestID` | строка, 1 — 128, `[A-Za-z0-9._:-]` | да | меняется при каждом изменении прочих полей spec | CI/инициатор задаёт уникальный ID (ADR 28.09 уточнение 1). Входит в `specDigest`. **[К8]** уникален в пределах ControlDomain и используется одним Operation (§4.1). |
| `release.sourceRevision` | струна (Git SHA-1/SHA-256) | да | изменчивый | Ревизия исходного кода приложения, из которой собран `artifact.digest`. Данные для сверки с авторизацией, не доказательство (ADR-G §4). Ревизию конфигурационного коммита, содержащего сам CR, CR указать не может (§5.1, §9-Q9). |
| `release.authorizationLocator` | string, стабильный ID (`[A-Za-z0-9._:/-]`, ≤256) | да | изменчивый | **[К12]** Стабильный идентификатор release authorization, известный до создания коммита и не зависящий от дайджест envelope. Envelope находится по нему (§5.4), а его точный дайджест закрепляется в store при приёмке. **Не** входит в `specDigest`. Смена только локатора — §4.3. |
| `transport.profile` | `direct_mtls` \| `tor_exit_tls` \| `tor_onion_mtls` | да | изменчивый | Выбор пользователя; Advisor не меняет, fallback запрещён (AGENT-CONTEXT). |
| `deletionPolicy` | `Retain` \| `Decommission` | нет, default `Retain` | mutable только `Decommission→Retain` | См. §6. Переход `Retain→Decommission` в существующем CR → `Rejected/PolicyEscalation` (требует нового CR и авторизации). |

Валидация CRD-схемой (OpenAPI + CEL `x-kubernetes-validations`): immutable-поля `self == oldSelf`; формат дайджест; `target.container` ∈ `workload.template.spec.containers[*].name`; отсутствие `image` у целевого контейнера в шаблоне. **Схема CRD — удобство и ранний отказ, а не граница доверия:** Controller повторяет все проверки над прочитанными байтами (CR может прийти от клиента с отключённой валидацией или из старой версии CRD).

**Канонический дайджест spec** (`specDigest`): JCS (RFC 8785) от `spec` без `release.authorizationLocator`. Используется в ключе дедупликации (§4), в release authorization (§5) и в предикате аттестации (ADR-A). `specDigest` включает `request.clientRequestID`, поэтому смена request ID всегда меняет дайджест.

<a id="22-status-status-subresource-пишет-только-a-status-adapter"></a>

### 2.2 `status` (status subresource; пишет только A′ status adapter)

| Поле | Смысл |
|---|---|
| `observedGeneration` | generation, для которой заполнены остальные поля. Health по устаревшей generation не выдаётся (ADR-G §2, P09). |
| `operationID`, `effectID`, `attemptID` | Идентификаторы из authoritative store; корреляция, не доказательство. |
| `conditions[]` | `Accepted`, `Progressing`, `Verified`, `AttentionRequired`, `Rejected` (ADR-G §2) с `observedGeneration`, `reason`, `message`. |
| `attestation.digest`, `attestation.ref` | дайджест и ссылка на DSSE envelope `VerifiedOutcomeAttestation` текущей generation. |
| `boundTarget.uid` | UID Deployment из BoundTarget (после I18); отсутствует до первого verified Create. |

Здоровье Арго Луа (ADR-G § 2): `Rejected` → Деградировал; `AttentionRequired` — деградирует; UNKNOWN/Progressing — прогрессирующий; `Verified=True` **и** `attestation.digest` непуст **и** `observedGeneration == metadata.generation` → Healthy; иначе Progressing. Status — подсказка оператору; CI доверяет только офлайн-проверенной аттестации (ADR-A).

Аттестация описывает Operation/Attempt и тот `authorizationDigest`, который записан в Attempt при dispatch (§6.2), а не generation CR.

<a id="3-таблица-владельцев-полей-p01"></a>

## 3. Таблица владельцев полей (P01)

Field manager A′ Executor: `a-prime-executor` (единственный). Argo CD управляет только `SecureWorkload` (spec) и не имеет tracking-метки на Deployment.

| Объект / поле | Писатель | Когда | Механизм | Отказ / конфликт |
|---|---|---|---|---|
| `SecureWorkload.spec` | Argo CD (из Git) | синхронизировать | Применять CR | — |
| `SecureWorkload.status` | Адаптер статуса A′ | асинхронно после store | status subresource, повторяемая запись | повтор записи не создаёт Effect |
| `SecureWorkload.metadata.finalizers[aprime…/lifecycle]` | A′ Controller | после записи Operation в store, до допуска к dispatch (§6.1) | JSON Patch с `test` на `metadata.uid` и `resourceVersion` | см. §6.1 |
| Deployment — весь объект при Create | A′ Исполнитель | `AbsentTarget` | Kubernetes **создавать** (POST, не SSA), I04 | `AlreadyExists` → re-read/re-plan; SSA для Create запрещён (§1, ред. 5) |
| Deployment `metadata.managedFields[manager=a-prime-executor]` **[ред. 5, К13]** | A′ Исполнитель | один раз после Create, отдельный Effect | JSON Patch: `test` UID/RV/всей собственной записи (выбор по manager/operation/apiVersion/fieldsType/без subresource), `replace` → `Apply`, `remove` `f:spec/f:replicas` только при наличии (ред. 5.1) | `test` не прошёл → 422 без записи → `Foreign`/re-plan, без повтора |
| Deployment `metadata.labels[aprime…/owner]` (стабильный маркер владельца) | A′ Исполнитель | создавать | в теле Create | маркер один не доказывает владения (I03) |
| Deployment `metadata.annotations[aprime…/operation]` | A′ Исполнитель | Create/Update | в теле запроса | корреляция, подделываема (ADR-A) |
| `spec.template.spec.containers[name=target].image` | A′ Исполнитель | `OwnedTargetSnapshot` после К13 | **[ред. 5]** SSA Apply **полного** шаблона CR без `spec.replicas`, с новым дайджест; `force=false`, field manager `a-prime-executor`, UID+resourceVersion в теле (I05). Минимальное image-only тело запрещено: SSA снимает владение опущенными полями (live: 422 или удаление поля). Остальные поля шаблона повторно утверждаются **тем же** значением; полное тело не даёт права их менять (К1) | конфликт менеджеров → `Foreign`/`AttentionRequired`, без force |
| `spec.replicas` | A′ только в Create; далее — HPA или никто | создавать | в теле POST Create; владение снимает К13, если оно ещё у A′ (ред. 5.1) | A′ никогда не включает поле в SSA Update; Guard/PEP и serializer отвергают тело Update с `spec.replicas` до dispatch. **[ред. 5.2]** Серверный конфликт этим запретом не заменяется: scale-запись только переносит **существующее** владение. Live: scale до К13, пока поле у A′, переносит его на scale-manager, и Update с полем получает FieldManagerConflict с `hpa-controller` (голый стенд). Scale после К13 оставляет поле без владельца, и ошибочный Update с полем принимается (HTTP 200) и перезаписывает число до следующего sync HPA (kind v1.37.0, настоящий HPA, `TestHPAKeepsReplicasAcrossK13Update`). Update без поля сохраняет текущее значение. При опущенном поле без К13 SSA сбрасывает replicas к значению по умолчанию (2 → 1, HTTP 200) |
| `metadata.ownerReferences` | **никто** (запрещено ставить CR владельцем) | — | — | наличие ownerReference на CR → `Foreign` (иначе GC удалит workload при удалении CR, ADR-G §3) |
| прочие поля Deployment | A′ Create; после — никто | — | **[ред. 5]** поля шаблона CR A′ повторно утверждает тем же значением в каждом Update | поле, которое после A′ изменил посторонний manager, даёт FieldManagerConflict на следующем Update без записи (live) → `AttentionRequired`; поля вне шаблона обнаруживаются сравнением с binding (P09) и не считаются автоматически `Foreign` |

Проверки P01: Argo self-heal включён, A′ обновил образ → Argo не откатывает (не управляет Deployment); посторонний manager пишет `image` → A′ SSA с `force=false` получает конфликт и уходит в `AttentionRequired`, не перезаписывает. **[ред. 5]** Дополнительно: посторонний Update меняет поле шаблона (например, образ sidecar) → Update A′ получает FieldManagerConflict и не откатывает; занятое имя при Create → `AlreadyExists` без записи; Update после К13 сохраняет `spec.replicas`, выставленный через scale.

<a id="4-поток-watch--operation-и-дедупликация-p03-p07-p08"></a>

## 4. Поток watch → Operation и дедупликация (P03, P07, P08)

Watch adapter (driving) на каждое событие CR строит `IntentKey = (clusterIdentity, namespace, cr.uid, cr.generation, specDigest, clientRequestID)` (ADR-G «Внутренняя архитектура», принято) и вызывает асинхронный `SubmitIntent`. Авторизация (§5) проверяется **до** записи accepted intent.

<a id="41-идентичность-operation--решение-кандидат-к8"></a>

### 4.1 Идентичность Operation — [Решение-кандидат К8]

ADR-G требует, чтобы один `IntentKey` давал один Operation. Контракт добавляет более сильное хранилищное правило: **`clientRequestID` уникален в пределах ControlDomain и одноразов**. Первая успешная приёмка создаёт строку `accepted_intents` с `UNIQUE (control_domain_id, client_request_id)` и `UNIQUE (control_domain_id, authorization_digest)` и закрепляет за ней `cr_uid`, `first_generation`, `spec_digest`, `principal`. Все последующие события с тем же request ID сравниваются с этой строкой (§4.2). Так replay той же пары «spec + авторизация» на другой CR, другой пространство имён или после recreate отвергается хранилищем, а не только сравнением полей.

<a id="42-правила-сопоставления"></a>

### 4.2 Правила сопоставления

`last_accepted` — последний принятый для данного `cr.uid` Operation. «Не dispatched» означает: ни у одного Attempt этого Operation нет `may_have_been_sent`.

| # | Событие CR | Решение | Operation / Attempt | Допуск к dispatch |
|---|---|---|---|---|
| R0 | Изменились `metadata.deletionTimestamp` или `metadata.finalizers` (generation может быть прежней) | **приоритет над R1–R8**: §6 | §6 | запрещён для не dispatched |
| R1 | Повтор того же `IntentKey` (requeue, resync, рестарт watch) | тот же `operation_id` | без изменений | не меняется; второго Effect нет |
| R2 | Изменились только `metadata.labels`/`metadata.annotations`, generation прежняя, R0 не применимо | игнор | без изменений | не меняется |
| R3 | Новая generation, новый `clientRequestID` (значит, новый `specDigest`), авторизация валидна | новый Operation/Effect (re-plan, I19) | прежний Operation: не dispatched → `Cancelled` (supersede); dispatched → доводится классификация/верификация, новых Attempt не получает | новый — после lifecycle pin (§6.1) **и** когда у Placement нет активного `placement_hold` (§7, C5) |
| R4 | Новая generation, тот же `clientRequestID`, другой `specDigest` | `Rejected/RequestIDReuse` для новой generation | прежний Operation: не dispatched → `Cancelled` (текущее desired state больше не авторизованное намерение); dispatched → только классификация | запрещён |
| R5 | Новая generation, тот же `clientRequestID`, тот же `specDigest` (изменился только `authorizationLocator`) | `Rejected/AuthorizationLocatorChanged` (§4.3, К7′) | прежний: не dispatched → `Cancelled`; dispatched → только классификация | запрещён |
| R6 | Возврат к ранее использованной паре (A→B→A: request ID и дайджест прежнего Operation, но `last_accepted` уже другой) | `Rejected/RequestIDConsumed` | старый Operation не оживает; `last_accepted` по R4 | запрещён |
| R7 | Тот же `clientRequestID` или та же авторизация на другом `cr.uid` (recreate, копия CR в другом пространство имён) | `Rejected/AuthorizationReplay` | новый Operation не создаётся | запрещён |
| R8 | Recreate CR с новым request ID и новой авторизацией | новый Operation | прежний BoundTarget не наследуется автоматически, см. К3 (§5.3) | по К3 |

Status adapter пишет результат по `operation_id` идемпотентно; потеря status update не меняет authoritative store.

<a id="43-смена-только-authorizationlocator--решение-кандидат-к7-первый-профиль"></a>

### 4.3 Смена только `authorizationLocator` — [Решение-кандидат К7′, первый профиль]

Первый профиль принимает строгий вариант, предложенный в протоколе: **новая авторизация — новый request ID.** Generation, в которой изменился только локатор, получает `Rejected/AuthorizationLocatorChanged` (R5). Прежний Operation, если он не dispatched, отменяется (`Cancelled`): текущее desired state CR больше не указывает на ту авторизацию, по которой он принят. Dispatched Operation доводится только до классификации. Истечение `notAfter` у поставленного в очередь Operation при перепроверке (§6.2) даёт Attempt `Cancelled` до маркера и отказ Operation `AuthorizationExpired`; нужен новый запрос.

Следствия: один Operation — ровно одна авторизация; `operation_authorizations` не нужна, достаточно полей `authorization_digest` и байтов envelope в `accepted_intents`. Исключение из правила ADR-G «один `IntentKey` — один Operation» не требуется.

Вариант К7 (обновление доказательства без нового Effect, редакция 2) отложен. Для него нужно определить, как новый envelope B получает собственный GuardDecision/AuthorizedCommand вместо решения, выданного по A, и доказать, что `Attempt.authorization_digest` не меняется после маркера. Возвращаться к нему — отдельным изменением контракта.

<a id="5-release-authorization-p02-p08"></a>

## 5. Разрешение Release (P02, P08)

ADR-G §4 (принято) требует проверяемую запись, привязанную к principal/release authority, exact revision, дайджест намерения, точной цели, `client_request_id` и транспорту; подпись коммита и Argo tracking не являются этим доказательством. P08 дополнительно требует сверки с CR UID/generation до dispatch.

<a id="51-формат--решение-кандидат-к4"></a>

### 5.1 Формат — [Решение-кандидат К4]

in-toto Statement/v1 в DSSE (как ADR-A, но отдельный `predicateType` `…/release-authorization/v1` и отдельный TrustDomain `release_authority` со своими эпохой/ротацией/отзывом). Тема: `artifact.digest`. Обязательные поля предиката: `principal`, `releaseAuthorityKeyID`, `authorizationLocator`, `sourceRevision`, `intentRevision` и `configRepository` (§5.1a), `specDigest`, `clusterIdentity`, `namespace`, **`resourceName`** (имя CR), `deploymentName`, `container`, `clientRequestID`, `transportProfile`, `notAfter`, `action` (`deploy` | `decommission`). Необязательное поле `expectedDeploymentUID` — только для принятия существующего Deployment (§5.3).

**Почему UID и generation CR не входят в эту подпись.** Выбран одноэтапный формат, который выпускается до применения CR. UID присваивает API server при первом Create, generation — при изменении spec, поэтому в такой подписи их ещё нет. Двухэтапный формат (вторая подпись после Create над известным UID) возможен, но в первом профиле не выбран. Привязку к UID/generation делает доверенное хранилище в момент приёмки (§4.1), и она перепроверяется перед dispatch (§6.2).

**Главный** берётся из реестра ключей `release_authority`: `releaseAuthorityKeyID` отображается на зарегистрированного principal, и поле `principal` предиката обязано ему равняться. Principal не выводится из ServiceAccount Argo, автора коммита или аннотаций CR.

<a id="51a-ревизии-и-порядок-выпуска--решение-кандидат-к12"></a>

### 5.1a Ревизии и порядок выпуска — [Решение-кандидат К12]

Хэш Git-коммита зависит от tree, а значит от содержимого CR. Отсюда две самоссылки: CR в коммите R не может содержать R, и CR не может заранее содержать дайджест envelope, который подписывает R (запись дайджест меняет R). Перенос envelope в OCI вторую самоссылку не снимает, если дайджест пишется обратно в CR.

Поэтому:

1. `sourceRevision` — ревизия исходного кода приложения; известна до коммита, пишется в CR и в предикат.
2. `intentRevision` — коммит R конфигурационного репозитория `configRepository`, содержащий CR. В CR не пишется. Release authority подписывает его **после** создания R.
3. CR содержит только `authorizationLocator` — стабильный ID, выбранный до коммита. дайджест envelope в CR не пишется.
4. Порядок: автор создаёт R с CR → release authority получает R, независимо проверяет CR по пути `crPath` в R, вычисляет `specDigest` и подписывает связь R + `specDigest` + principal + точная цель + request ID + transport → envelope публикуется отдельно под `authorizationLocator` → Argo применяет CR из R.
5. Authorizer (§5.2) проверяет, что `specDigest` CR, прочитанного из API, равен подписанному. Это доказывает, что применено авторизованное **содержимое**, но не то, что Argo синхронизировал именно R: одинаковые байты не доказывают причинного происхождения. Сведения Argo о синхронизированной ревизии остаются данными (ADR-G §4). Доказательство происхождения конкретного sync — вне первого профиля.

Отклонение, которое нужно подтвердить владельцу: ADR-G §1 перечисляет в CR «идентификатор разрешённой ревизии» и «ссылку на проверяемую авторизацию». Здесь первая роль у `sourceRevision`, вторая у `authorizationLocator`, а ревизия конфигурации R находится только в подписанном предикате.

<a id="52-проверка-authorizer"></a>

### 5.2 Проверка Authorizer

Authorizer (логический компонент Controller, ADR 28.09 решение 4) до GuardDecision:

1. Получает байты envelope только через Guarded contact Effect §5.4; прямой сетевой доступ Authorizer запрещён. Envelope, чей `authorizationLocator` в предикате не совпал с локатором CR, → `Rejected/Unauthorized`.
2. Проверяет DSSE по закреплённому bundle `release_authority`, эпоху и отзыв ключа, `notAfter` по ClockPort.
3. Проверяет поля предиката по категориям, а не универсальным равенством с CR:
   - **сопоставляемые с CR** — точное равенство прочитанному CR и вычисленному значению: `specDigest`, `namespace` (= `metadata.namespace`), `resourceName` (= `metadata.name`), `clusterIdentity`, `deploymentName`, `container`, `clientRequestID`, `transportProfile`, `sourceRevision`, `authorizationLocator`, subject = `artifact.digest`; `action=deploy` для обычного CR;
   - **доверие и время** — `principal` и `releaseAuthorityKeyID` по реестру ключей `release_authority` (п.2, §5.1), `notAfter` по ClockPort;
   - **только в подписи** — `intentRevision` и `configRepository` проверяются по протоколу выпуска §5.1a (формат, `configRepository` из allowlist ControlDomain). С полем CR или аннотацией/status Argo они **не сравниваются**, и неподписанная аннотация их не подменяет;
   - `expectedDeploymentUID` — по §5.3.
4. В одной транзакции store записывает `accepted_intents` (§4.1) с `authorization_digest` и байтами envelope. Нарушение UNIQUE → R6/R7.

Любое расхождение → `Rejected/<причина>` до dispatch. Сохранённые байты envelope, а не повторно загруженные по ссылке, используются при перепроверке перед dispatch и попадают в предикат `VerifiedOutcomeAttestation` как дайджест.

<a id="53-recreate-и-перенос-binding--решение-кандидат-к3-уточнено"></a>

### 5.3 Recreate и перенос binding — [Решение-кандидат К3, уточнено]

Новый `cr.uid` всегда даёт новый Operation и требует новой авторизации (R7/R8). Продолжить управление Deployment, привязанным к удалённому CR, разрешено только одновременно при:

1. прежний CR удалён с `Retain`, в store записан `retained`, BoundTarget деактивирован;
2. новая авторизация содержит `expectedDeploymentUID`, равный UID из деактивированного binding (release authority явно разрешает принятие именно этого объекта);
3. свежий OwnedTargetSnapshot совпадает с деактивированным binding по cluster identity, UID, owner marker и контейнеру (I03).

Иначе цель классифицируется `Foreign` → `Rejected/TargetNotAdoptable`. `expectedDeploymentUID` при отсутствии Deployment → `Rejected` (ожидалось принятие, а цель отсутствует; неявный Create запрещён).

<a id="54-получение-envelope--отдельный-guarded-contact-effect--решение-кандидат-к11"></a>

### 5.4 Получение envelope — отдельный Guarded contact Effect — [Решение-кандидат К11]

AGENT-CONTEXT (протокол, п.4): любой outbound fetch или trust lookup — отдельный Guarded Effect с write-ahead Attempt и резервированием contact budget до сетевого I/O (I12, I15). Deploy Guard ждёт проверки авторизации, поэтому fetch проходит **собственный** минимальный Guard-цикл, а не deploy Guard:

1. Watch adapter регистрирует в store Operation вида `FetchReleaseAuthorization` с ключом `(control_domain_id, authorization_locator)`; повтор события не создаёт второй.
2. Fetch Guard допускает запрос, только если `authorization_locator` отображается по allowlist ControlDomain на точную location (реестр/репозиторий/путь) и маршрут. Произвольный URL из CR не принимается. Проверяется contact budget ControlDomain и Placement.
3. Attempt резервирует budget и пишет `may_have_been_sent` до I/O.
4. Adapter делает ровно один запрос. Redirect за пределы allowlist, смена маршрута и скрытый повтор запрещены; любой из них — отказ Attempt. тайм-аут или обрыв после маркера — неопределённый исход (запрос мог уйти): по I14 и FSM 09 новый Attempt того же fetch Effect допустим только после протокольного NO_EFFECT; свежий Guard и свободный budget его не заменяют. Отдельный новый contact Effect — только по явному правилу планирования с собственным расходом budget, без объявления прежнего исхода NO_EFFECT.
5. Полученные байты сохраняются с sha256; дальше проверка в §5.2 идёт офлайн. Trust bundle `release_authority` закреплён локально; его обновление — отдельная процедура SecurityOperator, не сетевой lookup в этом потоке.

Граница: fetch по данным непроверенного CR может расходовать contact budget — это риск доступности (как B12), не безопасности; budget не даёт одному CR исчерпать чужой Placement. Локальный кэш проверенного envelope не доказывает, что исходный fetch был ограничен; поэтому журнал fetch Attempt сохраняется. Маршрут fetch (отдельный маршрут control plane или `transport.profile` CR) — §9-Q11.

<a id="55-негативные-тесты-кандидаты"></a>

### 5.5 Негативные тесты (кандидаты)

Чужой principal; та же ревизия, другой target; тот же дайджест, другой `clientRequestID`; другой transport; другое имя CR; просроченный `notAfter`; отозванный ключ release authority; подписанный Git commit без release authorization; поддельная аннотация revision. Отдельно по SW01: авторизовать CR U1/G1, предъявить тот же payload для U2/G1 → R7; для U1/G2 с другим spec → R4; повтор события U1/G1 → R1, тот же Operation. По §5.4: locator вне allowlist → сетевого запроса нет; исчерпанный contact budget → fetch Attempt не резервируется; redirect на чужой хост → отказ без второго запроса.

<a id="6-удаление-prune-и-finalizer-p04"></a>

## 6. Удаление, prune и финализатор (P04)

финализатор `aprime.pipeline-tool.dev/lifecycle`.

<a id="61-закрепление-lifecycle-до-dispatch--решение-кандидат-к9"></a>

### 6.1 Закрепление lifecycle до dispatch — [Решение-кандидат К9]

Приёмка намерения и допуск к dispatch разделены. Operation проходит состояния `Accepted` → `LifecyclePinned` → (Effect/Attempt по FSM 09).

1. Транзакция store записывает Operation в `Accepted`. Такой Operation **не** может получить Attempt в `Reserved`.
2. Controller ставит финализатор JSON Patch'ем с операциями `test /metadata/uid` = `cr_uid` и `test /metadata/resourceVersion` = прочитанная версия.
3. Исход патча:
   - успех → транзакция store: `LifecyclePinned`, записать `pinned_resource_version`;
   - `409 Conflict` → re-read CR; если UID и `specDigest` прежние и `deletionTimestamp` пуст — повторить патч (ограниченно, с backoff); иначе применить R0 (с приоритетом), затем R3/R4;
   - `404 NotFound` или другой UID (`test` не прошёл) → Operation `Cancelled` (proof: запись отмены до dispatch, ни одного Attempt не зарезервировано);
   - `deletionTimestamp` уже установлен (API server запрещает добавить новый финализатор удаляемому объекту) → `Cancelled`.
4. Сериализацию pin, dispatch и очистки задаёт строка `cr_lifecycle(control_domain_id, cr_uid, state)` со state `pinning` | `pinned` | `releasing` | `released`. Pin, транзакция dispatch (§6.2) и очистка берут её `FOR UPDATE`. Dispatch требует `pinned`; pin невозможен из `releasing`/`released`.
5. Восстановление после отказа Controller между шагами 1 и 3 (патч мог пройти, запись `LifecyclePinned` потеряна). Сначала проверяется identity store (I16): при недоступном, пустом или чужом store никаких действий с финализатор, финализатор остаётся. Затем:
   - Operation для `cr_uid` в `Accepted`, финализатор есть, `deletionTimestamp` пуст → записать `LifecyclePinned` (возобновление);
   - Operation в `Accepted`, CR удаляется → одна транзакция: Operation `Cancelled`, `cr_lifecycle` → `releasing`; только после коммита снять финализатор, затем `released`;
   - Operation для `cr_uid` в проверенном store действительно нет → транзакция создаёт `cr_lifecycle` в `releasing` (что запрещает последующий pin/accept для этого `cr_uid`), затем финализатор снимается. Очистка никогда не выводится из пустой выборки в непроверенном store.

Альтернатива: ставить финализатор до записи Operation. Отвергается: финализатор тогда может появиться у CR, который Authorizer отвергнет, и появляется ещё одна ветка очистки.

<a id="62-транзакция-dispatch-и-отмена"></a>

### 6.2 Транзакция dispatch и отмена

Перед транзакцией dispatch Controller читает CR через Observe-сессию: UID = `cr_uid`, `deletionTimestamp` пуст, собственный финализатор присутствует, `specDigest` текущей generation = дайджест Operation. Несовпадение → Attempt `Reserved → Cancelled`, dispatch не начинается. Это чтение — дополнительная проверка, а не сериализация: удаление CR после него возможно. Сериализацию между отменой и dispatch задаёт только блокировка строки Operation.

Переход Attempt `Reserved → Executing` (запись `may_have_been_sent`, I12) выполняется в одной транзакции, которая:

1. берёт `SELECT … FOR UPDATE` строк `cr_lifecycle` и Operation и проверяет: `cr_lifecycle.state = pinned`, `LifecyclePinned`, `cancel_requested = false`, Operation не superseded;
2. проверяет scope/epoch/lease (§7, п.4) и отсутствие активного `placement_hold` (§7, C5);
3. перепроверяет сохранённый envelope по текущему эпоха доверия `release_authority` и `notAfter` по ClockPort; истёкший → Attempt `Reserved → Cancelled/AuthorizationExpiredBeforeDispatch`, отозванный → `Reserved → Cancelled/AuthorizationRevokedBeforeDispatch` (FSM 09 не допускает `Reserved → Denied`); маркер не пишется, Operation получает отдельный отказ `AuthorizationExpired`/`AuthorizationRevoked`, повтор — только новый request ID; **[ред. 5.3, кандидат К14, не принят]** Запас срока действия. Истёкшим для этой проверки считается и envelope, у которого `notAfter − t < validity_margin`, и GuardDecision, у которого срок действия минус `t` меньше `validity_margin`; `t` — время ClockPort в этой транзакции. Исход тот же: `Reserved → Cancelled/AuthorizationExpiredBeforeDispatch` (или отказ GuardDecision по его протоколу), маркер не пишется. `validity_margin` > ожидаемого времени от записи маркера до use-site gate PEP (§6.2) и задаётся профилем, не Executor. Назначение — только **доступность**: реже возникает ветка «маркер записан, PEP отказал по сроку», после которой hold по C5 до B3 снять нечем. Запас **не** исключает истечения между маркером и PEP (пауза, GC, crash, рассинхронизация часов), **не** является proof для C5 и не позволяет снимать hold по слову Executor; PEP сохраняет собственную проверку срока без запаса. Источник `t` и согласование с часами БД — открытый B13; до его решения кандидат не принимается.
4. только затем пишет `may_have_been_sent` с `dispatch_epoch`, `authorization_digest` и дайджест AuthorizedCommand и создаёт `placement_hold` (§7). После записи эти поля Attempt неизменны.

После записи маркера Executor PEP выполняет **полный use-site gate** принятого протокола (AGENT-CONTEXT, протокол п.10, «компрометация ключа», проверка подписи Witness у PEP; I07, I09–I11, I21, I31), а не только проверку epoch:

- AuthorizedCommand связан с точными дайджест плана, session, precondition и `authorization_digest` этого Attempt;
- GuardDecision не истёк по ClockPort, часы доверены;
- capability MutateOwned и cluster identity сессии совпадают с планом;
- scope/holder/lease/epoch актуальны (§7 п.4 без записи);
- ArtifactAuthorization и эпоха доверия доменов `artifact`, `release_authority`, `witness` текущие, ключи не отозваны;
- для Update — подпись Witness evidence существующего binding независимо проверена PEP по закреплённому bundle; запись `valid` в БД недостаточна.

Если PEP отказывает уже после маркера, Attempt не объявляется `FailedNoEffect` по слову самого Executor: он проходит обычную классификацию (Verifying/Indeterminate/Reconciling), как любой Attempt с `may_have_been_sent`.

Отмена (удаление CR, R3/R4/R5) — транзакция, которая берёт ту же блокировку и ставит `cancel_requested = true`:

- если ни у одного Attempt нет `may_have_been_sent` → Operation и Attempt в `Reserved` → `Cancelled`;
- если есть → отмена запрещает только **новые** Attempt; текущий проходит Verifying/Indeterminate/Reconciling по FSM 09. Уже ушедший Kubernetes-запрос не отзывается задним числом; Kubernetes fencing не обещается (I17).

<a id="63-удаление-cr"></a>

### 6.3 Удаление CR

| `deletionPolicy` | При удалении CR (в т.ч. Арго Прюн? | Снятие финализатор |
|---|---|---|
| `Retain` (по умолчанию) | Отмена по §6.2. После классификации всех Attempt: в store Operation → `retained`, BoundTarget деактивируется (Deployment остаётся, owner marker остаётся). | После записи `retained` и терминального исхода или `AttentionRequired` для каждого Attempt с `may_have_been_sent`. `AttentionRequired` не снимает финализатор автоматически (§9-Q6). |
| `Decommission` | Отдельный Guarded Effect `Delete` (Delete — FUTURE/OUT в THESIS, AGENT-CONTEXT) требует **отдельной** release authorization с `action=decommission`; без неё → `AttentionRequired`, Deployment не удаляется. | После verified absence (ObservationWitness) или операторской процедуры. |

Prune сам по себе полномочий не даёт (ADR-G §3). Для THESIS допустим только `Retain`; `Decommission` в v1alpha1 схема принимает, но Controller всегда отвечает `AttentionRequired/DecommissionUnsupported` — **[Решение-кандидат К5]**, чтобы формат CR не менять позже.

Prune до закрепления финализатор (API server удалил CR сразу) → watch видит удаление или следующий шаг получает NotFound → Operation `Cancelled` по §6.1 п.3. Отсутствие CR сейчас не является доказательством NO_EFFECT для уже dispatched Attempt: такого Attempt в этом сценарии нет по построению, потому что dispatch требует `LifecyclePinned`.

<a id="7-scope-lease-epoch-cas-p03-i12-i16-i17-i24--решение-кандидат-к6-уточнено"></a>

## 7. Scope, аренда, epoch, CAS (P03, I12, I16, I17, I24) — [Решение-кандидат К6, уточнено]

Ключи (ADR-G «Масштабирование», принято; ARCHITECTURE-REPORT §4/§9):

- `ControlDomain` — административная область: одна установка A′, её trust bundles и store UUID (I16). THESIS: 1. работник получает `control_domain_id` из конфигурации и сверяет с store при старте.
- `Placement` — `(clusterIdentity, namespace, deploymentName)`; одна точная цель. Уникален в ControlDomain. **[ред. 5.10]** `clusterIdentity` — физический кластер (§2.1), поэтому одна цель, доступная по двум адресам, — один Placement.
- `CoordinationScope` — единица, за которую конкурируют работник. v1alpha1: ровно один Placement на scope (К6), переназначается весь scope.

Эскиз таблиц (TARGET, не миграция; синтаксис PostgreSQL 16):

```sql
control_domains(
  control_domain_id uuid primary key,
  store_uuid uuid not null unique);

coordination_scopes(
  control_domain_id uuid not null references control_domains,
  scope_id uuid not null,
  epoch bigint not null default 0,          -- растёт при каждом claim
  holder_worker_id text,                    -- NULL = свободен
  lease_expires_at timestamptz,             -- время БД (clock_timestamp), не worker
  version bigint not null default 0,        -- CAS
  primary key (control_domain_id, scope_id),
  check ((holder_worker_id is null) = (lease_expires_at is null)));

physical_clusters(                          -- [ред. 5.11] удостоверенная регистрация, родитель gate (§2.1)
  control_domain_id uuid not null references control_domains,
  physical_cluster_id uuid not null,        -- выдаёт регистрация; не hash endpoint/roster
  cluster_identity text not null unique,    -- [ред. 5.13] RG-02, вычисляется один раз, неизменна
  state text not null default 'active'
    check (state in ('active', 'retired')), -- [ред. 5.13] RG-08; строка не удаляется
  primary key (control_domain_id, physical_cluster_id));

placements(
  control_domain_id uuid not null,
  placement_id uuid not null,
  scope_id uuid not null,
  physical_cluster_id uuid not null,        -- [ред. 5.11] вместо cluster_identity text
  namespace text not null, deployment_name text not null,
  primary key (control_domain_id, placement_id),
  foreign key (control_domain_id, scope_id)
    references coordination_scopes (control_domain_id, scope_id),   -- C2
  foreign key (control_domain_id, physical_cluster_id)
    references physical_clusters,           -- [ред. 5.11]
  unique (control_domain_id, physical_cluster_id, namespace, deployment_name),  -- C3
  unique (control_domain_id, scope_id));    -- C4: К6, один Placement на scope
```

Требуемые ограничения новой схемы:

- **C1** Все таблицы Operation/Effect/Attempt/binding/budget несут `control_domain_id` и ссылаются составным FK `(control_domain_id, placement_id)`; одиночные FK на `placement_id` или `scope_id` запрещены.
- **C2** Составной FK `placements → coordination_scopes` не позволяет Placement ссылаться на scope другого ControlDomain.
- **C3** Одна точная цель — один Placement в ControlDomain. **[ред. 5.11]** Цель задаётся UUID зарегистрированного физического кластера, а не строкой `target.clusterIdentity` из CR: CR-значение сначала разрешается через удостоверенную регистрацию (§2.1), и только результат идёт в ключ. Иначе два строковых представления одного кластера дали бы два Placement на одну цель. **[ред. 5.13]** Каноническая строка — RG-02 (`physical_clusters.cluster_identity`), выдача UUID — RG-01. Новая работа принимается только для регистрации в состоянии `active`; перевод в `retired` — при закрытом gate и доказанном завершении late-set, под блокировкой gate (RG-08). `roster_version` и `cluster_generation` (К22/К23) хранятся не здесь, а в строке gate этого кластера: их повышение и сверка при consume идут под одной exclusive блокировкой этой строки, как в SQL-ядре gate. Полный roster, основание и actor — в журнале только на добавление (К21). Здесь — неизменяемая идентичность и состояние регистрации.
- **C4** (К6) Один Placement на scope; снимается при шардинге с группировкой.
- **C5** **[К10]** `placement_holds(control_domain_id, placement_id, attempt_id, created_at, released_at, release_proof_ref)` с частичным уникальным индексом `(control_domain_id, placement_id) WHERE released_at IS NULL`. Hold создаётся в той же транзакции, что и `may_have_been_sent` (§6.2 п.4), и снимается не по состоянию Attempt, а только типизированным основанием:
  - `Succeeded` с действительным Witness evidence → hold снят; binding обновлён;
  - `FailedNoEffect` с протокольным NO_EFFECT → hold снят; разрешён новый Attempt **того же** Effect через новый Guard;
  - `ReconciledAbsent` → разрешён только **новый** Plan/Effect через Guard, same-Effect retry запрещён (FSM 09). **[ред. 4]** Одно свидетельство текущего отсутствия hold **не** снимает: оно не исключает позднее применение запроса этого или более раннего Attempt (I17). Hold снимается так же, как после `AttentionRequired`, если нет отдельного **доказательство завершения**. Completion proof — проверенный окончательный ответ сервера, связанный с этим физическим Attempt (B09), при отсутствии других потенциально поздних Attempt этого Placement. Одного состояния `Verifying` или сохранённого Receipt недостаточно. С completion proof hold снимается после свежего Witness evidence по новому challenge, без операторской развязки. Условное правило B3 ([`DRAFT-ADR-implementation-SecureWorkload-2026-10-01.md`](../../../../handoff/ARCHIVE.md#draft-adr-implementation-secureworkload-2026-10-01.md)) может заменить это требование только после прохождения его gates, включая B08;
  - `AttentionRequired` — держи **остаётся**. Снимает его только запись операторской развязки SecurityOperator (§9-Q6), содержащая свежее Witness evidence текущего состояния цели, полученное по новому challenge после запроса развязки. **[ред. 4]** Кроме того, развязка требует ссылку на проверяемый completion/stop proof для всех потенциально поздних Attempt этого Placement. Принципал оператора и причина таким proof не являются. Пока протокол такого proof не определён и условное правило B3 не включено, hold не снимается. Это ограничение доступности принято осознанно (Q6). Развязка не меняет вердикт Attempt и не превращает UNKNOWN в NO_EFFECT; после неё разрешён только новый Plan/Effect по свежему чтению через Guard. Истечение deadline hold не снимает. Именно hold, а не список состояний, сериализует R3.
- **C6** `effect_attempts.dispatch_epoch` NOT NULL при `may_have_been_sent`; epoch не изменяется после записи.
- **C7** `accepted_intents` UNIQUE по `(control_domain_id, client_request_id)` и `(control_domain_id, authorization_digest)` (К8).

Протокол (единые имена полей):

1. **Claim**: `UPDATE coordination_scopes SET holder_worker_id=$w, epoch=epoch+1, lease_expires_at=clock_timestamp()+$ttl, version=version+1 WHERE control_domain_id=$d AND scope_id=$s AND version=$v AND (holder_worker_id IS NULL OR lease_expires_at <= clock_timestamp()) RETURNING epoch, version`. Нет строки → не владелец. Повторный claim тем же работник после истечения собственного аренда тоже даёт новый epoch.
2. **возрождать**: `… SET lease_expires_at=clock_timestamp()+$ttl, version=version+1 WHERE control_domain_id=$d AND scope_id=$s AND holder_worker_id=$w AND epoch=$e AND lease_expires_at > clock_timestamp()`. Epoch не меняется. Нет строки → аренда потерян: работник прекращает работу по scope и может только снова пройти claim. Renew каждые ≤ `$ttl/3`.
3. **Release**: `holder_worker_id=NULL, lease_expires_at=NULL, version=version+1` при том же условии, что renew. Epoch не меняется.
4. **Каждый переход** Operation/Effect/Attempt в scope выполняется в транзакции с `SELECT … FROM coordination_scopes WHERE control_domain_id=$d AND scope_id=$s AND holder_worker_id=$w AND epoch=$e AND lease_expires_at > clock_timestamp() FOR SHARE`; нет строки → откат. Для перехода `Reserved → Executing` дополнительно `lease_expires_at - clock_timestamp() >= $dispatch_margin`, где margin больше максимального времени I/O запроса Executor (иначе запрос уйдёт после истечения аренда).
5. **Исполнитель PEP** непосредственно перед отправкой выполняет полный use-site gate §6.2, включающий проверку п.4 без записи.
6. **После claim** (включая повторный claim тем же работник) новый владелец сначала находит Attempt с `may_have_been_sent`, `dispatch_epoch < epoch` и без терминального исхода и классифицирует их через ObservationWitness/reconciliation; повтор того же Effect только после протокольного NO_EFFECT (I14). слепой повтор запрещён.
7. Честная граница (I17): аренда не ограждает уже отправленный Kubernetes-запрос; старый владелец мог отправить запрос до потери аренда. Защита от последствий — UID/resourceVersion precondition (I05), C5 и reconciliation, а не аренда.
8. I24: переназначение scope = claim с ростом epoch; старый epoch не проходит п.4 → одновременное право мутации двух владельцев невозможно на стороне store.

Время аренда берётся из `clock_timestamp()`, а не `now()`/`statement_timestamp()`, чтобы долгая транзакция не проверяла аренда по моменту своего начала. Расхождение с ClockPort и граница `expires_at` — открытый B13.

Негативные тесты (кандидаты для новой SQL-базы, одноразовая PostgreSQL): два работник делают claim одновременно → ровно один; устаревший `version` → claim отклонён; просроченный аренда у живого работник → его переход и renew отклонены; повторный claim тем же работник → новый epoch, прежние Attempt классифицируются; Placement со scope другого ControlDomain → нарушение FK; второй dispatched Attempt на тот же Placement → нарушение C5; crash после `may_have_been_sent` → новый владелец не делает dispatch до классификации; повтор watch event → нет второго Operation.

<a id="8-сводная-таблица-случаев-sw01sw04"></a>

## 8. Сводная таблица случаев (SW01–SW04)

Состояния Attempt — по FSM `diagrams/09-effect-attempt-state.mmd`. «Отсутствует сейчас» (`CurrentAbsenceObserved`) никогда не читается как NO_EFFECT (I14).

| Случай | Ожидаемый исход | Operation / Attempt | Условие dispatch |
|---|---|---|---|
| Повтор event U1/G1 | тот же Operation (R1) | без изменений | прежнее |
| Тот же payload на U2 (recreate/копия) | `Rejected/AuthorizationReplay` (R7) | нового Operation нет | запрещён |
| U1/G2, другой spec, тот же request ID | `Rejected/RequestIDReuse` (R4) | прежний: не dispatched → `Cancelled`; иначе классификация | запрещён |
| U1/G2, новый request ID и авторизация | новый Operation (R3) | прежний не dispatched → `Cancelled` | `LifecyclePinned` + C5 + scope/epoch |
| U1/G2, сменился только локатор | `Rejected/AuthorizationLocatorChanged` (К7′) | прежний: не dispatched → `Cancelled`; иначе классификация | запрещён |
| Удаление при прежней generation | R0 имеет приоритет над R2 → §6 | как при удалении | запрещён для не dispatched |
| Crash после патча финализатор до `LifecyclePinned` | возобновление по §6.1 п.5 | Operation `Accepted` → `LifecyclePinned` или `Cancelled` | только после `pinned` |
| Два recovery работник: один pin/dispatch, другой cleanup | сериализация `cr_lifecycle FOR UPDATE` | финализатор не снимается, пока Operation способен к dispatch | `cr_lifecycle.state = pinned` |
| После маркера отозван ключ / истёк GuardDecision / подложный `valid` в БД | PEP отказывает (§6.2) | Attempt классифицируется, не `FailedNoEffect` по слову Executor | ноль мутаций после отказа; ушедший запрос не отзывается |
| A: `AttentionRequired`, затем новый запрос B на тот же Placement | B принят, но dispatch ждёт | hold A активен | только после операторской развязки со свежим Witness evidence (C5) |
| A: тайм-аут → Reconciling → `ReconciledAbsent`, затем запрос B | B принят, но dispatch ждёт | hold A активен: текущее отсутствие не исключает поздний Create A | после completion proof (B09) или операторской развязки, затем свежее Witness evidence по новому challenge (C5, ред. 4) |
| Locator вне allowlist / budget исчерпан | fetch не выполняется (§5.4) | fetch Attempt не резервируется | deploy Operation не создаётся |
| Prune до установки финализатор | `Cancelled` (§6.1) | Attempt не резервировался | никогда не наступает |
| Prune после финализатор, Attempt в `Reserved` | `Cancelled` (§6.2) | Operation `Cancelled`, затем `retained`, финализатор снят | запрещён |
| Prune после `may_have_been_sent` | классификация, затем `retained` | Attempt: Verifying/Indeterminate/Reconciling → терминал или `AttentionRequired` | новых Attempt нет; финализатор держится до исхода |
| Истёк аренда у работник | переходы отклонены (§7 п.4) | Attempt без изменений; после claim — классификация по п.6 | только новый epoch и только после классификации |
| Placement/Operation другого ControlDomain | нарушение FK C1/C2, отказ транзакции | не создаётся | запрещён |
| Отозван ключ `release_authority` или истёк `notAfter` после `Reserved`, до маркера | отказ при перепроверке §6.2 п.3 (I21) | Attempt `Reserved → Cancelled` с типизированной причиной, маркера нет; Operation — отказ `AuthorizationRevoked`/`AuthorizationExpired`, не оживает; повтор — новый request ID (К7′) | запрещён |
| Fetch: тайм-аут после маркера | исход fetch неопределён (§5.4) | новый Attempt того же fetch Effect не создаётся | только после протокольного NO_EFFECT |

<a id="9-рекомендации-по-решениям-и-открытые-вопросы"></a>

## 9. Рекомендации по решениям и открытые вопросы

Принятые требования (не решаются здесь): Argo применяет только CR, dedup-ключ ADR-G, release authorization ADR-G §4, `Retain` по умолчанию, lease/epoch/CAS в PostgreSQL, FSM 09, I01–I31.

| Решение | Рекомендация | Альтернатива |
|---|---|---|
| К1 / Q1 | Принять: A′ создаёт Deployment целиком и в v1alpha1 обновляет только образ | К1′ — отвергнута (§1) |
| К2 / Q2 | Принять: CR в пространство имён цели | кросс-пространство имён цель — FUTURE, отдельный ADR |
| К3 / Q5 | Принять в редакции §5.3 (`expectedDeploymentUID`) | запретить перенос: после recreate только ручная операторская процедура |
| К4 / Q4 | DSSE `release-authorization/v1` в отдельном хранилище, находимом по `authorizationLocator` (OCI-репозиторий или отдельный репозиторий авторизаций); выпускает отдельная CLI release authority с собственным ключом (в стенде — файл-ключ владельца, в production — KMS). OCI referrers — только транспорт и поиск, не доказательство | тот же коммит, что и CR, невозможен (§5.1a) |
| К5 | Принять | — |
| К6 / Q7 | Принять: один Placement на scope; production gate «два workloads, две реплики» — два scope, выполним | группировка Placement в scope при числе целей, где стоимость claim заметна; тогда C4 снимается |
| К7′ / Q10 | Принять для первого профиля (рекомендация протокола): новая авторизация — новый request ID (§4.3) | К7 — позже отдельным изменением контракта |
| К10 | Placement hold, снимаемый только типизированным основанием (§7, C5) | состояние-ориентированный индекс редакции 2 — отвергнут: освобождал Placement при `AttentionRequired` |
| К11 | Fetch авторизации — отдельный Guarded contact Effect (§5.4) | авторизация передаётся в CR inline — ограничено размером объекта и снова вводит самоссылку |
| К12 | `sourceRevision` в CR, `intentRevision` только в подписи, стабильный `authorizationLocator` (§5.1a) | двухэтапная подпись после Create |
| К8 | Request ID одноразов в ControlDomain | уникальность по `(cr_uid, client_request_id)` — слабее, replay на другой CR отсекается только сравнением полей |
| К9 | Operation `Accepted` → финализатор → `LifecyclePinned` → Отправка | финализатор до записи Operation — отвергнута (§6.1) |
| К14 (ред. 5.3, кандидат) | Запас срока действия envelope и GuardDecision при записи маркера (§6.2 п.3); только мера доступности, не proof | без запаса — каждый PEP-отказ по сроку после маркера оставляет hold до операторской процедуры с completion/stop proof |
| К13 (ред. 5) | POST Create → условная миграция managedFields `Update→Apply` с `remove f:spec/f:replicas` только при наличии (ред. 5.1) → полный SSA Update (§1) | SSA Create — нарушает I04; POST + strategic-merge PATCH — сервер не обнаружит чужого владельца поля; POST + минимальный Apply — самоконфликт (D1) |
| К15 (ред. 5.4, принят 08.10.2026) | В целевых пространство имён нет mutating admission на `apps/v1 deployments` CREATE/UPDATE, **[ред. 5.13]** включая подресурсы `scale` и `status` (§1); проверка профиля — кандидаты пп.2–6 P\*; **[ред. 5.5]** второе основание: нарушение снимает и fencing Update по UID/RV (A-07, A-13) | допустить mutating admission — нужен отдельный wire-тест Update после серверной мутации, до него I01/I02 не утверждаются |
| К16 (ред. 5.5, принят 15.10.2026) | Права на mutating и validating admission-объекты — только у принципала вне runtime A′ (§1, п.3 P\*) | без ограничения: любой writer cluster-scoped admission-объектов незаметно для A′ снимает точность области мутации и fencing Update |
| К15, правило проверки (ред. 5.7, принято 15.10.2026) | Mutating-объект на Deployment CREATE/UPDATE исключается из целевых пространство имён только по `kubernetes.io/metadata.name` или rules без deployments (§1, AR-02) | без правила профиль не квалифицируется |
| К17 (кандидат, отложен 15.10.2026) | Права на влияющие зависимости профиля (метки пространство имён, params, авторизация) — у принципала К16 | до решения первый профиль исключает такие зависимости (К18) |
| К18 (ред. 5.7, принят 15.10.2026) | Первый профиль: политики и webhook на K13 без CEL `authorizer`, `namespaceObject` и params (§1) | удерживать эти зависимости через К17 и аттестацию — сложнее проверять, отложено |
| К19 (ред. 5.7, принят 15.10.2026) | Внеплановая смена профиля — incident SuspendedUntrusted без автоматического возобновления (§1) | без принятой реакции основание стабильности для B3 не принимается |
| К20 (ред. 5.8, принят 15.10.2026) | Смена admission только после доказанного завершения late-set и при continuity statement (процедура ред. 3, §1); при UNKNOWN плановая смена невозможна | совместимость P1 со старым late-set или независимый stop/fencing — будущие варианты |
| К21 (ред. 5.12, принят 16.10.2026) | Roster — запись под отдельной платформенной ролью без подписи, журнал только на добавление под gate lock; роль не выдаётся runtime A′ | подписанный roster — кандидат следующего профиля (нет ключевого контура, B13, I32) |
| К22 (ред. 5.12, принят 16.10.2026) | Несовпадение UID/TLS/поколения — incident; объявленное новое поколение — новая квалификация, перепроверка привязок, отказ неиспользованных и классификация потреблённых marker | UID и TLS без поколения от платформы не ловят восстановление etcd и клоны; необъявленное восстановление не обнаруживается |
| К23 (ред. 5.12, принят 16.10.2026) | Смена roster без смены и перезапуска экземпляров — CAS под gate lock с `roster_version`, отказ marker прежней версии, сверка версии в `ConsumeDispatchUse`; иначе К20/К19 | без сверки при consume marker старого маршрута успевают потребить до отказа |
| К24 (ред. 5.13, принят 16.10.2026) | Компонент A′ при несовпадении кластера может только приостановить gate: отдельная роль, одна процедура `suspend_untrusted`, типизированное наблюдение, без CAS; открывает только platform-роль после квалификации (§1) | без права приостановки runtime, увидевший несовпадение, вынужден был бы получить роль platform с правом менять roster (нарушение К21) |

Открытые вопросы (нужно решение до CRD-кода):

- **Q3**: список разрешений `workload.template`. Предложение ведущего: разрешить метки/аннотации pod (кроме префикса A′), контейнеры с `name`, `command`, `args`, `ports`, `resources`, probes, `env` со значением или `configMapKeyRef`/`secretKeyRef` того же пространство имён, тома `configMap`/`secret`/`emptyDir`; запретить `hostPath`, `hostNetwork`/`hostPID`/`hostIPC`, `privileged`, `allowPrivilegeEscalation: true`, добавленные capabilities, `serviceAccountName` кроме заданного политикой, образы без дайджест. Это граница мутации: решает владелец/ведущий, не Copilot.
- **Q6**: операторская процедура при `AttentionRequired`. Набросок: отдельный principal SecurityOperator, команда с причиной записывает решение в store; финализатор снимает Controller только после этой записи, никогда не `kubectl edit`. Нужен отдельный документ.
- **Q8**: имя группы API и префикс меток/аннотаций — нужен домен, которым владеет владелец проекта.
- **Q9**: подтвердить К12 — разделение `sourceRevision` (в CR) и `intentRevision` (только в подписи) и отклонение от буквального перечня полей ADR-G §1 (§5.1a).
- **Q10**: К7′ для первого профиля (рекомендуют автор протокола и рецензент).
- **Q11 (новый)**: маршрут fetch авторизации — отдельный маршрут control plane ControlDomain или выбранный `transport.profile` CR; fallback в обоих случаях запрещён.

<a id="10-трассировка-к-воротам"></a>

## 10. Трассировка к воротам

| Ворота | Где закрывается контрактом | Чем проверять |
|---|---|---|
| P01 | §3, К1, К13 | добрый + настоящий Арго, самовосстанавливающийся B08 live (`conformance/kubernetes`, стенд `scripts/b08-disposable-stand.sh`) с отдельными случаями К13 |
| P02 | §5 | Блок (авторизатор) + энвтест |
| P03 | §4, §6.2, §7 (C5, К10) | SQL concurrency tests + envtest с двумя managers |
| P04 | §6 | envtest: delete с Retain/Decommission, prune до/после финализатор |
| P05 | §7 (ключи), вне контракта — эксплуатация | нагрузочный профиль, после core |
| P08 | §4.1, §5, §5.1a | unit на каждое поле предиката + SQL тест UNIQUE К8 |
| P09 | §2.2, §3 | envtest: stale observedGeneration; посторонний manager |
| I01–I05, I18–I20 | §2.1, §3, §4, §5.3 | как в AGENT-CONTEXT |

<a id="11-что-этот-документ-не-утверждает"></a>

## 11. Что этот документ **не** утверждает

Не описывает реализацию; никакой код, CRD или SQL из него не создан и не проверен. **[ред. 5.13]** Изолированное SQL-ядро gate (`0e9b83d`) реализует часть К20–К23 по спецификации gate/store на синтетических предпосылках; оно не реализует этот контракт (CRD, Controller, Operation/Effect, Placement §7). Перечисленные негативные сценарии — кандидаты, не выполненные тесты. Поведение §6 (финализатор, NotFound, `deletionTimestamp`, JSON Patch `test`) — гипотеза о реализации до envtest. Не доказывает идентичность кластера (требуется регистрация по I06). Не обещает exactly-once и fencing Kubernetes API (I17). Не заменяет ADR: принятые решения-кандидаты должны быть внесены в ADR или отдельный ADR владельцем.

[Исходный документ](../../../../handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md)

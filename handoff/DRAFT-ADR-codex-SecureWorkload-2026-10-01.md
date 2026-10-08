# Проект ADR: первый профиль SecureWorkload и release authorization

Дата: 01.10.2026; редакция 2 — ответ на A1–A6, редакция 3 — ответ на B1–B3;
редакция 4 — 02.10.2026, синхронизация К13 с контрактом 5.2 и принятым kind-срезом,
ссылка на отдельный план B3 gates; редакция 5 — 02.10.2026, ответ AV4-01…03:
неокончательные ответы, admission TOCTOU и доступность после PEP denial.
Автор: Codex.
Статус: **ПРЕДЛОЖЕНО; TARGET, проект целиком не принят, runtime не реализован**.
К13 отдельно принят владельцем; TESTED wire-пробы описаны в §4 и не доказывают
остальные свойства проекта. Собственный срез Codex; контракт и ответы Claude
не изменяются. Основание: ADR-G от 29.09, ADR-A от 29.09, ADR от 28.09,
AGENT-CONTEXT и контракт редакции 5.2 (`0c451258…`). Этот проект предназначен
для содержательного ревью Claude и решения владельца. Он не меняет статус
существующих ADR. История: [ответ A1–A6](REVIEW-RESPONSE-codex-adr-draft-2026-10-01.md);
разбор Q6/К10: [ответ B1–B3](REVIEW-RESPONSE-codex-adr-draft-v2-2026-10-01.md).

## 1. К12: предлагаемое уточнение ADR-G

В ADR-G §1 предлагается явно назвать поля выпуска: **sourceRevision исходного кода приложения и стабильный authorizationLocator**. Точная ревизия конфигурационного репозитория **intentRevision вместе с configRepository находится в отдельной подписанной release authorization**, выпущенной после создания соответствующего commit. Locator выбирается до commit и не зависит от будущего digest envelope. Digest envelope в CR не записывается; полученные bytes/digest закрепляются при приёмке в authoritative store.

Предлагаемый текст для смысла ADR-G §4: release authority подписывает связь controlDomainID, principal, sourceRevision, configRepository/intentRevision, canonicalizationVersion/specDigest, artifact digest, exact target, clientRequestID, transportProfile, action, authorizationLocator и notAfter. Проверенная подпись авторизует содержимое и указанный контекст. Совпадение specDigest применённого CR с подписанным не доказывает, что конкретный Argo sync происходил из указанного commit. Данные Argo не заменяют release authorization.

Это предложение изменяет перечень CR-полей и уточняет exact Git revision. Граница полномочий Argo, Guard, Executor и ObservationWitness остаётся заданной принятыми ADR; CRD и SQL из проекта не создаются.

## 2. Порядок выпуска, приёмки и использования

1. Автор задаёт новый clientRequestID, sourceRevision и stable authorizationLocator и создаёт конфигурационный commit R с CR.
2. Отдельный release issuer получает R из зарегистрированного configRepository, независимо читает нужный CR по crPath и проверяет exact target, namespace, закрытый allowlist spec/template, artifact authorization и выбранный transport. controlDomainID берётся из доверенной конфигурации выпуска, связанной с зарегистрированным store, а не из непроверенного CR. crPath — вход issuer; эта редакция не добавляет его в CR или обязательный предикат.
3. Issuer вычисляет specDigest по общей версионированной функции §3.1 и выпускает detached DSSE authorization с intentRevision=R, controlDomainID и canonicalizationVersion. Envelope публикуется отдельно, без изменения CR или R.
4. Argo применяет CR. Fetch проходит собственные Guard, allowlist, route и contact budget; marker фиксируется до одного сетевого запроса. Обновления trust bundle здесь нет.
5. Authorizer проверяет сохранённые bytes envelope и поля по таблице ниже. Accepted intent атомарно закрепляет controlDomainID, CR UID/first generation, principal, canonicalizationVersion/specDigest, exact authorization bytes/digest и одноразовый request ID в ControlDomain.
6. Lifecycle pin предшествует Reserved. Dispatch и полный Executor PEP используют эту авторизацию и актуальные полномочия. Поля Attempt после marker неизменны. Истечение/отзыв до marker отменяет Reserved Attempt; после возможной отправки исход классифицируется по FSM 09.

Issuer — доверенная граница проверки Git-содержимого. Его подпись удостоверяет выбор содержимого, но не делает поле допустимым: Controller/Authorizer независимо повторяют Q3 и проверку exact scope, а Executor PEP проверяет допустимость точного плана и актуальные полномочия перед I/O. Authorizer не выводит config revision из Argo и не обязан делать неописанный сетевой Git lookup. Если позже требуется независимое доказательство содержимого R или происхождения конкретного sync, оно проектируется отдельным протоколом с собственным Guarded fetch.

## 3. Поле → ожидаемое значение → проверка

Таблица относится к обычному deploy и принятому pre-Create формату. Для decommission нужна отдельная авторизация и отдельная реализованная политика; первый профиль его не исполняет.

| Поле | Источник ожидаемого значения | Проверка |
|---|---|---|
| Statement type / payloadType / predicateType | Версия схемы и закреплённая policy | Точное назначение release authorization, не outcome attestation; DSSE проверяет подписанные bytes, а не пересобранный payload. URI predicateType уточняется вместе с Q8. |
| controlDomainID | Доверенная конфигурация worker и зарегистрированная пара ControlDomain/store UUID, сверенная с authoritative store (I16) | Обязательное подписанное поле; exact equality при приёмке и у PEP. Отсутствие, иной домен или несверенный store дают отказ. Значение из CR не задаёт ожидаемый домен. |
| subject.digest | `spec.artifact.digest` CR и ArtifactAuthorization | Exact digest; release signature не заменяет проверку полномочий на артефакт. |
| authorizationLocator | `spec.release.authorizationLocator` CR | Exact equality; locator разрешается trusted allowlist ControlDomain, не произвольным URL. |
| sourceRevision | `spec.release.sourceRevision` CR | Exact equality; связь source→artifact проверяет политика issuer/artifact provenance, одно равенство её не доказывает. |
| canonicalizationVersion | Закреплённая версия закрытого allowlist и функции C_v из §3.1 | Обязательное подписанное поле; точная поддерживаемая версия у issuer, Authorizer и PEP. Неизвестная версия даёт отказ, без перебора старых версий. |
| specDigest | SHA-256 от JCS(C_v(spec)) по §3.1, без authorizationLocator | Exact equality после строгой проверки полей и общего defaulting; clientRequestID включён. Неизвестные поля не отбрасываются ради совпадения digest. |
| namespace / resourceName | `metadata.namespace` / `metadata.name` CR | Exact equality; это namespace и имя CR, не Deployment UID. |
| clusterIdentity | `spec.target.clusterIdentity` CR и enrolled Observe/MutateOwned sessions | Exact equality и независимая проверка identity сессий. Context name не является identity. |
| deploymentName / container | `spec.target.deploymentName` / `spec.target.container` | Exact equality и exact-scope plan; позднее — свежая проверка binding. |
| clientRequestID | `spec.request.clientRequestID` CR | Exact equality и UNIQUE в ControlDomain; replay/recreate не переиспользует авторизацию. |
| transportProfile | `spec.transport.profile` CR | Exact equality; доступность маршрута проверяет Guard, fallback запрещён. |
| principal / releaseAuthorityKeyID | Закреплённый registry TrustDomain release_authority | Допустимый purpose, key→principal, ControlDomain/target policy, trust epoch и revocation. Argo ServiceAccount и Git author не источник principal. |
| notAfter | ClockPort и политика срока решения | Непросроченное значение и доверенные часы; повторная проверка перед dispatch/PEP. |
| configRepository | Allowlist repository identity в ControlDomain; вход issuer | Подписанное значение должно принадлежать allowlist. Формат identity фиксируется до schema/verifier; не выводить его из Argo status. |
| intentRevision | Commit R, независимо проверенный issuer | Подписанная exact revision, допустимый формат и политика issuer; не сравнивается с отсутствующим CR-полем или неподписанными данными Argo. |
| action | Тип авторизуемого use case | `deploy` для обычного CR; prune не означает `decommission`. |
| expectedDeploymentUID, если присутствует | Retained/deactivated binding и свежий OwnedTargetSnapshot | Exact UID/identity/owner/container и явное право принятия; отсутствующая цель не превращается в неявный Create. |
| authorization_digest (store/Attempt) | Exact bytes принятого envelope | Вычисляется при приёмке, сохраняется и связывается с AuthorizedCommand/Attempt; не меняется по новой выдаче locator. Это не поле CR. |
| cr_uid / first_generation (store) | Прочитанный API CR при приёмке | Store binding + повторная проверка текущего CR до marker; UID не выдумывается в pre-Create подписи. |

Подписанный controlDomainID ограничивает область использования envelope, включая случай одного ключа в двух разных доменах. Копии store с теми же UUID/controlDomainID этим не различаются: восстановление требует отдельного протокола отключения прежних writers и явного enrollment; одновременно работающие изолированные копии не получают Kubernetes fencing от подписи или lease. Это не доказательство глобального единственного владельца цели между независимыми установками (I17).

### 3.1 Закрытая канонизация и defaulting (A2)

Предлагаю `specDigest = sha256(JCS(C_v(spec)))`. C_v — одна pure-функция с закреплённой версией, общей для issuer, Authorizer и проверки плана у PEP. Она сначала проверяет исходное представление spec по полному allowlist, включая вложенные поля Q3, затем применяет только перечисленные ниже defaults и исключает только `release.authorizationLocator`. Locator проверяется отдельно по подписи. В проекцию входят все остальные разрешённые поля spec, включая clientRequestID и deletionPolicy. Metadata CR не входит в specDigest; namespace/resourceName подписываются отдельно, UID/generation закрепляются в store.

Для первого профиля единственный предлагаемый default — отсутствующий `deletionPolicy` становится `Retain`. Явное допустимое значение сохраняется; default не перезаписывает поле. Отсутствие остальных необязательных полей сохраняется до отдельного версионированного решения. Никаких неявных преобразований строк, сортировки массивов или приведения `null` к отсутствию; `null`, неизвестные/запрещённые поля и дубли ключей отвергаются до построения проекции. Парсер исходного YAML issuer обязан отвергать дубли до преобразования в JSON. Ограничения JSON и точная сериализация — по [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785.html#section-3.1); это правило проекта, а не реализация кодека.

YAML→JSON — отдельный закреплённый input codec до C_v (B1). Рекомендую строгую конверсию семейства `sigs.k8s.io/yaml` с фиксированными версией и настройками, проверенную против **фактического** renderer/apply пути выбранных Argo/kubectl версий. Название библиотеки не доказывает совместимость всех версий Argo или YAML 1.2: [документация YAMLToJSON](https://pkg.go.dev/sigs.k8s.io/yaml#YAMLToJSON) прямо описывает YAML 1.1 implicit booleans, а Strict-вариант отдельно запрещает дубли. После конверсии allowlist остаётся case-sensitive, без struct-декодирования, скрытого удаления полей или потери точности через float64. Неоднозначные unquoted `on`/`yes`, `0755`, `1e3` входят в vectors: одинаковый разрешённый JSON или отказ issuer до подписи; текстовые значения автор задаёт в кавычках. Версии codec/renderer и golden vectors должны быть закреплены до schema/verifier, смена семантики требует новой canonicalizationVersion.

Рекомендую не задавать CRD `default:` и не допускать mutating webhook для spec этого профиля. Если API-объект всё же изменён, неизвестное/запрещённое поле даёт `Rejected`; изменение разрешённого значения должно дать несовпадение с подписанным digest и отказ. Ровно общий default эквивалентен его отсутствию. Issuer и Authorizer не пытаются восстановить удалённое webhook значение или заменить его default ради совпадения. Kubernetes применяет defaulting на нескольких этапах и может удалять неизвестные поля; это отдельный gate на поведение API, а не свойство JCS ([документация CRD](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/#defaulting)).

Проверка проводится до проекции на данных, доступных проверяющему. Authorizer не может обнаружить поле, уже удалённое API pruning: поэтому до фиксации CRD требуется отдельный ingress-тест, что неизвестные поля отвергаются или сохраняются до проверки, включая вложенный template. Нельзя объявлять обычный pruning отказом на неизвестное поле. Исходный Git-spec issuer проверяет до любых таких преобразований. Структура CRD/admission для сохранения или отказа требует отдельного ревью; этот проект её не создаёт.

Golden vectors: одинаковые bytes/digest для Git-spec и неизменённого API-spec; отсутствие deletionPolicy эквивалентно явному Retain; webhook меняет разрешённое поле → отказ; неизвестное вложенное поле → отказ до проекции; дубли ключей/null/неизвестная canonicalizationVersion → отказ. Полный перечень Q3 и эти проверки ещё нужны до фиксации verifier. Таблица и C_v — проект политики, не работающий кодек.

## 4. Техническая рекомендация ведущего по К1–К11

Рекомендую следующие решения для первого профиля. Владелец ещё не принял проект целиком.
01.10.2026 он отдельно **принял К13** редакции 5 контракта: POST Create → миграция
владения отдельным Effect → полный SSA Update без replicas. Принятие записано в
[ответе по К13](REVIEW-RESPONSE-codex-b08-k13-2026-10-01.md); 21 live-случай на
bare v1.37.0 проверяет wire-кандидат, а runtime Guard/Witness/C5 не реализован.
Уточнения редакций 5.1/5.2 применены автором контракта: условное снятие владения,
критерий успеха миграции по Witness и явный запрет replicas в Update.
Принят также [kind-срез](REVIEW-codex-b08-kind-recheck-2026-10-02.md):
kind v0.33.0, Kubernetes/kubectl v1.37.0, семь top-level PASS, 200 Create и
200 Update раундов под `-race`, PSA через ReplicaSet, HPA minReplicas без
metrics-server и GC с ConfigMap owner. Это свидетельства harness на одной
конфигурации, а не actual production adapter, Argo/CRD или закрытый B08/B3.
Это не изменение принятого ADR-G и не принятие остальных решений этой таблицы.

| Решение | Предлагаемый выбор |
|---|---|
| К1 / К13 | POST Create целого Deployment; отдельная условная миграция своего managedFields Update→Apply со снятием replicas ownership при наличии; затем SSA полного исходного шаблона без replicas, force=false, UID/RV. Update меняет только image точного контейнера. Template immutable; UpdateTemplate отдельно. К13 принят владельцем 01.10; редакции 5.1/5.2 и kind wire-пробы приняты отдельно от runtime enforcement. |
| К2 | CR и Deployment в одном namespace. Cross-namespace цели отсутствуют в первом профиле. |
| К3 | Перенос retained binding только по §5.3 контракта: новый request/authorization, expectedDeploymentUID и свежий совпавший OwnedTargetSnapshot. |
| К4 / Q4 | Отдельная release-authority CLI, в стенде запускаемая владельцем. Собственный signing key/TrustDomain и pinned registry; ключ вне репозитория и БД. Production KMS — отдельная проверяемая интеграция. Хранилище detached envelopes: по одной заранее настроенной location на поддерживаемый профиль в allowlist ControlDomain; registry credentials и пара profile+location выбираются до сетевого среза. |
| К5 | Исполняется Retain. Decommission получает AttentionRequired/DecommissionUnsupported, без mutation; принятие значения схемой не даёт полномочия на удаление. |
| К6 | Один Placement на scope; составные ключи ControlDomain и epoch/CAS. Несколько Placement проверяются в независимых scope, без singleton состояния. |
| К7′ | Одна авторизация на Operation; новый envelope требует нового request ID. Смена только locator отклоняется. |
| К8 | Одноразовый clientRequestID в ControlDomain; уникальность request ID и authorization digest, immutable accepted binding. |
| К9 | Accepted → успешный finalizer/lifecycle pin → Reserved → marker. Общая cr_lifecycle-сериализация и fail-closed recovery. |
| К10 | Marker+Placement hold атомарны; hold снимается только typed proof. Выбор Codex: условный профиль B3 по Q6 после прохождения B08 и тестов release/dispatch; до этого для неопределённого dispatch нужен проверяемый stop/completion proof, иначе hold остаётся. AttentionRequired и deadline автоматически его не освобождают. |
| К11 | Fetch — самостоятельный Guarded contact Effect. Один запрос, marker/budget до I/O, без скрытых retry/redirect/fallback. Same-Effect retry только после protocol NO_EFFECT. |

К13 проходит FSM 09 и C5 как отдельная мутация: новый план/Guard/Attempt,
marker+hold до I/O, после definitive response — Verifying, затем независимое
Witness evidence результата владения. Один HTTP 200 не даёт Succeeded и не
разрешает следующий Update. Неопределённая миграция удерживает Placement до
типизированного release proof; same-Effect retry требует protocol NO_EFFECT.
Миграция выбирает единственную свою запись с manager `a-prime-executor`,
operation `Update`, apiVersion `apps/v1`, fieldsType `FieldsV1`, без subresource;
проверяет UID/RV и всю запись. Ни одной или несколько подходящих записей —
отказ Plan до I/O. Witness-критерий результата: прежние UID, spec и защищённая
metadata, собственная запись Apply без replicas ownership, сохранённые чужие
записи. Это TARGET проверки runtime; live harness не выполняет I31.

После снятия владения replicas ошибочный SSA Update с этим полем может получить
HTTP 200 и перезаписать значение HPA до следующего sync. Серверный конфликт не
заменяет запрет: serializer и Guard/PEP должны отвергать Update с replicas до
dispatch/I/O. [Kind-проба и KST-02](REVIEW-codex-b08-kind-recheck-2026-10-02.md)
проверили wire-риск на v1.37.0; enforcement actual adapter ещё отсутствует.

Ограниченная гарантия B3 ниже сформулирована для Create и image Update:
её принятие нельзя автоматически распространить на старые migration Attempt
без отдельного ревью и gate. До этого действует консервативный C5 редакции 5.2.

## 5. Q3, Q6, Q8 и Q11

**Q3 — шаблон.** Рекомендую за основу узкий allowlist из §9 контракта: pod labels/annotations без служебных префиксов, containers с name/command/args/ports/resources/probes, env и configMap/secret/emptyDir volumes. Ссылки configMap/secret только из того же namespace и дополнительно разрешены deployment policy; произвольное имя существующего Secret не означает право монтировать его. Target image берётся только из ArtifactAuthorization; другие images — digest-pinned и разрешены той же policy. До schema нужен исчерпывающий список полей с отказом на неразрешённые, а не pass-through PodSpec.

Добавления к allowlist для первого профиля: фиксировать approved serviceAccountName и automountServiceAccountToken=false; запретить hostPath, hostNetwork/hostPID/hostIPC, privileged, allowPrivilegeEscalation=true, добавленные capabilities и неразрешённые image/secret/service-account references. AllowPrivilegeEscalation=false и drop capabilities задаются явно в допустимом securityContext. Неописанные поля, включая init/ephemeral containers, не принимаются до отдельной политики. Это уточнение кандидата Q3, а не незаметная правка контракта Claude.

Уточнение B2 для Linux-профиля: `template.spec.securityContext.runAsNonRoot=true` и `seccompProfile.type=RuntimeDefault` обязательны и явно входят в подписанный template; контейнеры не переопределяют эти значения. В каждом контейнере, включая sidecar, обязательны `allowPrivilegeEscalation=false` и `capabilities.drop=[ALL]`, добавленные capabilities отсутствуют. Если разрешён runAsUser, значение 0 запрещено; `Localhost` seccomp и Windows-профиль требуют отдельной политики. Это не defaults C_v. [PSA restricted](https://kubernetes.io/docs/concepts/security/pod-security-standards/#restricted) допускает pod-level значения для non-root/seccomp, поэтому дублировать их в каждом контейнере не требуется. Admission gate проверяет фактический Pod, созданный из template; он не доказывает, что образ может успешно стартовать под выбранным non-root пользователем.

`ports[]` разрешает только `name`, `containerPort`, `protocol` с проверкой типов/диапазонов; `hostPort` и `hostIP` запрещены. Для liveness/readiness/startup probes поля `httpGet.host` и `tcpSocket.host` запрещены; остальные подполя probes требуют исчерпывающего allowlist, а не включения API-типа целиком. Lifecycle hooks остаются вне allowlist. Рекомендую разрешить `imagePullSecrets` только как список явных ссылок на разрешённые deployment policy Secrets того же namespace; наследование новых ссылок через service account требует той же проверки effective references. Существование Secret не доказывает право использовать его. Namespace с Pod Security Admission `restricted` на закреплённой поддерживаемой версии — дополнительная проверка; совместимость допустимого template с ней должна пройти отдельный gate ([Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)).

**Q6 — операторская развязка.** Выбор Codex: профиль B3 с ограниченной серверной гарантией, включаемый **после** conformance B08 и перечисленных ниже проверок. До прохождения gate сохраняется вариант редакции 2: для неопределённого dispatch нет release hold без проверяемого завершения/пресечения возможных старых отправок и исключения позднего применения. Сам hold останавливает новые dispatch через store, но не уже прошедший PEP запрос A; это уточнение смысла прежней позиции, не обещание Kubernetes fencing. Конкретный stop/drain proof protocol пока не определён и не проверен.

Включённый B3 допускает operator hold release без доказательства невозможности позднего A. SecurityOperator записывает incident ID, ControlDomain/Placement, точные старые Attempt/plan digests и reason; store **после** запроса развязки выдаёт новый challenge. Witness выполняет новый exact read, evidence проходит I29/I31, классификацию цели и актуальные trust checks. Развязка сохраняет список всех потенциально поздних dispatch, не стирает marker и не меняет их терминальные вердикты. Foreign/Ambiguous/отозванное доверие binding не обходятся записью причины. Для AttentionRequired нужна отдельная authenticated операторская запись; после допустимого ReconciledAbsent может применяться автоматическая ветка того же проверенного release gate.

Транзакция release берёт общий Placement/scope lock и проверяет актуальные epoch/CAS, hold owner, digest запроса и evidence, действительность разрешённого профиля и пригодность будущего действия с учётом **всех** потенциально поздних Attempt. Проект следующего плана берёт preconditions из этого observation; перед реальным dispatch B нужны fresh exact read, ArtifactAuthorization, новая release authorization при необходимости, полный Guard/PEP и собственный атомарный marker+hold. Если fresh read не совпал со snapshot плана, нужен новый Plan/Effect/Guard, а не переписывание UID/RV готового плана. Между release и B цель может измениться: предикаты проверяет API server, исход конфликта не превращается в adoption или broad apply. Резолюция не выдаёт AuthorizedCommand сама по себе.

Ограниченная гарантия B3: точный Create не перезаписывает существующий объект; условный Update затрагивает только указанный UID/RV и не создаёт отсутствующий объект. Если A и B — **изменяющие** Update с одной парой UID/RV, успешно изменить эту версию может не более одного. Если A применился до observation B, B может получить новый RV и затем примениться: оба эффекта исторически возможны. Два Create взаимоисключаются, пока имя занято; после внешнего удаления B поздний Create A может создать новую инкарнацию. Поэтому обещание «не более одного из A/B применится вообще» отвергается. Новый UID без доверенного binding даёт Ambiguous/IdentityMismatch; совпавший marker не даёт owned и не создаёт binding. Update по прежнему binding дополнительно требует всех проверок I31 и actual state; release hold не разрешает неявный adopt. Это вывод из модели, ещё не runtime proof ([имя и UID](https://kubernetes.io/docs/concepts/overview/working-with-objects/names/)).

**Gate B08 обязателен для exact wire request**, выбранных API server/client версий и admission policy: stale UID/RV, отсутствующая и пересозданная цель отвергаются без записи; SSA `force=false` не превращается в Create; чужой контейнер/sidecar/поля не меняются. В [API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/#patch-and-apply) Apply при отсутствии объекта имеет create-семантику, поэтому добавление полей UID/RV в документ ещё не доказательство запрета. Нужны обе очередности A/B, delayed sender после PEP, delete/recreate между наблюдением и PATCH, новая инкарнация между двумя Create и поздний отказ/timeout самого B. Отдельный SQL/application gate проверяет race двух release workers и dispatch, provenance окончательного ответа, сохранение старых Attempt и новые Guard/budget cycles. Пока любой gate не пройден, B3 **не включён**; при несовместимом upgrade профиль снова fail closed. Область — только exact Create и conditional image Update, не Delete/generateName/force=true.

Актуальный статус и фальсифицируемые критерии вынесены в
[план gates B3](B3-GATE-PLAN-codex-2026-10-02.md).
Bare/kind wire-пробы покрывают часть этой таблицы; release/dispatch, обработка
expiry/revocation, несколько старых Attempt, B09 и admission/webhook-профиль
не проверены. План gates — TARGET и не включает B3 по факту своего появления.

Admission-профиль является предпосылкой ограниченной гарантии, а не её
автоматически наблюдаемым свойством. Inventory/digest до и после запроса
выявляет часть изменений, но не изменение с откатом внутри окна. RBAC,
разрешающий platform/SecurityOperator менять admission, сам по себе этого
не исключает. До отдельного согласования и проверки стабильности профиля
при всех потенциально поздних Attempt B3 не включается. Предполагаемое
окно стабильности должно охватывать их возможное I/O, а не только новый
dispatch. Поздний Witness обнаруживает drift и не предотвращает запись.

Для C5 предлагаю один критерий для ReconciledAbsent и Q6: обычная криптопроверка Witness evidence плюс либо типизированное доказательство завершения **всех** ещё возможных старых dispatch, либо включённый gate B3. Путь `Verifying` сам по себе не доказывает завершение: требуется связанный с точным Attempt окончательный ответ API с проверенной семантикой; timeout/ответ proxy/одна запись receipt этого не заменяют. До B3 `Indeterminate`/`Reconciling → ReconciledAbsent` сохраняет hold до операторской развязки с completion/stop proof; операторское имя без такого proof gate не обходит. После B3 освобождение остаётся отдельным auditable переходом, а не свойством одного имени состояния FSM. ReconciledAbsent не означает NO_EFFECT и не разрешает same-Effect retry. Конкретную правку C5 делает автор контракта отдельным diff.

Явное уточнение AV4-01: HTTP 504 с `Status.reason=Timeout`, включая ответ
самого apiserver, не доказывает completion или NO_EFFECT. Обрыв, нетипизированный
5xx, непроверенный `InternalError`/`ServiceUnavailable` и ответ, сгенерированный
proxy, также сохраняют UNKNOWN до классификации. Наличие JSON Status и его
происхождение от сервера недостаточны. Требуется отдельное B09-правило
для точного запроса/Attempt. Нормально пересланный proxy upstream-ответ не
отвергается лишь потому, что прошёл proxy; проверяется его происхождение
и семантика. Нового B09 proof protocol эта редакция не создаёт.

Уточнение RC-01, 08.10.2026: если происхождение ответа не удостоверено,
классификатор сохраняет UNKNOWN. HTTP-код, Content-Type и похожий на apiserver
JSON Status не позволяют объявить proxy-generated ответ окончательным отказом.
Для первого MutateOwned-профиля предлагается прямой аутентифицированный TLS
маршрут; это кандидат, а не принятое транспортное решение. Он также требует
operation-specific B09 proof и не превращает typed 504 в NO_EFFECT.

AV4-03: PEP denial после marker может оставить hold без доступного способа
снять его в нынешнем консервативном профиле. После классификации возможен
AttentionRequired, без автоматического release. Запас срока authorization/
GuardDecision до marker можно предложить в контракте как меру доступности;
он не исключает pause/crash между marker и PEP, не доказывает нулевой I/O
и не заменяет completion/stop proof. До согласования proof эта потеря
доступности остаётся явным ограничением, не исправляется снятием hold по
сообщению Executor.

Остаточная граница I17: поздний A способен применить прежний digest после supersede, expiry или revocation своей авторизации; B3, hold и store epoch не отменяют его на API server. Возможен также старый Create после удаления новой инкарнации. B3 обещает отказ от перезаписи чужого UID/состояния, а не текущую допустимость позднего A или вечный успех B. Claim о невозможности позднего A требует независимо обеспеченного и проверенного stop/fencing protocol. Оператор не назначает старому Attempt Succeeded/NoEffect задним числом. Finalizer cleanup проверяется отдельно; release hold не означает снять finalizer или удалить Deployment, восстановление доверия после компрометации остаётся independent/threshold policy. Сумма таймаутов и DB received_at доказательством завершения не являются; [KEP-4460](https://www.kubernetes.dev/resources/keps/4460/) не заменяет conformance стенда.

**Q8 — имя API.** Домен владельца пока не указан. `aprime.pipeline-tool.dev` остаётся только плейсхолдером. Group, finalizer/annotation prefixes и predicateType URI фиксируются согласованно после ответа владельца. Реальную принадлежность домена этот проект не утверждает.

**Q11 — маршрут fetch.** Для первого профиля рекомендую следовать запрошенному transport.profile CR: Fetch Guard разрешает contact только по заранее настроенной паре profile+location в allowlist ControlDomain. До проверки envelope это ещё непроверенный запрос профиля, поэтому право contact даёт собственная trusted Fetch policy, а не будущая release signature. После получения envelope его transportProfile должен точно совпасть с CR и выбранным fetch profile. Неподдерживаемый или недоступный маршрут даёт отказ, без перехода на direct. Отдельный control-plane route можно выбрать позднее явным ADR с собственными правилами раскрытия метаданных; он не появляется как скрытый fallback.

Конкретные issuer principal/key ID, policy-approved references и location/route — параметры стенда, которые задаются до его запуска; реальных секретов или network credentials этот проект не содержит.

## 6. Следующий срез и приёмка

Claude уже [проверил редакцию 3](REVIEW-claude-adr-draft-codex-v3-2026-10-01.md):
B1/B2 закрыты как замечания к тексту, B3 согласован в ограниченной форме,
runtime gate не закрыт. [Ревью редакции 4](REVIEW-claude-adr-v4-b3-gates-2026-10-02.md)
получено; уточнения AV4-01…03 внесены в редакцию 5 и план B3 ред. 2.
Теперь Claude: исправить свой admission-план по
[ревью Codex](REVIEW-codex-b08-admission-and-av4-2026-10-02.md) и read-only
перепроверить эти уточнения. Реализацию admission/WIP пока не продолжать.
Codex: владелец этого проекта и плана release/dispatch gates, затем независимое
ревью scope Claude. Copilot: только уже выданная синхронизация START-HERE.

Технический выбор Codex — К12 в текущем detached варианте, Q3 с закрытым allowlist
и B2, Q11 по transport.profile без fallback, Q6/К10 как условный B3 с
консервативным fallback до gate. Это рекомендация ведущего, не запись принятия
владельцем остальных решений. API domain Q8 остаётся плейсхолдером.
После принятия автор контракта синхронизирует его и ADR-G отдельным diff,
доступным для полного ревью. CRD/SQL до этого не замораживать.

Кандидаты в проверки: detached authorization после R не меняет R; правильные CR-bound поля принимаются, каждое несовпадение отклоняется; envelope домена D1 отклоняется в D2 при том же release key; vectors codec/C_v из §3.1; подпись не обходит Q3, включая hostPort/probe host/неразрешённые imagePullSecrets, non-root и seccomp; request/auth replay не принимается; untrusted fetch ограничен allowlist/budget; timeout не вызывает same-Effect retry; смена route отсутствует; lifecycle/Placement concurrency не разрешает второй blind dispatch; operator-close не меняет UNKNOWN на NO_EFFECT; до B3 текущее отсутствие/поздний received_at не снимает hold без completion/stop proof; после B3 действует полный gate Q6; marker без binding не даёт OwnedTargetSnapshot. Harness PSA restricted и ReplicaSet admission **TESTED** в указанном kind-срезе; закрытый Q3 validator и остальные runtime-проверки этого перечня — **not run**.

В редакциях 4/5 изменены только документы; новых Go/envtest/PostgreSQL/kind/DSSE/KMS
прогонов нет. Ранее наблюдённые результаты перечислены со ссылками на evidence.
Файлы ключей и .env не читались. Принятые ADR и контракт Claude остаются без
правок со стороны Codex. Pure Attempt FSM — отдельный срез, независимый от
issuer/storage/API-domain выбора. Реализацию пока не начинать.

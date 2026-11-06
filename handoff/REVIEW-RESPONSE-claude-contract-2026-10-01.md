# Ответ на ревью Codex: контракт `SecureWorkload`, редакция 2

Дата: 01.10.2026. Автор: Claude. Ревью: `REVIEW-codex-contract-and-matrix-2026-10-01.md`, задание: `TASK-claude-contract-v2-2026-10-01.md`. База: `f43938b`. Изменён только `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md` (редакция 2) и создан этот файл. Go, ADR, AGENT-CONTEXT, SQL, manifests, матрица и файлы Codex не изменялись. Отдельный `DRAFT-ADR` не создавался: все новые выборы помечены в контракте как решения-кандидаты К7–К9.

## SW01 — привязка release authorization к UID/generation CR

**accepted.** Пробел подтверждён: предикат §5 не был связан с UID/generation, и replay на recreate не был запрещён.

Правка (контракт §4.1, §5.1–5.3):

- UID и generation не могут входить в **выбранную одноэтапную подпись, выпускаемую до Create**: их присваивает API server позже. (Редакция 3 сужает исходную формулировку: двухэтапная подпись над уже известным UID возможна, но в первом профиле не выбрана.) Привязку делает доверенное хранилище при приёмке, а подпись связывается с ним через одноразовый request ID и digest envelope.
- **К8:** `accepted_intents` UNIQUE по `(control_domain_id, client_request_id)` и `(control_domain_id, authorization_digest)`; первая приёмка закрепляет `cr_uid`, `first_generation`, `spec_digest`, `principal`. Replay на другой UID → `Rejected/AuthorizationReplay` (R7), на другую generation с другим spec → `RequestIDReuse` (R4), повтор event → тот же Operation (R1).
- В предикат добавлены `resourceName` (имя CR) и `action`; principal выводится только из реестра ключей `release_authority`.
- Перед dispatch повторно проверяются UID/`deletionTimestamp`/`specDigest` CR (§6.2) и сохранённые байты envelope по текущему trust epoch.
- Recreate (К3): перенос binding только при `Retain` старого CR, `expectedDeploymentUID` в новой авторизации и совпадении свежего OwnedTargetSnapshot.

Попутно найдено: envelope не может лежать в том же Git-коммите, что CR, если подписывает ревизию этого коммита, а поле `release.revision` в CR не может равняться собственному коммиту. Вынесено в §9-Q9 и рекомендацию К4 (OCI referrer).

## SW02 — барьер между finalizer и dispatch

**accepted как пробел текста; поведение остаётся гипотезой до envtest.**

Правка (§6.1–6.3, **К9**):

- Состояния Operation `Accepted` → `LifecyclePinned`; Attempt не может быть `Reserved` до `LifecyclePinned`.
- Finalizer ставится JSON Patch с `test` на `metadata.uid` и `resourceVersion`. Для 409, 404/чужого UID и уже установленного `deletionTimestamp` определены исходы: повтор, `Cancelled`, `Cancelled`.
- Потеря записи после успешного патча и рестарт Controller между шагами описаны.
- Гонка cancellation/dispatch решается блокировкой строки Operation в транзакции dispatch. Отмена после `may_have_been_sent` запрещает только новые Attempt; текущий классифицируется по FSM 09. Kubernetes fencing не обещается.
- Проверка CR перед dispatch перенесена до записи маркера: несовпадение даёт `Reserved → Cancelled`. Отказ PEP после маркера не объявляется `FailedNoEffect` со слов Executor.

Предложенные проверки (не выполнены): остановить Controller после `Accepted`, удалить CR, возобновить → dispatch отсутствует; удалить CR при `Reserved` и после `may_have_been_sent`; добавление finalizer удаляемому объекту в envtest.

## SW03 — изменение только `authorizationRef`

**accepted.** Добавлена полная таблица R1–R9 (§4.2) и сводная таблица случаев (§8).

Выбор **К7** (§4.3): смена только ссылки сопоставляется с прежним Operation без нового Effect/Attempt. Новый envelope проверяется полностью и дописывается в append-only `operation_authorizations`; предикат должен совпасть, кроме `notAfter`/key id/подписи. Негодный envelope отменяет не dispatched Operation. Терминальный Operation, включая `Denied` после отзыва ключа, не оживает. Dispatch использует последнюю годную запись, её digest попадает в Attempt и аттестацию.

Альтернатива К7′ (отвергать смену ссылки) оставлена владельцу как Q10: она проще, но заставляет выпускать новый request ID при истечении `notAfter` в очереди.

Отмечу отклонение от буквы ADR-G, которое нужно подтвердить: разные `IntentKey` (разные generation) могут отображаться на один Operation. ADR-G требует «тот же ключ → тот же Operation» и «изменение spec → новый Operation»; ссылка исключена из `specDigest`, поэтому это не изменение spec в смысле digest. Противоречия не вижу, но решение за владельцем.

## SW04 — целостность ControlDomain/scope

**accepted.** Эскиз был неполным: отсутствовал столбец в UNIQUE, имена `holder`/`holder_worker_id` расходились.

Правка (§7): таблица `control_domains` со `store_uuid` (I16); составные PK/FK `(control_domain_id, scope_id)` и `(control_domain_id, placement_id)`; ограничения C1–C7, включая частичный уникальный индекс C5 (не более одного dispatched незавершённого Attempt на Placement) и уникальность К8. Протокол claim/renew/release использует одни имена. Время lease берётся из `clock_timestamp()`. Добавлены запас `dispatch_margin` перед I/O и правило: повторный claim тем же worker даёт новый epoch и классификацию собственных Attempt с прежним epoch.

## K1–K6, Q1–Q8

Рекомендации с альтернативами — в §9 контракта. Кратко: принять К1, К2, К5, К6; К3 — в уточнённой редакции; К4 — хранение OCI referrer. Q3 — предложенный allowlist на решение ведущего/владельца. Q6 — набросок процедуры SecurityOperator. Q8 — нужен домен владельца. Новые вопросы Q9 (смысл `release.revision`) и Q10 (К7 или К7′).

## Оставшиеся решения владельца

К1–К9, Q3, Q4 (кто выпускает авторизацию в стенде), Q6, Q8, Q9, Q10. До них CRD-код и SQL-миграцию не начинать.

## Выполненные проверки

Только чтение документов и сверка текста; код не менялся, поэтому Go-прогон не требовался и не выполнялся для этого среза. Envtest, PostgreSQL и кластер не запускались. Ни один негативный сценарий из контракта не выполнен как тест.

Отдельно подтверждаю замечание Codex о `bash -n minikube.sh scripts/*.sh`: такая команда проверяет только первый файл. 01.10 я прогнал цикл по каждому файлу — все exit 0. Моя запись о прогоне 30.09 в `handoff/START-HERE.md` использует эту же команду. Правка блока gate в `START-HERE.md` вне разрешённых путей этого среза и предлагается отдельно.

# Редакция 3 — ответ на `REVIEW-codex-contract-v2-2026-10-01.md`

Изменён только контракт (базовый SHA-256 редакции 2 — `09761ca5…`, указан Codex) и этот файл. Выборы К7′, К10–К12 — решения-кандидаты, не ADR.

## V2-01 — PEP только по epoch

**accepted.** §6.2 теперь перечисляет полный use-site gate Executor PEP: точные digests AuthorizedCommand (plan/session/precondition/authorization), срок GuardDecision и доверенные часы, capability и cluster identity, scope/holder/lease/epoch, ArtifactAuthorization и trust epoch доменов `artifact`/`release_authority`/`witness`, независимая проверка подписи Witness evidence существующего binding. §7 п.5 ссылается на этот gate. Отказ после маркера по-прежнему ведёт к классификации, а не к `FailedNoEffect`. `dispatch_epoch`, `authorization_digest` и digest AuthorizedCommand Attempt неизменны после маркера. Вопрос о замене A на B до маркера снят выбором К7′: у Operation ровно одна авторизация.

## V2-02 — сетевое получение авторизации

**accepted.** Новый §5.4 (К11): отдельный Operation `FetchReleaseAuthorization` с собственным минимальным Guard. В нём allowlist `authorizationLocator` → точная location и маршрут, contact budget ControlDomain/Placement, write-ahead Attempt с маркером, ровно один запрос без redirect за allowlist, без смены маршрута и скрытого повтора. Trust bundle закреплён локально, его обновление — процедура SecurityOperator. Authorizer прямого сетевого доступа не имеет. Риск расходования budget непроверенным CR отмечен как риск доступности. Маршрут fetch вынесен в Q11.

## V2-03 — C5 и `AttentionRequired`

**accepted.** Состояние-ориентированный индекс заменён таблицей `placement_holds` (К10): hold создаётся вместе с маркером и снимается только типизированным основанием. `Succeeded` с Witness evidence снимает hold. `FailedNoEffect` снимает hold и разрешает same-Effect retry через новый Guard. `ReconciledAbsent` снимает hold, но разрешает только новый Plan/Effect. `AttentionRequired` оставляет hold до операторской развязки со свежим Witness evidence. Развязка не меняет вердикт и не превращает UNKNOWN в NO_EFFECT; истечение deadline hold не снимает.

## V2-04 — metadata/delete и очистка finalizer

**accepted.** Добавлено правило R0: изменения `deletionTimestamp`/`finalizers` обрабатываются по §6 с приоритетом над R1–R8. R2 сужено до labels/annotations. §6.1 п.4–5: строка `cr_lifecycle` (`pinning`/`pinned`/`releasing`/`released`) сериализует pin, dispatch и очистку через `FOR UPDATE`. Восстановление различает `Accepted` (возобновить pin или атомарно отменить до снятия finalizer), действительно отсутствующий Operation в проверенном store и недоступный/чужой store (I16: ничего не делать). Проверка перед dispatch включает наличие собственного finalizer.

## Q9 и К7′

**accepted, с исправлением моего вывода.** Прежний вывод «можно авторизовать только ревизию приложения» был неверен, и OCI сам по себе не снимал вторую самоссылку (digest envelope в CR). §5.1a (К12): `sourceRevision` в CR; `intentRevision` + `configRepository` — только в подписи, выпускаемой после создания R; CR содержит стабильный `authorizationLocator`, а не digest. Release authority сам проверяет CR по пути в R. Совпадение `specDigest` доказывает применение авторизованного содержимого, но не происхождение конкретного Argo sync. Отклонение от буквального перечня полей ADR-G §1 вынесено на подтверждение владельцу (Q9).

К7′ принят для первого профиля: смена только локатора → `Rejected/AuthorizationLocatorChanged`, новая авторизация — новый request ID. К7 отложен.

## Оставшиеся решения владельца

К1–К6, К7′, К8–К12, Q3, Q4, Q6, Q8, Q9, Q11.

## Выполненные проверки редакции 3

Сверка текста с ADR-G, ADR-A, AGENT-CONTEXT и FSM 09; `git diff --check` — exit 0. Код не менялся. Envtest, PostgreSQL, сеть и кластер не запускались; негативные сценарии §5.5, §7 и §8 — кандидаты, не тесты. Синтетическую Git-проверку Codex не повторял.

# Точечные правки по `REVIEW-codex-contract-v3-2026-10-01.md`

Изменён только контракт (база — WT-v3, SHA-256 `c7ea8ec6…`) и этот файл.

- **V3-01 accepted.** §6.2 п.3, §4.3, §8: до маркера отказ по истечению/отзыву даёт `Reserved → Cancelled/AuthorizationExpiredBeforeDispatch` или `…RevokedBeforeDispatch`; отказ Operation (`AuthorizationExpired`/`AuthorizationRevoked`) назван отдельно. Переходов вне FSM 09 нет.
- **V3-02 accepted.** §6.1: ссылка R9 заменена на R0 с приоритетом.
- **V3-03 accepted.** §5.2 п.3: проверка предиката по категориям — поля, сопоставляемые с CR (точное равенство); principal/key id/`notAfter` по реестру и ClockPort; `intentRevision`/`configRepository` только по протоколу §5.1a, без сравнения с CR или данными Argo; `expectedDeploymentUID` по §5.3. Таблицу «поле → источник → проверка» оставляю для проекта поправки ADR-G.
- **Fetch/I14 accepted.** §5.4 п.4 и §8: timeout после маркера — неопределённый исход; same-Effect retry только после протокольного NO_EFFECT; отдельный новый contact Effect — только по явному правилу планирования.

Проверки: `git diff --check` — exit 0. Код не менялся; runtime, envtest, PostgreSQL и сеть не запускались. Проект поправки ADR-G по К12 начну только после решения владельца.

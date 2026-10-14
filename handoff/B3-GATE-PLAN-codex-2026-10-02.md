# B3: план gates для release hold и поздних Attempt

Дата: 02.10.2026. Автор и владелец: Codex. База:
`4f0bf70e152aacd0d62816681f865c7551b69eec`.
Редакция 2 — ответ на AV4-01…03, 02.10.2026.
Редакция 3 — 15.10.2026, ссылка на отдельный кандидат процедуры смены admission
после завершения late-set; матрица B3-01…14 не меняется.
Редакция 4 — 15.10.2026, ответ BC-01…07: у процедуры ред. 2 полный интервал
непрерывности, отдельный completion manifest и SuspendedUntrusted; AC-01…15
остаются NOT RUN, матрица B3-01…14 не меняется.
Редакция 5 — 15.10.2026, BC-08: процедура ред. 3 требует принятого правила
matching К15; без него P1 не квалифицируется. Runtime gates не меняются.
Редакция 6 — 15.10.2026, база `333f2d4`: синхронизация с контрактом 5.7
и протоколом ред. 4; AR-02/К18/К19 приняты, К17 отложен.
Редакция 7 — 15.10.2026: владелец принял TARGET-протокол ред. 5 и PostgreSQL
dispatch gate; [ADR](ADR-2026-10-15-ADMISSION-CHANGE-GATE.md). Основание
непрерывности и runtime gates этим не принимаются.
Статус: **TARGET / план gates; основание стабильности не принято, B3 не включён**.
Это критерии будущих проверок, не код, SQL-схема или результаты новых тестов.
Принятые ADR и контракт Claude не изменяются.

## Основание и текущие свидетельства

- [ADR-проект ред. 5, Q6/К10](DRAFT-ADR-codex-SecureWorkload-2026-10-01.md):
  условный B3 ограничен exact POST Create и conditional image SSA Update.
- [Контракт ред. 5.7, §6.2 и C5](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md):
  marker+hold атомарны; до B3 текущего отсутствия и операторской причины
  недостаточно для освобождения неопределённого dispatch.
- Решения владельца 15.10 в §1 того же контракта: AR-02 принят как правило
  проверки К15; К18 исключает authorizer/namespaceObject/params на K13;
  К19 задаёт incident без auto-open; К17 отложен. Это не принятие процедуры
  целиком, основания непрерывности или runtime gates.
- Последующее решение владельца — ADR 15.10.2026: процедура целиком и
  PostgreSQL gate приняты как TARGET, цена блокировки плановой смены при
  UNKNOWN без proof принята. B3 и доказательства непрерывности остаются открытыми.
- [Bare К13](REVIEW-RESPONSE-codex-b08-k13-2026-10-01.md): 21 live и 33 offline PASS.
- [Kind recheck](REVIEW-codex-b08-kind-recheck-2026-10-02.md): семь top-level PASS,
  200+200 race раундов, PSA/ReplicaSet, HPA minReplicas и GC fixtures.

TESTED относится к wire harness на Kubernetes v1.37.0. Нет свидетельства
actual trusted adapter, application/store release, B09, I31 или DSSE.
B08 остаётся открытым. Текстовые замечания B1/B2/B3 из предыдущего ревью
закрыты; это не означает прохождение одноимённых runtime gates.

## Что профиль может обещать

POST не перезаписывает занятое имя; AlreadyExists не вызывает Apply/adopt.
Изменяющий Update с проверенной парой UID/RV не должен менять другую инкарнацию
или версию и создавать отсутствующий объект. Два изменяющих Update с одной
парой UID/RV не должны оба записать изменение этой версии.

Два эффекта могут примениться последовательно после fresh read. После внешнего
удаления B поздний POST A может создать новый UID. После expiry/revocation A,
прошедший PEP, может материализовать прежний digest: это ограничение I17,
а не повод приписать store lease или B3 Kubernetes fencing. Release hold
не переписывает старые verdict, не создаёт binding, не снимает finalizer
и не превращает текущее отсутствие в исторический NO_EFFECT.

Неопределённая К13 migration не входит в этот B3: отдельная metadata-мутация
сохраняет консервативный C5 до отдельного proof/gate.

## Матрица будущих проверок

Все строки ниже **NOT RUN** для actual application/store/PEP. Существующие
API-пробы служат только частичным свидетельством для wire-предпосылок.
«Мутант» означает будущую намеренную поломку правила, которую oracle обязан поймать.

| ID | Управляемая трасса | Oracle и отрицательный случай | Слой |
|---|---|---|---|
| B3-01 | B08-профиль отсутствует, не принят, не квалифицирован по принятому AR-02, нарушает К18, обнаружено изменение версии/body/admission или нет достаточного основания стабильности admission для late-set; среди старых Attempt есть неизвестный тип мутации либо К13 migration. | B3 release запрещён; остаётся ветка completion/stop proof. Наблюдаемая утрата основания — incident по К19 без auto-open. Inventory/digest служит детектором части изменений, без обещания обнаружить любое TOCTOU. Мутант включает B3 по одному флагу, PASS другого harness, равенству двух inventory snapshots или допуску запрещённых К18 зависимостей через отложенный К17. | Application/profile gate |
| B3-02 | AttentionRequired → запрос SecurityOperator → новый challenge → свежий exact Witness read; отдельно автоматическая ветка ReconciledAbsent. | Проверены полномочия соответствующей ветки, request/hold/target/Attempt digests, I29/I31 и актуальное доверие. Evidence старого challenge, чужая цель, поддельное `valid` или один reason не снимают hold. Мутант принимает evidence до запроса release. | Application + verifier + store |
| B3-03 | B3 выключен; A и A0 потенциально поздние, completion proof имеется только для A. | Hold сохраняется. Release требует достаточного proof для всех поздних dispatch и свежего evidence; receipt, Verifying, timeout или received_at этого не заменяют. Мутант забывает A0 либо доверяет строке receipt. | B09 classifier + application |
| B3-04 | B3 условно включён, потенциально поздние A и A0; один уже имеет терминальный verdict без proof завершения. | Release проверяет весь сохраняемый late-set, не только нетерминальные Attempt; старые markers, digests и verdict неизменны. Мутант строит late-set по `state != terminal`. | Store/application |
| B3-05 | Два release worker одновременно читают один hold/version и пытаются его освободить. | Не более одного нового durable release; второй получает CAS-отказ либо идемпотентный уже сохранённый результат без новой записи. Мутант разносит проверку owner/version и запись по несериализованным транзакциям. | Реальная PostgreSQL concurrency |
| B3-06 | Release A конкурирует с dispatch B; после release ещё один worker использует старый snapshot hold A. | Пока hold A активен, B не пишет marker. После release B получает свой hold атомарно с marker; stale release A не снимает hold B. Мутант освобождает hold только по Placement без owner/version. | PostgreSQL + application barriers |
| B3-07 | Смена holder/epoch, истечение lease, старый CAS или подстановка другого ControlDomain/Placement между чтением и записью. | Stale worker не выполняет release/dispatch; чужая область не меняется. Порядок блокировок общий с lifecycle/Operation и не допускает частичной записи. Мутант пропускает scope/epoch/use-site проверку. | Store + application |
| B3-08 | Crash/fault на границах marker/hold/commit и перед I/O B. | До durable commit нет I/O; marker и hold появляются вместе. После marker restart сначала классифицирует Attempt; rollback/timeout не дают blind resend. Мутант отправляет до commit или создаёт hold второй транзакцией. | Store fault injection + executor |
| B3-09 | До marker истекают release authorization или GuardDecision, происходит revocation/supersede/отмена; ClockPort теряет доверие. | Marker и I/O отсутствуют; Reserved отменяется либо получает допустимый отказ своего протокола, без выдуманного `Reserved → Denied` для Attempt. Граничное время проверяется по согласованному clock contract; B13 остаётся зависимостью. Мутант проверяет только время при приёмке intent. | Application + ClockPort |
| B3-10 | Marker записан; перед PEP меняются expiry, epoch, artifact/release/witness trust или пригодность binding. | PEP отказывает до I/O. Marker/hold сохраняются до классификации и typed proof; до B3 без достаточного completion/stop proof возможен AttentionRequired без автоматического release. Слово Executor не назначает FailedNoEffect/Cancelled задним числом. Мутант доверяет DB `valid` или автоматически снимает hold после PEP denial. | Независимый PEP + classifier |
| B3-11 | A заморожен после успешного PEP; затем supersede/expiry/revocation и допустимый release; B строит новый план; A возобновляется в обеих очередностях. | Старый wire body/UID/RV не переписываются; результат классифицируется по I17 и ограниченной гарантии. Тест допускает историческое применение A, но запрещает чужой UID, неявный adopt и утверждение о текущей авторизованности A. Мутант «исправляет» stale RV по свежему GET. | Application barriers + реальный API |
| B3-12 | B подготовлен по observation, затем цель меняется/удаляется/пересоздаётся; отдельно A применился до observation B. | Несовпавший snapshot требует нового Plan/Effect/Guard; frozen Update не пересоздаёт объект. Последовательные A/B по разным RV допустимы; новый UID без доверенного binding остаётся Ambiguous. Мутант заменяет UID/RV или включает Apply Create. | Application + API |
| B3-13 | После release B получает доказанный окончательный отказ; отдельно typed 504 Timeout, непроверенный 5xx, proxy-generated error или disconnect с последующим наблюдением записи. | Неокончательный ответ оставляет UNKNOWN и hold B: NO_EFFECT/completion требует B09 exact Attempt proof. Нет скрытого retry/fallback/adopt; каждый новый допустимый цикл имеет свой Guard/budget/marker; release A не обходит hold B. Поздний ответ не переписывает terminal verdict. Мутант объявляет typed 504 от apiserver NO_EFFECT или completion. | Transport/classifier + application |
| B3-14 | Набор late Attempt или допуски профиля меняются между запросом release, observation и транзакцией; повторяется уже выполненный запрос. | Проверяется актуальный полный набор и версия профиля, digest сохранённой развязки неизменен; неподходящее evidence не переиспользуется. Мутант фиксирует late-set только при запросе и не проверяет при commit. | Store + application concurrency |

Смысл B3-09: до marker отказ допускает отмену Reserved по FSM/контракту.
Смысл B3-10: наличие marker уже требует консервативной классификации даже при
нулевом фактическом I/O. Эти две ветки нельзя объединить в «отказ = NO_EFFECT».

## Уточнения после AV4

**Неокончательные ответы.** Typed 504 `Timeout` от apiserver, нетипизированный
5xx, непроверенные `InternalError`/`ServiceUnavailable`, обрыв и proxy-generated
error не являются NO_EFFECT или completion proof по одному коду/Status.
Forwarded upstream-ответ и ответ, созданный proxy, различаются; наличие proxy
в маршруте само по себе не делает любой ответ недопустимым. Пока нет проверенного
operation-specific B09 правила и связи с Attempt, исход остаётся UNKNOWN.
Частичный WIP Claude мотивирует negative case, но не закрывает этот gate.

Уточнение RC-01, 08.10.2026: различение forwarded и proxy-generated ответа
требует проверяемого происхождения, а не догадки по коду, Content-Type или
JSON Status. Если происхождение не удостоверено, ответ остаётся UNKNOWN,
включая JSON 5xx, похожий на ответ apiserver. Прямой аутентифицированный TLS
маршрут к apiserver — кандидат первого MutateOwned-профиля; он не заменяет
operation-specific B09 proof и сам по себе не делает 504 доказательством
NO_EFFECT. Это уточнение проекта, не созданный transport/classifier.

**Admission.** Известный digest записывается и сверяется как кандидат диагностики;
совпавшие снимки не доказывают неизменность. Трасса «добавить MAP → запрос →
удалить MAP» может оставить одинаковый inventory до/после. Разрешённый RBAC
platform writer остаётся способным выполнить её. Для включения B3 требуется
отдельное принятое основание стабильности профиля для всего late-set.
Кандидат процедуры изменения сначала выключает B3 и новые dispatch, а перед
сменой admission требует завершения/пресечения всех потенциально поздних
отправок либо отдельного доказанного совместимого профиля. Это требование
для будущего проекта, не созданный stop/fencing protocol. B3-01/B3-14 не
обещают обнаружить незаметную смену. Witness drift postfactum не предотвращает I/O.

**Доступность.** До B3 после marker/PEP denial нет автоматического release по
сообщению Executor. Если достаточное proof получить нечем, hold остаётся после
AttentionRequired. Dispatch validity margin уменьшает риск этой ветки, но
не ограничивает произвольную паузу/crash и не служит release proof.

## Требования к будущему evidence

На каждый случай: точная база и source hashes, слой/версия среды, включённый
профиль, управляемая последовательность барьеров и версия late-set. Снимки
store до/после должны показать hold owner, epoch/CAS, marker, immutable plan/
authorization digests, бюджеты и ссылки на evidence/proof. API evidence включает
exact body, UID/RV, Status causes и проверку spec/защищённой metadata после отказа.
Каждый oracle должен падать при соответствующем мутанте; PASS позитивного случая
не заменяет отрицательную проверку. Credentials и ключи в evidence не сохранять.

Fake/unit/barrier tests не доказывают реальную PostgreSQL сериализацию,
криптографическую проверку или admission semantics. Каждый уровень учитывается
отдельно; для SQL нужны реальные конкурентные транзакции, для wire — реальный API,
для I31 — независимый use-site verifier с отрицательными криптопримерами.

## Следующий шаг и границы решения

Продолжение 15.10.2026: [принятый TARGET-протокол остановки перед сменой admission](B3-ADMISSION-CHANGE-PROTOCOL-codex-2026-10-15.md).
Первый принятый вариант требует доказанного завершения всего late-set
и отдельного основания непрерывности эффективного P0 от раннего marker до
Drained. Completion manifest не доказывает прошлый exact scope; текущий Witness
не восстанавливает исторический fencing. При утрате основания — отдельный
SuspendedUntrusted, без автоматического certificate/reopen. Документ содержит
интерфейс с admission-срезом Claude и будущие AC-01…15, **NOT RUN**. Его появление не
принимает фактическое основание стабильности и не включает B3. Взаимное ревью
исходного кандидата завершено; владелец принял процедуру целиком и PostgreSQL
gate отдельным [ADR](ADR-2026-10-15-ADMISSION-CHANGE-GATE.md), с описанной
потерей доступности. К17 отложен; текущий протокол — ред. 5. Повторное
подтверждение выбора не требуется; следующие работы — scoped gate/store
boundary, реализация и раздельные model/PostgreSQL/PEP/API gates.

Проверка текущего документального среза — [handoff](HANDOFF-codex-b3-contract57-alignment-2026-10-15.md).
Дальнейшие сведения о WIP/Copilot ниже относятся к историческому порядку работ
02.10, а не к текущим незавершённым задачам Claude.

### Исторический порядок работ редакции 2

Claude перепроверяет матрицу ред. 2 и ADR ред. 5 read-only, а свой
[B08 admission scope](B08-ADMISSION-SCOPE-claude-2026-10-02.md) исправляет по
[ревью Codex](REVIEW-codex-b08-admission-and-av4-2026-10-02.md).
WIP ambiguity сохраняется отдельно как незавершённый и не принятый срез;
его код/стенды пока не дорабатываются и не откатываются.
До начала runtime понадобятся согласованные profile identity/invalidation,
типизация B09 proof, clock contract B13 и принятые release/dispatch правила.
Этот документ не создаёт ни SQL grants, ни completion/stop protocol.

Реализацию и новый live-прогон пока не начинать. START-HERE принадлежит текущему
заданию Copilot. Полный B08/B3 открыт; новых тестов и коммита в этом срезе нет.

## Проверка документального среза редакции 1

Наблюдено 02.10: `git diff --check`, UTF-8 через `iconv` и проверка локальных
Markdown-ссылок — exit 0. Для двух новых документов no-index whitespace check —
exit 1 из-за наличия diff, диагностики whitespace нет. SHA-256 контракта 5.2
и трёх принятых ADR совпали до/после. Свой tracked diff ограничен ADR-проектом;
новые документы — этот план и задание Claude. Go/runtime тесты не запускались.

В общем дереве появились параллельные START-HERE и B08-ext Go-правки. Они
не изменялись Codex и не входят в этот документальный срез или новую приёмку.
Их статус требует отдельного handoff/review владельца.

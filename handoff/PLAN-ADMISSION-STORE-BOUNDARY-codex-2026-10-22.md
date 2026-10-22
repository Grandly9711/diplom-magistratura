**TI-01: граница приёма, печати плана и создания Effect**

Дата: 22.10.2026. Владелец — Codex. База анализа `275725e`, независимое
ревью `006` — `f51e532`. Статус: **рабочий контракт TARGET для реализации и
независимого ревью**. SQL/API этого среза ещё не написаны, TI-01 открыт.
Этот документ не меняет принятые ADR и не объявляет историческую схему новой
базой store. Сначала этот срез, затем перенос uncertainty.

Основания: [ревью TI-01](REVIEW-claude-target-integrity-2026-10-22.md),
[независимый повтор](REVIEW-codex-effect-identity-2026-10-22.md),
[ADR доверия](ADR.md), [GitOps/scale](ADR-2026-09-29-GITOPS-SCALE.md),
[общая граница dispatch](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md).

**Что требуется исправить.** Текущий writer может создать Effect вне плана,
дописать ресурс в принятый план, зарегистрировать другой кластер и сам
записать Guard allow. Все три трассы проходят `001–006`. `006` защищает
изменение уже созданной строки, но не происхождение её данных. Составной FK
полезен как дополнительная проверка, однако writer сейчас может создать обе
его стороны. Отзыв одного INSERT на guard_decisions не исправит связи
intent/plan/cluster, а запрет всех новых Effects не даст положительного
сценария приёма. Приёмка требует и запретов, и разрешённого пути.

**Авторитетные связи.** Для Kubernetes Effect цепочка должна разрешаться
store из неизменяемых данных:

```text
authenticated scope + accepted intent revision + authorization evidence
  -> sealed plan + complete inventory + exact session/cluster/transport
    -> Effect copied from one permitted plan item
      -> Attempt -> independently recorded Guard -> existing dispatch protocol
```

Для первого профиля один intent разрешает один Deployment/container.
Несколько workloads — независимые intents/plans, без глобального singleton.
Inventory не расширяет область намерения дополнительным namespace или
вторым Deployment. Точные cluster identity, API group/resource, namespace,
name и container должны совпадать; совпадения resource UUID недостаточно,
поскольку resource_identities не содержит container. Сессия плана относится
к тому же кластеру и разрешённой capability; context_label не удостоверяет
кластер. Incarnation/roster и transport берутся из соответствующих принятых
контрактов и не выводятся из адреса либо строки контекста.

План принадлежит конкретной ревизии принятого intent. Operation, Effect и
Guard не могут сослаться на другую ревизию, tenant/owner/scope, даже если
целевые имена совпали. Согласованность сохраняется после первоначальной
проверки: provenance Operation, header плана, inventory, session и resource
identity не могут позднее менять смысл уже созданного Effect. Изменение
намерения или replanning создаёт новые immutable записи.

**Полномочия.** Названия ниже обозначают capabilities, а не предписание
завести отдельный процесс для каждой. Финальный список SQL-ролей фиксируется
вместе с narrow API; NOLOGIN group сама по себе не заменяет SESSION_USER/scope.

| Capability | Разрешённое действие | Что ей не предоставляется |
|---|---|---|
| Platform/registrar | Зарегистрировать LOGIN/scope и доверенную cluster/session identity по профильному протоколу | Runtime выдача себе membership или подмена cluster DTO |
| Intake | Зафиксировать проверенное принятие конкретной intent revision и её authorization reference | Guard allow, dispatch, изменение принятой ревизии |
| Planner/sealer | Построить и запечатать план только для уже принятого intent в своей области | Создать новый accepted intent, расширить его цель, выпустить Guard |
| Worker/writer | Запросить Effect из готового sealed plan item и работать с разрешённой Attempt | INSERT/UPDATE accepted_intents, deployment_plans, plan_resources, identity/session registry, guard_decisions; сырой INSERT произвольного Effect |
| Guard recorder | Записать решение PDP для существующей exact Attempt/Effect/plan/current context | Создать intent, inventory, Effect или поменять target; передать решение другой попытке |
| Witness/finalizer/security | Существующие узкие полномочия соответствующего среза | Право создавать план или разрешение Guard через членство в общей writer-роли |

Для каждого LOGIN проверяется совокупность прямых, inherited и PUBLIC grants,
включая EXECUTE функций SECURITY DEFINER. Смена actor_ref, GUC или SET ROLE
не даёт чужую область. Runtime не владеет таблицами/functions, не получает
DDL/CREATE/TRIGGER/TRUNCATE либо SET session_replication_role. SQL owner и
миграционный оператор остаются за пределами этой защиты.

Утёкшая DB-роль Intake/Guard также не делает запись криптографическим proof.
Production GitOps обязан независимо проверять release authorization, а PEP —
исходные подписанные bytes, exact target и current trust. SQL seal защищает
целостность/связи принятой записи, а не удостоверяет автора намерения. Для
THESIS CLI действует прежний ADR об аутентифицированном входе; личная подпись
пользователя не добавляется этим контрактом.

**Печать плана.** План проходит подготовку и единственное запечатывание.
До печати у него нет пригодного для создания Kubernetes Effect inventory.
После печати header, inventory, scope и canonical bytes неизменяемы;
добавление, удаление, перенумерация и same-key replacement запрещены.
Seal не является разрешением отправки и не открывает закрытый gate.

Операция печати проверяет intent revision/authorization context, точную цель
каждого item, session/cluster/capability, полноту шаблона и типизированные
preconditions. Для Create — absent; для owned Update — требуемые UID/RV,
owner/binding и применимый профиль. Эти metadata не заменяют свежие проверки
Guard/PEP перед мутацией.

`inventory_digest` вычисляет store по полному отсортированному inventory;
переданный caller digest не принимается как доказательство полноты. До SQL
нужно зафиксировать versioned encoding, порядок ordinal, состав header/item,
различие NULL/пустого значения и связь с исходными canonical template bytes.
Обязательны golden vectors для Go/SQL и отрицательный parser differential.
Нельзя незаметно выбрать JSONB::text вместо согласованных canonical bytes
или приравнять plan digest, OCI digest и desired-state digest.

Добавление/изменение item и seal берут общий lock родительского плана;
после получения lock оба повторно проверяют его стадию. Если item успел
первым, seal включает его либо отказывает по области. Если seal успел первым,
item отказывает. Последовательное чтение inventory без этой сериализации
не закрывает concurrent INSERT. Публикация seal и полного inventory атомарна.
Rollback оставляет прежнюю стадию; потерянный COMMIT требует чтения stable
command result и не запускает новую печать с другими bytes.

**Создание Effect.** Вход narrow API — stable command key, exact store/scope,
ссылка на sealed plan/item и ожидаемые версии. Target, тип эффекта,
preconditions, body/template и их bindings store выводит из этого item.
API не принимает готовую строку Effect с новыми resource_id/plan_id/target.
Повтор той же команды читает ранее созданный Effect; другой смысл под тем же
ключом даёт conflict. Создание Effect не отправляет Kubernetes-запрос.

Схема дополнительно удерживает составные связи plan/item/resource, совпадение
Operation с intent revision плана и cluster/session/target. NULL/unsealed
plan для Kubernetes Effect отвергается. Неизвестный kind не превращается
в Kubernetes Effect; transport/artifact effects требуют собственного typed
правила и не получают неявный обход. `006` продолжает защищать identity
готового Effect; этот срез не ослабляет её ради легального admission.

**Guard.** Worker не пишет guard_decisions ни напрямую, ни через definer
с аргументом `allowed=true`. Recorder допускает только аутентифицированную
Guard capability своей области, разрешает связи через сохранённую Attempt,
Effect и sealed plan, сверяет policy/trust/lease/versions/срок и сохраняет
immutable решение. Подмена plan_digest/action_digest/session/target/transport
другого Effect отвергается. Повтор записи решения не выдаёт новое разрешение
I/O: однократный consume и transport остаются в существующем dispatch-контракте.
Компрометация DB-роли recorder не заменяет независимый PEP/use-site контроль.

**SQL-переход.** Старые `001–006` и evidence не переписываются. Изменение
добавляется отдельным срезом с явным порядком установки и ролями. Уже
существующие планы нельзя автоматически назвать sealed только потому, что
для них записан inventory_digest. Автоматического backfill и online upgrade
нет: исторические планы проходят явную квалификацию в одноразовой фикстуре,
а промышленная процедура миграции проектируется отдельно.

До реализации дополняется общая матрица locks: accepted intent/plan admission
согласуется с gate/scope/Operation/Effect/Attempt и trust locks существующих
контрактов. В транзакции нет внешнего I/O. Ошибки scope/permissions,
неполнота/несовпадение и CAS conflict различаются; отказ не оставляет seal,
Effect либо Guard частично. Глобальный SERIALIZABLE и доверие GUC не заменяют
проверок принадлежности и полномочий.

**Приёмка нового среза.** RED сначала повторяет существующие трассы на
`275725e`. На исправленной схеме действуют отдельные реальные LOGIN, а не
суперпользователь с actor_ref. Негативный сценарий проверяет точную причину,
неизменность данных и отсутствие побочного разрешения I/O.

| ID | Вход/порядок | Ожидаемый результат и мутант |
|---|---|---|
| PA-01 | Effect с ресурсом вне sealed plan | Отказ без Effect; удалён membership check |
| PA-02 | Новый ресурс в уже sealed inventory | Отказ; разрешён поздний INSERT |
| PA-03 | Writer создаёт intent, plan, resource/session identity либо Guard | Отказ нужной capability; прямой grant или чужой definer EXECUTE |
| PA-04 | Имя Deployment совпало, cluster/session другой | Отказ; сравниваются только namespace/name |
| PA-05 | Deployment совпал, container либо revision/principal/transport другой | Отказ; одно из bindings опущено |
| PA-06 | Caller подставляет digest inventory, скрывая item | Store вычисляет полный inventory/отказывает; доверен supplied digest |
| PA-07 | Конкурентные seal и INSERT item, оба порядка | Один полный immutable inventory, никаких поздних items; отсутствует parent lock/recheck |
| PA-08 | Unsealed/NULL plan, неподдерживаемый kind | Нет Kubernetes Effect; стадия/тип игнорируются |
| PA-09 | После создания меняется provenance Operation/plan/session | Отказ, старые связи сохраняются; защищён только effects.resource_id |
| PA-10 | Guard от другого Effect/Attempt либо с чужим digest/scope | Отказ; приняты поля caller без authoritative joins |
| PA-11 | Легальный intent → seal → Effect → Attempt → Guard | Успех в своей области; ошибочно запрещён весь admission |
| PA-12 | Легальный Create и owned Update, два независимых scope | Оба допустимы без взаимной блокировки; singleton/глобальный hold |
| PA-13 | Повтор command после COMMIT и после ROLLBACK, несовпадающий payload | Исторический результат/новое единственное применение/conflict; новое право dispatch не выдаётся |
| PA-14 | Запись item либо журнала seal падает посреди операции | Нет частичной публикации; данные пишутся отдельной транзакцией |
| PA-15 | DEFAULT PRIVILEGES, inherited роль, PUBLIC EXECUTE, SET ROLE/GUC | Нет обхода; группа/DTO вместо authenticated principal |
| PA-16 | Старый plan без подтверждённой квалификации после установки | Не считается sealed; автоматическое доверие историческому digest |

У каждого мутанта должен быть свой named oracle. Неправильный SQLSTATE,
setup failure, timeout и отсутствие корректного положительного пути не kill.
Исходный observation probe TI-01 при отказе writer в Guard способен подставить
admin-фикстуру: для приёмки новой границы такой fallback запрещён. Для
положительного пути используется только предусмотренная capability.

Регрессия сохраняет `001–006`, выбранный proof, NO_EFFECT/retry, journal,
recovery, права Witness и исходные SQL-тесты. Пять nested Go/PG baselines
перепроверяются при изменении общей поверхности. Взаимное соответствие
expected_digest/Effect/plan (FW-03), свежесть/последний proof (FW-04), настоящая
криптография и новый production store остаются отдельными явно открытыми
задачами. Закрытие TI-01 можно заявлять только после реализации, отрицательных
тестов, положительной вертикали и независимого ревью, а не по этому документу.

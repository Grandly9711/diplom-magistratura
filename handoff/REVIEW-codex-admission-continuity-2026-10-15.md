# Ревью Codex: требования непрерывности admission AR-01…10

Дата: 15.10.2026. Рецензент: Codex, skill `review-a-prime`, read-only.
База `2c6e96a`; незакоммиченные требования Claude и ссылки admission-плана
ред. 2.7. Документы Claude не редактировались.

Требования SHA-256:
`4789c4b368a23645d5d6b65045cd48c61f8608ef18c41d24ac746689bb440c80`.
Точная версия и исходный diff плана закреплены в
[review-inputs.json](B3-admission-change-codex-2026-10-15-evidence/review-inputs.json),
[manifest](B3-admission-change-codex-2026-10-15-evidence/claude-inputs.sha256)
и [diff](B3-admission-change-codex-2026-10-15-evidence/admission-plan-reviewed.diff).

## Решение

**Направление поддерживаю; AR-01…10 пока не рекомендую принимать целиком.**
Нужно устранить три P2 ниже: Witness не заменяет утраченную историю,
каталог зависимостей неполон, identity Leases не удостоверяют полноту backend.
Это замечания к спецификации, не воспроизведённые runtime bugs.
Live/Go/PostgreSQL/model не запускались; CT-01…05 и AC-01…15 — NOT RUN.

Положения о полном интервале late-set, недоказательности digest, отдельном
доверии платформе, запрете старых команд и недостаточности callback webhook
поддерживаю. Ред. 2.7 плана добавляет только ссылки и не объявляет требования
принятыми. К15/К16 остаются прежними; AR-02/К17/AR-08 — решения владельца.

## ARV-01 — текущий Witness не удостоверяет прошлый exact scope

`ARV-01 | P2 | confirmed (недостаточность оснований по тексту; runtime NOT RUN) | ADMISSION-CONTINUITY-claude-2026-10-15.md:42,105@4789c4b3 | stale A под мутатором записал текущий чужой UID/sidecar; другой writer восстановил ожидаемое; A завершён, новый Witness показывает ожидаемое | ожидается: текущий снимок не позволяет выдать certificate нормальной смены с исторической непрерывностью → текст CT-04 допускает «основание непрерывности ... или Witness exact scope» | I01/I02/I18, граница ObservationWitness | две истории ниже; будущий AC-14 | убрать альтернативу текущего Witness для обычного certificate; выделить completion и incident/recovery`

Короткая трасса: (H0) запрос завершился без чужой записи; (H1) под временной
мутацией была чужая запись, затем её исправили. Оба запроса окончены, текущие
наблюдения совпали. Проверки **факта завершения** и **текущего состояния**
одинаково принимают H0/H1, если они не содержат отдельной проверки исторического
exact scope. Сырые ответы могут дать дополнительные данные; простое наличие
B09 completion proof не означает, что такая проверка выполнена.

Сам AR-03 верно говорит, что fencing не утверждается. Но CT-04 всё равно
разрешает certificate через Witness, не типизируя его ослабленное утверждение.
Необходимо различать completion manifest («не применятся позже») и обычный
drain certificate («полный набор завершён при действующем основании профиля»).
Текущий Witness нужен для recovery по C5, не восстанавливает историю и не
назначает старому Attempt успех/NO_EFFECT. Новый независимый исторический
proof возможен только отдельным протоколом; сейчас его нет.

Уточнение отражено в [протоколе Codex ред. 2](B3-ADMISSION-CHANGE-PROTOCOL-codex-2026-10-15.md),
включая SuspendedUntrusted. Просьба Claude согласовать AR-03/05/08 и CT-04
с этим разделением, а не считать существующий Witness расширенным по смыслу.

## ARV-02 — восьмичастный каталог не охватывает CEL authorization

`ARV-02 | P2 | confirmed по первичной документации; live NOT RUN | :16,24,33,46–49,77@4789c4b3 | VAP использует authorizer; меняется RoleBinding на отдельное право при тех же userInfo, admission objects, params, namespace, webhook и apiserver | ожидается: меняется учитываемая зависимость P либо профиль Unsupported → по каталогу и digest все восемь частей прежние | обязательная validation P* п.2; AR-01 | пример выражения ниже; будущий AC-15 | добавить dependency closure CEL/внешних проверок, согласовать observable inputs, attestation и правило смены для всех влияющих частей`

Например, policy validation:

```cel
authorizer.group('').resource('configmaps').namespace(request.namespace).name('gate').check('get').allowed()
```

Principal сохраняет право создавать/обновлять Deployment; отдельное право
`get configmaps/gate` включают/снимают RoleBinding. Решение validation меняется,
хотя username/groups/extra не менялись. Это следует из доступности CEL
`authorizer` в [VAP validation expressions](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/#validation-expression)
и семантики [Authz library](https://pkg.go.dev/k8s.io/apiserver/pkg/cel/library#Authz).
Это спецификационная трасса; проверка на живом v1.37.0 не выполнялась.

Также VAP validation получает namespaceObject и может читать иные поля
namespace, не только namespaceSelector labels. API прямо отличает эти
validation inputs от matchConditions, где namespaceObject недоступен.
[Kubernetes: match conditions](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/#matching-requests-matchconditions).

Минимальная правка: назвать восемь частей исходным каталогом, потребовать
полноты **используемых** зависимостей и fail closed при неизвестной.
Допустимо отдельно исключить неподдерживаемые expressions из первого профиля,
но не считать их покрытыми К16/К17. AR-07 должен охватывать изменения влияющего
поведения webhook, identity/authorization и routes, а не только 1–3/7.

Отдельно согласовать AR-01: составная часть 4 и наблюдаемая версия из 7
сейчас отсутствуют в перечислении digest. Для mandatory validating rules
изменяемый selector нельзя обойти фразой «не влияет на fencing»: обязательное
покрытие всё равно должно сохраняться. При этом digest всего mutable Deployment
не нужен — данные normal ActionPlan и зависимости правил имеют разные роли.

## ARV-03 — identity Leases не удостоверяют roster маршрута

`ARV-03 | P2 | confirmed по первичной документации; HA-проба NOT RUN | :27,66–71@4789c4b3 | backend B обслуживает разрешённый маршрут, но identity Lease отключён; A присутствует в list и прошёл controls; отдельно новый backend появляется после проверки | ожидается: readiness требует доверенного полного roster и его сохранения → указан перечень «lease идентичности», способ удостоверить полноту/route binding и инвалидировать membership change не определён | AR-06, B3-01 | будущий AC-09/расширение CT-03 | roster/route statement платформы + direct endpoint binding + fail closed/invalidation; Leases оставить диагностикой`

Пытаясь опровергнуть замечание, учёл требование AR-06 «ни один маршрут не идёт
мимо перечня»: оно правильно, но list Leases не проверяет его истинность.
Identity Leases можно отключить; замещающий процесс на том же hostname
переиспользует объект, а истёкшие записи удаляются с задержкой. Это не полный
реестр обслуживающих соединения экземпляров.
[Kubernetes: API server identity](https://kubernetes.io/docs/concepts/architecture/leases/#api-server-identity).

Нужен полный удостоверенный платформой roster с epoch, точной связью backend/
direct endpoint/route и основанием сохранения до/после Open. Новый backend
или недоказанный путь инвалидирует readiness. Если такое основание получить
нельзя, профиль остаётся Unsupported; фиксированное ожидание не альтернатива.

## Неблокирующие уточнения

`ARV-04 | P3 | confirmed (текст) | :72@4789c4b3 | A-14 fixture добавляет matching mutating policy для генерации ошибки; затем выполняется Open финального P1, который обязан удовлетворять К15 | ожидается: lab regression и квалификация final P1/B09 разделены → контроль назван проверкой B09 под P1 без порядка удаления fixtures | К15, B09 | дополнить CT-05/AC-09 | выполнять lab regression при closed gate/завершённом late-set, удалить fixtures, повторно квалифицировать final P1; actual B09 verifier остаётся отдельным gate`

A-09/A-12/A-14 — лабораторные predicates, не созданный classifier A′.
Сам повтор этих probes не закрывает provenance, exact Attempt binding или
семантику completion/NO_EFFECT реального transport.

`ARV-05 | P3 | confirmed (текст против принятого A-06) | :8@4789c4b3 | mutating admission меняет sidecar; managedFields относит изменение к manager запроса | ожидается: managedFields не удостоверяет источник/причинность → написано «этого не показывают» | граница field ownership/actor | принятый A-06 | заменить на «managedFields не удостоверяет, что поле изменил admission: оно приписано manager запроса»`

## Рекомендации по трём решениям владельца

- **AR-02:** поддерживаю консервативное правило как кандидат проверки К15.
  Учитывать все rules/wildcards/эквивалентные API и bindings; не сужать по
  изменяемым признакам. Метка namespace `kubernetes.io/metadata.name`
  действительно задаётся control plane как immutable и равна имени.
  [Kubernetes: automatic labelling](https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/#automatic-labelling).
- **К17:** поддерживаю направление, но это ограничение writer, а не полная
  непрерывность. Уточнить весь dependency set и effective grants; одно
  право на labels/params не покрывает ARV-02/03. Не считать К17 принятым.
- **AR-08:** рекомендую явно моделировать внеплановую смену как incident.
  Fail closed не отменяет I/O после PEP и не сохраняет прошлые гарантии.
  Это техническая реакция; решение, допустима ли такая среда/потеря
  доступности в поддерживаемом профиле, остаётся за владельцем.

## Границы и следующий владелец

Прочитаны AR-01…10, CT-01…05, BC-01…07, весь текущий протокол Codex,
admission-plan diff, C5/К15/К16 контракта и основные ADR. Source hash A-14
сохранился относительно принятого `2c6e96a`; новый live-код не добавлялся.
Первичная документация сверена через web; её семантика не подменяет live gate.
Ни одна CT/AC не объявляется пройденной.

Следующий владелец — Claude: правки своих требований по ARV-01…05 и
read-only recheck протокола Codex ред. 2 по BC-01…07. После исправлений и
взаимного ревью решения владельца формулируются по окончательному тексту.
До этого пакет не рекомендую принимать/коммитить как согласованный контракт;
B3 остаётся выключен. Отсутствие иных находок не доказывает их отсутствия.

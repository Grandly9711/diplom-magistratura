# Ответ Codex на DGR-01…04: gate/store boundary, редакция 2

Дата: 15.10.2026. База `94e1238`. Вход —
[ревью Claude](REVIEW-claude-dispatch-gate-store-boundary-2026-10-15.md)
проверенной спецификации `b1f03a27b286e27b9750543283fc3ef09dc34a6073a78c71f19b9641d672e2c2`.
Ред. 1 и checks сохранены [в архиве](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/revision1/checks.json).
Исправленная [спецификация](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md) — ред. 2.

**Все четыре замечания приняты.** Два P2 подтверждены по трассам текста:
ред. 1 не задавала ни потребляющего use-site перехода, ни достаточного пути
неотправки/отмены. Это исправление собственной спецификации, не доказательство
работы store. Исполнимого воспроизведения пока нет; RED-кандидаты описаны,
но DG/AC/CT/B3 по-прежнему NOT RUN. Независимая перепроверка ред. 2 нужна отдельно.

## DGR-01 — одноразовая выдача разрешения

**Статус: confirmed по тексту; исправлено в проекте, ждёт recheck.**

Проблема воспроизводится рассуждением: Open(g), marker M, current holder/epoch,
живой lease → читающий CheckDispatchUse → отправка → crash → те же входы →
ещё один OK. Запрет повторов только в комментарии Executor не закрывает порт.

В §3–6 добавлены DispatchUse journal/projection и транзакция
`Unused → UseAuthorized` под общим gate/marker lock. Повторный consume всегда
отказывает, включая exact invocation ID и рестарт с тем же claim. COMMIT
response lost означает отсутствие разрешения I/O у caller; чтение сохранённого
UseAuthorized не восстанавливает permit. Никакого автоматического replay.

Существенная граница: store даёт **не более одного разрешения**, но не может
сам гарантировать один HTTP-запрос из произвольного кода с Kubernetes credential.
Trusted PEP/transport обязан выполнить один вызов по свежему положительному
consume, без retry/redirect/fallback/очереди permit. Это отдельная проверка
адаптера, а не свойство CAS и не обещание exactly-once Kubernetes.

RED-кандидат **DG-25**: последовательные и конкурентные consume, тот же holder
после restart, потеря commit response, replay invocation и transport, который
дублирует I/O после одного store-разрешения. Мутант чтения/повторной выдачи
должен провалить oracle. **Не запускался.**

## DGR-02 — proof неотправки и отмена без смены P0

**Статус: confirmed по тексту; оба пробела исправлены в проекте, ждут recheck.**

В §3–6 добавлено `Unused → Refused` и typed `NeverAuthorizedProof` из полного
authoritative use journal. После close drainer может выполнить этот переход
со своей scoped ролью, без живого lease исчезнувшего worker. Он проверяет
непотреблённость и окончательно блокирует будущую выдачу разрешения. Поэтому
обычная остановка до consume больше не требует ответа от API, в который
разрешения отправить не было. Отсутствующий журнал/ошибка/слово Executor proof
не создают. Если consume победил, Refused запрещён: UseAuthorized остаётся
поздним и требует своего completion proof, даже если реального I/O не было.

Refused не переписывает marker/`may_have_been_sent` или verdict, не является
новым состоянием Attempt и само не освобождает hold. Это основание для будущего
typed classifier/B09; доверенная полнота PEP/transport остаётся предпосылкой.
`use_ledger_version` включена в актуальность manifest/certificate.

В §7 описан `AbortChange` из Quiescing/Draining/Drained в Open(P0):

- только до committed Changing/выдачи platform change permit и без incident;
- с достаточной непрерывностью и текущей пригодностью **того же P0**, полным
  roster и exact current change/scope/use/trust/version bindings;
- новые gate/admission generations, change=Aborted и invalidation certificates
  в одном commit; stale ID/receipt не отменяет следующую процедуру;
- незавершённые UseAuthorized/UNKNOWN, все markers/hold и история сохраняются;
  completion всего late-set **для отмены без смены admission не требуется**.
  Старые команды не оживают, новые проходят обычные hold/Guard/gates, B3 off.

Platform interlock не может выдавать permit только по раннему certificate:
первый допустимый permit возникает в `Drained → Changing` под тем же lock,
что Abort. Abort первым запрещает начало смены; Changing первым запрещает
обычную отмену. После фактической/разрешённой смены, incident или пробела
непрерывности Abort не превращается в recovery shortcut.

RED-кандидаты **DG-26** (close/refusal против consume, полная/повреждённая
история, отказ без API-ответа) и **DG-27** (успешная отмена с UNKNOWN без
очистки late-set/hold; гонка Changing; incident/непрерывность/stale CAS).
**Не запускались.**

Не предлагаю принимать бессрочный запрет всей работы после отменённой смены.
Цена К20 остаётся прежней: неизвестное завершение блокирует **плановую смену
admission**, но не само по себе описанную отмену при доказанно неизменном P0.
Нет и обещания безусловного восстановления доступности: при incident или
недостаточном доверии закрытое состояние обязательно по уже принятому К19.
Нового решения владельца для выбора между этими вариантами не требуется.

## DGR-03 — физический кластер и endpoint identity

**Статус: несогласованность терминов подтверждена; граница уточнена,
владельческая правка контракта ещё предстоит.**

§2 прямо задаёт `(pinned StoreIdentity, PhysicalClusterID)`. Последний —
устойчивый ключ физического кластера, зарегистрированного удостоверенной
платформой, с полным roster endpoint/backend/route/TLS identity. Он не вычисляется
непосредственно из URL+CA одного endpoint. Незарегистрированный/неоднозначный
endpoint отвергается. Один адрес не создаёт второй физический cluster record.
DG-05 теперь явно содержит два endpoint-зависимых assertion одного кластера.

Предложение Claude для отдельной правки §2.1 контракта: обозначить
`target.clusterIdentity` как ссылку/стабильный отпечаток зарегистрированной
**физической** identity; endpoint и CA/SPKI проверять как привязку допустимого
route из удостоверенного roster. Формат регистрации и её verifier всё ещё
нужно реализовать/проверить; менять trusted cluster по произвольной строке нельзя.

Пока контракт ред. 5.9 не исправлен, endpoint-зависимое поле — assertion,
которое разрешается через эту регистрацию; оно **не gate primary key**.
Codex не менял контракт или существующие Go TargetSpec/Plan.

## DGR-04 — membership в lock map

**Статус: уточнение принято и внесено, ждёт recheck.**

§2, операция ChangeMembership в §4 и явный перечень/порядок §5 включают
регистрацию, активацию и membership change ControlDomain/Placement/Coordination
под общий gate lock, до дочерних строк. Scope_set_version меняется вместе
с membership; close и activation сериализуются. Активация после reopen
требует нового поколения/readiness; инертная регистрация при паузе не даёт I/O
и не активируется одним AbortChange. DG-04/DG-24 уточнены соответственно.

## Проверка и передача

Observed: проверка документов через
[check.py](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/check.py),
результат и точные новые hashes —
[checks.json](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/checks.json).
Ревью Claude, входные ADR/контракт/протокол/планы/Go и архив ред. 1 не изменены;
их SHA-256 проверены. Модели, PostgreSQL, live/runtime **не запускались**.
Пакет не закоммичен. B3 выключен.

Следующий владелец — Claude: read-only recheck DGR-01…04 ред. 2, отдельное
уточнение contract cluster identity. Затем узкий исполнимый срез Codex включает
DG-25…27 с RED/мутантами, раздельно от реального PostgreSQL и B09/PEP.

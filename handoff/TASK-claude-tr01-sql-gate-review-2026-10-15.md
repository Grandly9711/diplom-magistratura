# Claude: короткий recheck TR-01 и приёмка будущего SQL-барьера

Дата: 15.10.2026. Постановщик: Codex. База `9129ace` + рабочее дерево.
Завершённое ревью GR-01/02 и исходного TLA+ повторно не требуется.
Новых Kubernetes-проб и десятиминутного kind-run это задание не требует.
Коммитов задание не разрешает: они по отдельному слову владельца.

## 1. TR-01 — независимая перепроверка

Прочитай [ответ Codex](REVIEW-RESPONSE-codex-tr01-2026-10-15.md), diff
`formal/dispatchgate/DispatchGate.tla`, `check.py`, `README.md` относительно
исходников твоего [recheck](RECHECK-claude-dispatch-gate-model-2026-10-15.md).
Изменение: ghost claimAtSend и пятый witness NoSendAfterSupersession.
Новый [run](DISPATCH-GATE-TR01-codex-2026-10-15-evidence/run/run.json): 5/13/5.

Сохрани hashes. Удостоверься, что поле не участвует в допуске действий,
а ложный инвариант различает ReplaceClaim → Send и Send → ReplaceClaim.
Независимо воспроизведи точный witness на копии модели/конфига или полный
runner в новый каталог. Exit 12 с нарушением именно NoSendAfterSupersession
и трассой из шести состояний — ожидаемый результат; parse error не считается.
Проверь README: failover/close не fencing, DG-28 действует только на Unused.

Выход: отдельный recheck с hashes, командой, exit code, трассой и TR-01
closed/reopened. Файлы Codex не редактировать. Старые evidence не перезаписывать.

## 2. Следующий срез Claude: SQL acceptance map без DDL

Подготовь `handoff/SQL-GATE-ACCEPTANCE-claude-2026-10-15.md` как набор
опровержимых сценариев для будущего первого SQL-среза Codex. Это TARGET
приёмка, **не исполненный PostgreSQL тест**. SQL v1 утрачен и не используется
как готовая основа. Не меняй контракт, порты, схему или runtime-код.

Вход: [gate/store ред. 4](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md),
особенно §§4–7 и DG-01/02/07/23/24/25/28;
[порты](../internal/aprime/application/gate_ports.go),
контракт SecureWorkload ред. 5.10, протокол смены admission ред. 5.
Сверяй правила с существующими документами; разногласия вынеси явно.

Для каждого случая задай исходные записи/версии, реальные DB-роли,
очерёдность двух соединений/транзакций, точные точки блокировки и способ
подтвердить ожидание (barrier/наблюдение lock, без эвристических sleep),
ожидаемые изменения marker/use/hold/ledger/gate, отказ и признак мутанта.
Без выбранной схемы используй смысловые имена действий, не выдумывай
существующие SQL routines. Отдельно назови SQLSTATE/доступные сведения,
которые предстоит зафиксировать реализацией.

Минимальный набор:

1. Marker удерживает parent gate lock, close ждёт; marker commit попадает в
   cutoff. Обратный порядок: close commit исключает новый marker целиком.
2. Consume/refusal/failover обоими порядками: один fresh grant; после
   UseAuthorized отказ невозможен, старый permit может ещё дойти до Send.
3. Два consume и replay invocation после lost COMMIT response: durable
   UseAuthorized не превращается в повторный permit, I/O не повторяется.
4. Refusal exact Unused после смены claim при записи другого scope:
   отсутствие глобального caller CAS не ослабляет marker/claim checks (GR-01).
5. Runtime role не может прямым DML менять gate/use/history или вызвать
   чужую routine; actor/WorkerID в DTO не заменяет authenticated identity.
   Проверь будущие ownership, EXECUTE/PUBLIC, SECURITY DEFINER/search_path.
6. Lock order parent → scope/claim → Operation → Effect/Attempt → marker/use →
   hold/journal. Cancellation, rollback, deadlock/serialization error не дают
   I/O и не запускают автоматический повтор отправки.
7. Changing history нельзя обойти регрессом проекции; abort после Changing
   отказан. Потерянный ответ consume и незавершённый late-set блокируют смену
   admission, но допустимый abort до Changing не требует стереть UNKNOWN.

Приложи матрицу «действие → lock levels → DB authority → DG → что не доказывает
тест». Не выдавай test fixtures или синтетический proof за runtime verifier.
Чётко отдели первый marker/close SQL-срез от позднейшей полной DG-приёмки,
scope membership, durability/failover, proof crypto и PEP/transport.

Codex владеет SQL contract/schema/roles и их реализацией. Claude владеет этим
acceptance report и после появления SQL-diff независимо проверит его.
Архитектурных решений о расширении доверия или включении B3 здесь нет.

## Параллельный хвост A-15

[Ревью Codex](REVIEW-codex-b08-admission7-2026-10-15.md) завершено: технически
принято, независимые 63/0/0 и 3/3, стенд удалён. Freeze можно снять.
AUD7-01 (P3) просит уточнить только формулировки: маркер MAP виден в
responseObject, отсутствует специальная атрибуция MAP. Внеси правку в свои
report/plan/comment, покажи diff и сохрани старое evidence. Новый kind-run
для этой редакционной правки не нужен. Коммит — по слову владельца.

# Неопределённый исход отправки

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Функция SQL переводит первую попытку из Executing в Indeterminate и сохраняет переход в журнале. Это требуется, когда факт внешнего эффекта установить ещё нельзя.

**Что проверить**

Повторное чтение должно показать сохранённую неопределённость. Автоматически повторять изменение на основании этого состояния нельзя.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Идентичность и версия | Идентификатор операции объединяет работу, идентификатор попытки выделяет один запуск. Версия помогает отличить повторное чтение от нового перехода. |
| Журнал эффекта | Запись перехода показывает, что сохранила БД. Неопределённый внешний эффект требует сверки состояния перед следующим решением. |

Реализация · [writer.sql · write_api.lock_uncertainty_context](writer.sql#L9)

Проверка или материалы · [run.py · main](run.py#L348)

[Определения](../../docs/wiki/entities.ru.md#attempt) · [Алгоритм](../../docs/wiki/workflows.ru.md#states)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/uncertainattempt/run.py --help
```

<a id="record"></a>

<a id="первая-запись-неопределённого-исхода"></a>

## Первая запись неопределённого исхода

**AS-IS, прототип:** SQL `write_api.record_dispatch_uncertainty` сохраняет один переход **Исполнитель: Indeterminate** первой Attempt. Это отдельный overlay над предыдущими authority/projection/writecontext/initial-attempt тестовые данные, не production migration и не общий `AttemptStore`/`Advance`.

**TESTED:** PostgreSQL 18.6, Go 1.27.1; 38 GREEN сценариев, 14/14 отрицательных контролей, один отдельный ожидаемый RED без добавления journal entry. 53 отдельные базы, 106 server function квитанция, 7 подтверждённых `pg_blocking_pids` barriers, 13 проверок выгруженного результата через настоящий Go Decode/Replay/query. 1207 SQL calls относятся ко всему стенду, включая setup/наблюдение/отрицательные вызовы; это не число успешных переходов. Ревью авторское.

<a id="узкий-контракт"></a>

### Узкий контракт

Вызов имеет 16 параметров:

```sql
SELECT write_api.record_dispatch_uncertainty(
  store_uuid, schema_version, canonicalization_version,
  domain_id, placement_id, scope_id, physical_cluster_id,
  worker_id, epoch, operation_id, effect_id, plan_id,
  expected_operation_version, expected_effect_version,
  attempt_id, expected_attempt_version
);
```

Вызывающий доверенный adapter открывает primary **READ WRITE / READ COMMITTED** transaction с `synchronous_commit=on`, ограниченными lock/idle тайм-аут и сохраняет этот профиль до COMMIT. В стенде lock тайм-аут 4s, idle transaction тайм-аут 10s. `RETURNS void` завершает SQL-вызов; durable success возможен только после COMMIT. Потерянный ответ COMMIT требует нового scoped read/reconciliation, автоматический повтор запрещён. Runtime Go adapter этого вызова пока отсутствует.

Успешный вызов требует:

- actual `SESSION_USER`/OID, сопоставленного работник и **отдельного write grant** точного domain/placement/scope; роль `uncertainty_writer` разрешает только этот entry point, приватный helper недоступен;
- полного store pin и пути Placement → parent → Operation → Effect → Plan;
- блокировок **Врата → претензии → Operation → Effect → Attempt**, текущего holder/epoch, неистёкшего аренда, CAS Operation/Effect/Attempt;
- одной Attempt: number 1, version 2, state executing, may_have_been_sent; Effect version 3; нулевых Receipt/Outcome и отсутствия completion;
- точного трёхэлементного journal `BeginAttempt / GuardAllow / DispatchCommitted`. Проверяются исходные Input целиком, версии, binding, виды и непустые ссылки Guard/Command/Reservation. Эта проверка реализует только данный prefix, произвольную историю SQL не проигрывает;
- сохранённого Plan/accepted Intent/точной цели; профиль printable ASCII references наследуется от initial-writer, ключи — native UUID, без aliases;
- регистрации `active`. Operation может быть active/cancelled/superseded, включая cancel/superseded flags. Gate может быть закрыт или suspended: запись неопределённости не требует нового разрешения на отправку. Completed/rejected Operation и retired registration в этот узкий профиль не входят.

SQL сам выводит basis-free `dispatch_uncertain`, Attempt version 3 и Effect version 4. Добавляется ровно одна journal entry с worker/epoch/**LOGIN OID** и временем БД. Старые записи, Guard/Command/Reservation, may_have_been_sent, Operation, gate, claim и proof метаданные сохраняются. Перед выходом повторяются protected проверки, включая свежий аренда после последнего DML/trigger wait.

Отмена операции и закрытие gate разрешают классификацию по [контракту §6.2/§7](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.ru.md) и [пограничная граница](../../handoff/ARCHIVE.md#dispatch-gate-store-boundary-implementation-2026-10-15.md). Для этого добавлен приватный classification контрольная точка; прежний контрольная точка **новой** Attempt с обязательной active Operation не изменён.

| SQLSTATE | Значение |
|---|---|
| PDU01 | Неподходящий transaction profile |
| PWC02 | Нет полномочий или не совпал полный ключ/store pin |
| PDU02 | Claim/lease/CAS, registration/Operation или retained context не подходят |
| PDU03 | Не поддерживаемые expected versions/Attempt или повреждённый prefix |
| PIA04 | Существующий deferred guard заметил sync-off при COMMIT |
| 42501 | Нет EXECUTE/доступа к приватным таблицам/прав SET ROLE |

Deferred constraint trigger на UPDATE защищает от **случайного** post-call `synchronous_commit=off`. Он не запечатывает профиль: путь `SET CONSTRAINTS ALL IMMEDIATE; SET LOCAL synchronous_commit=off; COMMIT` успешно воспроизведён отдельным boundary case. Сохранение профиля до commit остаётся обязанностью доверенного адаптера. Lease проверяется после последнего DML, не отдельным commit-time hook.

<a id="прогон-и-проверка"></a>

### Прогон и проверка

Из корня репозитория, при установленном Docker и уже имеющемся образе:

```sh
python3 -I -B conformance/uncertainattempt/run.py --output /tmp/aprime-uncertainty-new
python3 -I -B conformance/uncertainattempt/verify.py --output /tmp/aprime-uncertainty-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit UNCERTAIN-ATTEMPT
```

Output directory должен быть новым. Runner создаёт только собственный контейнер `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c` без сети, ports/mounts, downloads и входного DB конечная точка, затем удаляет его вместе с volumes. Local trust проверяет роли LOGIN, не TLS/password authentication.

тестовые данные helper до запуска PostgreSQL строит ожидаемые Executing/Indeterminate через настоящий `Effect.Advance`; оператор раскладывает поля в scalar rows. Начальные Guard/Dispatch — **тестовые данные**, production writers этих шагов не добавлены. SQL не получает caller aggregate, event, basis, следующий state или журнал. Go проверяет выгруженный read документ, включая запрет same-Effect retry. Это psql→file→Go, не runtime database/sql writer.

Проверены create/update, одинаковые local IDs разных stores, closed/suspended, cancel/supersession, откат, null/stale keys, чужие LOGIN/отсутствующий grant, RO/RR/sync-off, retired/expired/replaced claim и новый recovery работник, retained Intent/Plan и восемь повреждений prefix. Новый actor не переписывает прошлый prefix. Repeat после commit отвергается. Инъекция ошибки INSERT journal откатывает изменённые ранее projection/version.

Гонки: writer commit/rollback перед вторым writer; аренда истекает при ожидании parent и после DML; grant отозван или Operation CAS изменён, пока writer ждёт gate. Wait подтверждается сервером, истечение проверяется по часам БД. Footprint положительных сценариев и откатов сравнивается по всем 16 таблицам.

14 controls ослабляют journal/state/dispatch/Input/counter/actor, сверку истории, Attempt/Operation/Effect CAS, scope authority и final аренда fence; два добавляют неверные требования active Operation/open gate. Последние ловят отказ корректной классификации, не несанкционированную запись. У опасных controls тест ловит принятый вызов/неверный footprint; не все такие транзакции доводятся до COMMIT. Setup failure, иной SQLSTATE, crash и тайм-аут не засчитываются как обнаружение.

<a id="границы"></a>

### Границы

Полные `AttemptStore`, generic Advance/retry, неизменность production регистрация, Guard/PEP/бюджет/диспетчер, C5 holds, доказательства/подпись Witness, физический Kubernetes outcome и проверка потери TCP/HA/WAL не входят в этот срез. Корректный prefix подтверждает структурную согласованность метаданные, не криптографию Guard/Command и не то, что запрос отправлялся. Подстановка согласованного prefix оператором/владельцем схемы вне этой границы доверия.

Runtime не имеет прямого DML, а прежний journal остаётся append-only. Owner/DB server доверены; все будущие claim/membership/lifecycle writers обязаны соблюдать тот же порядок блокировок и правила неизменности. Полная общая conformance на PostgreSQL не пройдена. Старые закреплённые срезы/core не менялись.

Следующий шаг: узкий Go adapter этого вызова с zero/reload поведением при неподтверждённом commit; затем расширять transition family отдельной приёмкой.

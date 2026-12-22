# Первая попытка исполнения

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Владелец транзакции передаёт составной ключ работы и ожидаемую версию. Функция SQL создаёт запись Proposed для эффекта с пустой историей.

**Что проверить**

Повторное чтение должно вернуть ту же запись после подтверждённого commit. Исполнение внешнего действия требует отдельного разрешения.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Идентичность и версия | Идентификатор операции объединяет работу, идентификатор попытки выделяет один запуск. Версия помогает отличить повторное чтение от нового перехода. |
| Журнал эффекта | Запись перехода показывает, что сохранила БД. Неопределённый внешний эффект требует сверки состояния перед следующим решением. |

Реализация · [writer.sql · write_api.initial_keys](writer.sql#L16)

Проверка или материалы · [run.py · main](run.py#L388)

[Определения](../../docs/wiki/entities.ru.md#attempt) · [Алгоритм](../../docs/wiki/workflows.ru.md#states)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/initialattempt/run.py --help
```

<a id="record"></a>

<a id="первая-попытка-атомарная-запись-proposed-и-genesis"></a>

## Первая попытка: атомарная запись Proposed и genesis

**прототип TESTED**, база 66ff68c, 17.10.2026. PostgreSQL 18.6, Go 1.27.1. Run6: **26 GREEN / 20 мутанты / 1 ожидаемый RED**, 1082 SQL calls, 4 подтверждённых server barriers, 376 function квитанция и 42 проверки существующими Go codec/query. Cleanup true. Это авторская проверка, без независимого ревью.

`write_api.commit_initial_attempt` создаёт **только первую попытку пустого Effect**. В одной caller transaction записывает Proposed с AttemptVersion=0, EffectVersion=1 и один `BeginAttempt` journal entry с нулевым Input. Сохраняет исходный authenticated worker/epoch/LOGIN OID в audit payload. Operation, Plan, placement, аренда, grants и соседние records не меняет.

Это первый SQL writer поверх экспериментальных scoped records, не реализация полного `application.AttemptStore`: нет retry/Advance, production schema, Go DB writer, процессов или Argo CD. Unchanged AttemptStore Run на PostgreSQL по-прежнему **NOT RUN**. Caller передаёт только key, expected CAS и AttemptID, не новый state, aggregate, Input, Guard или доказательство.

```sh
python3 -I -B conformance/initialattempt/run.py --output /tmp/aprime-initial-new
python3 -I -B conformance/initialattempt/review.py --output /tmp/aprime-initial-review-new
python3 -I -B scripts/check-historical-evidence.py --original-audit INITIAL-ATTEMPT
```

Runner требует Python 3, Go, Docker и заранее установленный pinned image прежнего PostgreSQL-стенда. Не принимает чужой конечная точка, не скачивает образ, создаёт свой контейнер без network/ports/host mounts и удаляет его с volumes. Новый output обязателен. Старые authority.sql, projection.sql и writecontext kernel загружаются без изменений, затем новый overlay; Attempts/journal должны быть пусты при установке. Production SQL/001/002/003/К24 не меняется.

<a id="профиль-и-проверка-записи"></a>

### Профиль и проверка записи

Действуют exact LOGIN/OID mapping и отдельный write ACL предыдущего контрольная точка. Execute initial API получает только `initial_attempt_writer`; только для чтения или контрольная точка group сами такого права не получают. WorkerID остаётся assertion, а не credential. Нет direct DML runtime в private tables.

Под gate→claim→Operation→Effect locks проверяются full scoped key, primary READ COMMITTED READ WRITE, synchronous_commit=on, live holder/epoch/lease, Active Operation/registration и CAS. Дополнительно сверяются cancellation/ supersession flags, retained Plan vs accepted Intent и точный placement target. Непустые Attempts/journal при EffectVersion=0 отвергаются без ремонта.

Plan validator — явно ограниченный профиль формы codec v1: точные JSON keys, integer revision до MaxInt64, apps/v1 Deployment target, Create/SSA Update preconditions. Nonempty метаданные refs ограничены printable ASCII без пробелов; Идентификаторы — родные UUID. Подмножество не нормализует строки и не добавляет UUID aliases. UID/resourceVersion сохраняются строками; в Update проверен opaque RV `rv/9007199254740993`. Позитивные Plan тестовые данные используют direct_mtls. Это структурные проверки, не authorization/evidence/signature verification.

AttemptID уникален **в логическом store/domain** текущего прототипа `control_domains.store_uuid UNIQUE`; проверен конфликт в другом scope. Другой logical store может иметь тот же local ID. Это не принятие окончательной production ID/registry policy и не решение duplicate physical-cluster регистрация.

После последних INSERT/UPDATE повторяется protected context check: уникальный индекс другого scope может задержать INSERT уже после начальной проверки аренда. В проверенной гонке ожидающий держит свой Effect lock, блокируется на ID другого gate, аренда истекает, первый writer откатывается. Текущий writer откатывает все свои изменения; mutant без final check успешно коммитит просроченную попытку.

<a id="транзакция-ошибки-и-журнал"></a>

### Транзакция, ошибки и журнал

Возврат SQL-функции **предшествует caller COMMIT**. Он не durable квитанция и не разрешение I/O. Успех проверяется отдельным fresh read после COMMIT; ROLLBACK, ошибка journal trigger, savepoint откат и termination backend до COMMIT оставляют исходные records. Request replay после commit получает отказ, а не повторное успешное разрешение; автоматического retry нет.

| SQLSTATE | Отказ |
|---|---|
| PIA01 | Вне initial-only profile: nonzero expected Effect version или NULL AttemptID |
| PIA02 | Некорректный retained Plan/Intent/target или отменённая/superseded Operation |
| PIA03 | Непустая история, duplicate AttemptID либо известный conflict |
| PIA04 | Deferred commit-profile guard обнаружил accidental synchronous_commit=off |
| PWC01…03 | Profile, authority/key и eligibility/CAS от предыдущего контрольная точка |

Journal UPDATE/DELETE/TRUNCATE отвергаются 55000 даже у operator. Owner/superuser может изменить DDL/отключить trigger; независимого WORM/anti-tamper proof нет. Projection и genesis строятся SQL, expected снимок — отдельно через Go `ProposeAttempt`. Raw inventory всех 16 tables сравнивает полный footprint; actor time допускается только внутри измеренного server-time interval.

Deferred constraint trigger ловит обычное изменение synchronous_commit после вызова. **Это защита от ошибки, а не sealed transaction policy:** `SET CONSTRAINTS ALL IMMEDIATE` позволяет проверить профиль раньше, затем изменить его и закоммитить. Такой путь воспроизведён отдельным GREEN boundary control. Будущий доверенный adapter обязан сохранять профиль до COMMIT. Crash/HA/disk durability и реальная потеря network COMMIT response не испытаны.

тестовые данные LOGIN имеет idle transaction тайм-аут 10s, caller задаёт lock_timeout 3s. Это настройки стенда, которые USERSET caller может изменить; production policy и Go pool/transaction lifecycle ещё не реализованы. Local trust — без TLS или проверки паролей.

<a id="evidence-и-self-review"></a>

### Evidence и self-review

Typed тестовые данные tool не имеет DB credentials. Он строит independent expected Create/Update proposals до SQL, затем проверяет возвращённые SQL документы существующими Decode/Replay/QueryService. Это psql→file→Go path; настоящий Go DB reader проверен предыдущим срезом, Go write adapter здесь не добавлен.

20 mutants проверяют journal/state/dispatch/Input/counters, CAS forwarding, Intent/Plan/placement/flags/history, store-wide ID, final аренда fence, actor, append-only journal и commit guard. Один mutant не пишет плохие records, а отказывает корректному запросу: final контрольная точка замечает пропущенный counter increment. Это functional regression control, не unsafe-write counterexample.

IA-03 P3 в runner исправлен: exit 0 checker без правильного подтверждения теперь SetupFailure. Frozen before воспроизводит неверную категорию, after **12/12**. В actual SQL runs все checker outputs были правильными; ложный kill не заявлен. Отклонённые setup runs сохранены, не засчитаны. Root build/vet/race/gofmt и семь предыдущих auditors прошли; один старый optional Groovy SKIP.

[Отчёт и ограничения](../../handoff/ARCHIVE.md#handoff-implementation-initial-attempt-2026-10-17.md).

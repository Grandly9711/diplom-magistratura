# Восстановление после неоднозначной записи

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Прикладной сценарий объединяет чтение, условную запись и повторную проверку состояния в PostgreSQL. Сопоставляются версии операции и попытки.

**Что проверить**

Для восстановления укажите, какая запись действительно зафиксирована. Один тайм-аут не позволяет вывести результат транзакции.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Идентичность и версия | Идентификатор операции объединяет работу, идентификатор попытки выделяет один запуск. Версия помогает отличить повторное чтение от нового перехода. |
| Журнал эффекта | Запись перехода показывает, что сохранила БД. Неопределённый внешний эффект требует сверки состояния перед следующим решением. |

Реализация · [service.go · New](../../internal/aprime/application/uncertainty/service.go#L75)

Проверка или материалы · [run.py · main](run.py#L64)

[Определения](../../docs/wiki/entities.ru.md#attempt) · [Алгоритм](../../docs/wiki/workflows.ru.md#states)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/uncertaintyflowpg/run.py --help
```

<a id="record"></a>

<a id="прикладной-сценарий-фиксации-неопределённого-исхода"></a>

## Прикладной сценарий фиксации неопределённого исхода

AS-IS: `internal/aprime/application/uncertainty.Service` читает одну точную попытку через существующий `AttemptQueryService`, выводит переход через `Effect.Advance` и вызывает свой узкий `Writer` один раз. `uncertaintyport.Adapter` переводит команду в уже проверенный `uncertaintywriter.Writer`. Старые пакеты и SQL не изменены. Прикладной пакет перенесён 23.10 в `internal/aprime/application/uncertainty`. Предыдущие evidence проверяются на закреплённой Git-ревизии через текущий gate; их inventories/hashes не изменены. Направление зависимостей прежнее: adapter → application scenario → application ports/domain.

Профиль: только первая попытка `executing`, Effect v3 / Attempt v2, с переходом в `indeterminate`, v4 / v3. Версии берутся из чтения. Caller передаёт только AttemptKey, AttemptID и GateKey; физический родитель остаётся утверждением, которое SQL проверяет по сохранённой принадлежности под блокировкой.

Отменённая или замещённая Operation допускает классификацию возможной отправки. Закрытый gate тоже не препятствует такой записи. Новый claim может записать неопределённость с собственным действующим ключом и полномочиями. Неактивная регистрация, истёкший аренда, смена claim или CAS между чтением и записью, чужие полномочия и неверный parent приводят к отказу SQL.

`Record` возвращает Effect только после nil writer и проверки context. Это проекция подтверждённого перехода, не новый снимок БД. На каждой ошибке результат нулевой. `ErrWriteUnconfirmed` сопровождает любую ошибку writer, включая известный отказ SQL, и отмену, замеченную после вызова. Причина сохраняется в error chain. Такой ответ не означает ни откат, ни разрешение на повтор отправки. Для восстановления метаданных caller отдельно вызывает `AttemptQueryService` с действующим ключом и пригодным context. Внутри сервиса нет повторов или recovery. Повтор `Record` после сохранённого `indeterminate` получает `ErrUnsupported` до writer. Это не идемпотентный API выдачи успеха.

<a id="историческая-приёмка-18102026"></a>

### Историческая приёмка 18.10.2026

- PostgreSQL 18.6, Go 1.27.1, pgx 5.11.0, детектор гонок: 20 сценариев, 22 PASS квитанция (20 подслучаев, родитель, проверка конфигурации bridge).
- Реальные отдельные LOGIN для чтения и записи; историческое чтение через PostgreSQL adapter, service, bridge и writer соединены в одном процессе теста.
- Create/Update, совпадающие локальные ID чужого domain, closed/cancelled/superseded, права, parent, retirement, новый claim. Operator фиксирует изменение версии или epoch **между** завершением чтения и записью — это проверка stale снимок, не нагрузочный тест конкурентных работник.
- Ошибка до COMMIT, после реального COMMIT, отмена после COMMIT, реальный deferred отказ commit-profile. Отдельное чтение сверяет полный typed снимок; оба возможных исхода запрещают `BeginAttempt`. Это контролируемые driver faults, не разрыв TCP и не отказ Kubernetes.
- Полная сверка 16 таблиц; после успеха меняются только нужная попытка, Effect и одна запись journal с исходным Input и authenticated actor. Prefix и соседние записи сохраняются. Отсутствуют незаметные автоматические чтения/повторы записи.
- 2/2 живых мутанта передачи CAS и 9/9 overlay-мутантов сервиса пойманы по конкретным отказам, без зачёта compile error / SKIP / panic / тайм-аут.
- 17/17 общих проверок, включая 12 предыдущих аудиторов. В корне 21 пакет с тестами прошёл; у нового сервиса 43 PASS квитанция. Единственный прежний необязательный test SKIP — Groovy runtime, он не засчитан как прохождение.

<a id="перепрогон"></a>

### Перепрогон

Из корня; каждый `--output` обязан быть новым каталогом. Docker runner использует только собственный контейнер с заранее имеющимся образом `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`, без сети, опубликованных портов, bind mounts и скачиваний; удаляет только его.

```sh
python3 -I -B conformance/uncertaintyflowpg/run.py --output /tmp/aprime-uncertainty-flow-baseline
python3 -I -B conformance/uncertaintyflowpg/run.py --variant wrong_operation_cas --output /tmp/aprime-uncertainty-flow-op-cas
python3 -I -B conformance/uncertaintyflowpg/run.py --variant wrong_attempt_cas --output /tmp/aprime-uncertainty-flow-attempt-cas
python3 -I -B conformance/uncertaintyflowpg/review.py --output /tmp/aprime-uncertainty-flow-controls
python3 -I -B scripts/check-aprime.py --live-postgres --output /tmp/aprime-uncertainty-flow-current
```

Старый `verify.py` и прямой `audit.py` относятся к прежнему layout/evidence. Их исторические assertions запускает pinned profile текущего gate; новый layout не требует редактирования старых packets. Сравнение переноса — в [`HANDOFF-implementation-uncertainty-layout-2026-10-23.md`](../../handoff/ARCHIVE.md#handoff-implementation-uncertainty-layout-2026-10-23.md).

Runner для ожидаемого отрицательного контроля возвращает 0 только при точном семантическом падении указанного теста; внутренний Go exit при этом 1. Аудитор проверяет сохранённые байты и результаты, а не запускает свежую БД и не выдаёт независимую приёмку. Авторский разбор и отклонённый запуск описаны в [`HANDOFF-implementation-uncertainty-service-2026-10-18.md`](../../handoff/ARCHIVE.md#handoff-implementation-uncertainty-service-2026-10-18.md).

<a id="границы"></a>

### Границы

Проведено авторское ревью. Не реализованы общий `Advance`, полный `AttemptStore`, запись Guard/dispatch-prefix рабочим процессом, production работник, подпись Ed25519, Argo CD или отправка в Kubernetes. SQL остаётся conformance-схемой. Живой стенд начинает с prefix, созданного тестовые данные-оператором. C5 hold отсутствует в этой схеме и этим срезом не доказан. Проверка commit-profile сохраняет известную границу доверия к SQL-адаптеру; она не стала защитой от произвольного SQL caller.

Следующий узкий шаг — запись получения квитанция: без вывода `succeeded` из ответа API и с сохранением той же дисциплины CAS, journal и неопределённого COMMIT.

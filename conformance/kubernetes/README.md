# Изменение ресурса Kubernetes и владение полями

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

После первоначального Create тест проверяет предусловия перехода к обновлению Server-Side Apply. Идентичность объекта и сведения о менеджере полей определяют допустимые изменения.

**Что проверить**

Сопоставляйте UID, ресурсную версию и ответ API. Успех теста адаптера относится к зарегистрированному профилю и его версии Kubernetes.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Заранее заданные параметры | Цель, digest разрешённого образа, план и полномочия участника задают область решения. Сравнивайте с запрошенной операцией до исполнения. |
| Запись допуска | Идентификатор попытки или маркера связывает решение с журналом отправки. Фактическое состояние ресурса устанавливается последующим наблюдением. |

Реализация · [ownership_migration_test.go](ownership_migration_test.go)

Проверка или материалы · [conditional_ssa_test.go · TestB08ConditionalSSA](conditional_ssa_test.go#L48)

[Определения](../../docs/wiki/entities.ru.md#plan) · [Алгоритм](../../docs/wiki/workflows.ru.md#admission) · [Криптография и допуск образов](../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Три локальных теста проверяют тело изменения владельца, полное обновление и разбор причины конфликта. Подтверждение принятия запроса API требует отдельного опыта на кластере.

```sh
go test -count=1 -v -tags b08 -run '^(TestOwnershipMigrationBody|TestFullTemplateUpdateBody|TestConflictCauseOracle)$' ./conformance/kubernetes
```

<a id="record"></a>

<a id="кандидат-conformance-b08-conditional-ssa"></a>

## Кандидат conformance B08: conditional SSA

Срез Implementation, 01.10.2026. **К13 принят владельцем. POST Create → условная миграция владения → полный SSA Update проверены Implementation на v1.37.0: 21 live-случай и 33 офлайн-проверки PASS, exit 0; полный B08 gate не пройден.** [Отчёт и точные артефакты](../../handoff/ARCHIVE.md#review-response-implementation-b08-k13-2026-10-01.md) содержат совпадающие source хеши до/после и manifest вне каталога стенда. Предыдущие 9 live PASS Reviewer относятся к прежней full-SSA тестовые данные редакции. Первый live-прогон исходного кандидата у Reviewer получил FAIL `fresh` / D1 на apiserver v1.37.0: [отчёт](../../handoff/ARCHIVE.md#b08-live-reviewer-2026-10-01.md). Implementation этот прогон не повторял. Это тестовый клиент на Go standard library, не trusted Kubernetes adapter. Он не реализует Guard, регистрация, ResourceBinding, PEP или ObservationWitness. Основание: `handoff/POTENTIAL-BUGS-AND-GATES.md` B08/I05 и [выбор D1 / ответ D5](../../handoff/ARCHIVE.md#review-response-implementation-b08-d1-d5-2026-10-01.md).

<a id="точный-кандидат-запроса"></a>

### Точный кандидат запроса

```http
PATCH /apis/apps/v1/namespaces/<fixture-ns>/deployments/<exact-name>?fieldManager=a-prime-executor&force=false
Content-Type: application/apply-patch+yaml
```

Create использует **POST коллекции** с `fieldManager=a-prime-executor`, без UID/RV и без Apply fallback. На занятом имени требуется `409 AlreadyExists`. Следом отдельный JSON Patch с тем же manager переводит свою запись managedFields `Update → Apply` и снимает владение replicas. Он проверяет UID/RV, всю выбранную запись и её operation. Выбирается единственная запись основного ресурса executor, `apps/v1`, `FieldsV1`; индекс не фиксирован, записи subresource не мигрируются. `remove f:spec/f:replicas` включается только при наличии своего владения: scale между POST и миграцией может уже передать это поле другому manager. Иные поля и владельцы сохраняются. Неоднозначный снимок не даёт тела запроса.

Update использует маршрут выше, копирует полный исходный тестовые данные **без replicas**, меняет image `app` и добавляет UID/RV из наблюдения. От GET берутся только preconditions: status, managedFields, defaults и чужие поля не становятся намерением. тестовые данные заменяет будущий авторизованный шаблон в этом тесте; подпись не проверяется.

Пример Update body — JSON (допустимое представление для этого media type):

```json
{
  "apiVersion": "apps/v1",
  "kind": "Deployment",
  "metadata": {
    "name": "<exact-name>",
    "namespace": "<fixture-ns>",
    "labels": {"b08": "<exact-name>"},
    "annotations": {"b08.example.test/purpose": "conditional-ssa"},
    "uid": "<observed-uid>",
    "resourceVersion": "<observed-rv>"
  },
  "spec": {
    "selector": {"matchLabels": {"b08": "<exact-name>"}},
    "template": {
      "metadata": {"labels": {"b08": "<exact-name>"}},
      "spec": {
        "containers": [
          {"name": "app", "image": "example.invalid/b08@sha256:<digest>",
           "env": [{"name": "SCOPE_SENTINEL", "value": "keep"}]},
          {"name": "sidecar", "image": "example.invalid/b08@sha256:<sidecar-digest>"}
        ]
      }
    }
  }
}
```

UID/RV отправляются в body, а не проверяются только клиентским GET. Это **кандидат** будущего запроса; совпадение с настоящим adapter нужно проверить, когда он появится. [Концепции Kubernetes API](https://kubernetes.io/docs/reference/using-api/api-concepts/#patch-and-apply) описывает create-семантику Apply для отсутствующего объекта. Нельзя закрывать B08 одним фактом, что клиент сериализовал UID/RV.

<a id="запуск-на-явно-выбранном-одноразовом-стенде"></a>

### Запуск на явно выбранном одноразовом стенде

Обычный `go test ./...` не включает эти live-тесты: необходим build tag `b08`. С тегом также запускаются offline `TestConflictCauseOracle` (11 Status тестовые данные), `TestOwnershipMigrationBody` (21 snapshot/patch тестовые данные) и `TestFullTemplateUpdateBody` (полный шаблон без replicas, исключение чужих полей). Они не требуют конечная точка. Их PASS не закрывает live B08. Harness не запускает кластер или proxy и не читает kubeconfig, .env или файлы ключей. Для подготовки bare apiserver+etcd используйте [`scripts/b08-disposable-stand.sh`](../../scripts/b08-disposable-stand.sh): `up`, `status`, `down [--purge]`. Он требует абсолютный новый `B08_STAND_DIR` и `B08_BIN_DIR` с уже установленными etcd/kube-apiserver/**настоящим kubectl**. Мультибинарник k3s, переписывающий argv, не подходит для проверки владения процессом. Скрипт фиксирует версии/SHA-256/argv/admission/authorization в manifest и сверяет UID kube-system напрямую и через loopback proxy. Это операторский тестовые данные, не production регистрация. Отказы занятых портов и несовпадения UID не обходятся.

Запускайте из корня репозитория без параллельного редактирования пакета. Evidence сохраняется **вне** каталога стенда, чтобы последующий purge его не уничтожил:

```sh
export B08_BIN_DIR=/absolute/path/to/envtest/binaries
B08_EVIDENCE_DIR="$(mktemp -d /tmp/aprime-b08-evidence.XXXXXX)"
export B08_STAND_DIR="$B08_EVIDENCE_DIR/stand"
bash scripts/b08-disposable-stand.sh up
bash scripts/b08-disposable-stand.sh status
cp "$B08_STAND_DIR/manifest.txt" "$B08_EVIDENCE_DIR/manifest.txt"
go version > "$B08_EVIDENCE_DIR/go-version.txt"
sha256sum go.mod conformance/kubernetes/*.go scripts/b08-disposable-stand.sh \
  scripts/test-b08-disposable-stand.sh > "$B08_EVIDENCE_DIR/source-before.sha256"
probe_exit=0
APRIME_B08_ENDPOINT="http://127.0.0.1:${B08_PROXY_PORT:-18001}" APRIME_B08_DISPOSABLE=true \
  APRIME_B08_NO_CONTROLLERS=true GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -tags b08 -count=1 -v ./conformance/kubernetes \
  > "$B08_EVIDENCE_DIR/probe.log" 2>&1 || probe_exit=$?
printf '%s\n' "$probe_exit" > "$B08_EVIDENCE_DIR/test-exit.txt"
sha256sum go.mod conformance/kubernetes/*.go scripts/b08-disposable-stand.sh \
  scripts/test-b08-disposable-stand.sh > "$B08_EVIDENCE_DIR/source-after.sha256"
bash scripts/b08-disposable-stand.sh down
diff -u "$B08_EVIDENCE_DIR/source-before.sha256" "$B08_EVIDENCE_DIR/source-after.sha256"
```

Приёмка требует совпадающих source хеши, exit 0 и всех live cases PASS. Промежуточная редакция, отдельные PASS и SKIP не закрывают gate. Reviewer исправил [S1: ложный успех остановки](../../handoff/ARCHIVE.md#review-response-reviewer-b08-stand-s1-2026-10-01.md). Implementation проверил новые хэши, offline fault injection и live down: процессы завершены, четыре порта свободны. При ошибке сигналов или незавершённом процессе down теперь возвращает ошибку, сохраняя PID/state. Evidence хранится отдельно и при purge.

Офлайн-проверка скрипта: `bash scripts/test-b08-disposable-stand.sh`. Она использует fake binaries и собственный процесс, игнорирующий TERM, не слушает порты и не доказывает live B08. Можно использовать отдельно подготовленный proxy с явным kubeconfig/context; его loopback-адрес сам по себе не доказывает backend identity или disposable-статус. Harness по-прежнему требует отдельное явное утверждение disposable.

Без конечная точка тест пишет `B08 NOT RUN` и **SKIP**, а не результат conformance. конечная точка допускает только literal loopback IP, явный порт и HTTP без credentials, параметров, path prefix и redirect. Transport не использует environment proxy; keep-alive выключен, каждый вызов ограничен тайм-аут, кандидат PATCH не повторяется. HTTP выбран только для локального тестовые данные proxy, не как транспорт продукта «NeGNU SHUE».

Каждый запуск создаёт новый пространство имён `aprime-b08-<random>` и собственные Deployment. Удаление ограничено UID созданных тестовые данные objects; нет delete по label, force или действий над существующим пространство имён. пространство имён cleanup запрашивается с UID precondition. На envtest без controllers пространство имён может остаться terminating; уничтожение одноразового control plane завершает его lifecycle. Если тест прерван, имя созданного пространство имён есть в логе, его удаление остаётся задачей оператора стенда.

Основные тестовые данные имеют replicas=0. Пять `replicas_*` контролей используют 2/3 либо default 1; missing create-valid тоже создаётся с default 1, поскольку полное Update body не содержит replicas. Эти шесть случаев требуют дополнительного `APRIME_B08_NO_CONTROLLERS=true`: оператор утверждает, что это bare disposable apiserver без controllers/scheduler. Без этого флага они **SKIP**, полная приёмка пакета невозможна. На таком стенде Pods не создаются и образы не запускаются. Это специально тестовый Deployment, не production allowlist Q3 и не свидетельство PSA admission/старта образа. пространство имён POST/fixture Delete — полномочия подготовки стенда, не добавление Delete в программу «NeGNU SHUE». Deployment создаётся POST в новом тестовые данные пространство имён, затем мигрирует собственное владение под `a-prime-executor`. Только missing-контроль намеренно использует SSA Create без UID/RV, доказывая валидность тела Update для создания. Guard/Attempt, Witness и binding не реализованы; проверка POST не закрывает весь production I04.

<a id="проверки-и-oracle"></a>

### Проверки и oracle

| Случай | Ожидание |
|---|---|
| Свежий UID/RV | HTTP 200; изменён только образ `app`, RV изменился; весь остальной spec, sidecar/env, UID и защищённая метаданные сохранены. |
| Несвежий UID | Окончательный 400/404/409/422; объект и RV не изменены. |
| Несвежий RV | HTTP 409, Status reason=Conflict, без причины FieldManagerConflict; объект и RV не изменены. RV заранее увеличен отдельной UID-условной тестовые данные mutation. |
| Пропавший | Тот же полный Update body без UID/RV сначала успешно создаёт объект (201). Контроль удаляется по UID; исходный body с прежними UID/RV отвергнут, следующий GET 404. Это отделяет preconditions от ошибки валидации; отдельный дублирующий missing_create_valid больше не нужен. |
| `recreated` | Новый UID подтверждён, replacement прошёл миграцию; старые UID+RV дают 409 без FieldManagerConflict, replacement/RV сохранены. |
| `recreated_current_rv` | Старый UID + **текущий RV replacement после миграции** дают 422 с cause `FieldValueInvalid` на `metadata.uid`; replacement/RV сохранены. Это UID validation, не B09 proof. |
| Другой field manager | Минимальный тестовые данные-only Apply `b08-other-manager` разделяет прежний image. Full-template Update executor получает 409, Status reason=Conflict и FieldManagerConflict **на image app с b08-other-manager**, без самоконфликта executor; объект/RV сохранены. |
| `same_snapshot_updates` | Два изменяющих Update заморожены на одном UID/RV; первый меняет image на b, второй с image c получает 409 без FieldManagerConflict; состояние первого и RV сохранены. |
| `applied_then_fresh_then_replay` | A с прежним RV меняет image на b; B по свежему GET меняет image на c. Оба изменяют RV и сохраняют scope. Повтор замороженного A получает 409 без FieldManagerConflict; состояние B и RV сохранены. |
| `template_omission` | После POST/миграции намеренно минимальный Apply executor получает 422; spec/metadata/RV сохранены. Это отрицательный контроль omission, не разрешённый Update body. |
| `create_already_exists` | Второй POST с другим image на занятое имя даёт 409 AlreadyExists; spec/metadata/managedFields/RV сохранены. |
| `migration_stale_rv` | Замороженный patch, затем advance RV; миграция даёт 422, spec/metadata/managedFields/RV сохранены; Update не отправляется. |
| `migration_stale_uid` | Неверный UID при текущем RV даёт 422 и тот же no-write oracle; Update не отправляется. |
| `migration_replay` | Успешная миграция, затем повтор исходного patch с прежним RV даёт 422; владение Apply и объект/RV сохранены. |
| `migration_other_manager` | Перед миграцией другой manager записывает annotation; миграция сохраняет его поля/владение, затем Update меняет только app image. |
| `replicas_unscaled` | POST replicas=2 → миграция со снятием владения → Update без replicas; 2 сохраняется без scale. |
| `replicas_scaled` | После миграции тестовые данные пишет `/scale` под hpa-controller: replicas=3; Update сохраняет 3 и меняет только app image. Это запрос scale, не работа настоящего HPA. |
| `replicas_scaled_before_migration` | Scale 2→3 до миграции уже убирает своё владение replicas. Буквальный безусловный remove из ред. 5 даёт 422 без записи; корректная миграция без remove и Update сохраняют 3. |
| `replicas_create_omitted` | POST без replicas → default 1; миграция и Update сохраняют 1. |
| `replicas_owned_omission` | **Намеренно небезопасный контроль:** миграция без снятия replicas, затем Update без replicas даёт HTTP 200 и reset 2→1. PASS доказывает обнаружение дефекта, этот путь запрещён. |
| `foreign_sidecar` | Другой manager меняет sidecar image; полный Update получает 409 FieldManagerConflict на sidecar с b08-other-manager, без самоконфликта; чужое изменение и RV сохранены. |

Для каждого non-2xx клиент пишет сырое тело ответа, `reason`, `message` и `details.causes` (если поля отсутствуют — null). Причина [`FieldManagerConflict`](https://pkg.go.dev/k8s.io/apimachinery/pkg/apis/meta/v1#CauseType) проверяется отдельно от HTTP 409: отказ по владению не принимается за stale-RV enforcement. Oracle просматривает все causes: хотя бы одна должна назвать `b08-other-manager` на `.spec.template.spec.containers[name="app"].image`, а любая FieldManagerConflict cause с `"a-prime-executor"` отклоняется. Для manager/field контроля используется diagnostic message и точный field path закреплённой версии; текст message не является стабильным API. Изменение формата даёт FAIL до пересмотра oracle и live-проверки. Это не production classifier B09.

`fresh` — обязательный положительный контроль для всего набора. Подтесты выполняются независимо: PASS отдельных отказов при FAIL `fresh` не доказывает preconditions. По первому live-отчёту Reviewer POST с manager `a-prime-executor` → image-only Apply того же manager получает FieldManagerConflict из-за managedFields ownership (D1). Текущий кандидат использует POST, отдельную условную миграцию, затем full-template SSA без replicas. На v1.37.0 положительные контроли работают без самоконфликта. Force/fallback не включаются, новый Effect после неопределённого исхода не моделируется.

403/5xx, тайм-аут, redirect, невалидный ответ и неподтверждённый контроль не принимаются за успешный отрицательный тест. После отказа проверяются spec/metadata и неизменный RV, поэтому обнаруженная конкурентная запись controller тоже делает случай непригодным для чистого no-write свидетельства. Предпочтителен контролируемый apiserver/etcd без controllers, затем отдельный kind-прогон.

Клиент сравнивает наблюдения до/после; это не аудит всей истории и не signed proof. Проба не классифицирует ответы как production NO_EFFECT и не закрывает B09. Версия API server печатается из `/version`; конфигурацию admission/proxy и версии бинарников оператор фиксирует отдельно. В отчёте нельзя заменить их словом «Kubernetes».

<a id="граница-результата"></a>

### Граница результата

Даже live PASS относится к этому body, manager, истории POST/миграции/Update и серверной конфигурации. Нужно отдельно проверить поддерживаемые версии, реальный adapter и его scope validator. Fake API не закрывает B08; dry-run не является эквивалентом записывающего запроса.

`protected` проверяет весь spec/защищённую метаданные, включая sidecar/env. `assertMigrationOnly` отдельно проверяет весь managedFields projection, исключая только порядок записей и time: ожидаются только собственные Update→Apply и снятие replicas при наличии. После отказа миграции managedFields сравниваются полностью. Ни успешный HTTP, ни GET harness не заменяют независимое Witness evidence и typed release proof C5. До verified success миграции production Update не планируется. Будущий adapter должен проверить полный шаблон, defaults, webhooks и admission.

Create/Create с промежуточным удалением, Update/Create, SQL race release/dispatch, несколько старых Attempt, отозванная авторизация, I31/DSSE и финализатор здесь не проверяются. Этот срез не включает B3 автоматически и не замораживает CRD/SQL.

Во время сдачи появился отдельный [B08-ext пакет Reviewer](../../handoff/ARCHIVE.md#b08-ext-reviewer-2026-10-01.md) с Create/Create, concurrent Update и реальным PSA Pod. Его результаты не входят в наши 21 live-случай. [Независимое ревью](../../handoff/ARCHIVE.md#review-implementation-b08ext-2026-10-01.md) воспроизвело baseline с -race и три FAIL-мутанта. После [ответа Reviewer](../../handoff/ARCHIVE.md#review-response-reviewer-b08ext-2026-10-01.md) [перепроверка на новых хэшах](../../handoff/ARCHIVE.md#review-implementation-b08ext-recheck-2026-10-01.md) закрыла EXT-01 scope oracle и EXT-02 точное тело поздней миграции: 200 Create и 200 Update раундов с -race PASS, все четыре мутанта FAIL, исходный и поздний К13 body совпали. B08/B3 остаются открытыми.

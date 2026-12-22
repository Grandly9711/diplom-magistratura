# Формальная модель допуска на отправку

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Состояние модели включает выбор участника, маркер и факт потребления разрешения. TLC перебирает переходы в пределах указанной конфигурации.

**Что проверить**

При чтении протокола укажите конфигурацию, проверенный инвариант и границы модели. Проверка модели не заменяет измерение PostgreSQL или Kubernetes.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Заранее заданные параметры | Цель, digest разрешённого образа, план и полномочия участника задают область решения. Сравнивайте с запрошенной операцией до исполнения. |
| Запись допуска | Идентификатор попытки или маркера связывает решение с журналом отправки. Фактическое состояние ресурса устанавливается последующим наблюдением. |

Реализация · [DispatchGate.tla · Init](DispatchGate.tla#L47)

Проверка или материалы · [check.py · main](check.py#L156)

[Определения](../../docs/wiki/entities.ru.md#plan) · [Алгоритм](../../docs/wiki/workflows.ru.md#admission) · [Криптография и допуск образов](../../docs/wiki/cryptography.ru.md)

<a id="record"></a>

<a id="ограниченная-tla-модель-dispatch-gate"></a>

## Ограниченная TLA+ модель dispatch gate

Срез Implementation, 16.10.2026: К20 и принятые К22/К23 [спецификации gate/store](../../handoff/ARCHIVE.md#dispatch-gate-store-boundary-implementation-2026-10-15.md). Исходная модель К20 независимо рассмотрена Reviewer: GR-01/02 закрыты [перепроверкой](../../handoff/ARCHIVE.md#recheck-reviewer-dispatch-gate-model-2026-10-15.md), TR-01 — [отдельной перепроверкой](../../handoff/ARCHIVE.md#recheck-reviewer-tr01-2026-10-15.md). **Расширение регистрации независимо рассмотрено Reviewer без блокирующих замечаний** ([обзор](../../handoff/ARCHIVE.md#review-reviewer-dispatch-gate-registration-tla-2026-10-16.md)), commit `555c056`; ограничение чувствительности TL-01 описано ниже. Runtime не подключён.

`DispatchGate.tla` описывает атомарные store-переходы, process-local permit и физическую отправку. `CHECK_DEADLOCK FALSE` выбран явно: закрытый gate, UNKNOWN и исчерпанные конечные границы допускают остановку. Fairness и временных liveness properties нет. Это safety model checking конечных конфигураций, не доказательство прогресса или неограниченной системы.

<a id="воспроизведение"></a>

### Воспроизведение

Нужны Java и отдельно полученный официальный [tla2tools.jar v1.7.4](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4). Runner ничего не скачивает и проверяет SHA-256:

```text
936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88
```

```sh
python3 -I -B formal/dispatchgate/check.py \
  --jar /absolute/path/to/tla2tools.jar \
  --output /tmp/aprime-dispatch-gate-tlc-new
```

Output должен отсутствовать. OpenJDK `25.0.4.1`, TLC `2.19`, один работник, BFS, отпечаток polynomial 0, seed 1, heap 768 MB. В этом sandbox встроенный RMI TLC требует разрешения local sockets. Инструмент хранится вне репозитория; hash закрепляет инструмент, не является независимой аттестацией поставщика. Официальная [документация TLC](https://github.com/tlaplus/tlaplus/blob/master/general/docs/current-tools.md).

Сначала 23 ослабленные копии должны нарушить свой named invariant (RED), затем 8 baseline исчерпывают очередь без нарушений (GREEN). После них идут 10 отдельных reachability witnesses и 4 проверки различения порядка. Контрпример принимается только с exit 12, именем нужного инварианта и trace; parse/setup/Java error, другая причина, тайм-аут и suspension не принимаются. Baseline/control-holds требуют exit 0 и пустую очередь. Проверяются хеши до/после и сон хоста по wall/monotonic каждого case и полного bundle.

Каждый case сохраняет effective `.tla`/`.cfg`, команду, хеши, лог и trace; метаданные TLC создаются в собственном временном каталоге и удаляются. TLC использует отпечаток, в логах есть оценка риска коллизий. Эквивалентность Go/SQL/TLA+ не доказана. `go test ./...` эту модель не запускает.

<a id="конечные-конфигурации"></a>

### Конечные конфигурации

Все восемь проверяют **27 инвариантов**, без state/action constraints, симуляции или ограничения глубины. Границы заданы конечными константами.

| конфигурация | Область |
|---|---|
| `DispatchGate` | Прежний К20: 1 кластер, 2 физических запроса, claim/trust 1…2, 1 change |
| `Isolation` | Прежний К20: 2 кластера, по 1 запросу, 1 change на кластер |
| `UnknownContinuity` | Прежний К20: 1 запрос, continuity неизвестна, basis не выдаётся |
| `TwoChanges` | Прежний К20: 1 запрос, 2 последовательных change |
| `CorruptProjection` | Прежний К20: privileged regression Changing → Drained с retained history |
| `Roster` | 1 кластер/запрос, roster 1…2, incarnation 1, claim/trust 1, 1 admission change |
| `Registration` | 1 кластер/2 запроса, roster/incarnation 1…2, claim/trust 1, 1 admission change |
| `RegistrationIsolation` | 2 кластера, по 1 запросу, roster/incarnation 1…2, admission changes отключены (`MaxChanges=0`) |

В первых пяти новые версии ограничены единицей: регистрационные переходы отключены, прежний К20 проверяется повторно. Isolation новой регистрации не подменяет прежнюю проверку admission-паузы двух кластеров. Точные states/depth/timing — в [итоговом run](../../handoff/ARCHIVE.md#dispatch-gate-registration-tla-implementation-2026-10-16-evidence). Старые принятые runs сохранены с их effective источниками.

<a id="переходы-и-границы"></a>

### Переходы и границы

| Действие | Смысл и проверяемое условие |
|---|---|
| `Prepare`, `CommitMarker` | Immutable command/marker связывают gate/admission/claim и roster/incarnation. Guard/target/route/reservation предполагаются внешне проверенными |
| `Consume` | Unused → UseAuthorized ровно один раз при текущих версиях; lost reply не даёт local permit |
| `Send`, `Restart` | Один trusted call расходует permit; restart теряет только local permit, use не сбрасывается |
| `Refuse` | Unused после закрытия/инвалидации gate/roster/incarnation или вытеснения claim; expiry недостаточно; общий ledger без caller CAS |
| `ChangeRoster` | Лёгкий путь К23 под общей атомарной границей: те же apiserver без перезапуска — предпосылка платформы. Старые команды/proofs stale, permit не отзывается |
| `AnnounceGeneration` | К22: закрытый gate, qualified=false, bindings recheck; Unused → Refused, UseAuthorized сохраняется с отдельным unknown=true |
| `Incident` | Удостоверенное обнаружение утраты основания, включая UID/TLS/incarnation mismatch; SuspendUntrusted, без автоматического reopen |
| `Complete` | Достаточный exact B09 proof физического completion — внешняя предпосылка. UNKNOWN классификации при новой инкарнации сам не снимается |
| `Close`, `StartDrain` | Общий closure cutoff и Draining; стадия отличается от immutable barrier |
| `IssueBasis`, `Certify` | Внешняя непрерывность и полный completion; basis/certificate связывают roster/incarnation, trust и ledger |
| `BeginChanging`, `Abort` | Текущий certificate либо отмена до Changing с достаточным неизменным P0; новые abort generations, retention hold/late-set/history |
| `ReplaceClaim`, `Expire`, `InvalidateTrust` | Claim/lease/proof invalidation; не отзыв уже выданного permit |
| `ProjectionRegression` | Только corruption config; regression не стирает changingEver |

Новая инкарнация не имеет действия requalification/resume: остаётся Closed либо Suspended при incident. Реальные bindings представлены одним recheck flag на cluster. Полный registry, authenticated roles, endpoint/TLS/UID, проверка платформенного объявления и необъявленный restore не моделируются.

<a id="safety-чувствительность-и-свидетели"></a>

### Safety, чувствительность и свидетели

19 прежних инвариантов дополнены восемью: current registration при commit/use, доступность отказа по roster-инвалидации, registration certificate при Changing, закрытие/утрата квалификации/recheck после объявления, отказ старому Unused, UNKNOWN старому UseAuthorized и отсутствие UNKNOWN в чужом кластере. Проверки commit/use смотрят версии **на момент выдачи**, не требуют совпадения с более поздней регистрацией: уже выданное разрешение остаётся late.

23 мутанта включают 13 прежних и 10 новых: потерянные roster guards при marker/consume/refusal/certificate, auto-open, сохранение qualification, пропуск recheck/refusal/UNKNOWN и изменение markers другого кластера.

**Граница чувствительности TL-01.** В модели нет повторного открытия после AnnounceGeneration/Incident: qualified в Prepare/CommitMarker/Consume и incarnation в CommitMarker/Consume и Refuse поглощаются проверкой Open. Три копии без этих guards в Registration исчерпывают те же 519 192 состояния без нарушения ([проверка Reviewer](../../handoff/ARCHIVE.md#review-reviewer-dispatch-gate-registration-tla-2026-10-16.md)). Поэтому их необходимость отдельно мутантами не подтверждена; roster guards различимы, так как лёгкая смена roster оставляет Open. При добавлении requalification понадобятся отдельные мутанты incarnation/qualified guards.

10 reachability witnesses проверяются отдельно от PASS safety: пять прежних (late send, send после supersession, lost consume reply, abort с UNKNOWN, refusal при failover) и пять новых:

- `NoSendAfterRoster`: Prepare → Маркер → Потребляйте → ChangeRoster → Отправьте.
- `NoSendAfterGeneration`: Prepare → Маркер → Потребляйте → AnnounceGeneration → Отправьте.
- `NoOpenRosterRefusal`: marker прежней версии получает Refused при Open.
- `NoMixedGenerationStates`: объявление отказывает одному Unused и оставляет другой UseAuthorized с UNKNOWN; учитывается инкарнация на момент refusal.
- `NoStaleRosterCertificate`: Drained certificate остаётся историей после смены roster и не даёт нового разрешения Changing.

`rosterAtSend`/`incarnationAtSend` и `refusalRoster`/`refusalIncarnation` — наблюдения истории, а не guards. Версия на момент refusal исключает ложное срабатывание на Refuse → ChangeRoster. Это отдельно проверено контрольной копией: отказ по старому roster в ней запрещён. Старый пробник давал ложный свидетель, исправленный исчерпывает очередь без нарушения.

Ещё две контрольные копии запрещают ChangeRoster/AnnounceGeneration при наличии permit. В каждой поздняя отправка становится недостижима (exit 0), а Send → смена регистрации остаётся достижим (exit 12). Это четыре проверки различения порядка, **не** предлагаемое изменение протокола или отзыв permit.

`NoBlindRedispatch` относится к одному физическому запросу/marker. Same-Effect retry, Operation lifecycle, Advisor, Witness protocol, Argo CD, обычный P1 resume, requalification, конкретные SQL locks/WAL/restore и transport retry не проверяются. Атомарность store actions и достаточность proof даны средой.

[SQL К22/К23](../../sql/dispatchgate/README.md) независимо проверен Reviewer; формальная модель не расширяет область SQL/Go приёмки автоматически. Полные DG/AC/CT/B3 — NOT RUN, B3 выключен. Итоговый handoff нового среза — [здесь](../../handoff/ARCHIVE.md#handoff-implementation-dispatch-gate-registration-tla-2026-10-16.md).

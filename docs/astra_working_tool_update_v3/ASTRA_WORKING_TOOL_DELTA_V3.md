# ASTRA WORKING TOOL DELTA V3

<details>
<summary>На других языках</summary>

**Русский** · [English](ASTRA_WORKING_TOOL_DELTA_V3.en.md) · [简体中文](ASTRA_WORKING_TOOL_DELTA_V3.zh-CN.md)

</details>

<a id="astra-working-tool-delta-v3"></a>
<a id="override-к-уже-переданным-astra-mastercompact-prompt"></a>

## Override к уже переданным Astra master/compact prompt

Используй этот файл как **добавление и приоритетный override**, а не как новый полный master prompt. Не пересказывай старый prompt. Продолжай текущий milestone, но учитывай изменения ниже.

<a id="1-целевая-форма-продукта"></a>

## 1. Целевая форма продукта

Целевая система должна развиваться не только как исследовательский прототип, а как **рабочий self-hosted инструмент**:

> Автономная безопасная инфраструктура Orchestrator

Эксплуатационные свойства:
- саморасположенный;
- CLI-first UX на раннем этапе;
- развертывание, управляемое умыслом;
- воспроизводимый жизненный цикл;
- Проверенная доставка OCI;
- исполнение Kubernetes;
- Tor/I2P delivery и service publication;
- наблюдаемость;
- детерминированное самовосстановление;
- TTL/automatic снос;
- Профили production/research/blue-team/sanctioned red-team/cyber-range.

Не делай одноразовые research stubs, если milestone можно оформить как повторно используемый модуль.

<a id="2-рабочий-инструмент-не-отменяет-m0m6"></a>

## 2. Рабочий инструмент не отменяет M0→M6

Сохранять порядок из `master-architecture-plan.md`:

```text
M0 correctness/security/measurement
M1 planning/rendering split
M2 closed verified deployment path
M3 durable deterministic recovery
M4 transport overlays
M5 experimental protocol
M6 ML usefulness
```

Не прыгать к Tor/I2P/AI ради видимого функционала.

<a id="3-сохранять-существующий-jenkins-cli"></a>

## 3. Сохранять существующий Jenkins CLI

Бакалаврская функциональность остаётся compatibility path:

```text
existing CLI -> PipelinePlan -> JenkinsRenderer
```

Параллельно появляется runtime path:

```text
Signed DeploymentIntent -> Verified Artifact -> KubernetesExecutor
```

Jenkins — adapter, но рабочий.

<a id="4-ux-должен-стать-lifecycle-oriented"></a>

## 4. UX должен стать lifecycle-oriented

Целевой UX концептуально:

```text
inspect
plan
release
deploy
status
recover
destroy
```

Точные имена команд могут отличаться. Не добавляй CLI-команды раньше устойчивых внутренних contracts.

<a id="5-buildplan--artifactdescriptor--deploymentintent"></a>

## 5. BuildPlan / ArtifactDescriptor / DeploymentIntent

Разделение обязательно:

```text
Project -> Discover -> BuildPlan -> Builder/CI
        -> ArtifactDescriptor(digest)
        -> Release Authorization
        -> Signed DeploymentIntent
```

`DeploymentIntent` не является build recipe и не использует `latest` как identity.

<a id="6-verified-deployment-path-должен-быть-реальным"></a>

## 6. Verified deployment path должен быть реальным

M2 должен физически обеспечивать:

```text
untrusted source
  -> bounded quarantine
  -> verify
  -> approved OCI registry
  -> digest confirmation
  -> Kubernetes image@sha256:<verified-digest>
```

Не считать проверку локального архива достаточной, если runtime потом pull'ит другой объект.

<a id="7-approved-registry--practical-bridge"></a>

## 7. Утвержденный реестр — практический мост

Не писать собственный registry/CRI. Использовать существующий private OCI registry как trusted bridge.

Нужны:
- Проверенный контент import/push;
- Реестр подтверждения дайджест;
- ограниченные полномочия;
- явный траст реестра;
- обработка неисправностей;
- Политика очистки.

<a id="8-bootstrap--отдельная-процедура"></a>

## 8. Bootstrap — отдельная процедура

Отдельно описать bootstrap:
- контроллер;
- магазин полисов;
- операционный магазин;
- Освобождение корней доверия;
- утвержденный реестр;
- личность исполнителя;
- Цель cluster/context;
- Первоначальные системные изображения.

Bootstrap можно автоматизировать Ansible/Terraform/OpenTofu/cloud-init/scripts, но не смешивать с runtime Recovery Controller.

<a id="9-профили--ортогональные-axes"></a>

## 9. Профили — ортогональные axes

Не использовать один взаимоисключающий enum `production/onion/redteam/...`.

Использовать независимые axes:

```text
environment
delivery_routes
service_publication
execution_restrictions
recovery_authority
lifecycle
```

Пример:

```yaml
environment: research
delivery_routes: [tor, i2p]
service_publication: onion
lifecycle:
  mode: ttl
  ttl: 8h
recovery_authority: autonomous
```

Это позволяет сочетать `redteam-lab + onion + ttl`, `production + tor delivery`, `blueteam + persistent` и т.д.

<a id="10-red-teamcyber-range--first-class-operational-profile"></a>

## 10. Red-team/cyber-range — первоклассный эксплуатационный профиль

Платформа должна быть удобна для санкционированных лабораторий:
- быстрый bootstrap;
- изолированная среда;
- TTL;
- автоматический снос;
- Публикация Tor/I2P;
- расширенная телеметрия;
- восстановление;
- воспроизводимый сценарий отдыха.

Authorized C2/adversary-emulation component в cyber range рассматривается как **рабочая нагрузка**, а не как внутренний protocol платформы.

Не делать частью core:
- инфекция;
- Имплантат регистрация;
- Стелс настойчивость;
- кража учетных данных;
- антикриминалистика;
- Тайное произвольное задание.

<a id="11-self-healing-должен-быть-эксплуатационным-контуром"></a>

## 11. Self-healing должен быть эксплуатационным контуром

После M3 нормальный lifecycle:

```text
Intent -> Deploy -> Observe -> Detect -> Plan -> Guard
       -> Execute -> Verify -> Continue / SafeMode
```

Обязательны:
- постоянный операционный журнал;
- бюджеты;
- cooldown/backoff;
- состояние UNKNOWN/indeterminate;
- примирение;
- свежие доказательства после действия;
- Безопасный режим.

Recovery должен переживать restart controller.

<a id="12-не-дублировать-kubernetes-native-healing"></a>

## 12. Не дублировать Kubernetes native healing

Не повторять то, что Kubernetes уже делает:
- реплика примирения;
- обычный Pod restart;
- стандартный Deployment rollout.

Первый custom recovery action set:
- Подожди.
- повторное извлечение;
- разрешённая смена source/route;
- Заморозка abort/scoped;
- Безопасный режим, управляемый проверкой.

<a id="13-tori2p--рабочие-adapters-после-m3"></a>

## 13. Tor/I2P — рабочие adapters после M3

Каждый adapter проходит один conformance suite:
- Идентичность контента;
- cancellation/deadlines;
- частичное чтение;
- предельные размеры;
- недоступный маршрут;
- неправильного происхождения;
- Запрещенные прямые откаты;
- Неизвестное здоровье;
- холодный бутстрап;
- Отключение шлюза.

Transport switch не меняет artifact identity.

<a id="14-service-publication-отделить-от-artifact-delivery"></a>

## 14. Service publication отделить от artifact delivery

Не смешивать `ArtifactTransport` и `ServicePublisher`.

Для Onion/I2P publication отдельно проверять:
- key/destination - настойчивость;
- publish/unpublish;
- достижимость;
- жизненный цикл;
- разорвать;
- случайное публичное облучение;
- Идентификационный охват.

<a id="15-practical-transport-topology-mvp"></a>

## 15. Практическая транспортная топология MVP

Для первого стенда предпочесть отдельный **Лабораторные шлюзы/транспортные услуги** вместо обязательного Tor/I2P daemon на каждом работник.

Цель:
- теплые сеансы;
- меньше coupling;
- разделение identities по security domain;
- проще update/testing.

Пересмотреть по результатам измерений.

<a id="16-ttl--teardown--обязательная-функция-временных-сред"></a>

## 16. TTL / teardown — обязательная функция временных сред

Поддержать:

```yaml
lifecycle:
  mode: ttl
  ttl: 8h
  destroy_after: true
```

Teardown success требует verification:
- вывозимые ресурсы;
- публикация удалена;
- временно отозванные полномочия;
- Сообщалось о частичной уборке.

<a id="17-status-и-audit--часть-ux"></a>

## 17. Status и audit — часть UX

Инструмент должен уметь показывать:
- принятый пересмотр намерений;
- Артефакт дайджест;
- текущая цель;
- текущий маршрут delivery/publication;
- Восстановительное состояние;
- последнее проверенное состояние;
- история операций;
- Окончательная причина.

Пользователь не должен читать SQLite вручную для обычной диагностики.

<a id="18-operation-journal--часть-operational-model"></a>

## 18. Operation journal — часть operational model

Хранить минимум:
- episodeID / operationID;
- пересмотр намерений;
- Цель UID;
- действие;
- государство;
- временные метки;
- Доказательные ссылки;
- результат.

После restart:
- восстановить journal;
- проверить ownership;
- примирить UNKNOWN;
- не сбрасывать budgets/cooldowns.

<a id="19-single-active-execution-authority"></a>

## 19. Единый орган по активному исполнению

MVP:
- один активный controller/executor;
- Постоянный локальный SQLite журнал;
- явное ownership locking/fencing;
- Нет претензий HA.

`replicas:1` недостаточно как гарантия.

<a id="20-telemetry-единая-для-operations-и-research"></a>

## 20. Telemetry единая для operations и research

Не создавать отдельную ML-only telemetry.

Один normalized Observation model должен обслуживать:

```text
status
recovery
audit
dataset
ML
```

Observation включает source, receive time, target UID/version, freshness, units, missing/unknown и validity window.

<a id="21-система-должна-работать-без-ml"></a>

## 21. Система должна работать без ML

До M6 система должна быть полноценным рабочим deterministic инструментом.

Если модель недоступна/timeout/incompatible:

```text
rules + guard
```

остаются рабочими.

ML — advisor, а не обязательная runtime dependency.

<a id="22-первый-practical-vertical-slice"></a>

## 22. Первый practical vertical slice

После M2–M3 получить:

```text
signed stateless OCI workload
  -> direct TLS/OCI fetch
  -> quarantine
  -> verify
  -> approved registry
  -> Kubernetes by digest
  -> observe
  -> source failure
  -> bounded retry / permitted source switch
  -> fresh verification
```

Сначала сделать это надёжно. Затем Tor. Затем I2P.

<a id="23-red-team-like-operational-qualities-которые-переносим"></a>

## 23. Red-team-like operational qualities, которые переносим

Как универсальные infrastructure qualities:
- быстрый бутстрап;
- самоорганизующаяся операция;
- эфемерная инфраструктура;
- TTL;
- автоматический снос;
- абстракция маршрута;
- быстрый отдых;
- недолговечные полномочия;
- минимальное ручное восстановление;
- изолированные среды;
- воспроизводимый сценарий развертывания.

Не переносить malware-specific behavior в core.

<a id="24-критерий-рабочего-milestone"></a>

## 24. Критерий рабочего milestone

Каждый milestone должен давать не только interfaces, но и сценарий:

```text
command/config
  -> observable effect
  -> status
  -> testable failure
  -> recover/abort
  -> auditable result
```

Интерфейс без первого потребителя — повод пересмотреть scope.

<a id="25-operational-goal-после-m4"></a>

## 25. Operational goal после M4

Система без ML должна уметь:
1. принять intent;
2. проверить authorization;
3. получить artifact по разрешённому route;
4. проверить artifact;
5. поместить в approved registry;
6. deploy по дайджест;
7. проверить состояние;
8. вести journal;
9. пережить restart controller;
10. retry/failover в пределах policy;
11. перейти в Safe Mode;
12. публиковать workload через Tor/I2P отдельной capability;
13. удалять ephemeral environment по TTL;
14. показывать status оператору.

Это минимально убедительная версия **рабочего автономного инструмента**.

<a id="26-что-делать-astra-сейчас"></a>

## 26. Что делать Astra сейчас

Не реализовывать всё из этого delta одновременно.

Следовать `master-architecture-plan.md` и текущему milestone. Этот delta меняет target UX, profile model, lifecycle, publication и operational requirements, но **не отменяет M0–M6 и не требует massive rewrite**.

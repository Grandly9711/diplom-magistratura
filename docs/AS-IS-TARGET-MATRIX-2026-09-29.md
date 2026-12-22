# Матрица AS-IS / TARGET / FUTURE-OUT

<details>
<summary>На других языках</summary>

**Русский** · [English](AS-IS-TARGET-MATRIX-2026-09-29.en.md) · [简体中文](AS-IS-TARGET-MATRIX-2026-09-29.zh-CN.md)

</details>

<a id="матрица-as-is--target--future-out"></a>

Сверка старого `docs/master-architecture-plan.md` с принятыми требованиями A′ на 29.09.2026. AS-IS ниже установлен поиском по `internal/` и `scripts/`; целевые документы описывают требования, а не реализованные возможности.

| # | Тема | Старый план (файл:строка, цитата ≤15 слов) | Актуальный источник (файл:строка) | Статус: AS-IS / TARGET / FUTURE-OUT / УСТАРЕЛО | AS-IS в коде (путь или «нет») |
|---:|---|---|---|---|---|
| 1 | Авторитетное хранилище | `docs/master-architecture-plan.md:26`: «транзакционный SQLite journal на persistent storage»; также `:41–43` | `handoff/AGENT-CONTEXT.md:77–80`; `handoff/ADR-2026-09-29-GITOPS-SCALE.md:14,18–19` | УСТАРЕЛО: SQLite-план заменён изолированным PostgreSQL operation store | Нет реализации SQLite/PostgreSQL в `internal/` или `scripts/` |
| 2 | TTL и автоматическое удаление временной среды | `docs/master-architecture-plan.md:9,28,318,334`: «TTL; manual destroy и durable automatic teardown» | `handoff/AGENT-CONTEXT.md:86–89` явно относит Automatic Delete к FUTURE/OUT; `handoff/ADR-2026-09-29-GITOPS-SCALE.md:9` задаёт отдельную политику удаления CR | FUTURE-OUT для TTL teardown в текущем thesis scope | Нет TTL/deadline/lifecycle реализации; есть ограниченные удаления Pod в `internal/integration/kubernetes_resilience.go:583–614`, scanner Pod в `internal/generator/scanner.go:119–124` и demo-ресурсов в `scripts/` |
| 3 | Удаление `SecureWorkload` CR и его workload | `docs/master-architecture-plan.md:28`: «Удаление, его проверка и восстановление после partial cleanup входят в M3» | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:9`: по умолчанию `retain`; `decommission` — отдельный авторизованный Effect; `:36` оставляет конкретную модель права на проектирование | TARGET | Нет CRD/controller или политики удаления CR в `internal/` и `scripts/` |
| 4 | Транспорт доставки | `docs/master-architecture-plan.md:9,24`: «Доставка Tor/I2P»; «OCI по direct TLS, затем один overlay» | `handoff/AGENT-CONTEXT.md:82–89`: `direct_mtls` и выбранный Tor-профиль; `i2p_destination_tls` — демонстрация расширяемости, не production transport | TARGET; производство I2P — FUTURE-OUT | Нет transport adapter или идентификаторов transport profile в `internal/` и `scripts/` |
| 5 | Сервисная публикация Onion/I2P | `docs/master-architecture-plan.md:29,260,333`: «Отдельный ServicePublisher для Onion/I2P» | `handoff/AGENT-CONTEXT.md:86–89` ограничивает I2P transport; `handoff/ADR-2026-09-29-GITOPS-SCALE.md:14` упоминает publication status как adapter, но не фиксирует контракт Onion/I2P publisher | FUTURE-OUT для заявленного старым планом I2P production; scope Tor publisher не установлен | Нет publisher, gateway или publish/unpublish реализации в `internal/` и `scripts/` |
| 6 | ML / Восстановление Advisor | `docs/master-architecture-plan.md:11,32,310`: «необязательного ML advisor» | `handoff/AGENT-CONTEXT.md:82,214–225`: обученный Advisor обязателен как thesis result; runtime использует RulesPolicy fallback, Advisor не имеет полномочий | TARGET; «optional advisor» как цель дипломного результата устарел | Нет Recovery Advisor, `RulesPolicy` или ML runtime в `internal/` и `scripts/` |
| 7 | Argo CD и `SecureWorkload` CRD | `docs/master-architecture-plan.md:33`: «CRD при необходимости Kubernetes-native API/lifecycle» | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:3,7–8,14,28–30`; `handoff/AGENT-CONTEXT.md:12–15` | TARGET продукта, принято; не реализовано | Нет Argo adapter, `SecureWorkload` CRD или controller в `internal/` и `scripts/` |
| 8 | Масштабирование и HA | `docs/master-architecture-plan.md:26–27`: «Первая эксплуатационная конфигурация без HA»; «Отдельный этап с общим store, CAS/fencing» | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:17–21,30`; `handoff/AGENT-CONTEXT.md:12–15` | TARGET продукта: несколько Controller/worker, PostgreSQL lease/epoch/CAS; single-работник допустим как профиль теста, не как ограничение модели | Нет Controller/worker replicas или lease/epoch coordination в `internal/` и `scripts/` |
| 9 | Шлем, Скаффолд, Композиция | В старом плане отдельного контракта для этих инструментов нет | `handoff/AGENT-CONTEXT.md:86–89` относит Helm, Skaffold и Kompose к FUTURE/OUT A′ | FUTURE-OUT для A′; текущие вызовы — legacy generator | Legacy команды генерируются в `internal/generator/generator.go:534,536,782–801`; проверка scope в wrapper не превращает команды в trusted A′ |
| 10 | Подписанная аттестация результата | В старом плане отдельный контракт attestation не найден | `handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md:3,5–11`; уточнение в `handoff/ADR.md:3,7–11` | TARGET; формат принят, runtime не реализован | Нет `VerifiedOutcomeAttestation`, DSSE выпуска или проверки в `internal/` и `scripts/` |
| 11 | Имя независимого наблюдателя | В старом плане `ObservationWitness` не найден | `handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md:17`; `handoff/AGENT-CONTEXT.md:16,227–232` | TARGET vocabulary: новые API/docs используют `ObservationWitness`; старые SQL/диаграммы `Witness` — совместимые ссылки | Нет Witness/ObservationWitness процесса или API в `internal/` и `scripts/` |
| 12 | Точная цель: cluster / пространство имён / Deployment / container | `docs/master-architecture-plan.md:19`: «Один stateless Deployment в выделенном пространство имён» | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:7`; `handoff/README.md:146–153` (I01–I08) | TARGET; точная цель и ownership — обязательные требования A′ | Live checks требуют context/namespace/workload/container и сверяют контейнер: `internal/integration/integration.go:116–133,271–280`. Jenkins deploy wrapper прямо маркирует ограничение: `internal/generator/generator.go:647–666,669–706`; generated `apply` сохраняет широкий legacy scope |
| 13 | Идентичность Kubernetes cluster | В старом плане контракт cluster identity не найден | `handoff/README.md:151–152` (I06–I07); `handoff/AGENT-CONTEXT.md:77–78` | TARGET: identity сильнее, чем имя context/cluster в kubeconfig | `internal/integration/kubernetes.go:408–424,435–457` закрепляет kubeconfig снимок и сравнивает имя cluster; криптографической проверки endpoint/CA/incarnation в этом пути нет |
| 14 | Context и `update-context` | В старом плане `update-context`/правила context isolation не найдены | `handoff/IMPLEMENTATION-STATUS-2026-09-29.md:7–10`; `handoff/README.md:151–153` (I06–I08) | AS-IS для отсутствия исполняемого `update-context` и snapshot/scoping; это не доказательство cluster identity или namespace/workload authorization | Snapshot/context pinning: `internal/integration/kubernetes.go:408–434`; deploy снимок: `internal/generator/generator.go:669–704`; поиск `update-context` в production code не дал совпадений, только тестовые запреты |

<a id="проверка-as-is"></a>

## Проверка AS-IS

Команды выполнены из корня дерева. Результат относится только к текущим `internal/` и `scripts/`; совпадение/отсутствие строки не подтверждает поведение вне найденного кода.

| Команда | Краткий результат |
|---|---|
| `rg -n 'SQLite\|PostgreSQL\|database/sql\|sqlite\|postgres' internal scripts` | Совпадений нет: в текущем Go/shell-коде не найдено подключённого operation store |
| `rg -n 'TTL\|destroy_after\|acceptedAt\|expiresAt' internal scripts` | Совпадений нет |
| `rg -n 'Tor\|I2P\|i2p_\|tor_\|onion\|Argo CD\|SecureWorkload\|Recovery Advisor\|ObservationWitness\|VerifiedOutcomeAttestation\|DSSE' internal scripts` | Совпадений нет |
| `rg -n 'scale down\|replica patch\|rollout restart\|delete --raw' internal/integration scripts` | Найдены opt-in resilience fault-тесты и ограниченная очистка Pod; это не TTL/controller teardown |
| `rg -n 'skaffold run\|helm upgrade\|kompose convert\|kubectl apply' internal/generator/generator.go` | Найдены генераторы Skaffold, Helm, Kompose и широких manifest/kustomize apply команд |
| `rg -n 'update-context' internal scripts` | Найдены только тестовые проверки запрета строки; исполняемых вызовов не найдено |
| `rg -n 'pinKubernetesContext\|verifyKubernetesClusterBinding\|--kubeconfig\|--context' internal/integration internal/generator scripts` | Найдены snapshot/context binding и scoped deploy helpers; сравнение `--kube-cluster` — по имени из kubeconfig |

<a id="неясно"></a>

## Неясно

- ADR 29.09 не определяют, входит ли Tor Onion service publication в целевой продукт отдельно от Tor transport; поздние документы проясняют I2P demo/out-of-scope, но не дают полного контракта Tor publisher.
- ADR GITOPS-SCALE принимает `retain` по умолчанию и отдельный авторизованный `decommission`, но модель права на `decommission`, CRD/status schema и таблица владельцев полей оставлены на отдельное проектирование (`handoff/ADR-2026-09-29-GITOPS-SCALE.md:9,36`).
- Multi-cluster остаётся FUTURE/OUT как runtime thesis scope (`handoff/AGENT-CONTEXT.md:87–89`); ADR GITOPS-SCALE допускает такую архитектуру, но запрещает заявлять её работающей без отдельного двухкластерного e2e (`handoff/ADR-2026-09-29-GITOPS-SCALE.md:20,36`).
- Противоречия между двумя ADR от 29.09 в рассмотренных темах не обнаружено: более поздний ADR уточняет статус Argo/CRD/HA и формат attestation, не ослабляя требований безопасности.

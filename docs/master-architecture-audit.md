# Архитектурный аудит магистерской версии pipeline-tool

<details>
<summary>На других языках</summary>

**Русский** · [English](master-architecture-audit.en.md) · [简体中文](master-architecture-audit.zh-CN.md)

</details>

<a id="архитектурный-аудит-магистерской-версии-pipeline-tool"></a>

Дата: 2026-09-05. Статус: анализ и проектные рекомендации; новая платформа ещё не реализована.

Исходный документ: `master_prompt_astra_fable_bachelor_to_master_self_healing.md` из Downloads, 70 разделов. Его задания на реализацию рассматриваются как предложения автора. Объём этой работы — проверка предложенной архитектуры по текущему исходному коду, модель доверия, корректировка научной постановки и план миграции.

<a id="1-основной-вывод"></a>

## 1. Основной вывод

Промпт задаёт полезное направление, но пока представляет собой программу нескольких исследований и инфраструктурных проектов, а не согласованное техническое задание на одну магистерскую работу. Сохранить следует независимую проверку артефактов, ограниченное политикой восстановление, разделение наблюдения и действий, проверку результата и эволюционный переход от Jenkins.

Главные недостатки — не отсутствие очередной технологии, а незавершённые связи между компонентами:

1. `PipelinePlan` до сборки и подписанный `DeploymentIntent` с известным дайджест имеют разные жизненные циклы.
2. Получение образа через Tor/I2P не объясняет, как этот образ получит контейнерный runtime на узле Kubernetes.
3. `Safety Guard` не связан с конкретной ревизией плана, политикой, состоянием и полномочиями исполнителя.
4. Budget/cooldown существуют как идеи, но не определено их сохранение при перезапуске, конкуренции и неопределённом результате действия.
5. Автоматический откат конфликтует с anti-откат, пока не разведены версия артефакта и ревизия разрешения на deployment.
6. Текущие DORA/resilience данные недостаточно достоверны для сравнения методов восстановления.
7. Одновременно заявленные Tor, I2P, publication, artifact distribution, identity recovery, node containment, temporal encoder и RL чрезмерно расширяют исследовательский объём.

Рекомендуемое научное ядро: **адаптивный выбор допустимого действия при отказах доставки артефакта с проверяемым восстановлением и устойчивым ограничением числа действий**. Kubernetes обеспечивает исполняемый стенд; ML сравнивается с сильной детерминированной политикой. Полноценное security containment узлов и собственная система распределения блоков — отдельные расширения.

<a id="2-основание-и-пределы-проверки"></a>

## 2. Основание и пределы проверки

Изучены исходный промпт, Go-пакеты, Jenkins/Kubernetes manifests, Dockerfile, provisioning script, CI и существующая документация. Проведены независимые проверки кода, runtime и исследовательской постановки с последующим сопоставлением результатов.

`go test ./...` завершился успешно: семь пакетов с тестами; корневой пакет и domain без тестовых файлов. Использован установленный `go1.26.7-X:nodwarf5 linux/amd64`. Это не подтверждает совместимость с минимальным Go 1.22. Первый запуск ограничила недоступность стандартного Go cache для записи; повторный запуск с разрешённым доступом прошёл.

В предоставленной рабочей директории `git status` сообщает об отсутствии Git-репозитория: привязать выводы к commit SHA невозможно. Ссылки вида `путь:строка` ниже относятся к текущему снимку файлов. Go-код, manifests и provisioning не изменялись. Живой кластер, Jenkins и внешние transport adapters не запускались; exploit и chaos experiments не проводились.

«Подтверждено» ниже означает подтверждение по коду/конфигурации, а не доказательство эксплуатации в конкретном окружении. Внешние технические положения сверены с первичными источниками, ссылки приведены рядом с соответствующими выводами.

<a id="3-что-действительно-есть-в-проекте"></a>

## 3. Что действительно есть в проекте

~~~text
main -> cli
cli -> analyzer, generator, integration, dora, k8sruntime, domain
integration -> analyzer, generator, k8sruntime, domain
generator -> projectfs, k8sruntime, domain
analyzer -> projectfs, domain
dora -> domain
k8sruntime -> domain
~~~

Граф ацикличен, внешних Go-модулей в `go.mod` нет. Отсутствие внешних Go-зависимостей уменьшает одну часть supply-chain поверхности: остаются toolchain, контейнеры, Jenkins plugins, устанавливаемые CLI и зависимости анализируемых проектов.

`analyzer` и `projectfs` читают файлы. `GeneratePipeline` совмещает валидацию, дополнительные filesystem probes, рендеринг и запись. `integration.TestPipeline` сам вызывает анализ и генерацию, проверяет текст, а при соответствующих опциях обращается к кластеру и выполняет fault injection. Это ещё не длительно работающий reconciliation controller.

Детерминизм ограничен: результат зависит не только от `ProjectInfo + Config`, но и от повторно читаемой файловой системы и `KUBERNETES_RUNTIME`. Порядок `Dependencies` зависит от обхода Go map (`internal/analyzer/analyzer.go:219,280`). Эти зависимости сейчас не вставляются в Jenkinsfile, поэтому ими нельзя доказывать нестабильность именно его текста. Для подписываемых контрактов потребуются снимок, нормализация и отдельная сериализация.

<a id="4-перепроверка-замечаний-раздела-5-промпта"></a>

## 4. Перепроверка замечаний раздела 5 промпта

| Пункт | Результат проверки | Основание и уточнение |
|---|---|---|
| 5.1 Jenkins RBAC | Подтверждено с оговоркой | `k8s/jenkins/rbac.yaml:14–21`: secrets, pods/exec, широкие verbs. Это Role в пространство имён jenkins, не cluster-admin. Build identity следует отделить от deploy identity. |
| 5.2 NodePort | Подтверждено, номер порта требует исправления | `k8s/jenkins/service.yaml:7–17`: UI имеет nodePort 32000; у агента port/targetPort 50000, его nodePort явно не задан. Внешняя достижимость зависит от сети/firewall. |
| Упрочнение 5.3 Pod | Подтверждено частично | `k8s/jenkins/deployment.yaml:18–63`: есть fsGroup, requests/limits, probes; перечисленных в промпте ограничений securityContext нет. Нельзя утверждать, что Pod уже запускается root, только по отсутствию явного поля. |
| 5.4 hostPath | Подтверждено | `k8s/jenkins/pv-pvc.yaml:13–14`: локальный hostPath. Подходит для demo; это не portable production storage design. |
| 5.5 Мутабельные изображения | Подтверждено | Jenkins lts-tag, `generator.go:683,692–696,764`, `security.go:48`, `k8s/deployment.yaml:18`. дайджест фиксирует содержимое, но отдельно нужны доверие к подписи и политика обновлений. |
| 5.6 Поздний scanning | Подтверждено | `internal/generator/generator.go:212–228`: Deploy раньше Security Scan; kube-hunter добавляется внутри deploy flow. Нужны отдельные pre-deploy и runtime проверки. |
| 5.7 Opt-in Безопасность | Обобщение промпта слишком сильное | kube-bench/Kubescape opt-in (`cli/run.go:251,254`), но security в целом включена по умолчанию (`392`), kube-hunter добавляется для ряда deployment strategies (`generator.go:738–747`). Обязательного полноценного pre-deploy gate нет. |
| 5.8 curl installer | Подтверждено | `scripts/k3s-test-server-setup.sh:148,168,181`: удалённые scripts исполняются без локально закреплённой проверки их содержимого. Также Go/kompose скачиваются без собственной проверки checksum (`117,173`). |
| 5.9 kubeconfig 644 | Подтверждено | `scripts/k3s-test-server-setup.sh:148`. Фактическая доступность другим пользователям зависит и от прав родительских каталогов. |
| Композиция 5.10 Shell | Подтверждено | `generator.go:683,692–709,784,839–842`, `security.go:35–72`: значения соединяются в shell text; Groovy escaping не сохраняет shell argument boundaries. |
| 5.11 Jenkins - центричный генератор | Подтверждено | `generator.go:25–77` связывает API, платформу и запись. Нужны planner, renderer и publisher; полный rewrite не требуется. |
| 5.12 kubectl API шов | Подтверждено как характеристика | Для локальной диагностики допустим. Необходимость controller-runtime возникает вместе с reconcile/watch/status, а не из самого наличия subprocess. |
| 5.13 DORA WildCard связывается | Подтверждено | `cli/run.go:225`, `dora/dora.go:261`: `:9091`. Есть ReadHeaderTimeout (`266`), поэтому «HTTP server совсем без тайм-аут» было бы неверно. |
| 5.14 Go версии | Подтверждено расхождение политики, не доказана несовместимость | `go.mod:3` — 1.22, `Dockerfile:1` — 1.25, script `23` требует minor >=25, CI берёт go.mod. Нужна объявленная minimum/build/test policy. |

Применение Pod Security Restricted, storage, RBAC и сетевых ограничений необходимо проверять раздельно: это разные механизмы. Для Jenkins нужны реально writable home/tmp paths; выключение automount без предоставления отдельной deploy identity ломает API-доступ. Restricted не заменяет сетевые ограничения. См. [Стандарты безопасности Pod](https://kubernetes.io/docs/concepts/security/pod-security-standards/).

<a id="5-существенные-проблемы-сверх-промпта"></a>

## 5. Существенные проблемы сверх промпта

Приоритет P1 означает «до использования в привилегированном CI или исследования recovery»; P2 — «до нового сервиса/профиля с недоверенными входами». Это инженерный приоритет, не CVSS.

| ID | Приоритет | Наблюдение | Практическое следствие |
|---|---|---|---|
| F01 | P1 | `--image` → `cli/run.go:247,389` → TrimSpace → `generator.go:683,692–696`; варианты сканера → `security.go:35–72`. Каталог диаграмм `generator.go:779–784`. | Недоверенные значения становятся shell syntax при выполнении Jenkinsfile. Сам analyze/generate их не исполняет. Нужны grammar, shell quoting и отдельный Groovy encoder. |
| F02 | P1 | `generator.go:709`: `kubectl set image deployment,statefulset,daemonset '*=…' --all`. В `domain.Config` нет target пространство имён. | Opt-in режим заменяет образы всех контейнеров перечисленных workloads текущего пространство имён, включая sidecars и чужие приложения. Нужны конкретные target/container/ownership. |
| F03 | P1 | `generator.go:434`: pytest failure завершается успешным echo; `419` аналогично для C build; `483` использует pipe в tee. | Успех pipeline может не означать успешные build/tests. Обрабатывать отсутствие тестов отдельно от их падения; сохранять exit status основной команды. |
| F04 | P1 | `security.go:47–50`: run Pod → logs → delete без ожидания завершения и проверки container exit code. | Наличие scanner stage не гарантирует завершённого scan/gate. Ошибка сканера, incomplete coverage и отсутствие findings должны различаться. |
| F05 | P1 | `generator.go:224,235–245,340–357`: branch gate, обычный report stage, status из config, recovery=0. | Возможны ложные success при skipped deploy и отсутствие failed events. MTTR/CFR baseline исследованию не пригоден. |
| F06 | P1 | `kubernetes_resilience.go:64–87,178–188`: первый healthy снимок сразу считается recovery. | Может наблюдаться старое здоровое состояние, пока действие ещё не отразилось. Нужны target UID/revision, подтверждение действия и устойчивое окно проверки. |
| F07 | P1 | `kubernetes_resilience.go:164–170,219–250`: 0 replicas заменяется 1; restore использует исходный ctx. | Ошибочно меняется исходное desired state; отменённый ctx может помешать восстановить replicas после scale-to-zero. Нужны cleanup deadline и сохранённая операция восстановления. |
| F08 | P2 | `generator.go:64–74`, `observability.go:45–52`: прямая запись, Jenkinsfile раньше assets, symlink policy отсутствует. | В недоверенном дереве возможна перезапись доступного внешнего файла через symlink и частичный bundle при ошибке. Нужен безопасный publisher с явной overwrite policy. |
| F09 | P2 | Повторные probes, обходы без лимитов/исключения больших dependency directories; `analyzer.go:359–375`. | При переходе к сервису возможны чрезмерные затраты и ложные признаки тестов. Heuristic detection нельзя использовать как security authorization. |
| F10 | P1 | `integration.go:184–205`: minikube status failure может запускать bootstrap/update-context; команды Kubernetes используют ambient context. | Нужны отдельные Observe/Bootstrap/Mutate capabilities и явная cluster identity. Нельзя строить unattended recovery поверх глобально переключаемого контекста. |
| F11 | P1 | `kubernetes.go:108–134`, `kubernetes_resilience.go:203–216`: health scope шире workload; `integration.go:408–414`: warning не делает report failed. | Посторонний service/node может искажать recovery; пропущенная проверка может попадать в общий Passed. Отделить target health, incident history и unknown/not-run outcomes. |
| F12 | P2 | `kubernetes_diagnostics.go:74–89`: логи всех containers без redaction; `integration.go:122`: Режим отчетов 0644. | Telemetry/audit способны раскрыть credentials и sensitive метаданные. Нужны policy redaction, доступ и retention до централизованного сбора. |

F01 — самостоятельный риск даже при typed Command: Jenkins всё равно превращает аргументы в shell program. Вызов `npm run build` намеренно исполняет проектный код и требует изоляции build работник; quoting не делает недоверенную сборку безопасной.

F05 имеет ещё одну причину неверного lead time: `build_started_at` заполняется `env.BUILD_ID` (`generator.go:352`), а parser ожидает дату (`dora.go:158–169`). В современных Jenkins BUILD_ID соответствует номеру сборки. См. [переменные среды Jenkins](https://www.jenkins.io/doc/book/pipeline/jenkinsfile/#using-environment-variables).

F10 не означает скрытый bootstrap при обычном analyze: он находится в явно включаемом live integration path. Сам Go adapter использует `exec.CommandContext` с argv; это отличается от проблемы shell composition сгенерированного Jenkinsfile.

<a id="6-исправленная-целевая-архитектура"></a>

## 6. Исправленная целевая архитектура

~~~mermaid
flowchart TD
    Project["Снимок проекта"] --> Planner["Планировщик сборки"]
    Planner --> Pipeline["PipelinePlan"]
    Pipeline --> Jenkins["Генератор Jenkins и изолированная сборка"]
    Jenkins --> Artifact["Описание артефакта и свидетельства"]
    Artifact --> Authorize["Разрешение на выпуск"]
    Authorize --> Intent["Подписанный DeploymentIntent"]
    Intent --> Admission["Проверка подлинности запроса и допуск по политике"]
    Admission --> Delivery["Координатор доставки"]
    Delivery --> Transport["Адаптеры прямого TLS, Tor и I2P"]
    Transport --> Quarantine["Карантинное хранилище с ограничениями"]
    Quarantine --> Verify["Проверка артефакта"]
    Verify --> Registry["Доверенный внутренний реестр OCI"]
    Registry --> Runtime["Kubelet и среда выполнения контейнеров"]
    Verify --> Gate["Проверка политики выполнения"]
    Gate --> Executor["Исполнитель Kubernetes с ограниченными правами"]
    Executor --> API["API Kubernetes"]
    API --> Runtime
    Runtime --> Observe["Наблюдатели и телеметрия"]
    Observe --> Recovery["Планировщик восстановления по правилам или модели"]
    Recovery --> Guard["Guard и долговременное резервирование бюджета"]
    Guard --> Actions["Исполнители типизированных действий"]
    Actions --> PostVerify["Проверка результата действия"]
    PostVerify --> Observe
    Guard <--> Journal["Долговременный журнал операций"]
    Actions --> Journal
    PostVerify --> Journal
~~~

Схема — предлагаемое решение. Policy enforcement применяется к первоначальному deployment, детерминированным recovery actions и ML proposals одинаково. Внутренний registry — мост между доставкой и runtime, а не ещё один собственный registry protocol.

<a id="61-разделить-build-plan-и-deployment-authorization"></a>

### 6.1 Разделить build plan и deployment authorization

`PipelinePlan` описывает сборку и проверки до появления результата. После build известны дайджест и provenance, появляется `ArtifactDescriptor`. Уполномоченный release actor разрешает deployment конкретного результата в конкретное окружение. Только тогда создаётся финальный подписанный `DeploymentIntent`.

Build работник не получает автоматически право подписывать production deployment intent. Если он является также release actor в локальном стенде, это явно обозначается как упрощение доверия.

Контракт intent связывает artifact дайджест, manifest/config bundle дайджест, cluster identity, пространство имён, workload identity, policy дайджест, ревизию, срок действия и issuer. Изменение replicas/transport в заранее разрешённом диапазоне оформляется планом действия; выход за диапазон требует нового разрешения.

<a id="62-закрыть-путь-oci-bytes--runtime"></a>

### 6.2 Закрыть путь OCI bytes → runtime

Kubernetes получает image reference, а загрузку образа kubelet поручает container runtime. Наличие `io.ReadCloser` у controller не помещает образ на узлы. См. [Изображения Kubernetes](https://kubernetes.io/docs/concepts/containers/images/).

Предлагаемый MVP: fetch OCI content graph в ограниченное карантин storage → проверить index/manifest/config/layers и attestations → опубликовать одобренный дайджест в существующем внутреннем registry → развернуть `registry/repository@sha256:…`. Проверять дайджест после переноса; при multi-platform образе явно фиксировать платформу и отношение index→manifest. Не считать дайджест архива эквивалентом дайджест OCI manifest.

Различение manifest, config, layers и дайджест-addressed blobs следует из [OCI Спецификация дистрибуции](https://github.com/opencontainers/distribution-spec/blob/main/spec.md). Собственные chunks требуют аутентифицированной карты границ и хешей; наличие Range/resume само по себе такой карты не создаёт.

Trust evidence привязывается к дайджест и сохраняется независимо от registry location. Дополнительные образы init containers и sidecars тоже проходят gate. Ссылки на внешние blobs, redirects и auth endpoints входят в transport policy.

Критерий проверки стенда: workload запускается на новом узле с пустым image cache при недоступном внешнем registry, используя разрешённый внутренний путь. Отдельно измерять upstream delivery, import и node pull.

Потоки kubelet/host и bootstrap самого стенда должны входить в сетевую модель. Одна Pod NetworkPolicy не доказывает отсутствие обходного host egress; работоспособность policy зависит от сетевого плагина. См. [Сетевая политика](https://kubernetes.io/docs/concepts/services-networking/network-policies/).

<a id="63-разделить-transport-content-protocol-и-publication"></a>

### 6.3 Разделить transport, content protocol и publication

HTTPS/OCI, Tor и I2P находятся на разных уровнях. Полезнее моделировать `content protocol = OCI Distribution`, `delivery route = direct | tor | i2p`, `publication = private | https | onion | i2p`. TLS может использоваться поверх overlay; переход на TLS сам по себе не означает выход в публичную сеть.

`require_anonymity: true` слишком груб. Задать защищаемое свойство: скрывается адрес источника или получателя, допустимы ли exit/outproxy, где разрешается DNS, какие конечная точка identities доверены, можно ли переносить credentials между origins. Переход Tor→I2P разрешён только при совместимых свойствах, доступном источнике того же дайджест и разрешении политики. Он не безопасен автоматически.

SOCKS hostname handling важен для предотвращения локальных DNS lookup; SAM предоставляет API доступа к I2P, но не готовую модель источников OCI. См. [Tor SOCKS расширения](https://spec.torproject.org/socks-extensions), [I2P SAM v3](https://www.i2p.net/en/docs/api/samv3/).

Artifact transport и service publisher имеют разные контракты: первый завершает передачу байтов, второй поддерживает доступность адреса и жизненный цикл identity. Их общая реализация скрыла бы разные security и availability обязательства.

<a id="64-trust-model-должен-предшествовать-ai"></a>

### 6.4 Trust model должен предшествовать AI

Для первого стенда доверенными считаются release trust roots, policy store, operation store, controller, executor identity, Kubernetes control plane, execution nodes и внутренний approved registry. Источники артефактов и сеть недоверенны; telemetry может быть ошибочной или поддельной. Подпись подтверждает происхождение согласно trust policy, но не отсутствие уязвимостей.

Полностью скомпрометированный host/kernel способен влиять на workloads и собственную telemetry. Его достоверное «самоисцеление» не следует из переезда Pod. Аппаратная attestation, reimage и внешнее подтверждение возврата узла — самостоятельный проект; в MVP security events узлов моделируются, автоматического возвращения доверия нет.

| Граница | Угроза | Требуемая защита/проверка |
|---|---|---|
| Репозиторий → Строительство | Проектные scripts, path/symlink abuse | Изолированные работник, bounded analysis, отдельные build credentials |
| Актер Release: прием | Подмена target, replay, использование отозванного issuer | Подпись intent, target binding, expiry, persisted revisions и trust policy |
| Источник: Fetcher | Повреждение, oversized content, redirects/SSRF | дайджест graph, byte/time limits, конечная точка allowlist, карантин, разделение origins credentials |
| Артефакт → Исполнитель | Подмена manifest после проверки | Evidence связывает exact manifest/config дайджест и image дайджест; final policy recheck |
| Telemetry/model — планировщик | Stale/spoofed signals, опасные proposals | Source/sequence/time, missingness, provenance, correlation; model не получает executor credentials |
| Планировщик - исполнитель | TOCTOU, повтор или иной target | Approval связывает plan hash, policy дайджест, target UID/revision и deadline; executor перепроверяет |
| Controller — государственный магазин | Потеря budget, конкуренция, crash после действия | Durable reservation, operation IDs, CAS/fencing при нескольких работник, сверка фактического результата |

Digest/signature/provenance — разные проверки. Provenance gate проверяет subject дайджест и разрешённые builder/source/build parameters, а не просто наличие JSON. См. [Проверка артефактов SLSA](https://slsa.dev/spec/v1.2/verifying-artifacts).

Deterministic protobuf не является canonical serialization между версиями/реализациями. Для подписей нужно выбрать нормативный формат байтов и validation rules, например строго ограниченную схему JCS с тестовыми векторами, либо подписывать и хранить исходный envelope. Одного флага deterministic недостаточно. См. [Буфер протокола: сериализация не является канонической](https://protobuf.dev/programming-guides/serialization-not-canonical/).

Anti-replay/anti-rollback требуют сохранённого состояния доверенных версий, модели времени и обработки ротации roots; подпись сама этого не предоставляет. Использовать существующую модель доверенных метаданные, не собирать свой update protocol из названий алгоритмов. См. [Спецификация TUF](https://theupdateframework.github.io/specification/latest/index.html).

Повторная reconciliation уже принятого intent допустима и должна быть идемпотентна. Защита от replay запрещает повторную неразрешённую операцию или старое authorization, но не мешает controller продолжить поддержание того же desired state после restart.

<a id="65-разрешённый-rollback-и-защита-от-отката"></a>

### 6.5 Разрешённый откат и защита от отката

Разделить монотонную `intentRevision` и версию workload artifact. Например, intent revision 12 может разрешить возврат на предыдущий дайджест; после принятия 12 revision 10 отклоняется. Та же revision с тем же payload допускает необходимые corrective effects внутри действующего envelope; та же revision с другим payload отклоняется. Revision scoped по cluster/namespace/workload. откат target заново проверяется по текущим revocation/security policy. Он должен быть заранее разрешён действующим recovery envelope либо отдельным новым intent. Возможность отката схемы данных рассматривается отдельно; восстановление stateless образа не гарантирует восстановление базы.

<a id="66-recovery--протокол-а-не-набор-интерфейсов"></a>

### 6.6 Recovery — протокол, а не набор интерфейсов

Минимальная запись операции: `operationID, incidentID, intentRevision, targetUID, observedVersion, action, planDigest, policyDigest, budgetReservation, deadline, state, result, verificationEvidence`.

Состояния операции: `proposed → reserved → executing → verifying → succeeded | failed | indeterminate`. тайм-аут API не доказывает, что side effect не произошёл. После перезапуска сначала сверить target и operation evidence; не повторять автоматически неидемпотентное действие.

Budget учитывает начатые/зарезервированные попытки и неопределённые результаты, хранится вместе с журналом и не сбрасывается при рестарте процесса или смене incidentID. Применяются ограничения по workload/action, environment и общему числу параллельных действий. Для нескольких работник нужны атомарное резервирование и fencing; leader election сама по себе не доказывает отсутствие дублированных side effects.

Cooldown, minimum dwell, hysteresis, backoff с ограниченным jitter и deadline имеют разные роли. Неактуальная telemetry означает unknown, а не healthy. Детерминированный planner получает clock/random source через зависимости; replay использует сохранённые внешние события.

Kubernetes отвечает за replica reconciliation и обычный restart. Recovery controller владеет только описанными операциями и полями; он не конкурирует с HPA/GitOps за replicas/spec. Предпочтительны явная координация владения и работа через desired state. Удаление Pod и scale-to-zero не являются безусловно безопасным универсальным recovery.

Разделить состояния service health, security trust и режима контроллера. Например: service=degraded, trust=unknown, controller=safe_mode. Safe Mode блокирует новые изменения в заданной области, сохраняет наблюдение и разрешённые действия сохранения состояния; не обязан останавливать все здоровые workloads. Выход имеет собственные policy preconditions и audit.

Исключение узла из eligible pool не изолирует уже работающий workload и не отзывает credentials. Containment требует отдельного исполнителя/полномочий. Ротация credential не доказывает отзыв старого: контракт identity provider должен описывать реальную revocation/expiry семантику и проверку результата.

<a id="67-размещение-transport-plane"></a>

### 6.7 Размещение transport plane

| Вариант | Выигрыш | Цена/ограничение | Рекомендация |
|---|---|---|---|
| Sidecar каждого workload | Отдельный lifecycle и identity | Повторный bootstrap, расход ресурсов, состояние теряется с Pod | Только если isolation важнее стабильности сессии |
| Услуги DaemonSet /host | Тёплая сессия на каждом узле | Общий blast radius, node privileges, host egress | Отложить до обоснования |
| Отдельный transport gateway в пространство имён | Простой контроль upstream fetch, независимый lifecycle | Общий отказ и возможная корреляция потоков | Первый lab MVP; отдельные identities по security domain |
| Выделенный шлюз nodes/external | Сильнее операционное разделение | Стоимость, сложнее отказоустойчивость | Последующее расширение |

Long-lived session не должна означать одну общую identity для всех tenants. Stateful publication keys и recovery controller state не уничтожаются вместе с ephemeral app workload. Для transport gateway измерять cold/warm bootstrap и стоимость его собственного отказа.

<a id="68-security-audit-и-package-boundaries"></a>

### 6.8 Security audit и package boundaries

`[]Finding` недостаточно: отсутствие findings может означать неудавшийся scan. Результат включает status (`passed/failed/error/unsupported/incomplete`), scope, scanner/version/ruleset дайджест, artifact/manifest дайджест, timestamps и findings. Policy gate независимо решает, достаточно ли coverage. Privileged node scanner не запускается с той же identity, что обычный deploy.

Сохранить DTO текущего `internal/domain` для совместимости. Новые wire contracts версионировать на границе хранения/API; не требуется немедленно переносить все внутренние типы в protobuf. Узкие interfaces определять у потребителей. Предлагаемые будущие границы: `planning`, Jenkins renderer, artifact delivery/verification, `policy`, `recovery`, Kubernetes adapters, telemetry и operation store. Создавать пакет только вместе с первым потребителем и проверяемым поведением.

<a id="7-исследовательская-постановка"></a>

## 7. Исследовательская постановка

Предлагаемая тема: **«Метод адаптивного восстановления доставки и развёртывания программных артефактов при ограничениях политики безопасности»**.

HTTPS/Tor/I2P integrations сами по себе — инженерный вклад. Научная гипотеза: наблюдение истории деградации позволяет выбирать разрешённое recovery action лучше настроенной статической политики при одинаковых guard, ресурсах и бюджете. Улучшение нужно продемонстрировать; отрицательный результат также содержателен.

<a id="71-последовательность-вопросов"></a>

### 7.1 Последовательность вопросов

| Вопрос | Эксперимент | Основной результат |
|---|---|---|
| RQ-A | Одинаковый signed OCI artifact через доступные routes; cold/warm отдельно | Проверенное время завершения, хорошая репутация, байты, сбои |
| RQ-B | Static и adaptive recovery при одном policy envelope | Вероятность verified completion/recovery до горизонта, downtime, action cost |
| RQ-C | Новые сочетания/интенсивности отказов и stale/spoofed telemetry | Обобщение, охрана отвергает, выполненные нарушения, колебание |
| RQ-D | Temporal features против point-in-time при том же learner/action set | Дополнительная польза истории с учётом latency и объёма данных |

Для первого исследования action space ограничить `wait, retry_fetch, switch_allowed_source_or_route, abort`. Обычный Pod recovery оставить Kubernetes. Recreate/rollback добавить отдельным этапом для stateless workload; node карантин и credential rotation не смешивать с первым transport benchmark.

<a id="72-baselines-и-ablations"></a>

### 7.2 Baselines и ablations

A0: Kubernetes-native recovery как платформенный ориентир, с явным указанием, что он не выбирает upstream overlay route. A1: bounded static retry/failover. A2: настроенная telemetry-aware rule policy с EWMA/hysteresis. A3: простая learned/scoring policy; contextual bandit возможен только при подходящей постановке обратной связи. Temporal/RL вариант добавляется после этих baseline.

В основной сравнительной группе одинаковы action set, доступная telemetry, policy/guard, бюджеты, deadlines, verification и compute envelope. Safety Guard не отключается у production-capable вариантов. Его выключение — только simulation ablation; ноль нарушений с включённым guard характеризует систему enforcement, а не доказывает безопасность модели.

PPO/DQN — алгоритмы, MLP/GRU/TCN — представления, статические правила — семейство политик. Их нельзя смешивать в одном списке как независимые альтернативы. Проверяя пользу temporal encoder, фиксировать optimizer/action space и отдельно контролировать размер/стоимость модели. Начать с одного temporal кандидата, а не сразу со всех архитектур.

Reward задаёт стоимость времени, bandwidth и действий; обязательные security invariants остаются hard constraints вне reward. Не награждать abort как успешное восстановление. RL оправдан, если действия меняют будущую динамику и простой predictor/scoring policy недостаточен.

<a id="73-протокол-воспроизводимости"></a>

### 7.3 Протокол воспроизводимости

До финальных прогонов зафиксировать primary конечная точка, deadline, stability window, минимально значимый эффект и анализ. Число повторений выбрать по pilot variance и требуемой точности, а не объявлять любое фиксированное N достаточным.

Разделять train/validation/test целыми episodes, сценариями, хостами и временными блоками. Перекрывающиеся telemetry windows не должны попадать в разные splits. Scalers, imputation, self-supervised pretraining и replay buffers строятся только на training данных; validation служит настройке, test открывается после фиксации.

Сравнивать политики на согласованных seeds внешних faults, но не проигрывать всем один и тот же action-dependent trace как полноценную среду. Ошибки сети в public overlays не контролируются seed полностью: сохранять реальные traces, версии, timestamps и состояние bootstrap. Делать несколько training seeds; интервалы неопределённости считать по независимым episodes/сценариям, а не по строкам telemetry.

Для fairness фиксировать artifact graph, endpoints и ресурсы источников, load/concurrency, warm/cold caches, тайм-аут и verify policy. До завершения upstream transfer сервис может оставаться доступным на старой версии: delivery completion и service recovery — разные endpoints.

<a id="74-измерение-recovery-и-связь-с-dora"></a>

### 7.4 Измерение recovery и связь с DORA

Разделить два вида эпизода. Для `DeliveryEpisode` успех — получен и проверен нужный content graph, а при включённом в конечная точка import — подтверждена доступность его дайджест в approved registry. Workload может ещё не существовать. Если начальная доставка ни разу не отказала, это успешная delivery, но не recovery.

Для `ServiceRecoveryEpisode` успех — восстановлены заданные service/trust postconditions и выдержано непрерывное healthy окно с service-level probe. Когда применялось действие изменения rollout, проверяется соответствующая workload revision/UID. При wait или Kubernetes-native восстановлении действие собственного controller может отсутствовать: это допустимый исход.

Сохранять `t_fault, t_detect, t_action_start, t_action_end, t_verified`; timestamps отсутствовавшего действия — unknown/not-applicable. Evidence должно подтверждать выполненные actions, если они были, и конечное условие выбранного вида эпизода. Uptime может не прерываться при корректном rollout. Если outage не наблюдался, нельзя выдавать время rollout за длительность простоя.

Для одного эпизода: time-to-detect = detect−fault; восстановление после обнаружения = verified−detect; полное время восстановления = verified−fault. MTTD — среднее времени обнаружения по заранее определённой совокупности, с отдельным учётом необнаруженных инцидентов. В реальном окружении неизвестное начало отказа помечается unknown/interval, а не заменяется временем alert.

Primary endpoints: вероятность verified recovery к фиксированному горизонту, суммарный downtime, доля integrity/policy violations и стоимость действий. MTTR только среди успешных эпизодов — вторичная условная статистика. Не удалять невосстановившиеся episodes. Административный deadline даёт правое цензурирование; терминальные abort/SafeMode учитывать как отдельный исход, а не как независимое цензурирование. Для service recovery и первоначальной delivery заранее определить разные критерии успеха.

Текущие `DORAEvent` можно читать как legacy approximation, но для исследования нужны `DeploymentEvent` и `RecoveryEpisode` с уникальными IDs, типом delivery/service, соответствующим artifact/workload subject и причиной инцидента. Агрегирование разделять по приложению и environment, устранять дубликаты. Отсутствующее измерение не кодировать нулём.

DORA теперь определяет failed deployment recovery time, относящийся к неудачному deployment; transport outage и security containment не следует автоматически включать в ту же метрику. Связь с бакалаврской работой — переиспользование событий/observability и уточнение измерений, а не переименование любого cyber MTTR в DORA. См. [Метрики DORA](https://dora.dev/guides/dora-metrics/).

<a id="8-ответы-на-15-вопросов-из-раздела-70"></a>

## 8. Ответы на 15 вопросов из раздела 70

| № | Вопрос | Проектное решение |
|---|---|---|
| 1 | Какие failures восстанавливать? | В MVP временная недоступность разрешённого источника, тайм-аут, испорченный download; обычный Pod restart выполняет Kubernetes. Integrity failure не разрешает запуск. |
| 2 | Какие действия deterministic? | Retry, backoff, eligibility, budgets, переход в Safe Mode, verify и отказ по policy. |
| 3 | Где нужен AI? | Только для сравнительно лучшего выбора среди уже допустимых действий при неопределённости; необходимость подтверждается экспериментом. |
| 4 | Где human approval? | По предлагаемой production policy: расширение target/привилегий, node containment, trust-root changes и выход из security Safe Mode. В lab допускается заранее делегированное ограниченное разрешение. Это дизайн будущей системы, не запрос разрешения на текущий аудит. |
| 5 | Как остановить recovery-loop abuse? | Проверка источников/свежести сигналов, correlation, ограничения по environment, durable budget, concurrency caps. |
| 6 | Как работает budget? | Атомарная reservation до side effect, persist across restart, учёт indeterminate, заданные scope/window. |
| 7 | Как остановить flapping? | Hysteresis, minimum dwell, cooldown, bounded backoff/jitter; исключения тоже ограничены policy. |
| 8 | Нет безопасного recovery? | Scoped Safe Mode/abort с наблюдением и audit; здоровый сервис не выключается автоматически. |
| 9 | Как измерить MTTR? | Отдельный episode, определённые timestamps, verified stability window, учёт невосстановившихся исходов. |
| 10 | Статический против AI? | Общий guard/action set/resources и matched fault scenarios; сильная настроенная rule baseline. |
| 11 | HA против киберустойчивости? | Restart/replicas дают доступность; сохранение integrity/trust/policy при искажённых сигналах и ограниченное containment — дополнительное свойство, проверяемое отдельно. |
| 12 | Как не снижать security profile? | Eligibility до выбора, binding approval к policy/plan/target, повторная проверка перед исполнением и независимые сетевые/identity ограничения. |
| 13 | Версии policy/model? | Immutable content дайджест, schema version, feature schema, training dataset/simulator revision; событие хранит использованные версии. |
| 14 | Audit/replay? | Durable operation/event IDs, причины решения, observation revisions, execution/verification results; redaction и retention для sensitive метаданные. |
| 15 | Преемственность DORA? | Сохранить exporter/legacy reader, исправить lifecycle events, добавить отдельную recovery aggregation без смешения семантики. |

<a id="9-вердикт-миграции"></a>

## 9. Вердикт миграции

| Компонент | Решение | Смысл |
|---|---|---|
| основной | KEEP | Сохранить тонкую точку входа |
| анализатор | KEEP + HARDEN | Evidence, bounds, normalized снимок; эвристики остаются эвристиками |
| проектф | KEEP + HARDEN | Общие probes с явными path/symlink правилами |
| домен | REFACTOR постепенно | Legacy DTO остаются; новые persisted/API contracts версионируются отдельно |
| генератор | REFACTOR + HARDEN | Pure planner → Jenkins renderer → publisher; исправить F01–F05 |
| интеграция | REFACTOR | Развести static validation, только для чтения observations и opt-in fault injection |
| k8sruntime | KEEP сейчас | Resolver режима полезен; capability model появится с реальными API consumers |
| дора | KEEP + HARDEN | Сначала исправить источники событий, потом расширять агрегацию |
| CLI | KEEP + небольшой REFACTOR | Явная нормализация config; application service при втором frontend |
| Jenkins проявляет | HARDEN по профилям | Рабочий demo и проверяемый hardened вариант |
| предоставление | HARDEN, локальный REWRITE | Закреплённые artifacts, проверка, идемпотентность, ошибки |
| Jenkins как единственная модель | REWRITE концепции | Jenkins остаётся adapter; build plan отделяется от deploy authorization |
| Тесты | KEEP + целевой EXPAND | Проверять семантику, отказы, restart и competing operations |
| Ненужные технологии | DEFER | CRD/HA, собственный swarm, RaptorQ, HSM/TPM, несколько neural architectures — до конкретной гипотезы |

Рабочая последовательность, критерии приёмки и сокращённое задание для следующего этапа находятся в [плане развития](master-architecture-plan.md). Данный аудит не подтверждает научную новизну сравнением с полным корпусом публикаций: отдельный literature review потребуется после фиксации узкого research question.

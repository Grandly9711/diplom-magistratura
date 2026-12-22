# Code Quality Review Контекст

<details>
<summary>На других языках</summary>

**Русский** · [English](code-quality-review-context.md) · [简体中文](code-quality-review-context.zh-CN.md)

</details>

<a id="code-quality-review-context"></a>

Этот файл фиксирует обзор текущей реализации после добавления интеграционных проверок Kubernetes, активов наблюдения, отчетов DORA, тестов на устойчивость, проверок дыма и демонстрационных скриптов.

Никакие изменения исходного кода не должны вноситься в этот план без явного одобрения пользователя.

<a id="review-goals"></a>

## Обзор целей

- Найдите вероятные ошибки и хрупкое поведение.
- Идентификация дублированного кода и переросших функций.
- Маркировка кода, который выглядит слишком ad hoc или «написан просто для того, чтобы пройти момент».
- Предложите компактные, бетонные рефакторы.
- Держите рабочее поведение нетронутым, если исправление ошибки не требует изменения поведения.

<a id="highest-priority-findings"></a>

## Высшие приоритетные выводы

<a id="1-cli-parsing-is-too-broad-and-duplicated"></a>

### 1. CLI слишком широк и дублирован

Файлы:

- `internal/cli/run.go`

Текущие симптомы:

- `Run` определяет все флаги для каждой команды, даже если команда не использует их.
- Картографирование с флагов на `domain.Config` и `domain.IntegrationOptions` повторяется по строкам.
- `report-dora` и `serve-dora` имеют специальный корпус после разбора большого общего набора флагов.
- `flagTakesValue` - это список, который должен обновляться каждый раз, когда добавляется флаг строки.

Риск:

- Новые флаги легко забыть на одном из карт.
- Специфическая проверка команд неясна.
- Файл будет продолжать расти и его будет сложнее тестировать.

Изменение Proposed:

- Распределение команд на более мелкие функции:
  - `runAnalyzeCommand(args []string) int`
  - `runGenerateCommand(args []string) int`
  - `runTestPipelineCommand(args []string) int`
  - `runReportDORACommand(args []string) int`
  - `runServeDORACommand(args []string) int`
- Введите небольшие вспомогательные структуры для парсированных флагов:
  - `pipelineFlags`
  - `kubernetesFlags`
  - `observabilityFlags`
- Добавьте помощников по конверсии:
  - `toGeneratorConfig(flags pipelineFlags) domain.Config`
  - `toIntegrationOptions(flags pipelineFlags) domain.IntegrationOptions`
- Удалите или уменьшите `reorderArgs`, если командно-специфический разбор может принять текущую форму CLI.

Предлагаемый приказ:

1. Сначала извлекайте только картографических помощников.
2. Держите тесты зелеными.
3. Разделение парсеров команд после дублирования карт исчезло.

Статус:

- Готово.
- `Run` теперь отправляет в командно-специфические обработчики: `runAnalyzeCommand`, `runGenerateCommand`, `runTestPipelineCommand`, `runReportDORACommand` и `runServeDORACommand`.
- Команды трубопроводов разделяют `registerPipelineFlags`, в то время как команды DORA/exporter регистрируют только свои собственные флаги.
- `report-dora` и `serve-dora` больше не разбирают несвязанные флаги pipeline/Kubernetes.
- Для команд проектного трубопровода поддерживается валидация существующих путей и валидация только платформы Jenkins.

<a id="2-scale-downup-recovery-check-can-pass-too-loosely"></a>

### 2. Масштабная проверка восстановления down/up может пройти слишком свободно

Файлы:

- `internal/integration/kubernetes_resilience.go`

Текущие симптомы:

- `waitForKubernetesScaleDown` рассматривает `AvailableDeployments == 0` или `ReadyPods == 0` как достаточное количество.
- Он не подтверждает, что выбранное развертывание конкретно достигло нуля копий.
- Он использует агрегированные счетчики снимок, поэтому другая деградированная рабочая нагрузка в пространство имён может повлиять на результат.

Риск:

- Тест на сбой в масштабе может пройти, потому что некоторый несвязанный pod/deployment снижается.
- В пространствах имен с несколькими рабочими нагрузками результат может вводить в заблуждение.

Изменение Proposed:

- Добавьте выбранную идентификационную информацию развертывания в проверку масштаба.
- Соберите состояние, характерное для выбранного развертывания.
- Предпочитаю `kubectl rollout status deployment/<name>` после восстановления.
- Необязательно проверять конечные точки обслуживания для выбранной службы, когда доступен селектор услуг.

Предлагаемый приказ:

1. Сохраняйте нынешнее поведение под государственным флагом.
2. Добавьте помощника, который читает одно развертывание по имени.
3. Обновить тесты, чтобы включить несвязанные деградированные объекты и доказать, что выбранное развертывание приводит к результату.

<a id="3-generated-jenkins-json-reports-are-fragile-shell-strings"></a>

### 3. Сгенерированные отчеты Jenkins JSON представляют собой хрупкие оболочки

Файлы:

- `internal/generator/generator.go`

Текущие симптомы:

- `getPipelineReportCommands` и `getDORAReportCommands` создают JSON с помощью оболочки `printf`.
- Значения из переменных среды Jenkins вставляются в JSON без выхода JSON.
- `jsonValue` обрезает котировки от маршалированного значения, которое легко использовать неправильно для значений с обратными сокращениями или котировками.

Риск:

- Имя ветви, содержащее цитаты, обратные сокращения или новые линии, может привести к недействительному JSON.
- Код выглядит компактным, но хрупким.

Изменение Proposed:

- Создавайте отчеты, используя небольшой блок поддержки, безопасный для оболочки.
- Предпочитают `cat > file <<'JSON'` только для статических полей, затем используйте инструмент, когда он доступен.
- Поскольку агенты Jenkins могут не всегда иметь `jq`, практичным более безопасным вариантом является:
  - писать строки key/value с вырванными переменными оболочки;
  - или генерировать отчеты из самой `pipeline-tool` в более поздней команде.

Краткосрочное исправление:

- Добавить тесты для значений branch/build env, содержащих котировки.
- Замените `jsonValue` более четким поведением `jsonStringLiteral`, если оно по-прежнему необходимо.

Лучше долгосрочное исправление:

- Добавьте команду в стиле `pipeline-tool write-report` и назовите ее из Jenkinsfile.

Статус:

- Сделано для немедленной проблемы хрупкой оболочки.
- `pipeline-report.json` и `dora-report.json` теперь написаны из блоков Jenkins Groovy `script` с `groovy.json.JsonOutput.toJson(report)`.
- `benchmark-results.json` также записывается из блока Jenkins Groovy `script` после выполнения командной строки эталонной оболочки.
- Сгенерированный конвейер больше не строит файлы JSON с оболочкой `printf`.
- Тесты теперь проверяют `JsonOutput` / `writeFile` и защищают от старой оболочки `printf` JSON.

<a id="4-scriptscheck-pipeline-on-projectsh-is-now-too-large"></a>

### 4. `scripts/check-pipeline-on-project.sh` стал слишком большим

Файлы:

- `scripts/check-pipeline-on-project.sh`

Текущие симптомы:

- Много глобальных переменных.
- Многие булевы флаги управляют долгим императивным потоком.
- Командная сборка для агрегации `generate`, `test-pipeline` и DORA разбросана.
- Сценарий выполняет тесты дыма на местном языке, развертывание minikube, интеграцию сервисов Kubernetes, интеграцию инструментов конвейера и экспорт DORA в одном файле.

Риск:

- Трудно рассуждать о взаимодействии между флагами.
- Легко вводить случайные побочные эффекты, особенно при деструктивных проверках.
- Трудно тестировать за пределами `bash -n`.

Изменение Proposed:

- Держите сценарий в качестве точки входа, но извлекайте команды строителей:
  - `build_generate_command`
  - `build_test_pipeline_command`
  - `build_dora_command`
- Добавьте помощник `print_command` для последовательного эхо-команды.
- Глобалы группируются в четко названные секции.
- Добавить ограждение:
  - - не удается раньше, если `--scale-failure-test` используется без `--selector`;
  - Предупреждение о том, что `--failure-tests` используется без `--run-kubernetes`.
  - Избегайте запуска агрегации DORA в каталогах, которые не содержат `dora-report.json`.

Не делитесь на несколько скриптов, пока файл не будет расти.

<a id="medium-priority-findings"></a>

## Среднеприоритетные выводы

<a id="41-kubernetes-runtime-was-minikube-only"></a>

### 4.1 Kubernetes был только для миникуба

Файлы:

- `internal/cli/run.go`
- `internal/generator/generator.go`
- `internal/integration/integration.go`
- `scripts/check-pipeline-on-project.sh`

Текущие симптомы:

- Generated Jenkinsfiles предполагал `minikube` для загрузки Kubernetes и локальной загрузки изображения.
- Проверка интеграции Kubernetes в режиме реального времени требовала проверки `minikube`, даже если целевой кластер может быть `k3s` или любым существующим контекстом kubectl.

Статус:

- Сделано для `k3s` и общих внешних кластеров.
- CLI и скрипты теперь принимают `--kubernetes-runtime minikube|k3s|external`.
- `minikube` сохраняет существующее поведение start/update-context. (заменено 29.09.2026: M0.2 использует --keep-context и явный --context; update-context удалён)
- `k3s` и `external` используют текущий контекст `kubectl` и не пытаются запускать кластерные сервисы.
- Генерируемые Jenkinsfiles для `k3s` избегают `minikube docker-env` и используют поведение `docker build` плюс opt-in/controlled `docker push` через `KUBERNETES_IMAGE_PUSH`.

Подробности осуществления:

- `domain.KubernetesOptions` теперь имеет `Runtime`, а `domain.KubernetesReport` включает `runtime` в отчеты JSON.
- `domain.Config.Deployment` теперь имеет `KubernetesRuntime`, поэтому генератор может решить, как загрузить и создать изображения.
- Константы времени выполнения живут в `internal/domain/kubernetes.go`:
  - `minikube`
  - `k3s`
  - `external`
- `internal/cli/run.go` подтверждает `--kubernetes-runtime` для `generate` и `test-pipeline`.
- `internal/integration/integration.go` сначала разрешает время выполнения от опций, затем `KUBERNETES_RUNTIME`, затем по умолчанию до `minikube`.
- Для `minikube` все еще требуются интеграционные проверки `minikube` и `kubectl`, а затем запускаются `minikube status/start/update-context`. (заменено 29.09.2026: M0.2 использует --keep-context и явный --context; update-context удалён)
- Для `k3s` и `external` для проверки интеграции требуется только `kubectl`, а затем проверить `kubectl config current-context` и `kubectl cluster-info`.
- `internal/generator/generator.go` сохраняет `Ensure Minikube Cluster` для миникуба и генерирует `Ensure Kubernetes Cluster` для `k3s` / `external`.
- Для `k3s`/`external` используются сгенерированные команды развертывания Docker:
  - `docker build -t <image>:latest .`
  - `docker push <image>:latest`, когда `KUBERNETES_IMAGE_PUSH` не установлен на `false`
  - `kubectl create deployment ... --dry-run=client -o yaml | kubectl apply -f -`
- `scripts/check-pipeline-on-project.sh` проверяет и пересылает `--kubernetes-runtime` как в `generate`, так и в `test-pipeline`.
- Тесты охватывают анализ CLI, отказ от неподдерживаемой среды выполнения, сериализацию во время выполнения отчета, требования к инструментам k3s и генерацию K3s Jenkinsfile.

Известные ограничения:

- Программа не устанавливает и не запускает `k3s`; это намеренно для устройств IoT/edge, поскольку запуск системных служб потребует привилегий хоста.
- Путь `k3s` предполагает, что текущий контекст `kubectl` может достичь кластера, как правило, через `KUBECONFIG=/etc/rancher/k3s/k3s.yaml` или скопированный kubeconfig.
- Доставка изображений для `k3s` в настоящее время предполагает наличие реестра, доступного кластеру. Будущее улучшение может добавить явные стратегии, такие как `registry`, `ctr-import` или `skip-build`.

<a id="5-integration-live-check-has-hard-coded-minikube-resources"></a>

### 5. Интеграция live check имеет жестко закодированные ресурсы minikube

Файлы:

- `internal/integration/integration.go`

Текущие симптомы:

- `minikube start` использует жестко закодированный драйвер, CPU, память и размер диска.
- Эти значения отличаются от переопределений среды на уровне сценариев.

Риск:

- Поведение CLI и дрейф сценариев поведения.
- Пользователи с ограниченными машинами могут потерпеть неудачу в живых проверках, даже если их конфигурация сценария будет работать.

Изменение Proposed:

- Добавить дополнительные поля Kubernetes/minikube:
  - водитель
  - брюшной пол
  - память
  - размер диска
  - профиль
- Или прочитайте те же переменные среды, которые уже используются скриптами:
  - `MINIKUBE_DRIVER`
  - `MINIKUBE_CPUS`
  - `MINIKUBE_MEMORY`
  - `MINIKUBE_DISK_SIZE`
  - `MINIKUBE_PROFILE`

Статус:

- Используются переменные среды.
- `internal/integration/integration.go` теперь читается как `MINIKUBE_PROFILE`, `MINIKUBE_DRIVER`, `MINIKUBE_CPUS`, `MINIKUBE_MEMORY` и `MINIKUBE_DISK_SIZE`.
- Дефолты остаются `minikube`, `docker`, `2`, `4096` и `10g`.
- В настоящее время для проверки в режиме реального времени используется выбранный профиль для `minikube status`, `minikube start` и `minikube update-context`. (заменено 29.09.2026: M0.2 использует --keep-context и явный --context; update-context удалён)
- Последующий дрейф также фиксируется: генерируемые Jenkinsfiles и корневые `minikube.sh` теперь используют `MINIKUBE_PROFILE` вместо того, чтобы принимать профиль `minikube`.

<a id="6-tool-availability-detection-is-substring-based"></a>

### 6. Обнаружение доступности инструмента основано на подстрочных

Файлы:

- `internal/integration/integration.go`

Текущие симптомы:

- Необходимые инструменты выводятся путем проверки, содержит ли Jenkinsfile строки, такие как `tool + " "` или `command -v tool`.

Риск:

- Возможны ложное срабатывание и ложные отрицательные значения.
- Добавление сгенерированных команд неявно изменяет поведение проверки инструментов.

Изменение Proposed:

- Возврат генератора или экспонирование необходимого инструмента метаданные.
- Краткосрочные: централизуйте шаблоны обнаружения инструментов в одном помощнике с тестами.

Статус:

- Готово.
- `internal/integration/integration.go` теперь централизует обнаружение в `requiredToolsFromContent` и `commandReferenced`.
- Обнаружение инструментов теперь использует командно-граничное сопоставление вместо прямых проверок подстрок.
- Тесты охватывают реальные ссылки команд и только подстрочную ложное срабатывание, такую как `helmfile` и `dockerized`.
- `domain.PipelineResult` теперь включает в себя `required_tools`.
- `internal/generator/generator.go` заполняет `required_tools` для генерируемых трубопроводов Jenkins.
- `internal/integration/integration.go` теперь предпочитает генератор метаданные и сохраняет обнаружение контента только в качестве запасного варианта.

<a id="7-observability-assets-are-raw-jsonyaml-strings"></a>

### 7. Активы наблюдения — это сырые строки JSON/YAML.

Файлы:

- `internal/generator/observability.go`

Текущие симптомы:

- Графанные панели приборов и правила Прометея — рукописные строки.
- Тесты проверяют только действительный JSON для приборных панелей и фрагментов строк для некоторых панелей.

Риск:

- Легко взломать JSON/YAML путем редактирования.
- Трудно повторно использовать общую конструкцию панели приборной панели.

Изменение Proposed:

- Для приборных панелей Grafana используйте структуры Go и `json.MarshalIndent`.
- Для Prometheus YAML либо сохраняйте статические строки, либо используйте небольшие шаблоны.
- Сохраняйте генерируемый выход стабильным с помощью целенаправленных тестов.

Статус:

- Сделано для приборных панелей Grafana.
- `kubernetes-overview.json` и `pipeline-observability.json` теперь генерируются из структур Go с `json.MarshalIndent`.
- Ноты Prometheus YAML и Markdown пока остаются статическими, потому что они короткие и в основном являются фрагментами prose/config.

<a id="8-dora-aggregation-has-simple-but-debatable-semantics"></a>

### 8. Агрегация DORA имеет простую, но спорную семантику.

Файлы:

- `internal/dora/dora.go`

Текущие симптомы:

- При увеличении `failed_deployments` статус `failed` или откат является истинным.
- Ведущее время использует старт сборки вместо фиксации метки времени.
- Частота Deployment возвращает `successful` при наличии менее двух меток времени.

Риск:

- Метрики приемлемы для стартовой демонстрации, но должны быть задокументированы как приближения.
- Пользователи могут интерпретировать их как строгие определения DORA.

Изменение Proposed:

- Добавить явные примечания `Approximation` или output/docs.
- Рассмотрите возможность добавления исходных полей:
  - `lead_time_source: build_started_at`
  - `frequency_window_days`
- Позже, поддержка фиксирует временные метки, когда они доступны.

Статус:

- Сделано для явной начальной семантики.
- `DORAMetricsReport` теперь включает в себя `approximation`, `lead_time_source`, `frequency_window_days` и `notes`.
- Выход Prometheus теперь включает `pipeline_tool_dora_info` с ярлыками, которые описывают приближение семантики.
- CLI краткое изложение approximation/source/window метаданные.
- Сгенерированные примечания DORA теперь утверждают, что текущая агрегация является приближением.

<a id="low-priority--cleanup-findings"></a>

## Низкий приоритет / Чистка

<a id="9-repeated-stage-append-pattern-in-jenkins-generator"></a>

### 9. Повторяющийся шаблон «приложения этапа» в генераторе Jenkins

Файлы:

- `internal/generator/generator.go`

Текущие симптомы:

- Каждый этап Jenkins вручную добавляется по строкам.

Изменение Proposed:

- Добавить помощника:
  - `appendStage(lines []string, name string, commands []string) []string`
  - Факультативный `appendStageWithWhen`

Польза:

- Меньше визуального шума.
- Легче добавлять новые этапы без копирования-вставки.

<a id="10-domain-types-are-becoming-a-catch-all"></a>

### 10. Типы доменов становятся универсальными

Файлы:

- `internal/domain/project.go`
- `internal/domain/config.go`
- `internal/domain/integration.go`
- `internal/domain/kubernetes.go`
- `internal/domain/dora.go`

Текущие симптомы:

- Проектный анализ DTO, конфигурация генератора, конфигурация интеграции, структуры отчетов Kubernetes, структуры устойчивости и структуры DORA — все они живут в одном файле.

Изменение Proposed:

- Разделите файлы внутри одного пакета:
  - `project.go`
  - `config.go`
  - `integration.go`
  - `kubernetes.go`
  - `dora.go`

Никакого изменения поведения.

Статус:

- Готово.
- Бывший универсальный `internal/domain/types.go` был разделен на сфокусированные файлы внутри одного и того же пакета `domain`.
- Названия типов, теги JSON и API на уровне пакетов были намеренно оставлены без изменений.

<a id="11-script-and-cli-use-different-names-for-similar-concepts"></a>

### 11. Сценарий и CLI используют разные названия для похожих концепций

Примеры:

- Сценарий: `--run-kubernetes`
- CLI: `--run-kubernetes-checks`
- Сценарий: `--dora-prometheus`
- CLI: `--prometheus-output`

Изменение Proposed:

- Поддерживайте обратную совместимость, но выравнивайте документацию и рассматривайте псевдонимы.

Статус:

- выполнены с обратно совместимыми псевдонимами.
- CLI теперь принимает `--run-kubernetes` в качестве псевдонима для `--run-kubernetes-checks`.
- CLI теперь принимает `--dora-prometheus` в качестве псевдонима для `--prometheus-output`.
- `scripts/check-pipeline-on-project.sh` теперь принимает `--run-kubernetes-checks` в качестве псевдонима для `--run-kubernetes`.
- `scripts/check-pipeline-on-project.sh` теперь принимает `--prometheus-output` в качестве псевдонима для `--dora-prometheus`.

<a id="suggested-refactor-plan"></a>

## Рефактор Plan

<a id="step-1-safety-fixes-only"></a>

### Шаг 1: только безопасность

Перед широкой уборкой исправьте поведение, которое может ввести в заблуждение или удивить:

1. Усилить проверку down/up для выбранного развертывания.
2. Добавьте ограждения в `check-pipeline-on-project.sh` для разрушительных флагов.
3. Добавить тесты для Jenkins JSON отчет побег.

<a id="step-2-reduce-duplication"></a>

### Шаг 2: Уменьшить дублирование

1. Извлеките помощников для отображения флага CLI.
2. Извлеките помощников по строительству сцены Jenkins.
3. Создатели команд Extract script.

Статус:

- CLI Flag-to-config картографирование помощников.
- `internal/cli/run.go` теперь собирает разрезанные флаги в `cliOptions`.
- Генератор и варианты интеграции построены через `buildGeneratorConfig`, `buildIntegrationOptions` и `buildObservabilityOptions`.
- Командное поведение и названия флагов были намеренно оставлены без изменений.
- Помощники по строительству Jenkins готовы.
- `internal/generator/generator.go` теперь использует `appendJenkinsStage` вместо повторных приложений блока этапов вручную.
- Генерированное поведение Дженкинсфила намеренно оставили без изменений.
- Строители команд скриптов готовы.
- `scripts/check-pipeline-on-project.sh` теперь строит команды агрегации `generate`, `test-pipeline` и DORA через `build_generate_command`, `build_test_pipeline_command` и `build_dora_command`.
- Командная печать теперь проходит через одного помощника `print_command`.
- Поведение сценария и названия флагов были намеренно оставлены без изменений.

<a id="step-3-improve-generated-assets"></a>

### Шаг 3: Улучшение генерируемых активов

1. Переместите генерацию приборной панели Grafana от сырых струн к структурам.
2. Добавить более четкое приближение DORA к fields/docs.
3. Дополнительный: добавьте сгенерированный конфигуратор Prometheus для `serve-dora`.

Статус:

- Готово.
- В настоящее время генерация приборной панели Grafana использует структуры и `json.MarshalIndent`.
- Приближение DORA fields/docs включено в JSON, CLI, Prometheus метаданные и сгенерированные примечания.
- `observability/prometheus/dora-exporter-scrape.yml` генерируется при включении видимости Прометея и DORA, включая пример цели для скребок `pipeline-tool serve-dora`.

<a id="proposed-first-change-batch"></a>

## Proposed Первая смена

В случае одобрения первое изменение кода должно быть небольшим и малоопасным:

1. Добавить ограждение в `scripts/check-pipeline-on-project.sh`:
   - если `--scale-failure-test` используется без `--selector`;
   - если `--failure-tests` используется без `--run-kubernetes`;
   - Предупреждение о том, что входные данные агрегации `--dora` не содержат `dora-report.json`.
2. Добавить тесты или валидацию оболочки там, где это практично:
   - `bash -n scripts/check-pipeline-on-project.sh`;
   - Сохранить `go test ./...`.

Причина:

- Это снижает риск деструктивных операций.
- Это не меняет поведение Go.
- Проще проверить перед более крупными рефакторами.

Статус:

- Готово.
- `--failure-tests` теперь требует явного `--run-kubernetes`.
- `--scale-failure-test` теперь требует явного `--failure-tests`.
- `--scale-failure-test` теперь требует `--selector <selector>`.
- Агрегация DORA предупреждает, когда в каталоге ввода нет `dora-report.json`.
- Реализация Go и логика Kubernetes были намеренно оставлены неизменными в этой партии.
- Шкала проверки down/up теперь считывает выбранное состояние `deployment/<name>` вместо того, чтобы полагаться на агрегированные счетчики пространство имён снимок.

Валидация:

- Run `bash -n scripts/check-pipeline-on-project.sh`.
- Run `go test ./...`.
- Проверяйте пути ошибок для опасных комбинаций флагов перед началом любого действия сборки или кластера.

<a id="approval-rule"></a>

## Правило утверждения

Никакие изменения кода не должны вноситься из этого контекста, пока пользователь не одобрит конкретную партию.

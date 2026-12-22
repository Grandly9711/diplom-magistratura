# Kubernetes Security Scanners Context (кубе-бенч + кубескейп)

<details>
<summary>На других языках</summary>

**Русский** · [English](security-scanners-context.md) · [简体中文](security-scanners-context.zh-CN.md)

</details>

<a id="kubernetes-security-scanners-context-kube-bench--kubescape"></a>

Этот файл фиксирует план добавления сканирования безопасности **Opt-in, расширяемая политика** Kubernetes в генерируемые трубопроводы Jenkins: `kube-bench` (аудит конфигурации CIS Benchmark) и `kubescape` (сканирование framework/posture), наряду с существующей интеграцией `kube-hunter`.

Никакие изменения исходного кода не должны вноситься из этого плана без явного одобрения пользователя на определенном этапе. Этот файл является только планом.

<a id="goal"></a>

## Цель

- Позволяйте пользователям необязательно запускать `kube-bench` and/or `kubescape` из сгенерированного трубопровода, в дополнение к текущему этапу `kube-hunter`.
- Сделайте **Политика, устанавливаемая расширяемыми** для потребностей пользователя: выберите целевые показатели CIS, kubescape Frameworks (nsa/mitre/cis/custom) и поставьте пользовательскую политику files/directories..
- Сохраняйте все новое поведение по умолчанию.

<a id="current-status-checkpoint"></a>

## Текущее состояние (контрольная точка)

- Стадия 1 (кубе-бенч): **Сделано и проверено.**
- Стадия 2 (кубескейп): **Сделано и проверено.**
- Стадия 3 (сообщение о времени выполнения + harness/docs; усовершенствованный объем): **Сделано и проверено.**

Стандартная проверка выполняется после каждого этапа (тот же рабочий процесс, что и рефактор projectfs): `go build ./...`, `go vet ./...`, `go test -count=1 ./...`, `gofmt -l .`, плюс эмпирическая матрица сценария против встроенной двоичной (по умолчанию / включен / kube-bench +kubescape комбинированный / `--no-security` шлюз / обратный компатент без флагов) и регрессионная развертка поколения Kubernetes ( helm/kustomize/kubernetes/docker все еще производит ожидаемые команды). См. блоки состояния на стадии ниже для деталей.

<a id="hard-constraints-from-agentsmd--do-not-violate"></a>

## Жесткие ограничения (от AGENTS.md — не нарушать)

- `internal/domain/AGENTS.md`: домен остается **свободный от поведения и зависимостей**. Добавьте только вариант structs/fields, никакой логики.
- `internal/generator/AGENTS.md`: «Продолжайте генерировать детерминированный выход; тесты часто утверждают фрагменты строк». Новый stages/commands должен быть детерминированным и упорядоченным. «Побег команд оболочки перед встраиванием их в строки Jenkins Groovy».
- `internal/AGENTS.md`: сохраняйте имена помощников конкретными; концентрируйте побочные эффекты файловой системы; `cli` проверяет пользовательский ввод.
- Обратная совместимость: без новых флагов генерируемый Jenkinsfile должен быть байтоидентичен сегодняшним (существующее поведение `kube-hunter` не изменилось).

<a id="current-state-verified"></a>

## Текущее состояние (проверено)

- `kube-hunter` уже генерируется: `shouldRunKubeHunter(config, strategy)` (безопасность + стратегия в skaffold/helm/kustomize/kubernetes/docker / docker-compose) и `getKubeHunterCommands()` (запускает `aquasec/kube-hunter --pod` через `kubectl run`, захватывает журналы, очищает). Прилагается **Внутри стадии развертывания** в `getDeployCommands`.
- `getArchiveArtifacts(config)` перечисляет `pipeline-report.json`, `integration-report.json`, `benchmark-results.json`, необязательный `dora-report.json`, затем `observability/**/*`.
- В настоящее время `domain.Config.Security` является `struct { Enabled bool }` (входным).
- CLI: `--no-security` → `cliOptions.noSecurity` → `config.Security.Enabled = !options.noSecurity` (run.go).
- Примечание: `kube-hunter` вверх по течению архивируется Aqua (~ 2024). Сохраняем его для обратной совместимости; `kubescape` (CNCF) является более перспективным сканером осанки и рекомендуется по умолчанию.

<a id="design-decisions"></a>

## Дизайнерские решения

1. **Куда они бегут.** — выделенный этап `Security Scan` (отдельно от Deploy), добавленный при `KubeBench.Enabled || Kubescape.Enabled`. Размещаются **После развертывания** (так кластер доступен для kube-bench) и **Перед публикацией отчета по трубопроводам**. `kube-hunter` остается там, где он есть (внутри Deploy), чтобы избежать изменения существующего объема производства.
2. **Включай.** Все сканеры отключены. Они также требуют `Security.Enabled` (т.е. не `--no-security`), соответствующий воротам охотника за кубе.
3. **Kubescape может работать без кластера** (сканирует manifests/charts), поэтому работает даже без `--deploy`. **kube-bench аудит конфигураций node/cluster**, так что он имеет смысл только с достижимым кластером; doc/help заявит об этом, и этап запустит его в соответствии с текущим контекстом kubectl.
4. **Отчеты, а не тяжелые неудачи, по умолчанию.** Каждый сканер записывает артефакт JSON; сборка выходит из строя только при настройке порога (kubescape `--compliance-threshold` или ненулевая политика kube-bench позже). Это отражает существующий стиль предупреждения о провале проекта.
5. **Проверка времени выполнения.** Для `k3s`, по умолчанию тест kube-bench для k3s-соответствующей цели или результатов оценки (стандарт CIS шумный на k3s); kubescape работает обычно в любое время выполнения.

<a id="policy-extensibility-the-core-requirement"></a>

## Расширяемость политики (основное требование)

- **кубе-бенч**: `--benchmark <name>` выбирает цель CIS; --config-dir
  <dir>` / custom control YAMLs let users add or override checks. Exposed via `--kube-bench-benchmark` and `--kube-bench-config`.
- **кубескейп**: несколько фреймворков (`scan framework nsa,mitre,cis,...`), пользовательский frameworks/controls через `--use-from <file>`, порог отказа через `--compliance-threshold <n>`. Экспонируется через `--kubescape-framework`, `--kubescape-policy`, `--kubescape-threshold`.
- **Общий пакет политики**: общий `--security-policy-dir <path>`, который трубопровод делает доступным для обоих сканеров (mounted/copied), поэтому команды могут отправить один каталог политик для конкретных организаций. (Стадия 3.)

<a id="planned-changes-what-and-where"></a>

## Планируемые изменения (что и где)

<a id="domain--internaldomainconfiggo"></a>

### Домен — `internal/domain/config.go`

Расширьте встроенную структуру `Config.Security` (без логики, только DTO):

```go
Security struct {
    Enabled   bool
    KubeBench KubeBenchOptions
    Kubescape KubescapeOptions
}

type KubeBenchOptions struct {
    Enabled   bool
    Benchmark string   // "", "cis-1.x", "k3s-..."
    ConfigDir string   // custom control directory
}

type KubescapeOptions struct {
    Enabled    bool
    Frameworks []string // nsa, mitre, cis, or custom names
    PolicyPath string   // custom framework/controls file (--use-from)
    Threshold  int      // 0 = report only; >0 = fail threshold
}
```

<a id="cli--internalclirungo"></a>

### CLI — `internal/cli/run.go`

- `cliOptions` + `pipelineFlagValues`: добавьте `kubeBench bool`, `kubeBenchBenchmark string`, `kubeBenchConfig string`, `kubescape bool`, `kubescapeFramework string` (разделенный на запятую), `kubescapePolicy string`, `kubescapeThreshold int`.
- `registerPipelineFlags`: регистр `--kube-bench`, `--kube-bench-benchmark`, `--kube-bench-config`, `--kubescape`, `--kubescape-framework`, `--kubescape-policy`, `--kubescape-threshold` (все по умолчанию off/empty/0).
- `(flags) options()`: скопируйте их в `cliOptions`.
- `buildGeneratorConfig`: множество `config.Security.KubeBench.*` и `config.Security.Kubescape.*`; разделите `kubescapeFramework` на запятые на `[]string` (трим, капли).
- `flagTakesValue`: добавьте флаги для оценки (`--kube-bench-benchmark`, `--kube-bench-config`, `--kubescape-framework`, `--kubescape-policy`, `--kubescape-threshold`), чтобы `reorderArgs` сохранял свои значения.
- `printHelp`: документируйте новые флаги в разделе безопасности.
- Валидация: сохраняйте свет; разрешите пользовательские имена benchmark/framework (расширяемость), но отклоните отрицательный `--kubescape-threshold`.

<a id="generator--new-internalgeneratorsecuritygo"></a>

### Генератор — новый `internal/generator/security.go`

- Переместите существующие `shouldRunKubeHunter` / `getKubeHunterCommands` для сплочения (чистое перемещение, отсутствие изменений в поведении) или оставьте их и добавьте вместе.
- Добавьте `shouldRunKubeBench(config)`, `getKubeBenchCommands(config)`, `shouldRunKubescape(config)`, `getKubescapeCommands(info, config)` и `securityScanSteps(info, config)` для создания сценического корпуса.
- `buildJenkinsfile`: после этапа развертывания и до публикации отчета о трубопроводе добавьте этап `Security Scan`, когда `shouldRunKubeBench || shouldRunKubescape`.
- `getArchiveArtifacts`: добавьте `kube-bench-report.json` при включении kube-bench, `kubescape-report.json` при включении kubescape.
- `requiredToolsForPipeline`: добавьте `kubescape` при включении kubescape (запускается как локальный двоичный); kube-bench работает через `kubectl run`, поэтому ему нужен только `kubectl`, который уже требуется стратегиям K8s — добавьте `kubectl`, если включена kube-bench без стратегии развертывания K8s.

<a id="generated-pipeline-shape-illustrative"></a>

### Сгенерированная форма трубопровода (иллюстративная)

kubescape (проявленное сканирование, кластер не требуется):

```
kubescape scan framework nsa,cis ./k8s --format json --output kubescape-report.json --compliance-threshold 0
```

kube-bench (контейнер через kubectl, кластер потребностей):

```
kubectl delete pod kube-bench --ignore-not-found=true
kubectl run kube-bench --restart=Never --image=aquasec/kube-bench:latest -- --benchmark <b> --json | tee kube-bench-report.json
kubectl logs pod/kube-bench
kubectl delete pod kube-bench --ignore-not-found=true
```

Известные ограничения для документирования: голый kube-bench pod не может читать файлы узла хоста; полные проверки узлов CIS требуют вакансии с креплениями hostPath. Этап 3 может генерировать надлежащий манифест работы (опционально из ConfigMap для пользовательских политик). v1 сохраняет легковесные призывы в стиле кубе-охотника и документирует это.

<a id="staged-plan"></a>

## Стадион Plan

<a id="stage-1-kube-bench-opt-in-benchmark-selectable"></a>

### Стадия 1: kube-bench (opt-in, benchmark-selectable)

- домен `KubeBenchOptions`; CLI `--kube-bench`, `--kube-bench-benchmark`, `--kube-bench-config`; генератор `Security Scan` с командами kube-bench; артефакт + необходимые инструменты; справочный текст.
- Испытания: распространение флага; стадия присутствует только при включении; benchmark/config вводится в команды; выход по умолчанию не изменяется при отключении.

Состояние: выполнено.

- Домен: `domain.KubeBenchOptions` + `Config.Security.KubeBench` и `IntegrationOptions.Security.KubeBench` (DTO-only, JSON-tagged).
- CLI: `--kube-bench`, `--kube-bench-benchmark`, `--kube-bench-config` зарегистрированы, отображены через `cliOptions` / `buildGeneratorConfig` / `buildIntegrationOptions`, добавлены в `flagTakesValue` (reorderArgs) и `printHelp`.
- Генератор: новый `internal/generator/security.go` с `shouldRunSecurityScan`, `getSecurityScanSteps`, `shouldRunKubeBench`, `getKubeBenchCommands`. Стадия `Security Scan` испускается после развертывания, когда включена кубе-бенч; `kube-bench-report.json` архивируется; `kubectl` добавляется к необходимым инструментам (даже без развертывания). Отстает от `Security.Enabled` (так что `--no-security` отключается).
- Интеграция: `TestPipeline` потоки `config.Security.KubeBench`.
- Тесты: `generator/security_test.go` (кейсы 4) + распространение `run_test.go` CLI.
- Валидация зеленая: `go build`/`vet`/`test ./...`/`gofmt -l`. Эмпирический (построенный двоичный): выход по умолчанию не имеет Security Scan/kube-bench (обратно-совместимый); включенный выход излучает стадию с резьбой `--benchmark` / `--config-dir` и артефактом отчета; `--no-security` подавляет его.
- Известное ограничение (документировано): голый kube-bench pod не может читать файлы узла хоста; для полной проверки узлов CIS требуется задание с креплениями hostPath — отложенное до стадии 3.

<a id="stage-2-kubescape-frameworks-threshold-custom-policy"></a>

### Стадия 2: kubescape (фреймворки, порог, пользовательская политика)

- домен `KubescapeOptions`; CLI `--kubescape`, `--kubescape-framework`, `--kubescape-policy`, `--kubescape-threshold`; команды генератора kubescape на той же стадии; артефакт + `kubescape` требуется инструмент.
- Тесты: анализ рамочного списка; threshold/policy резьба; явное целевое разрешение (k8s / vs диаграмма против `.`); выход по умолчанию не изменился при отключении.

Состояние: выполнено.

- Домен: `domain.KubescapeOptions` + `Config.Security.Kubescape` и `IntegrationOptions.Security.Kubescape` (фреймворки `[]string`, путь политики, порог int).
- CLI: `--kubescape`, `--kubescape-framework` (список запятых через новый `parseCommaList`), `--kubescape-policy`, `--kubescape-threshold` (int); отображается как через `buildGeneratorConfig`, так и через `buildIntegrationOptions`; добавляется к `flagTakesValue` и `printHelp`.
- Генератор (`security.go`): `shouldRunKubescape`, `getKubescapeCommands`, `kubescapeScanTarget` (k8s/ → kubernetes/ → `.`, повторное использование `projectfs.PathExists`). Оба сканера имеют одну стадию `Security Scan`. `getSecurityScanSteps` теперь занимает `info`. `kubescape-report.json` архивируется; `kubescape` добавляется к необходимым инструментам. Неисправности в системе `nsa`, если они не указаны.
- Интеграция: `TestPipeline` потоки `config.Security.Kubescape`.
- Тесты: чехлы генератора 4 + распространение CLI (список запятых + порог через reorderArgs).
- Валидация зеленая: `go build`/`vet`/`test ./...`/`gofmt -l`. Эмпирическая (двоичная): цель по умолчанию nsa + `.`; frameworks/policy/threshold все резьбовые; k8s/цель обнаружена; kube-bench + kubescape сосуществуют в одной стадии; back-compat (нет стадии без флагов) и `--no-security` ворота подтверждены.

<a id="stage-3-policy-extensibility--runtime-awareness--docs"></a>

### Стадия 3: расширяемость политики + осведомленность о времени выполнения + документы

- Общий `--security-policy-dir`; поколение kube-bench ConfigMap /Job для пользовательских элементов управления; стандартная по умолчанию / консультативная маркировка k3s.
- Обновление `README.md`, `K3S_IOT_SETUP.md`, `Jenkinsfile.*.example` и `scripts/check-pipeline-on-project.sh` (передовые новые флаги).
- Тесты + матрица сценариев.

Статус: выполнено (сфера, очищенная для честности / низкого риска).

Осуществлено:

- k3s-aware kube-bench: `getKubeBenchCommands` излучает консультативный `echo`, когда время выполнения `k3s` и не установлен явный `--kube-bench-benchmark` (стандартный CIS шумен на k3s). Покрывается `TestGenerateJenkinsKubeBenchK3sAddsAdvisory`.
- `scripts/check-pipeline-on-project.sh` принимает и пересылает все семь флагов сканера в `generate` и `test-pipeline` через новый помощник `append_security_scanner_flags` nameref.
- Документы: `README.md` переписан (был пустым заполнителем) с разделом безопасности; `K3S_IOT_SETUP.md` получил раздел «Сканирование безопасности».

Преднамеренно отложенные/отложенные (с обоснованием):

- `--security-policy-dir` (единый общий флаг): **упал.** Два сканера используют разные форматы политики - kube-bench берет каталог (`--config-dir`), kubescape берет файл (`--use-from`) - поэтому один общий флаг не имеет чистого отображения поперечного инструмента. Флаги для инструментов (`--kube-bench-config`, `--kubescape-policy`, `--kubescape-framework`) уже обеспечивают расширяемость, поэтому общий флаг добавит путаницу без значения.
- kube-bench Job + ConfigMap генерация для пользовательских элементов управления / файлов узлов хоста: **Отложена как документированная будущая работа.** Эмитирование привилегированного манифеста работы с объемами hostPath/ConfigMap, поскольку YAML-heredoc внутри Groovy является хрупким и сталкивается с правилами генератора генератора «сохраняйте генерируемый выход детерминированной / аварийной оболочки». Ограничение голого поддона задокументировано в README и K3S_IOT_SETUP.
- `Jenkinsfile.*.example`: оставлен без изменений; использование охватывается разделом безопасности README и K3S_IOT_SETUP.

Проверка: `go build` / `vet` / `test -count=1 ./...` / `gofmt -l` чистый; `bash -n` по сценарию; эмпирический k3s-консультативный present/absent и сквозная упряжка работают с `--kube-bench` / `--kubescape`, создавая этап Security Scan.

<a id="validation-every-stage"></a>

## Проверка (каждый этап)

- `go build ./...`, `go vet ./...`, `go test ./...`, `gofmt -l .` все чисто.
- Тесты фрагментов генератора: утверждают, что этап `Security Scan` и команды появляются только при включении, и что без флагов Jenkinsfile не изменяется.
- Сценарная матрица через встроенный двоичный (например, проверка Projectfs): рулевой / kustomize/k8s × время выполнения × сканеры on/off.

<a id="backward-compatibility-guarantee"></a>

## Гарантия обратной совместимости

Поскольку ни один из новых флагов не установлен, выход `GeneratePipeline` и необходимые инструменты должны быть идентичны текущему поведению. Регрессионный тест утверждает, что генерируемый Jenkinsfile без флагов сканера безопасности не содержит ссылок `kube-bench` / `kubescape` и стадии `Security Scan`.

<a id="approval-rule"></a>

## Правило утверждения

Никакие изменения кода не должны вноситься из этого контекста до тех пор, пока пользователь не одобрит конкретный этап. Начните с этапа 1.

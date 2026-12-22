# Проект FS Helpers Refactor Context

<details>
<summary>На других языках</summary>

**Русский** · [English](projectfs-refactor-context.md) · [简体中文](projectfs-refactor-context.zh-CN.md)

</details>

<a id="shared-project-fs-helpers-refactor-context"></a>

Этот файл фиксирует план удаления дублированных помощников проверки проекта только для чтения, которые в настоящее время живут как в `internal/analyzer`, так и в `internal/generator`.

Это соответствует «Точка 1» последнего анализа кода: извлеките общие помощники filesystem/automation-detection в одну внутреннюю упаковку листьев.

Никакие изменения исходного кода не должны вноситься из этого плана без явного одобрения пользователя для конкретной партии. Этот файл является только планом.

<a id="goal"></a>

## Цель

- У вас есть один дом для помощников только для чтения, которые исследуют каталог проектов.
- Сохраняйте поведение `analyzer` и `generator` байт за байтом одинаковым.
- Избегать будущего дрейфа между двумя копиями.

<a id="hard-constraints-from-agentsmd--do-not-violate"></a>

## Жесткие ограничения (от AGENTS.md — не нарушать)

- `internal/domain/AGENTS.md`: домен должен оставаться **свободный от поведения и зависимостей**. Общие помощники MUST NOT переходят в `internal/domain`.
- `internal/AGENTS.md`: «Избегать циклов зависимости».Новый пакет должен быть пакетом **лист**: он может импортировать только стандартную библиотеку, никогда `analyzer`, `generator`, `cli` или `integration`. Следуйте существующему прецеденту `internal/k8sruntime` (небольшая общая упаковка листьев, константы остаются в `domain`).
- `internal/AGENTS.md`: «Сохраняйте конкретные имена помощников, потому что анализатор и генератор содержат аналогичные помощники по автоматизации». Держите экспортные названия конкретными (например, `HasMakeTarget`, `DetectAutomationTool`, не превращайте их в неопределенные общие имена.
- `internal/generator/AGENTS.md`: «Продолжайте генерировать детерминированный выход; тесты часто утверждают фрагменты струн». → Созданный Jenkinsfile не должен меняться.
- `internal/analyzer/AGENTS.md`: «Относитесь к отсутствующим или искаженным файлам как к «не обнаруженным»; анализатор не должен сильно потерпеть неудачу». → Сохраняйте поведение «проглатывания ошибок» (помощники возвращают false/empty на ошибки read/parse, никогда не panic/error).

<a id="verified-inventory-byte-compared-between-analyzergo-and-generatorgo"></a>

## Проверенная инвентаризация (по сравнению с analyzer.go и generator.go)

IDENTICAL в обоих файлах — безопасный механический ход:

- `pathExists(projectPath, name string) bool`
- `hasNamedTarget(path, target string) bool`
- `hasMakeTarget(projectPath, target string) bool`
- `hasTaskfileTask(projectPath, target string) bool`
- `hasJustTarget(projectPath, target string) bool`
- `hasPackageScript(projectPath, script string) bool`
- `detectAutomationTool(projectPath, target string) string`
- `hasKustomize(projectPath string) bool`

DIVERGENT — одинаковое эффективное поведение, разная реализация. Требуется обдуманный выбор того, какая реализация сохранится (см. ниже). NOT предполагает, что они идентичны:

- `getPackageScripts(projectPath string) map[string]string`
- `hasHelmChart(projectPath string) bool`

<a id="divergence-details-the-easy-to-break-part"></a>

## Детали дивергенции (легкая для взлома часть)

<a id="getpackagescripts"></a>

### `getPackageScripts`

- Версия анализатора: считывает только анализатор `readPackageJSON()`, который возвращает `interface{}`, а затем тип-аттестаты.
- Версия генератора: автономная — `os.ReadFile(package.json)` + `json.Unmarshal` напрямую.
- Оба возвращают карту имени сценария → непустая командная строка.
- Решение: общий пакет должен использовать **Самодостаточная реализация генератора** (без зависимости от анализатора `readPackageJSON`).
- `readPackageJSON` остается в `analyzer` — он также используется для обнаружения языка (analyzer.go: 34) и `hasJavaScriptWorkspaces` (analyzer.go: 423), поэтому он не перемещается.

<a id="hashelmchart"></a>

### `hasHelmChart`

- Версия анализатора: зонды `Chart.yaml`, `chart/Chart.yaml`, `helm/Chart.yaml`, затем `globExists(projectPath, "charts/*/Chart.yaml")`.
- Версия генератора: зонды `Chart.yaml`, `helm/Chart.yaml`, `chart/Chart.yaml`, затем `filepath.Glob(.../charts/*/Chart.yaml)`.
- Один и тот же эффективный набор локаций; различаются только порядок зонда и помощник шара.
- Решение: общая версия должна называться `filepath.Glob` напрямую (самостоятельно), совпадая с реализацией генератора, поскольку `globExists` является анализатором.
- `globExists` остается в `analyzer` — он используется для обнаружения C/C # /Java (analyzer.go: 183, 187, 590) и не требуется генератором.

<a id="functions-that-must-not-move-stay-package-local"></a>

## Функции, которые должны двигаться NOT (локальный пакет)

- Только анализатор: `globExists`, `readPackageJSON`, `hasJavaScriptWorkspaces`, `hasMultipleServiceDirectories`, `hasAutomationTarget`, считыватели манифестов `read*` и помощники `detect*Framework`.
- Только генератор: `getAutomationCommand` (заворачивает `detectAutomationTool` и отображает инструмент в свою конкретную команду запуска — заботу о генераторе, сохраняйте его в генераторе).

<a id="call-sites-to-update-every-reference-must-switch-to-the-new-package"></a>

## Обновление сайтов (каждая ссылка должна перейти на новый пакет)

Потребители ONLY `analyzer` и `generator` (подтверждено: `cli` и `integration` не используют ни одного из этих помощников).

- `pathExists`: анализатор ~ 22 call sites, генератор ~ 13 call sites.
- `hasNamedTarget`: анализатор 3, генератор 3 (называется через помощников make/task/just).
- `hasMakeTarget`: анализатор 1, генератор 2.
- `hasTaskfileTask`: анализатор 1, генератор 1.
- `hasJustTarget`: анализатор 1, генератор 1.
- `hasPackageScript`: анализатор 2, генератор 2.
- `detectAutomationTool`: анализатор 1 (`hasAutomationTarget`), генератор 1 (`getAutomationCommand`).
- `getPackageScripts`: анализатор 1 (`hasPackageScript`), генератор 1.
- `hasHelmChart`: анализатор 1 (`detectDeployment`), генератор 1 (`validateExplicitDeploymentStrategy`).
- `hasKustomize`: анализатор 1 (`detectDeployment`), генератор 1 (`validateExplicitDeploymentStrategy`).

<a id="package-decided"></a>

## Пакет (решено)

- Имя: `internal/projectfs` (зонды проекта только для чтения filesystem/automation). Выбран как самый безопасный вариант: он следует конвенции Go `fs`-суффикса (ср. `io/fs`, `testing/fstest` ), точно подходит для проверки только для чтения и сохраняет этот документ + его имя файла внутренне согласованным (без риска переименования). Отклоненные альтернативы: `projectscan` (предполагает активную хождение по каталогам, чего большинство из этих помощников не делают) и `detectfs` (предполагает логику обнаружения, которая остается в `analyzer`).
- Экспорт (конкретные наименования, согласно руководству AGENTS.md): `PathExists`, `HasNamedTarget`, `HasMakeTarget`, `HasTaskfileTask`, `HasJustTarget`, `HasPackageScript`, `DetectAutomationTool`, `GetPackageScripts`, `HasHelmChart`, `HasKustomize`.
- Импорт: только стандартная библиотека.

<a id="staged-plan"></a>

## Стадион Plan

<a id="stage-1-move-the-dependency-free-identical-helpers-mechanical-lowest-risk"></a>

### Стадия 1: Перемещение идентичных помощников без зависимости (механический, самый низкий риск)

Коррекция объема (найдена во время выполнения): байт-идентичные помощники 8, два (`hasPackageScript`, `detectAutomationTool`) транзитивно зависят от DIVERGENT `getPackageScripts` (Stage 2), поэтому они пока не могут двигаться чисто. Стадия 1, таким образом, перемещает помощников 6, которые являются идентичными AND, без какой-либо зависимости от стадии 2: `PathExists`, `HasNamedTarget`, `HasMakeTarget`, `HasTaskfileTask`, `HasJustTarget`, `HasKustomize`.

- Создать `internal/projectfs` с помощью 6-помощников, экспортируемых.
- Замените копии анализатора + генератора вызовами на `projectfs.*`.
- Удалите неиспользуемые местные копии.
- Добавьте `internal/projectfs/projectfs_test.go`, покрывающий каждого помощника временными ресницами.

Состояние: выполнено.

- `internal/projectfs/projectfs.go`, созданный с помощью экспортируемых помощников 6 (упаковка листьев только для стиляба) плюс `projectfs_test.go`.
- `analyzer.go` и `generator.go` теперь называют `projectfs.*` (сайты 29 и 17), и их локальные копии помощников 6 были удалены.
- Чистое изменение: вставки 48 / удаления 190 в двух файлах.
- Зелёная валидация: `go build ./...`, `go vet ./...`, `go test ./...`, `gofmt -l .`. Тесты струнного фрагмента генератора все еще проходят (выход не изменился).

<a id="stage-2-reconcile-the-divergent--dependent-helpers-deliberate"></a>

### Стадия 2: Reconcile расходящиеся + зависимые помощники (преднамеренные)

- Переместите `GetPackageScripts` с помощью автономной реализации чтения файлов (вариант генератора; маршрут анализатора `readPackageJSON` здесь отброшен).
- Переместить `HasHelmChart` с помощью прямой реализации `filepath.Glob`.
- Переместите `HasPackageScript` и `DetectAutomationTool` (отложены от стадии 1, потому что они зависят от `getPackageScripts`).
- Обновление анализатора + сайты вызовов генератора; удаление локальных копий.
- Храните `readPackageJSON` и `globExists` в анализаторе.

Состояние: выполнено.

- `internal/projectfs` теперь экспортирует всех помощников 10 `GetPackageScripts` использует автономный вариант `os.ReadFile` + `json.Unmarshal`, `HasHelmChart` — прямой вариант `filepath.Glob`.
- Были удалены локальные копии анализатора и генератора `getPackageScripts`, `hasPackageScript`, `detectAutomationTool` и `hasHelmChart`; сайты вызовов теперь используют `projectfs.*`. `hasAutomationTarget` остается в анализаторе; `getAutomationCommand` остается в генераторе; оба называют `projectfs.DetectAutomationTool`.
- В настоящее время неиспользуемый импорт `encoding/json` был удален из `generator.go`.
- `readPackageJSON` и `globExists` остаются локальными, как и планировалось.
- Тесты на добавленных помощников 4 были добавлены к `projectfs_test.go`.
- Зелёная валидация: `go build ./...`, `go vet ./...`, `go test ./...`, `gofmt -l .`. Комбинированное снижение 1+2 стадии: вставки 46 / делеции 309 через analyzer.go + generator.go.

<a id="refactor-complete"></a>

## Рефактор завершен

Оба этапа выполнены. Все дублированные помощники по проверке проектов только для чтения теперь живут в пакете листьев `internal/projectfs` со своими собственными тестами, а дублирование analyzer/generator этого целевого плана устранено.

<a id="validation-must-stay-green-at-every-stage"></a>

## Валидация (должна оставаться зеленой на каждом этапе)

- `go build ./...`
- `go vet ./...`
- `go test ./...` (в настоящее время все пакеты проходят)
- `gofmt -l .` (в настоящее время чистый)
- Проверка `git diff` генерируемых тестов, связанных с Jenkinsfile: утверждения о выходе генератора должны быть неизменными (без дрейфа поведения).

<a id="baseline-captured-before-any-change"></a>

## Базовая линия (захвачена перед любым изменением)

- Сеть инструментов Go: go1. 26.0; `go.mod` объявляет `go 1.25.0` (действительным, оставить как есть).
- `go build`, `go vet`, `go test ./...`, `gofmt -l .` все чисто по этому плану.
- Неиспытательный LOC ~ 4801, тест LOC ~ 2746.

<a id="out-of-scope-for-this-refactor"></a>

## Вне сферы действия этого рефактора

- Очистка от мертвого кода (`firstDeploymentName`, `appendShellCommands`, недосягаемый `case "deploy"` в `getJenkinsScript`) — отдельная партия.
- Очистка по анонимной структуре-параметру `hasReadyCondition` — отдельная партия.
- Избыточный `time.RFC3339` -дублированный макет в `dora.go` - отдельная партия.

<a id="approval-rule"></a>

## Правило утверждения

Никакие изменения кода не должны вноситься из этого контекста до тех пор, пока пользователь не одобрит конкретный этап. Начните с этапа 1.

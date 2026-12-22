# Задание Copilot: инвентаризация Kubernetes-команд генератора (G02, 01.10.2026)

<details>
<summary>На других языках</summary>

**Русский** · [English](COPILOT-TASK-k8s-command-inventory-2026-10-01.en.md) · [简体中文](COPILOT-TASK-k8s-command-inventory-2026-10-01.zh-CN.md)

</details>

<a id="задание-copilot-инвентаризация-kubernetes-команд-генератора-g02-01102026"></a>

Подготовил: ведущий. Это только для чтения инвентаризация legacy CLI; Copilot не принимает решений о владении целью, авторизации, trusted A′ или исправлении генератора. Результат проверяется ведущим до любого следующего среза.

```text
Goal and status: одна таблица AS-IS-инвентаризации всех Kubernetes-related команд,
которые может сгенерировать internal/generator/. Проверить, какие параметры цели
действительно доходят до каждой команды; код не менять. Это legacy AS-IS, не
доказательство свойств trusted A′.

Read (в этом порядке):
  - handoff/START-HERE.md
  - AGENTS.md
  - handoff/POTENTIAL-BUGS-AND-GATES.md, строку G02 и связанные G01/G07/G08
  - internal/generator/generator.go
  - internal/generator/command.go
  - internal/generator/security.go
  - internal/generator/scanner.go
  - internal/generator/observability.go
  - internal/generator/*_test.go
  - internal/domain/* (только определения deployment/target config, на которые
    ссылается generator)
  - internal/cli/run.go (только место сборки target config для generate)

Допустимые пути:
  - handoff/COPILOT-K8S-COMMAND-INVENTORY-2026-10-01.md (новый файл,
    единственный разрешённый изменяемый путь)

Forbidden Редактировать:
  - любые существующие файлы и любой код;
  - internal/generator/generator.go, internal/generator/command.go,
    internal/generator/security.go, internal/generator/scanner.go,
    internal/integration/*, internal/cli/*;
  - тесты, тестовые данные, документация вне нового файла;
  - любые решения или формулировки, утверждающие target ownership, authorization,
    fail-closed или production/trusted A′-гарантии.

Вводы:
  - базовая ревизия: f43938b (полный SHA можно получить через git rev-parse);
  - G02 из handoff/POTENTIAL-BUGS-AND-GATES.md: CLI передаёт точный target в
    config, но legacy generator commands могут не использовать его;
  - инвентаризация должна охватить kubectl apply/create/delete/rollout/exec и
    иные kubectl-вызовы, Helm, Skaffold, Kompose, kustomize, kube-hunter,
    kube-bench, Kubescape и другие scanner-команды, если они реально
    генерируются кодом;
  - учитывать только команды, формируемые генератором или его helper-функциями,
    а не произвольные строки в комментариях и тестовых fake tools.

Формат:
  Заголовок, дата и базовая ревизия.
  Одна основная таблица с колонками:
  | # | Команда/стратегия | Путь и строки генерации | Условие генерации |
  | Реально используемые target-параметры | Неиспользуемые/неясные параметры |
  | Покрывающий тест (путь, функция/строки) | Статус AS-IS |

  В колонке «Реально используемые target-параметры» отдельно перечислять:
  context/cluster, kubeconfig, пространство имён, workload/Deployment и container,
  если параметр присутствует. Не считать параметр использованным только потому,
  что он записан в config: показать конкретный фрагмент сгенерированной команды
  или явно указать «не используется».

  Для каждой строки привести точную команду или устойчивый шаблон команды,
  включая переменные окружения и аргументы. Для динамических команд указать,
  откуда берутся image, workload, container, пространство имён и имя файла/манифеста.
  Если один helper генерирует несколько вариантов, сделать отдельные строки
  либо перечислить варианты в одной строке с ясным разделением.

  После таблицы добавить раздел «Метод и ограничения»: использованные только для чтения
  команды поиска (например, rg с путями), отсутствие live-кластера/реальных
  Helm/Skaffold/scanner запусков, и различие между «команда генерируется» и
  «команда проверена тестом». Не делать выводов о том, безопасна ли команда.

Принятие:
  - таблица покрывает каждую реально генерируемую Kubernetes-related команду и
    стратегию из internal/generator/, включая scanner/security ветки;
  - для каждой строки есть путь и номера строк генерации, условие, фактические
    target-поля и конкретный тест либо «нет отдельного теста»;
  - G02 отражён проверяемыми фактами: target-поле отмечено использованным только
    при наличии его в итоговом command string/script;
  - не смешаны AS-IS факты, TARGET-требования и предложения по исправлению;
  - новый файл UTF-8, существующие файлы не изменены;
  - выполнить git diff --check и git status --short; в deliver указать exit code
    и подтвердить, что изменён только разрешённый файл;
  - код, тесты и generated pipeline output не менять.

Доставка:
  - diff только нового handoff-файла;
  - краткий список команд поиска с exit codes;
  - git diff --check и git status --short с exit codes;
  - вопросы и ограничения, если путь генерации или покрытие тестом неоднозначны.

Остановитесь и спросите лидера, когда:
  - найдено противоречие между кодом и принятым ADR/контекстом;
  - для классификации команды требуется решить вопрос владения целью,
    authorization, release authority, trusted A′ или fail-closed поведения;
  - невозможно отличить production path от demo path без архитектурного решения;
  - для продолжения нужна правка кода, теста или существующего документа.
```

<a id="примечание-ведущему"></a>

## Примечание ведущему

После возврата результата проверить весь diff, пути и `git diff --check`. Таблица является только входом для отдельного решения по G02 и не разрешает Copilot менять генератор или добавлять негативные тесты на чужой Deployment, sidecar, recreate либо неверный cluster/context.

[Исходный документ](../../../../handoff/COPILOT-TASK-k8s-command-inventory-2026-10-01.md)

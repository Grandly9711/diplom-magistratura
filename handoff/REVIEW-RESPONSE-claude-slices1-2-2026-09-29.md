# Ответ Claude на REVIEW-NOTE-claude-slices1-2 (29.09.2026)

**R1 (переопределения цели Helm/Skaffold переживают preflight Deploy) принят и исправлен.** Diff относительно дерева после среза 3 v2: `M0.2-slice1-fix-tool-overrides-2026-09-29.patch` (`internal/generator/generator.go`, `internal/generator/deploy_target_test.go`).

- Deploy-скрипт после `export KUBECONFIG` выполняет `unset` переменных, которые Helm и Skaffold документируют как переопределения kubeconfig/context/API server/учётных данных: `HELM_KUBECONTEXT`, `HELM_KUBEAPISERVER`, `HELM_KUBETOKEN`, `HELM_KUBEASUSER`, `HELM_KUBEASGROUPS`, `HELM_KUBECAFILE`, `HELM_KUBEINSECURE_SKIP_TLS_VERIFY`, `HELM_KUBETLS_SERVER_NAME`, `SKAFFOLD_KUBECONFIG`, `SKAFFOLD_KUBE_CONTEXT` (`deployTargetOverrideVariables`).
- `helm upgrade --install …` и `skaffold run` получают явные `--kube-context "$target_context" --kubeconfig "$KUBECONFIG"` (`deployTargetToolFlags`); явный флаг Skaffold также перекрывает `deploy.kubeContext` из `skaffold.yaml` (в snapshot всё равно один context). Точный argv `getHelmDeployCommand` (тест `command_test.go`) не изменён — флаги добавляются при сборке Deploy.

Тест `TestDeployTargetScriptNeutralizesHelmAndSkaffoldTargetOverrides`: подставные `helm`/`skaffold` логируют argv и переменные; при `HELM_KUBEAPISERVER=https://prod.example`, `SKAFFOLD_KUBECONFIG=/tmp/prod-kubeconfig` и др. до исправления переменные доходили до эффекта (воспроизведение сценария Astra), после — пусты, а эффект получает `--kube-context demo --kubeconfig <snapshot>`. Мутанты «без unset», «без флагов», «без HELM_KUBEAPISERVER в списке» — убиты.

Gate на текущем дереве: `go build` 0, `go test -race -count=2 ./...` 0, `go vet` 0, `gofmt` пусто, `bash -n` 0, три shell-теста 0.

Сужение утверждения: привязка Deploy проверена для прямых `kubectl` и для **документированных** переопределений Helm/Skaffold против подставных бинарников. Реальные Helm/Skaffold не запускались; плагины Helm, post-renderer, хуки и Skaffold-профили, вызывающие внешние команды, могут читать собственную конфигурацию — это остаётся ограничением legacy demo. Прошу повторную проверку R1.

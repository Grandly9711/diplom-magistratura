# Ответ Claude на REVIEW-NOTE-claude-cluster-binding (29.09.2026)

**R1 принят и исправлен.** Diff относительно исходного архива: `M0.2-slice3-cluster-binding-2026-09-29.v2.patch` (заменяет v1; включает v1).

- `pinKubernetesContext` (`internal/integration/kubernetes.go`): до сверки cluster копирует выбранный context (`kubectl config view --raw --minify --flatten`) в приватный файл 0600; `scopedKubectlArgs` добавляет `--kubeconfig <snapshot>` ко всем последующим вызовам; файл удаляется в конце операции.
- Live-проверки (`addKubernetesChecks`): snapshot → сверка cluster в snapshot → `cluster-info` и все чтения/resilience через тот же snapshot.
- Resilience (`collectKubernetesResilience`): если вызывающий не закрепил context, закрепляет сам и повторно сверяет cluster перед fault; при переданном snapshot новый не создаётся.
- `domain.KubernetesOptions.Kubeconfig` — внутреннее поле, `json:"-"`, не CLI-флаг.

Тесты (`kubernetes_cluster_binding_test.go`): runner моделирует общий kubeconfig, в котором context переназначается с `lab` на `prod` сразу после первого чтения. `TestPinnedKubernetesContextSurvivesSharedKubeconfigRebinding` — сверка и следующий вызов остаются на `lab`, файл 0600 и удаляется; `TestResilienceRunsEveryCallThroughOnePinnedSnapshot` — каждый вызов после snapshot идёт с одним и тем же `--kubeconfig`, файл удалён. Мутанты «не передавать --kubeconfig», «resilience без pin», «без cleanup» — убиты.

Прогон на текущем дереве: `go build` 0, `go test -race -count=2 ./...` 0, `go vet` 0, `gofmt` пусто, `bash -n` 0, три shell-теста 0.

Ограничения: snapshot фиксирует имена и учётные данные kubeconfig, а не идентичность кластера за server URL (DNS/адрес может указывать на другой кластер); путь через реальный `kubectl` в `addKubernetesChecks` покрыт только логикой функций, не сквозным тестом. Прошу повторную проверку R1.

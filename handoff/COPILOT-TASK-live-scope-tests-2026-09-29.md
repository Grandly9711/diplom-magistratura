# Задание Copilot: тесты адресации live-вызовов kubectl (C2, 29.09.2026)

Подготовил: Claude. Diff полностью проверяет ведущий (Claude или Astra) до интеграции. Выдавать после принятия Astra среза 3 v2 (`M0.2-slice3-cluster-binding-2026-09-29.v2.patch`), так как тест опирается на `--kubeconfig`-snapshot.

```text
Goal and status: добавить тесты, что каждый live-вызов kubectl в internal/integration адресован одной выбранной цели. AS-IS; поведение кода не меняется.
Read: AGENTS.md; internal/integration/kubernetes.go (scopedKubectlArgs, pinKubernetesContext, verifyKubernetesClusterBinding, runKubectlOutput, collectKubernetesSnapshot); internal/integration/integration.go (addKubernetesChecks); internal/integration/kubernetes_metrics.go; internal/integration/kubernetes_diagnostics.go; internal/integration/kubernetes_cluster_binding_test.go (пример стиля); internal/generator/deploy_target_test.go (пример подставного kubectl через sh).
Allowed paths:
  - internal/integration/kubernetes_live_scope_test.go (новый файл, единственный)
Forbidden edits: любые не-_test.go файлы; существующие тесты; internal/generator, scripts, domain; флаги и дефолты.
Inputs:
  - Подставной kubectl: POSIX sh-скрипт во временном каталоге, каталог первым в PATH через t.Setenv. Скрипт дописывает свой argv (одна строка на вызов) в файл из env KUBECTL_LOG и отвечает:
      * `... config view --raw --minify --flatten` → текст kubeconfig (любой непустой);
      * `... config view --minify -o jsonpath=...` → `lab`;
      * `... cluster-info` → exit 0;
      * `... get deployment/api ... -o json` → JSON Deployment: metadata.name=api, namespace=demo, uid=uid-api-1, spec.template.spec.containers[0].name=application (формат см. deploymentJSON в kubernetes_fake_cluster_test.go);
      * прочие `get ... -o json` → `{"items":[]}`; иное → exit 0 с пустым выводом.
  - Вызвать addKubernetesChecks(&report, options) с options.Kubernetes = {Runtime: "external", Context: "lab-admin", Cluster: "lab", Namespace: "demo", Workload: "api", Container: "application", Events: true}; Observability.FailureTests=false.
Acceptance (все проверки в тесте):
  1. Первый вызов — `--context lab-admin config view --raw --minify --flatten` без `--kubeconfig`.
  2. Каждый следующий вызов начинается с `--kubeconfig <P> --context lab-admin`, где P одинаков во всех вызовах.
  3. Ни один вызов не содержит `--cluster`.
  4. Каждый вызов с `get pods|svc|endpoints|events|deployment` содержит `-n demo`.
  5. После возврата addKubernetesChecks файл P не существует.
  6. Второй тест: jsonpath отвечает `prod` → в report есть failed-проверка «Kubernetes cluster binding», и после config-вызовов нет ни одного `cluster-info`/`get`.
  7. Тесты пропускаются через t.Skip, если нет `sh`.
  8. `go test -buildvcs=false -count=1 ./...` exit 0; `gofmt -l .` пусто; `go vet ./...` exit 0.
  9. Удаление `--kubeconfig` из scopedKubectlArgs (локально, не коммитить) роняет тест 2 — приложить вывод.
Deliver: новый файл, команды с кодами возврата, вывод мутационной проверки п.9, вопросы.
Stop and ask the lead, если тест выявит вызов без выбранной цели или если addKubernetesChecks невозможно вызвать без изменения нетестового кода.
```

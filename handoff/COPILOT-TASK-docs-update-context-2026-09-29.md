# Задание Copilot: синхронизировать документацию с удалением `update-context` (29.09.2026)

Подготовил: Claude (ведущий среза M0.2). Diff Copilot полностью проверяет один из ведущих (Claude или Astra) до интеграции.

```text
Goal and status: убрать из пользовательской документации устаревшие инструкции `minikube update-context` и описание `kubectl set image`, которого нет в коде. AS-IS документация, поведение кода не меняется.
Read: AGENTS.md; handoff/IMPLEMENTATION-STATUS-2026-09-29.md (разделы M0.2 и «Срез 1»); minikube.sh; internal/generator/generator.go (функции getKubernetesBootstrapCommands, kubernetesDeployTargetScript); internal/generator/generator_test.go:706 (запрет `kubectl set image`).
Allowed paths:
  - MINIKUBE_JENKINS_SETUP.md
  - K3S_IOT_SETUP.md
  - docs/code-quality-review-context.md
Forbidden edits: любые *.go, *.sh, k8s/, handoff/, .agents/, Jenkinsfile*.example; изменение флагов, дефолтов, команд в коде.
Inputs:
  1. MINIKUBE_JENKINS_SETUP.md:10-11 — заменить `minikube start ...` + `update-context` на `minikube start -p "${MINIKUBE_PROFILE:-minikube}" --keep-context ...`; добавить одну фразу: общий current-context не переключается, команды адресуют профиль через `kubectl --context "${MINIKUBE_PROFILE:-minikube}"`.
  2. K3S_IOT_SETUP.md:~70 — фраза про `--image-injection workloads` и `kubectl set image` не соответствует коду: режим `workloads` отклоняется генератором («workload ownership cannot be proven», generator.go validateKubernetesImageInjection). Переписать: манифесты должны ссылаться на тот же образ, что `--image`; `--image-injection workloads` сейчас отключён.
  3. docs/code-quality-review-context.md строки с `update-context` (~193, ~207, ~259) — это исторический журнал: не переписывать историю, а добавить после каждой пометку `(заменено 29.09.2026: M0.2 использует --keep-context и явный --context; update-context удалён)`.
Acceptance:
  - `grep -n 'update-context' MINIKUBE_JENKINS_SETUP.md K3S_IOT_SETUP.md` — нет совпадений; в docs/code-quality-review-context.md каждое вхождение сопровождается пометкой.
  - `grep -n 'set image' K3S_IOT_SETUP.md` — нет утверждения, что пайплайн выполняет `kubectl set image`.
  - Кодировка UTF-8 сохранена; русские тексты не искажены.
  - `go test -buildvcs=false -count=1 ./...` exit 0 (контроль, что код не тронут).
Deliver: diff трёх файлов, список изменённых путей, команды grep и go test с кодами возврата, вопросы.
Stop and ask the lead, если найдёте другое место документации с командой, меняющей context или кластер, или расхождение, требующее решения о поведении.
```

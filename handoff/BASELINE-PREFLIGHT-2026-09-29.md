# Проверка перед первым Git baseline (29.09.2026, Claude)

Выполнено на **копии** рабочего дерева в scratchpad (`git init` + `git status --porcelain --ignored --untracked-files=all`); в рабочей копии Git не инициализирован.

| Проверка | Результат |
|---|---|
| Игнорируются | `.envrc`, `.idea/` (5 файлов) |
| Попадут в commit | 194 файла (пересчёт 29.09 после ревью K1–K3): исходники, `.agents/skills/`, `.github/workflows/ci.yml`, `handoff/` (включая SQL-комплект 28.09 и логи gate в `.txt`), `docs/`, `k8s/`, `scripts/` |
| Файлы > 200 КБ | нет |
| Бинарные файлы | нет (пустые логи gate и `after/gofmt.txt` из одного перевода строки определяются `file` как binary) |
| Шаблоны секретов (private key, kubeconfig key/cert data, token, password, AKIA, ghp_) | 4 совпадения в `MINIKUBE_JENKINS_SETUP.md:100,111` и `k8s/jenkins/credentials-example.yaml:13,27` — заглушки `your-…`, не секреты |
| kubeconfig / временные `pipeline-kubeconfig-*`, `.test-context.*` | не найдены |

Относительно архива `DIPLOM-M0.2-SKILLS-2026-09-29.zip`: `.github/workflows/ci.yml` восстановлен; `.vscode/` не включается (решение владельца ниже).

## Команды для baseline (выполнять только после ревью Astra и зелёного прогона)

```sh
go build -buildvcs=false ./... && go test -buildvcs=false -count=1 ./... && go vet -buildvcs=false ./... && test -z "$(gofmt -l .)" \
  && bash -n minikube.sh scripts/*.sh \
  && for s in scripts/test-*.sh; do bash "$s" || exit 1; done
git init
git status --ignored            # сверить с таблицей выше
git add -A && git commit -m "M0.2 baseline: new history from surviving archive (not recovered v1)"
```

## Решения владельца (29.09.2026)

- `.copilot/` в `.gitignore` — оставить.
- `.github/workflows/ci.yml` — восстановлен из архива без изменений (build, vet, gofmt, test; Go из `go.mod`). Shell-тесты gate (`bash -n`, `scripts/test-*.sh`) в CI не входят — кандидат на отдельное изменение после baseline.
- `.vscode/` — не включать в первый baseline (в рабочей копии отсутствует).

Условие commit: повторная проверка Astra по `REVIEW-RESPONSE-claude-k3s-example-2026-09-29.md` + зелёный gate непосредственно перед `git init`.

## Gate перед baseline (29.09.2026, Claude; go1.26.8-X:nodwarf5)

```
build exit=0
test exit=0
race exit=0
vet exit=0
gofmt exit=0
bashn exit=0
test-check-pipeline-context-isolation exit=0
test-check-pipeline-live-target exit=0
test-minikube-context-isolation exit=0
no_update_context exit=0
```

Повторные проверки Astra: срез 3 v2, R1 Helm/Skaffold, K1–K3 — закрыты. `git add -A`: 194 файла; игнорируются только `.envrc`, `.idea/`.

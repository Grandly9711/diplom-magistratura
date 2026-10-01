# Начало локальной разработки A′

Снимок: 29.09.2026. Это **полная передаваемая рабочая копия** последнего сохранившегося `diplom.zip` с начатыми правками M0.2, проектными skills и сохранившимися материалами A′. Это не готовый диплом, не восстановленная история Git и не реализация A′ (зелёный только legacy baseline, см. ниже). Рабочая SQL v1 от 13.09 безвозвратно утрачена; вложенный SQL-комплект проверялся только на снимке 12.09.

## Куда смотреть

1. `../AGENTS.md` — текущий код и расположение skills. `.agents/skills/implement-a-prime/` — разработка Codex и Astra; `.agents/skills/review-a-prime/` — независимое ревью; `.agents/skills/prepare-a-prime-routine/` — задания Copilot.
2. `AGENT-SKILLS-ROLES-2026-09-29.md` заменяет **только** прежний список ролей с Claude на Codex–Astra–Copilot. Старый `AGENT-KICKOFF.md` сохранён как исторический анализ задач и входного архива, но его трёхагентный состав устарел.
3. `ADR.md`, `ADR-2026-09-29-GITOPS-SCALE.md`, `ADR-2026-09-29-ATTESTATION-INTEROP.md`, затем `AGENT-CONTEXT.md`, `BRIEF-FOR-MAIN-AGENT.md`, `ARCHITECTURE-REPORT.md`. Эти документы задают **TARGET**, а не описывают уже реализованный код. `README.md`, `schema/operation-store-target.postgresql.sql`, `diagrams/09-effect-attempt-state.mmd` и два протокола рядом — исторические ссылки на модель 12/22.09 для разрешения ссылок из контекста, не новая принятая миграция.
4. `witness-signature-check-2026-09-28/` — сохранённый строгий SQL-комплект, включая `run-all-strict.sh`, тесты и логи. Он **не слит** в новую базовую схему. Не запускать скрипт на рабочей БД: он рассчитан на явно выбранную одноразовую PostgreSQL.
5. `IMPLEMENTATION-STATUS-2026-09-29.md` — точные результаты сделанного M0.2; `POTENTIAL-BUGS-AND-GATES.md` — гипотезы и проверки, а не доказательство ошибок; `M0.2-initial-code-2026-09-29.patch` — исторический diff относительно исходного ZIP.

## Ближайший обязательный gate

На машине с Go 1.22+ установить зависимости обычным способом и выполнить из корня:

```sh
go test -buildvcs=false -count=1 ./...
go vet -buildvcs=false ./...
gofmt -l .
for script in minikube.sh scripts/*.sh
do
  bash -n "$script" || exit "$?"
done
bash scripts/test-minikube-context-isolation.sh
bash scripts/test-check-pipeline-context-isolation.sh
bash scripts/test-b08-disposable-stand.sh
```

Сохранить exit codes и лог красного теста до/после исправления. В упаковочной среде Go отсутствовал; 30.09.2026 на локальной копии Go-проверки (go 1.26.8) и shell-тесты завершились с кодом 0. Тогда команда `bash -n minikube.sh scripts/*.sh` проверяла только `minikube.sh`: остальные пути передавались ему как аргументы. 01.10.2026 синтаксис каждого файла проверен отдельно циклом выше; все проверки завершились с кодом 0. Shell-тесты используют fake `kubectl`/`minikube`, не живой кластер. Правки M0.2 ещё не доказывают authorization точной цели до effect; широкие legacy пути должны оставаться **demo**. Новая точка Git создана: `65469e4 first commit` (29.09.2026); история до архива не восстановлена. В архиве `.git` намеренно отсутствовал.

## Live-пробы B08 (опционально)

Пробы опциональны: они требуют отдельно скачанных бинарников etcd/kube-apiserver/kubectl (`setup-envtest use -p path 1.37.0 --bin-dir <dir>` из usage скрипта); обычный `go test ./...` их не запускает (build tag `b08`), без `APRIME_B08_ENDPOINT` тесты дают SKIP, и SKIP не является свидетельством.

```sh
B08_EVIDENCE_DIR="$(mktemp -d /tmp/aprime-b08-evidence.XXXXXX)"
export B08_BIN_DIR=/absolute/path/to/envtest/binaries
export B08_STAND_DIR="$B08_EVIDENCE_DIR/stand"
bash scripts/b08-disposable-stand.sh up
APRIME_B08_ENDPOINT="http://127.0.0.1:${B08_PROXY_PORT:-18001}" APRIME_B08_DISPOSABLE=true APRIME_B08_NO_CONTROLLERS=true go test -buildvcs=false -tags b08 -count=1 -v ./conformance/kubernetes
APRIME_B08_ENDPOINT="http://127.0.0.1:${B08_PROXY_PORT:-18001}" APRIME_B08_DISPOSABLE=true go test -tags b08 -count=1 -v ./conformance/b08ext
bash scripts/b08-disposable-stand.sh down --purge
```

Сохраняйте evidence **вне** каталога стенда, чтобы последующий purge его не уничтожил; полный порядок команд приведён в `conformance/kubernetes/README.md`.

Граница стенда: это голый apiserver без controllers; kind, webhooks, другие версии и B09 не проверяются (см. «Не проверялось» в `handoff/B08-EXT-claude-2026-10-01.md`).

## Важно при переносе

`.gitignore` сохраняет исходники, `go.mod`, примеры манифестов, миграции и project skills; он скрывает локальные бинарники, отчёты, IDE-состояние, kubeconfig и секреты. Архив не содержит локальную `.claude/settings.local.json` с разрешениями команд или `.idea/`. Перед первым коммитом проверить `git status --ignored` и убедиться, что в новом репозитории нет ключей, kubeconfig и персональных конфигураций.

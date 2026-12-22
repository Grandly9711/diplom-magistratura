# Начало локальной разработки A′

<details>
<summary>На других языках</summary>

**Русский** · [English](START-HERE.en.md) · [简体中文](START-HERE.zh-CN.md)

</details>

<a id="начало-локальной-разработки-a"></a>

Снимок: 29.09.2026. Это **полная передаваемая рабочая копия** последнего сохранившегося `diplom.zip` с начатыми правками M0.2, проектными skills и сохранившимися материалами A′. Это не готовый диплом, не восстановленная история Git и не реализация A′ (зелёный только legacy baseline, см. ниже). Рабочая SQL v1 от 13.09 безвозвратно утрачена; вложенный SQL-комплект проверялся только на снимке 12.09.

<a id="куда-смотреть"></a>

## Куда смотреть

1. [README](../README.md) описывает текущий код, а [инструкции проекта](../.agents/skills/) описывают порядок работы агента.
2. [Первый handoff](ARCHIVE.md#agent-kickoff.md) и [историческое распределение ролей](ARCHIVE.md#agent-skills-roles-2026-09-29.md) доступны в архиве.
3. `ADR.md`, `ADR-2026-09-29-GITOPS-SCALE.md`, `ADR-2026-09-29-ATTESTATION-INTEROP.md`, затем `AGENT-CONTEXT.md`, `BRIEF-FOR-MAIN-AGENT.md`, `ARCHITECTURE-REPORT.md`. Эти документы задают **TARGET**, а не описывают уже реализованный код. `README.md`, `schema/operation-store-target.postgresql.sql`, `diagrams/09-effect-attempt-state.mmd` и два протокола рядом — исторические ссылки на модель 12/22.09 для разрешения ссылок из контекста, не новая принятая миграция.
4. `witness-signature-check-2026-09-28/` — сохранённый строгий SQL-комплект, включая `run-all-strict.sh`, тесты и логи. Он **не слит** в новую базовую схему. Не запускать скрипт на рабочей БД: он рассчитан на явно выбранную одноразовую PostgreSQL.
5. [`IMPLEMENTATION-STATUS-2026-09-29.md`](ARCHIVE.md#implementation-status-2026-09-29.md) — точные результаты сделанного M0.2; `POTENTIAL-BUGS-AND-GATES.md` — гипотезы и проверки, а не доказательство ошибок; `M0.2-initial-code-2026-09-29.patch` — исторический diff относительно исходного ZIP.

<a id="ближайший-обязательный-gate"></a>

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
bash scripts/test-b08-kind-stand.sh
```

Сохранить exit codes и лог красного теста до/после исправления. В упаковочной среде Go отсутствовал; 30.09.2026 на локальной копии Go-проверки (go 1.26.8) и shell-тесты завершились с кодом 0. Тогда команда `bash -n minikube.sh scripts/*.sh` проверяла только `minikube.sh`: остальные пути передавались ему как аргументы. 01.10.2026 синтаксис каждого файла проверен отдельно циклом выше; все проверки завершились с кодом 0. Shell-тесты используют fake `kubectl`/`minikube`, не живой кластер. Правки M0.2 ещё не доказывают authorization точной цели до effect; широкие legacy пути должны оставаться **демонстрационный**. Новая точка Git создана: `65469e4 first commit` (29.09.2026); история до архива не восстановлена. В архиве `.git` намеренно отсутствовал.

<a id="live-пробы-b08-опционально"></a>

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

Граница bare-стенда: перечисленные ограничения относятся к этому голому apiserver без controllers; они не описывают отдельный kind-прогон ниже. Для kind, webhooks, других версий и B09 нужны отдельные проверки.

<a id="live-пробы-b08-на-kind-опционально"></a>

## Live-пробы B08 на kind (опционально)

**AS-IS:** это одноразовый kind-стенд с controllers; нужны работающие Docker и заранее установленные kind/kubectl в `B08_BIN_DIR`; скрипт инструменты не устанавливает, kind может скачать закреплённый дайджест образа node. `B08_STAND_DIR` — новый абсолютный путь; proxy слушает loopback, ambient kubeconfig не используется. Это полномочия оператора тестового стенда, а не реализованная авторизация A′.

**TESTED:** kind v0.33.0 и Kubernetes/kubectl v1.37.0 с закреплённым дайджест образа; другие версии не покрыты. Обычный `go test ./...` не запускает `b08`; нужны все три opt-in ниже, а SKIP не свидетельствует о прохождении. Recheck: семь top-level тестов PASS, 200 Create и 200 К13 Update раундов под `-race`, очистка успешна; KST-01/KST-02 закрыты. HPA проверяет minReplicas без metrics-server, GC использует ConfigMap как owner; это не metrics-based scaling и не реальный CRD. Пробы не доказывают production Guard/PEP, webhooks или полный B08/B3; B08 и B3 остаются открытыми.

```sh
B08_KIND_EVIDENCE_DIR="$(mktemp -d /tmp/aprime-b08-kind-evidence.XXXXXX)"
export B08_BIN_DIR=/absolute/path/to/kind-and-kubectl
export B08_STAND_DIR="$B08_KIND_EVIDENCE_DIR/stand"
export B08_PROXY_PORT=18002
bash scripts/b08-kind-stand.sh up
bash scripts/b08-kind-stand.sh status
APRIME_B08_ENDPOINT=http://127.0.0.1:18002 APRIME_B08_DISPOSABLE=true \
  APRIME_B08_CONTROLLERS=true APRIME_B08_RACE_ROUNDS=200 \
  GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -race -tags b08 -count=1 -v ./conformance/b08ext
bash scripts/b08-kind-stand.sh down --purge
```

При падении теста сначала сохраните manifest и логи вне state dir, не копируйте kubeconfig/ключи, затем выполните `down --purge`. При ошибке очистки сохраните state и сообщите ведущему. Подробности: [перепроверять](ARCHIVE.md#review-implementation-b08-kind-recheck-2026-10-02.md) и [доказательства](ARCHIVE.md#b08-kind-recheck-evidence-implementation-2026-10-02). **TARGET:** Guard/PEP остаётся нереализованным; этот kind-срез не закрывает полный B08/B3.

<a id="важно-при-переносе"></a>

## Важно при переносе

`.gitignore` сохраняет исходники, `go.mod`, примеры манифестов, миграции и project skills; он скрывает локальные бинарники, отчёты, IDE-состояние, kubeconfig и секреты. Архив не содержит локальные настройки разрешений команд и IDE. Перед первым коммитом проверить `git status --ignored` и убедиться, что в новом репозитории нет ключей, kubeconfig и персональных конфигураций.

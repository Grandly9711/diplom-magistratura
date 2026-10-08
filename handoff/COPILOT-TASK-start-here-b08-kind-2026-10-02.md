# Задание Copilot: принятый kind-срез в START-HERE

Дата: 02.10.2026. Подготовил: Codex. Только документационная синхронизация;
реализацию, тесты и стенды не менять и не запускать. Результат принимает Codex
после проверки полного diff.

## Goal and status

Обновить один документ — `handoff/START-HERE.md` — по уже принятому B08 kind-срезу.
Описать AS-IS стенда и TESTED результаты для одной проверенной версии.
Реализация Guard/PEP остаётся TARGET; полный B08/B3 остаётся открытым.

## Read

Прочитать из корня репозитория:

- `AGENTS.md` и `.agents/skills/prepare-a-prime-routine/SKILL.md`;
- `handoff/START-HERE.md` целиком;
- `scripts/AGENTS.md`;
- `scripts/b08-kind-stand.sh`: начальный комментарий, usage, up/status/down;
- `scripts/test-b08-kind-stand.sh`: назначение офлайн-теста;
- `conformance/b08ext/controllers_test.go`: opt-in и назначение трёх проб;
- `handoff/REVIEW-codex-b08-kind-recheck-2026-10-02.md` целиком;
- `handoff/REVIEW-RESPONSE-claude-b08-kind-2026-10-02.md`;
- `handoff/B08-kind-recheck-evidence-codex-2026-10-02/manifest.txt`.

Не читать `.env`, kubeconfig и файлы с ключами. Последний recheck — источник
текущей приёмки; исторические ограничения bare-стенда не переносить на kind.

## Allowed paths

Только `handoff/START-HERE.md`. В нём разрешены ровно три изменения:

1. После `bash scripts/test-b08-disposable-stand.sh` добавить строку
   `bash scripts/test-b08-kind-stand.sh` в существующий блок обязательных проверок.
2. Заменить один абзац «Граница стенда» в разделе bare apiserver утверждением,
   что перечисленные ограничения относятся к этому bare-стенду; отдельный
   kind-прогон описан ниже. Не утверждать, что kind вообще не проверялся.
3. Перед «## Важно при переносе» добавить раздел
   «## Live-пробы B08 на kind (опционально)» объёмом до 35 строк,
   включая блок команд и ссылки.

Остальной текст, включая историю, старые роли и bare-команды, оставить без изменений.

## Forbidden edits and actions

- Любые другие файлы, включая этот task, evidence, ADR и контракт.
- Go/Bash-код, схемы, security policy, Guard/PEP, ownership и release authority.
- Запуск тестов, создание или удаление кластеров, установка инструментов.
- Коммит, push, изменение git config, remote и hooks.
- Объявление B08/B3 закрытыми или вывод о production enforcement.

## Inputs

Базовая ревизия:
`4f0bf70e152aacd0d62816681f865c7551b69eec`
(`test: validate B08 kind controllers and fail closed on inventory errors`).

Перед правкой проверить HEAD и исходный diff. При другой базе или чужих правках
в START-HERE остановиться и сообщить ведущему; чужие изменения не откатывать.

Принятые факты для нового раздела:

- Это опциональный одноразовый kind-стенд с controllers; нужны работающий Docker
  и заранее установленные kind/kubectl в `B08_BIN_DIR`. Скрипт инструменты
  не устанавливает; kind может скачать закреплённый digest образа node.
- Проверены kind v0.33.0 и Kubernetes/kubectl v1.37.0. Используется default
  node image скрипта, закреплённый digest; другие версии этим прогоном не покрыты.
- `B08_STAND_DIR` должен быть новым абсолютным путём. Proxy слушает loopback;
  ambient kubeconfig не используется. Это полномочия тестового оператора,
  а не реализованная авторизация A′.
- Обычный `go test ./...` пробы не запускает из-за build tag `b08`.
  Для controller-проб нужны все три opt-in из блока ниже; SKIP не свидетельство.
- Независимый recheck: семь top-level тестов PASS, 200 раундов Create и
  200 раундов К13 Update под `-race`, успешная очистка; KST-01/KST-02 закрыты.
- HPA-проба проверяет minReplicas без metrics-server, GC-проба использует
  ConfigMap как owner. Это не проверка metrics-based scaling или реального CRD.
  Пробы не доказывают production Guard/PEP, webhooks или полный B08/B3.

Утверждённый блок команд для нового раздела — перенести без изменения поведения:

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

Этот блок является инструкцией для будущего оператора: Copilot его не исполняет.
Не добавлять `APRIME_B08_NO_CONTROLLERS=true` к kind-команде.
В тексте явно указать: выполнить `down --purge` и при падении теста; сначала
сохранить manifest и логи вне state dir. Не копировать kubeconfig/ключи
в evidence. При ошибке очистки сохранить state и сообщить ведущему.

Добавить относительные Markdown-ссылки на
`REVIEW-codex-b08-kind-recheck-2026-10-02.md` и
`B08-kind-recheck-evidence-codex-2026-10-02/`.
Формулировки можно сжать, сохранив все перечисленные границы доказательств.

## Acceptance

- Diff ограничен разрешёнными тремя изменениями START-HERE.
- Каждое утверждение о результате подтверждается recheck или manifest;
  команды совпадают с утверждённым блоком, prerequisites — со скриптом.
- AS-IS/TESTED/TARGET различены; полный B08/B3 остаётся открытым.
- Файл UTF-8, новый раздел не больше 35 строк, относительные ссылки разрешаются.
- `git diff --check` завершается с exit 0.
- Документационная правка не требует нового Go/shell/live-прогона.

## Deliver

Вернуть полный diff `handoff/START-HERE.md`, список изменённых путей и короткую
таблицу «утверждение/команда → файл-источник». Приложить команды и exit codes
для `git rev-parse HEAD`, `git diff --check`, `git diff --name-only` и
`git status --short`. Указать вопросы и ограничения; ничего не коммитить.

## Stop and ask the lead when

Источники противоречат друг другу, изменились база/целевой файл, нужен другой
путь или новое решение о том, что тесты доказывают. Зафиксировать расхождение
и передать Codex; policy и архитектуру самостоятельно не менять.

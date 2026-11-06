# Задание Copilot: раздел о B08-стенде в START-HERE (01.10.2026)

Подготовил: Claude (ведущий). Документационная задача: перенести уже проверенные команды запуска в стартовый документ. Copilot не меняет команды, скрипты и тесты и не описывает свойства, которых нет в источниках.

```text
Goal and status: в handoff/START-HERE.md добавить один раздел «Live-пробы B08
(опционально)» с командами запуска стенда и двух conformance-пакетов, а в
существующий блок проверок — offline-тест стенда. AS-IS; только перенос из
перечисленных источников.

Read:
  - AGENTS.md
  - handoff/START-HERE.md (целиком)
  - scripts/b08-disposable-stand.sh (функция usage и комментарий в начале файла)
  - scripts/test-b08-disposable-stand.sh (комментарий в начале файла)
  - conformance/kubernetes/README.md (разделы о запуске и evidence)
  - conformance/b08ext/doc.go
  - handoff/B08-EXT-claude-2026-10-01.md (раздел «Что добавлено»)

Allowed paths:
  - handoff/START-HERE.md

Forbidden edits:
  - любые другие файлы;
  - изменение существующих абзацев START-HERE, кроме добавления одной строки
    `bash scripts/test-b08-disposable-stand.sh` в существующий блок sh после
    строки `bash scripts/test-check-pipeline-context-isolation.sh`;
  - формулировки «B08 пройден», «gate закрыт», «production», любые новые
    переменные окружения, флаги или команды, которых нет в источниках.

Inputs:
  - базовая ревизия: b312154;
  - новый раздел вставить перед «## Важно при переносе»;
  - объём раздела — не более 25 строк, включая один блок sh.

Format раздела:
  1. Одна фраза: пробы опциональны, требуют отдельно скачанных бинарников
     etcd/kube-apiserver/kubectl (команда setup-envtest из usage скрипта),
     обычный `go test ./...` их не запускает (build tag b08), без
     APRIME_B08_ENDPOINT тесты дают SKIP, и SKIP не является свидетельством.
  2. Блок sh в порядке: up стенда с B08_STAND_DIR/B08_BIN_DIR; запуск
     ./conformance/kubernetes с переменными из README (включая
     APRIME_B08_NO_CONTROLLERS=true, как в README); запуск
     ./conformance/b08ext; down --purge.
  3. Одна фраза о сохранении evidence вне каталога стенда — дословно по
     смыслу README conformance/kubernetes, со ссылкой на этот README.
  4. Одна фраза о границе: голый apiserver без controllers; kind, webhooks,
     другие версии и B09 не проверяются (по B08-EXT, раздел «Не проверялось»).

Acceptance:
  - каждая команда и переменная в разделе дословно присутствует в одном из
    источников из Read;
  - остальной текст START-HERE не изменён (git diff показывает только
    добавленные строки);
  - файл в UTF-8; bash -n не требуется (файл Markdown);
  - git diff --check — exit 0.

Deliver:
  - полный diff handoff/START-HERE.md;
  - для каждой команды раздела — файл-источник;
  - git diff --check и git status --short с exit codes;
  - вопросы, если источники расходятся.

Stop and ask the lead when:
  - источники расходятся в команде или переменной;
  - для текста нужно решить, что пробы доказывают;
  - нужно изменить любой другой файл или существующий абзац.
```

## Примечание ведущему

Сверить каждую команду раздела с источником и выполнить её на стенде перед приёмкой. Ревью: Claude, выборочная проверка — Codex.

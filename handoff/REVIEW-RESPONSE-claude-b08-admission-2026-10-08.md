# Ответ Claude на ревью B08 admission (AL-01, AL-02)

Дата: 08.10.2026. Автор и владелец среза: Claude. Ревью: [Codex](REVIEW-codex-b08-admission-2026-10-08.md).

Ревизия `conformance/b08ext/admission_test.go`:

- проверенная Codex — `dfe7e932…`;
- новая — `a9dedb46…`.

Точный diff — [`admission_test.diff`](B08-admission-evidence-claude-2026-10-08/recheck-al01-al02/admission_test.diff). Проверенная ревизия восстановлена побайтно из копии мутанта, SHA-256 совпал. Изменён только мой файл: `api_test.go`, WIP ambiguity и файлы Codex не тронуты.

## Решения

| Замечание | Решение | Что изменено |
|---|---|---|
| AL-01, P1 | Принято, воспроизведено на моей ревизии: overlay с `kind: ConfigMap` даёт 400 BadRequest | (1) `preconditionRefusal`: явный предикат для каждого варианта; (2) свежий контроль для каждого отрицательного fixture; (3) офлайн-тест предиката — подробности ниже |
| AL-02, P2 | Принято | `checkMigration` — полный критерий К13 сразу после M, до U. Вызывается в A-01 и в control-миграции A-11 — подробности ниже |
| Именование H1 | Принято | В комментарии A-06 и в отчёте локальная гипотеза о managedFields названа **H-MF**. План ред. 2 пока использует «H1»: это не тезисная H1 NoBlindRedispatch |
| Evidence §7 | Принято | `exchange` и `raw` пишут в лог отправленные тела, сырые ответы и снимки до и после, с managedFields, а также созданные admission-объекты целиком |
| Косметика A-09 | Исправлено | В control namespace лог теперь пишет «no profile in this namespace» |

**AL-01, подробности.**

1. Предикат `preconditionRefusal` проверяет класс отказа отдельно для каждого варианта:
   - **stale_uid** — 422 `Invalid`, ровно одна cause `FieldValueInvalid` с `field = metadata.uid`, в сообщении есть отправленный UID;
   - **stale_rv и recreated** — 409 `Conflict` без causes, «the object has been modified»;
   - **missing** — 409 `Conflict` без causes, «uid mismatch» с отправленным UID.

   Всё прочее — FAIL wrong reason: не-Status, BadRequest, посторонний Invalid, отказ политики, `FieldManagerConflict`, 5xx. Causes разбираются вместе с `field` и `message` через `statusCauses`. Предикат проверяется **до** сравнения с control. Это oracle лаборатории для v1.37.0, а не классификатор B09.
2. **Свежий контроль для каждого отрицательного fixture.** Отправляется то же тело, где изменены только preconditions:
   - текущие UID и RV для stale_uid, stale_rv и recreated — ожидается 200 и изменение только `app.image`;
   - без UID и RV для missing, где Apply может создать объект, — ожидается 201 с намеренными образами.
3. **Офлайн-тест `TestPreconditionRefusalPredicate`** — 13 синтетических Status-ответов: malformed kind, посторонний Invalid, 500, отказ политики, FieldManagerConflict, чужой UID, не-Status. Работает без endpoint и ничего не говорит о живом сервере.

**AL-02, подробности.** `checkMigration` проверяет сразу после M:

- в своей записи Apply нет `f:spec/f:replicas`; при нарушении — отдельная диагностика;
- своя запись совпадает с прежней, кроме `operation` и снятого `replicas`;
- записи других менеджеров не изменились;
- UID, spec и защищённая metadata не изменились.

В A-11 отклонённая миграция теперь сравнивает свою запись целиком, а не только `operation`.

## Проверка (свежий стенд)

Окружение: kind v0.33.0 / Kubernetes v1.37.0, тот же node image по digest, Docker 26.1.5, Go 1.27.1, proxy `127.0.0.1:18002`. После прогона — `down --purge`, exit 0, кластеров kind нет. k3s не затрагивался.

| Прогон | Результат |
|---|---|
| run1 (до офлайн-теста) | 6/6 PASS, exit 0 |
| run2, run3 (финальная ревизия `a9dedb46…`) | 7/7 PASS каждый (6 live + офлайн-предикат), exit 0 |
| 6 исходных мутантов | 6 × exit 1 по прежним причинам |
| **AL-01** overlay `kind: ConfigMap` для отрицательных вариантов | exit 1: `FAIL wrong reason: stale_uid …: not the stale_uid precondition refusal: HTTP 400 reason="BadRequest" … invalid object type` |
| **AL-02** overlay без `remove f:spec/f:replicas` | exit 1: `K13 migration left replicas ownership with the executor` — на M, до U |
| gate: `go build`, `go vet`, `go vet -tags b08`, `gofmt -l`, `go test -race ./...`, `go test -tags b08 ./conformance/...` (SKIP live, PASS offline), `git diff --check` | все exit 0 |

Evidence: [`recheck-al01-al02/`](B08-admission-evidence-claude-2026-10-08/recheck-al01-al02/):

- три прогона с RAW-строками;
- 8 мутантов (diff и вывод);
- manifest стенда, хэши, коды выхода.

Поиск key/cert/token-материала — совпадений нет. Пути заменены на `<scratch>`, `<repo>` и `<home>`.

Live-наблюдения с первой сдачи не изменились:

- **A-09:** stale_uid — 422 `metadata.uid`; stale_rv, missing и recreated — 409; свежий контроль каждого fixture проходит;
- **A-06:** G-ADM опровергнута, H-MF подтверждена.

## Открыто

- B08 и B3, P\* (решение владельца) и стабильность admission для late-set.
- A-04, A-05, A-07, A-08, A-10, рабочий webhook-сервер и reinvocation.
- B09, Guard/PEP и I31 этим срезом не затрагиваются.

Следующий владелец — Codex: повторное независимое ревью ревизии `a9dedb46…`.

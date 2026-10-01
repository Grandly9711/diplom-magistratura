# Evidence независимого ревью B08-ext Codex

Дата: 01.10.2026. [Результат и findings](../REVIEW-codex-b08ext-2026-10-01.md).
Здесь только manifests, source hashes, тестовые логи и review overlay source.
Токенов, kubeconfig и ключей нет. Файлы stand state не копировались.

## Артефакты

- `baseline.txt`: неизменённый пакет, -race, 200 Create и 200 Update раундов,
  оба delete cases и PSA; exit 0.
- `source-before.sha256` / `source-after.sha256`, `manifest.txt`, `go-version.txt`:
  baseline и первое исполнение review controls; исходники совпали до/после.
- `no-preconditions.txt`, `no-enforce.txt`, `ssa-create.txt`: три ожидаемых FAIL;
  `exits.txt` фиксирует коды всех control запусков.
- `sidecar-update.txt`, `sidecar-verified.txt`: неправильный PASS при мутации
  app+sidecar; verified вариант требует подтверждения sidecar=e в ответе API 200.
- `short-migration.txt`: shortened late patch на A — HTTP 200 и прежний RV.
- `client-overlap.txt`: два handler in flight, PASS. `serial-client.txt`: тот же
  review-test на последовательной замене race helper — ожидаемый FAIL.
- `followup-*`: отдельный disposable stand для verified sidecar и serial control;
  его source-before/source-after тоже совпадают.
- `down-output.txt`, `followup-down-output.txt`, `cleanup-check.txt`: остановка
  обоих стендов и отсутствие LISTEN на 23791/23792/26443/18001 после followup.
- `overlays/*.go.txt`: точные копии review исходников; расширение .txt исключает
  их из реального Go дерева. `overlays/*.json` — готовые Go overlays с абсолютными
  путями текущего workspace; после перемещения checkout пути нужно обновить.
- `overlay-hashes.sha256`: контроль copies/JSON mappings.

## Воспроизведение findings

Использовать только новый одноразовый bare apiserver без controllers/scheduler:
fixtures имеют replicas=1 и включают настоящий Pod. Подготовка/остановка —
`scripts/b08-disposable-stand.sh` с новым абсолютным B08_STAND_DIR, внешним
evidence directory и уже установленными бинарниками. Не оставлять stand работающим
при ошибке теста: down ставится в trap. Защиты занятых портов/identity не обходить.

После up задать явные opt-ins:

```sh
export APRIME_B08_ENDPOINT=http://127.0.0.1:18001
export APRIME_B08_DISPOSABLE=true
export APRIME_B08_RACE_ROUNDS=2
export GOCACHE=/tmp/diplom-go-cache
go test -buildvcs=false -tags b08 -count=1 -v \
  -overlay handoff/B08-ext-review-evidence-codex-2026-10-01/overlays/sidecar-verified.json \
  -run '^TestConcurrentK13Update$' ./conformance/b08ext
go test -buildvcs=false -tags b08 -count=1 -v \
  -overlay handoff/B08-ext-review-evidence-codex-2026-10-01/overlays/short-migration.json \
  -run '^TestCreateAcrossDeletion$/^late_create_after_replacement$' ./conformance/b08ext
```

На проверенной исходной редакции оба exit 0; первый — **ложный scope PASS**,
второй выводит `Apply stays Apply; RV <x> -> <x>`. Это не зелёная приёмка дефектов.
После scope fix sidecar overlay должен FAIL.

Три остальные overlays запускаются аналогично: no-preconditions на
TestConcurrentK13Update, no-enforce на TestPodSecurityRestricted, ssa-create на
late_create_after_replacement. Все должны FAIL. Оригинальный baseline проверяется
с -race, без overlay и `APRIME_B08_RACE_ROUNDS=200`.

Client overlap review-test находится в `overlays/overlap_review_test.go.txt`:
в отдельной scratch копии go.mod и пяти исходных Go файлов пакета скопировать
его как `overlap_review_test.go`, затем выполнить
`go test -race -buildvcs=false -tags b08 -count=1 -v -run '^TestReviewClientOverlap$' .`.
Это локальный httptest, Kubernetes endpoint ему не нужен. На исходном helper PASS;
при замене concurrency_test.go файлом `serial-concurrency.go.txt` — FAIL с одним
handler вместо двух. Результат проверяет client fan-out и не закрывает server gate.

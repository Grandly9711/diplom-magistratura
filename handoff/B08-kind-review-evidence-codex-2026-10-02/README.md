# B08-kind: evidence независимого прогона Codex

См. [ревью](../REVIEW-codex-b08-kind-2026-10-02.md). База `1f38326` плюс
незакоммиченный срез Claude. Даты UTC в manifest; локально прогон перешёл на 02.10.2026.
В каталоге нет kubeconfig, токенов, сертификатов или ключей.

Основной результат — `live-reviewed.txt` / `.exit` (0),
`manifest-reviewed.txt`, одинаковые `source-reviewed-before.sha256` и
`source-reviewed-after.sha256`. Семь top-level тестов с `-race`, по 200 раундов
Create/Update. В reviewed stand script тогда была одна начальная пустая строка;
source-delivered.sha256 фиксирует позднейшую редакцию без неё (поведение функций то же).

`live-final.txt` — предварительные пять выбранных проб перед тремя мутантами.
`manifest-mutants.txt` и `source-mutants.sha256` отмечают, что только их lifecycle
script имел предложенный inventory fix. Go-файлы совпадают с reviewed baseline.
`mutants/*.diff` и `mutant-*.txt` / `.exit` (1) фиксируют три ожидаемых отказа:
лишние replicas, невалидный restricted control, отсутствие ownerReference.
GC-мутант имеет сокращённый poll timeout 5s.

Для повторного создания изолированных Go-копий:

```sh
uv run --no-project --offline python handoff/B08-kind-review-evidence-codex-2026-10-02/make-mutants.py
```

Затем на отдельно поднятом disposable kind с loopback proxy и контроллерами:

```sh
cd /tmp/aprime-b08-controller-mutants
APRIME_B08_ENDPOINT=http://127.0.0.1:18002 APRIME_B08_DISPOSABLE=true \
  APRIME_B08_CONTROLLERS=true GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -race -tags b08 -count=1 -v \
  -run '^TestHPAKeepsReplicasAcrossK13Update$' ./replicas
# ./psa: -run '^TestReplicaSetPodSecurity$'
# ./gc:  -run '^TestGarbageCollectionOwnerReference$'
```

KST-01: `reproduce-kst01.sh` — самостоятельный offline oracle, который не
вызывает Docker. На исходном скрипте exit 1, на исправленном exit 0;
`kst01-red.txt` и `kst01-green.txt` содержат фактический exit самого down.
`kind-inventory-fix.patch` — предложение владельцу, не применённое исправление.
`proposed-shell-tests.txt` / `.exit` (0) — расширенный shell-набор на копии с патчем.

`tagged-offline.txt` / `.exit` (0) — общий Go-набор с -race и b08 без endpoint:
обычные/offline тесты PASS, live B08 SKIP. `tagged-offline-sandbox.txt` фиксирует
предшествовавший отказ штатного httptest открыть сокет в sandbox; это ошибка среды.
`syntax`, `gofmt`, четыре shell-проверки имеют exit 0.

`down-reviewed` и `down-final` подтверждают exit 0 и удаление собственных кластеров.
После сохранения evidence собственные state dirs были purged, порт 18002 свободен.
Ранее существовавший aprime-b08k-437beb2a6d68 не удалялся.

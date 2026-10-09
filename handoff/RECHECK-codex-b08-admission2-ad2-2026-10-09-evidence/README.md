# Evidence независимой перепроверки AD2-01/AD2-02

Владелец: Codex, 09.10.2026. Peer: Claude, B08 admission срез 2, ред. 2.
Проверяемый `admission_test.go`:
`b746780652122f1adc11361ad5802cd52fff3752817e114ce73c73f6d5ef5be2`.
Исходники peer не редактируются: faults и mutants исполняются Go overlays.

- `run-recheck.py` — собственный последовательный раннер. Берёт точные bytes
  двух прежних воспроизводителей из независимого review, literal-таблицу пяти
  offline mutants из авторского скрипта и неизменённый runner первого среза.
  Исходные модули импортируются без вызова их `main`; авторский offline runner
  не импортируется, его таблица читается через `ast.literal_eval`.
- `live/recheck.json` — команды, exit codes, timing, semantic gates, хэши
  исходников до/после, хэши раннеров, итог `accepted_checks`, cleanup и suspend.
- `live/*.txt` — полные stdout/stderr; соответствующие `.diff` — overlays.
  Успешный exit раннера требует всех baseline и ожидаемых named failures,
  отсутствия compilation failure/data race, неизменности исходников и cleanup.
- `live/a04-suppress-short-request-io.*` — прежний воспроизводитель AD2-01,
  те же synthetic 504 bytes без отправки короткого запроса.
- `live/a08-unread-inventory.*` — прежний воспроизводитель AD2-02: admission
  collection LIST получает 403, остальные операции настоящие.
- `live/a08-after-inventory-unread.*` — дополнительная проверка второго снимка:
  первые шесть LIST настоящие, следующие получают 403. Fixture запускается
  только с одной последовательной пробой A-08; остальные запросы делегируются
  прежнему `send`, переименованному только в overlay.
- `live/old-regression/` — baseline всех десяти admission-проб и восемь
  adversarial случаев первого среза (AL-01, AL-02 и шесть author mutants).
  Этот старый runner исполняет тесты без `-race`; новые пробы, новые offline
  cases/mutants, новые faults и AL-03 запускаются здесь с `-race`.
- `live/stand-manifest.txt`, `live/stand-up.txt`, `live/stand-down.txt` — свой
  disposable kind, закреплённый node digest, cleanup. Kubeconfig и ключи
  остаются в `/tmp` state стенда, удаляемом штатным `down --purge`.
- `live/memory.tsv` — память и swap каждые 15 с; wall/monotonic timings
  проверяют отсутствие сна хоста.
- `source-reconstruction.txt` — воспроизведение текущих bytes из `8bdc8ac`,
  исторического `reviewed.diff` и авторского `ad2-fix.diff`.
- `authority.sha256`, `author-evidence-check.json` — неизменность project
  authority относительно review, совпадение author source hashes с текущим
  деревом и проверка author logs. Это просмотр чужого evidence, отдельно от
  самостоятельно исполненных тестов в `live/`.
- `source-checks.txt` — отдельно выполненные diff/format/vet проверки.

Из корня репозитория, с доступом к Docker и loopback listeners:

```sh
python3 -I -B handoff/RECHECK-codex-b08-admission2-ad2-2026-10-09-evidence/run-recheck.py \
  --output /tmp/new-ad2-recheck-evidence
```

Раннер требует новый output directory, использует explicit proxy `18022`,
kind/kubectl в `/home/user/.local/aprime-b08-bin`, собственный fresh stand и
`APRIME_B08_DISPOSABLE=true`. Он не выбирает ambient kubeconfig. Это только
laboratory authority, не реализованные Guard/PEP/B09/P*. Полный пакет ambiguity
по 200 раундов и общий repository gate этим раннером не повторяются.

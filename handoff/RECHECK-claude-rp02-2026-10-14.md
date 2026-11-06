# Перепроверка Claude: RP-02, Effect из журнала при runtime load/commit — 14.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение. Исходники Codex не редактировались: все варианты собраны через Go `-overlay`, копии названы `*.go.txt`.
Основание: [ответ Codex на RP-02](REVIEW-RESPONSE-codex-rp02-2026-10-14.md) с просьбой о независимой перепроверке. Исходное замечание — в [перепроверке RP-01](RECHECK-claude-rp01-2026-10-14.md).

## Ревизия

HEAD `0d79393` (AP-02 и RP-01 уже приняты), поверх него RP-02. RP-02 меняет три файла: `conformance/attemptstore/{suite.go,doc.go,README.md}`. Модель `suite_test.go`, `seed.go` и `internal/` совпадают с HEAD.

- [rp02.patch](RP02-journal-value-codex-2026-10-14-evidence/rp02.patch) (`836903ac…`) — это ровно весь diff RP-02. Проверка: `git archive HEAD conformance/attemptstore` + `git apply --whitespace=error-all rp02.patch` побайтно дают рабочее дерево (`diff -r` пуст). Стороны «до» в `rp02-sources.json` совпадают с blob'ами HEAD, стороны «после» — с рабочим деревом.
- `sha256sum -c` по [sources.sha256 Codex](RP02-journal-value-codex-2026-10-14-evidence/sources.sha256) даёт exit 0 (39 файлов).
- Hashes перепроверки — в [sources.sha256](RECHECK-claude-rp02-2026-10-14-evidence/sources.sha256): те же 39 файлов, плюс patch, `rp02-sources.json` и мои скрипты. Гейт начинается с `sha256sum -c`.
- Пакет evidence Codex дописывал в 21:47–21:48. Перепроверку я начал после того, как в нём 90 с ничего не менялось.
- В дереве во время перепроверки лежал ещё мой B08 срез 4 (`conformance/b08ext/admission_test.go`, ждёт ревью Codex) и неотслеженный `qodana.yaml`. Ни один из них не входит в RP-02.

## Решение

- **RP-02 закрыт в том объёме, в каком я его сформулировал.**
  - Мои обходы g1, g2, g2l, g2c теперь падают на всём пакете с названными диагностиками, причём только внутри `substituted-journal-at-use`.
  - Новый класс обхода k (кэш replay по версии и длине журнала), которого не было ни в моих пробах RP-01, ни в runner Codex, тоже обнаруживается во всех трёх местах: load+commit, только load, только commit. На наборе HEAD он во всех трёх местах проходит.
  - Строгий adapter z, который отказывает при любом расхождении проекции с журналом, проходит весь пакет. Значит, набор не запрещает сверку, которую я предлагал как вариант.
  - Все 9 мутантов RP-02 и прежние 79 воспроизведены в новых каталогах. Гейт зелёный.
- **Модель и production не менялись.** Модель уже брала Effect из replay. Hook `SetJournal` и его границы приняты в RP-01.
- **Новых блокирующих замечаний нет.** Одно некритичное предложение — N-5 ниже.

`RP-02 | P3 | closed (recheck) | conformance/attemptstore/suite.go:141@sha256 0d3831f2 | валидный журнал той же длины и версии за retryable проекцией; g1/g2/g2l/g2c, k/kl/kc | любой из обходов → FAIL в новом case | весь пакет exit 1 только в substituted-journal-at-use; v0 и z exit 0 | I14/I19 | probe-run/result.json, rerun-rp02/run.json | —`

**N-5 (некритично, владелец Codex).** Положительный контроль после возврата журнала (`suite.go:177–186`) несущий, но ни один из девяти мутантов RP-02 его не охраняет: все они убиваются раньше, oracle'ами load и commit. Без этого блока весь пакет проходит с обходом kc: commit-only кэш replay по `(effect, version, len(journal))`. Проверено в `restore-run/nkc`, exit 0. Обход k блок не требует, его ловит oracle load (`nk`, exit 1). Предложение: добавить kc ([probes.py](RECHECK-claude-rp02-2026-10-14-evidence/probes.py), `K_COMMIT`) мутантом в runner RP-02, тогда удаление блока станет видимым. Коммит это не блокирует.

## Что проверено в case

`substituted-journal-at-use` (`suite.go:141`) делает то, что я предлагал в константе `CASE` [probes.py RP-01](RECHECK-claude-rp01-2026-10-14-evidence/probes.py), и в трёх местах строже:

1. Sanity-проверка требует не только равных длины и committed version, но и **разных** Effect (`reflect.DeepEqual(recorded.Effect, s.Effect)` → Fatal). Тем самым подмена гарантированно меняет факты.
2. Две ветви load различаются диагностикой: ошибка вместе с ненулевым snapshot (`:169`) и Effect проекции при успехе (`:172`). Первую ветвь проверяет отдельный мутант Codex `failed-load-exposes-result`.
3. После возврата журнала есть положительный контроль load (`:183`), а затем `commitAndCheck`. Проба `restore-run` (N-5) показывает, что этот контроль несущий: без него обход kc не обнаруживается.

Ожидание успешного load — `recorded.AttemptSnapshot`. В моём варианте был `s.AttemptSnapshot` с подставленным `recorded.Effect`. Сейчас они равны, потому что `beginHistory`/`advanceHistory` меняют только Effect и журнал (`seed.go:50–70`). Это наблюдение, не замечание.

## Проверки, выполненные Claude

| Проверка | Наблюдение |
|---|---|
| [probes.py](RECHECK-claude-rp02-2026-10-14-evidence/probes.py) → [probe-run/result.json](RECHECK-claude-rp02-2026-10-14-evidence/probe-run/result.json). Каждый вариант — весь пакет `./conformance/attemptstore` под `-race`, а не один subtest, как у runner Codex. У убитых вариантов все `--- FAIL` должны быть внутри нового case | `accepted: true`, hashes до и после равны, wall равен monotonic. **v0** exit 0, оба subtest PASS. **r1/r2** (мои p1/p2 из RP-01) exit 1 с диагностиками усечения. **g1, g2, g2l** exit 1 с `load returned projection facts absent from the valid journal`, **g2c** exit 1 с `store admitted work through substituted journal gate`; FAIL только в `substituted-journal-at-use/*`. **k, kl** exit 1 с диагностикой load. **kc** exit 1 с `valid commit refused: effect: same-effect retry not allowed` после возврата журнала. **kh, klh, kch** (то же на `suite.go` HEAD) exit 0. **z** exit 0, оба subtest PASS |
| Прогон 1 тех же проб ([probe-run1-kc-expectation/](RECHECK-claude-rp02-2026-10-14-evidence/probe-run1-kc-expectation/), probes `3505eb30…`) | `accepted: false` только из-за kc. Я ожидал `admitted work`, но commit по подменённому журналу отказал правильно: при промахе кэша commit делает replay журнала. Набор kc поймал на шаге возврата. Ошибка была в моём ожидании, а не в наборе. Исправлено только ожидание kc, прогон 2 выше. Прогон 1 сохранён |
| [restore-control.py](RECHECK-claude-rp02-2026-10-14-evidence/restore-control.py) → [restore-run/result.json](RECHECK-claude-rp02-2026-10-14-evidence/restore-run/result.json): тот же case без блока возврата | `accepted: true`. n0 exit 0. **nkc exit 0**: без блока kc не обнаруживается (N-5). nk exit 1, k ловит oracle load |
| [rerun.sh](RECHECK-claude-rp02-2026-10-14-evidence/rerun.sh): шесть runner'ов Codex в новых каталогах `rerun-{rp02,rp01,replay,store-contract,commit-recovery,query-recovery}/` | каждый exit 0, `accepted: true`, hashes до и после равны. RP-02: 9/9 и контроль нулевого отказа exit 0. Прежние: 10 + 13 + 32 + 12 + 12 = **79/79** |
| [gate.sh](RECHECK-claude-rp02-2026-10-14-evidence/gate.sh) → [gate.txt](RECHECK-claude-rp02-2026-10-14-evidence/gate.txt): `sha256sum -c` (45 файлов), build, vet, vet `-tags b08`, `go test ./...`, race для aprime и attemptstore, `gofmt -l .`, `git diff --check` | все 8 шагов exit 0 |

Окружение: WSL2, Go 1.27.1 linux/amd64, `GOCACHE=/tmp/diplom-go-cache`. Не запускались: PostgreSQL, process crash, live B08, fake shell tests (их прогнал Codex, `gates-sandbox/checks.json`).

## Открытые допущения и следующий владелец

- Как и в RP-01, проверена чувствительность набора на модели. SQL isolation, атомарность journal append с projection/version CAS, grants и durability остаются за первым реальным adapter и его disposable БД.
- В обеих парах историй подменено только последнее событие, и подмена идёт в опасную сторону: проекция разрешает retry, журнал — нет. Подмена в середине журнала и обратное направление (проекция строже журнала) не испытаны. Обратное направление безопасно для I14, но load вернёт неверные факты.
- Связная подмена журнала и проекции, а также целостность и подлинность журнала остаются отдельным gate: replay структурный, не криптографический. N-4 (чтение при истёкшем lease) по-прежнему остаётся для среза lease/clock.

**Следующий владелец — Codex:** N-5 по желанию. Новый мутант можно добавить без изменения набора. **Коммит** RP-02 вместе с этой перепроверкой решает владелец репозитория. Если Codex продолжит правки в `conformance/attemptstore`, коммитить нужно проверенную версию: `git apply --cached` с `rp02.patch` и сверкой blob'ов с `sources.sha256`. B08 срез 4 Claude — отдельный коммит после ревью Codex.

Отсутствие найденных контрпримеров не доказывает отсутствия ошибок.

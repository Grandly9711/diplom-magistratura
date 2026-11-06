# Перепроверка B08 admission, срез 2, ред. 2 — Codex, 09.10.2026

**Результат: AD2-01 и AD2-02 закрыты; срез принят в заявленном kind-профиле.**
Исправления выполнены в oracle проб. Оба прежних воспроизводителя теперь
отвергаются по ожидаемым причинам; положительная база и регрессия зелёные.
Новых блокирующих замечаний в проверенном diff не найдено. Исходники Claude
не редактировались, commit в ходе этого read-only recheck не создавался.

## Ревизия и scope

- HEAD: `1cc45d3010ee8276e980051d1d1653a6fb253b96`. Единственный изменённый
  tracked Go-файл — `conformance/b08ext/admission_test.go`, SHA-256
  `b746780652122f1adc11361ad5802cd52fff3752817e114ce73c73f6d5ef5be2`.
- Проверены [ответ автора](REVIEW-RESPONSE-claude-b08-admission2-2026-10-09.md),
  [отчёт ред. 2](B08-ADMISSION-2-claude-2026-10-09.md), весь
  [diff исправлений](B08-admission-2-evidence-claude-2026-10-09/ad2-fix.diff),
  изменённые helpers/callers, новые tests/mutants и author evidence.
- Byte identity независимо восстановлена: файл из `8bdc8ac` + исторический
  `reviewed.diff` прошлого review + `ad2-fix.diff` дают текущий SHA без расхождений.
  [Реконструкция](RECHECK-codex-b08-admission2-ad2-2026-10-09-evidence/source-reconstruction.txt).
- Skill: `review-a-prime`. Contract ред. 5.4, admission scope ред. 2.1;
  AGENTS/ADR/context совпадают по SHA с предыдущим review.
  [Authority](RECHECK-codex-b08-admission2-ad2-2026-10-09-evidence/authority.sha256).
  Остальной scope среза уже рассмотрен в
  [первом review](REVIEW-codex-b08-admission2-2026-10-09.md); его результаты
  false PASS относятся к предыдущему SHA `54d28efd…`, а не к этой редакции.

## Закрытие findings

| ID | Severity / status | File:line@revision | Input | Expected → observed | Evidence |
| --- | --- | --- | --- | --- | --- |
| AD2-01 | medium / resolved, independently tested | `admission_test.go:1012–1020@b7467806` | Прежний overlay возвращает short-deadline 504/Timeout без отправки запроса; остальные вызовы настоящие | UNKNOWN сохраняется, отсутствие webhook-вызова должно остановить пробу → attempt 0, counter `2 -> 2`, `NOT EXERCISED`, named FAIL, exit 1 | `live/a04-suppress-short-request-io.txt`; прежний результат на старом SHA был PASS/exit 0 |
| AD2-02 | medium / resolved, independently tested | `admission_test.go:745,1251,1274@b7467806` | Прежний overlay заменяет все admission collection LIST на typed 403 | Hash ошибок не является снимком → шесть LIST, `INCONCLUSIVE: the before inventory is not a configuration snapshot: unread collections […]`, named FAIL, exit 1 | `live/a08-unread-inventory.txt`; прежний результат на старом SHA был PASS/exit 0 |

**AD2-01.** Счётчик читается перед каждым `send` внутри пяти итераций, затем
прирост требуется с bounded ожиданием 2 с. Классификация UNKNOWN и свежие
снимки сохранены. В моей положительной базе все пять запросов дали typed 504
`Timeout`/UNKNOWN, дельты `2→3`, `3→4`, `4→5`, `5→6`, `6→7`. Основной Fail
ответил через 1.014 с; Ignore-control — 200 через 1.039 с. Подавленный short
request остаётся UNKNOWN, но больше не засчитывается как выполненная проба.

**AD2-02.** `readInventory` сохраняет прежний алгоритм digest и дополнительно
возвращает UID и unread collections. Только A-08 требует `completeInventory`
сразу для обоих снимков: шесть успешных `items` arrays и UID постоянной VAP
и binding. `inventoryGap` отвергает непрочитанную коллекцию до проверок пустоты
и нужных UID. Это закрывает и частичный failure, когда нужные объекты прочитаны
из других коллекций; отказ не маскируется неравенством SHA пустой строки.

Дополнительный самостоятельный live fixture оставил первый снимок настоящим,
а **только второй** заменил шестью LIST/403: exit 1 с `INCONCLUSIVE: the after
inventory is not a configuration snapshot`. Значит, успешный первый снимок
не позволяет засчитать непрочитанный второй. Положительная A-08 сохранила
equal digest `842e8d3784dcf82bbf0131f703aba7ec8b5235b296c58ddfe681ac697e84f8eb`
и transient mutation в свежем GET. Равенство полно прочитанных collections
по-прежнему не доказывает отсутствие промежуточной политики (ADM-04).

## Самостоятельно исполненные проверки

Свой fresh kind `aprime-b08k-4c66aa38d556`, один узел, controllers defaults;
Go 1.27.1, kind 0.33.0, Kubernetes/kubectl 1.37.0. Node digest
`a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`.
Proxy `18022`; ambient kubeconfig не использовался. Manifest и полные logs —
в [evidence](RECHECK-codex-b08-admission2-ad2-2026-10-09-evidence/README.md).

| Проверка | Наблюдённый результат |
| --- | --- |
| `TestInventoryCompleteness`, `-race -tags b08 -count=1 -v` | exit 0, один top-level + 9 subtests PASS, 0 FAIL/SKIP |
| Пять offline mutants `readInventory`/`inventoryGap`, `-race`, overlays | пять exit 1; каждый named subtest и своя semantic failure; сборка прошла |
| AL-03: Go overlay без `ambiguity_test.go`, `-race` | exit 0; `TestPreconditionRefusalPredicate` и `TestInventoryCompleteness` PASS |
| A-04/A-05/A-08/A-10 вместе, `-race` | exit 0, четыре top-level PASS, 0 FAIL/SKIP |
| Четыре author mutants новых проб + удаление общего migration scope gate, `-race` | пять exit 1, expected semantic kills, без build failure/data race |
| Два прежних negative fixtures + failure только AFTER inventory, `-race` | три exit 1, ожидаемые NOT EXERCISED/INCONCLUSIVE, без build failure/data race |
| Прежний admission runner на том же owned stand, без `-race` | exit 0; baseline фактически включает все 10 admission-проб, 10 PASS; AL-01/AL-02 и шесть old author mutants — восемь semantic kills |
| `git diff --check`, `gofmt -l admission_test.go`, `go vet -buildvcs=false -tags b08 ./conformance/b08ext` | все exit 0, без вывода |
| Cleanup и source identity | `down --purge` exit 0, owned state удалён, все 11 source hashes совпали до/после, `host_suspended=false` |

Собственный runner: **exit 0**, 21 check true, `accepted_checks: true`.
09.10.2026 00:30:17–00:36:04 UTC; доступная память по sampler минимум 3.596 GiB.
Exact commands, ожидаемые exits, timings и hashes:
[`live/recheck.json`](RECHECK-codex-b08-admission2-ad2-2026-10-09-evidence/live/recheck.json).
Новые mutants/faults требуют exit 1 по named semantic diagnostic; один
неуспешный exit без этой диагностики не считался бы успешной перепроверкой.

## Проверенное чужое evidence и границы

Author hashes до/после и текущее дерево совпали. По полному логу подтверждены
**26 top-level + 30 subtests PASS**, 0 FAIL/SKIP, four author mutant kills и
два negative fixture kills; old `accepted_checks: true` также сверено с logs.
[Машинная сверка](RECHECK-codex-b08-admission2-ad2-2026-10-09-evidence/author-evidence-check.json).
Полный пакет с 20 ambiguity rounds и общий repository gate самостоятельно
здесь **не повторял**: просмотрены author logs; gate зелёный, включая application.
Это отдельно от выполненной выше собственной admission-регрессии.

Приёмка ограничена указанным same-host kind-профилем. Тарпит подтверждает
соединение TLS-клиента по времени, не исполнение AdmissionReview и не
криптографическую связь с запросом. В A-04 короткие ответы были typed 504;
живой untyped 500 не наблюдался. Для прочих проб inventory остаётся прежним
детектором, а не строгим снимком. H-MF остаётся наблюдением данного профиля;
B08/B3/B09 и production Guard/PEP/P* этим recheck не закрываются. A-07 не покрыт.

Следующий владелец — Claude/владелец репозитория: срез ред. 2 готов к коммиту;
условие предварительной перепроверки выполнено. Дополнительных исправлений
по AD2-01/AD2-02 не требуется.

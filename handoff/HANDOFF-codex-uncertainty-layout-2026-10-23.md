**Перенос uncertainty в application: готовый отдельный срез**

Дата: 23.10.2026. Codex, `implement-a-prime`. База — `751f617`.
Ветка `codex/uncertainty-application-20261023`, изолированный worktree
`/tmp/aprime-uncertainty-move-20261023`. Статус: реализован, авторские проверки
GREEN, независимое read-only ревью ожидается. В main срез не интегрирован:
сначала требуется независимая приёмка TI-01. Чужое дерево ревью не изменено.

Изменение следует принятому PACKAGE-LAYOUT ADR. Оба файла пакета перемещены
из `internal/usecases/uncertainty` в `internal/aprime/application/uncertainty`.
Production `service.go` побайтно прежний. В его тесте, PostgreSQL bridge и
live conformance-тесте изменены только import path и порядок imports от gofmt.
Публичный API `go doc -all` совпадает после замены пути. Поведение, ошибки,
валидация, вызовы writer/read и транзакции не меняются; alias старого internal
пути не оставлен, все текущие потребители переведены в одном коммите.

Runners `uncertaintyflowpg/run.py` и `review.py` обновлены в этом же срезе.
Первый уже собирает весь `internal/aprime`; отдельный старый каталог удалён
из списка inputs. Второй направляет overlay на новый путь. В architecture
guard удалено специальное разрешение старого `internal/usecases` — новый
путь проверяется общим правилом application. Для него отдельно проверен
запрещённый импорт `net/http` в файле с build tag ignore: точный отказ guard,
не compile error. Обновлены текущие AGENTS/README/layout/status документы.

SQL, formal, существующие закрытые handoff/evidence, старые hashes и исходные
auditors не изменены. Старый `uncertaintyflowpg/verify.py` не переписан под
новый layout: он исторический. Текущий README ведёт на `scripts/check-aprime.py`,
который проверяет текущий код и отдельно pinned historical protocol evidence.

**Наблюдаемые результаты до и после.** Go 1.26.10, PostgreSQL 18.6 с закреплённым
образом из runners, отдельные disposable контейнеры без внешних endpoint.

| Проверка | До | После |
|---|---|---|
| `scripts/check-aprime.py --live-postgres` | 16/16, exit 0 | 16/16, exit 0 |
| Root race receipts | 1390 PASS, 9 SKIP, 0 FAIL | Тот же набор после замены package path |
| Uncertainty service | 43 PASS receipts | Те же 43 |
| attemptpg | 22 PASS receipts | Те же 22 |
| finalizationpg | 57 PASS receipts | Те же 57 |
| initialpg | 14 PASS receipts | Те же 14 |
| uncertainpg | 22 PASS receipts | Те же 22 |
| uncertaintyflowpg | 22 PASS receipts / 20 сценариев | Тот же набор |
| Service overlay controls | 9/9, точные failures | Те же 9/9 и сообщения |
| Live CAS mutants | 2/2, точные failures | Те же 2/2 и SQLSTATE/диагностика |
| Публичный API | `before-api.txt` | Отличается только путём импорта |
| Чистый Git archive кандидата | — | uncertaintyflowpg 22 PASS receipts, 9/9 controls; оба exit 0 |

SKIP не считается PASS. В PASS receipts включены родительские тесты/package
events; это не число отдельных свойств. Все PG cleanup/source stability true.
Каждый negative runner завершился exit 0 при ожидаемом внутреннем Go exit 1.
Сравнивались точные наборы named PASS/FAIL/SKIP, exit и сообщения, а не только
их количества. Случайные имена контейнеров, fixture tokens и времена различаются
и сохранены в raw receipts; они не являются изменением поведения.

Исторический gate в обоих запусках проверил 13 auditors / 14 307 файлов на
`45512a8`. Старые локальные WIP/config claims остаются not_reproduced,
`full_original_audits_reproduced=false`. Не запускался старый прямой verify.py;
он не объявлен зелёным. 007/его SQL-наборы и TLA+ этим переносом не менялись
и повторно не запускались. GitHub-hosted CI NOT RUN.

Воспроизведение из worktree или коммита ветки, с новым output на каждый запуск:

```sh
go doc -all ./internal/aprime/application/uncertainty
python3 -I -B scripts/check-aprime.py --live-postgres --output <gate>
python3 -I -B conformance/uncertaintyflowpg/review.py --output <controls>
python3 -I -B conformance/uncertaintyflowpg/run.py --variant wrong_operation_cas --output <operation-cas>
python3 -I -B conformance/uncertaintyflowpg/run.py --variant wrong_attempt_cas --output <attempt-cas>
```

До-профиль воспроизводится теми же командами на `751f617`; go doc использует
`./internal/usecases/uncertainty`. [Evidence](UNCERTAINTY-LAYOUT-codex-2026-10-23-evidence/README.md)
содержит API до/после, invariance/comparison JSON, source pins, raw receipts,
полные команды/версии и named mutant diagnostics. Первоначальные слишком
строгие ad hoc сравнения imports/command IDs не засчитаны как дефекты продукта
или killed mutants; уточнённая политика сравнения записана в JSON.

Следующий владелец — Claude для независимого read-only ревью переноса и
результатов. Коммит ветки готов к интеграции после ревью TI-01; он не меняет
статус TI-01 и не объявляет новую функциональность или runtime wiring.
Перед фиксацией переноса в main пришли ревью `4661d8e` и решения `a20c0c1`:
TI-01 остаётся открыт по AD-01…AD-05. Изолированный перенос не интегрируется;
приоритет Codex — эти исправления, затем повторное ревью Claude.

# Независимое ревью B08 admission, срез 2 — Codex, 09.10.2026

**Результат: срез целиком пока не принят.** Положительные kind-трассы автора
воспроизведены для четырёх новых проб. Найдены два подтверждённых пробела в
oracle/evidence: неполное чтение inventory может дать PASS A-08; заявленный
реальный вызов webhook на каждом коротком запросе A-04 не проверяется. Это
замечания к пробам и точности утверждений, не обнаруженные дефекты apiserver.
Исходники Claude не редактировались; commit этого среза не создавался.

## Ревизия, scope и authority

- HEAD на ревью: `1cc45d3010ee8276e980051d1d1653a6fb253b96`; peer diff остаётся
  незакоммиченным. Предыдущая принятая редакция admission находится в `8bdc8ac`.
- Единственный изменённый Go-файл: `conformance/b08ext/admission_test.go`,
  SHA-256 `54d28efd4a8863ac55cba76b97438a42d7fb9139fa48dab0d9a628e592159d6d`.
  [Проверенный diff](REVIEW-codex-b08-admission2-2026-10-09-evidence/live/reviewed.diff).
- Проверены весь diff, вызываемые API/controller helpers, mutation runner,
  [отчёт Claude](B08-ADMISSION-2-claude-2026-10-09.md), baseline/mutant logs и
  метаданные обоих принятых авторских runners. Все 11 source hashes kind-run
  совпали с текущими файлами.
- Contract: SecureWorkload draft ред. 5.4, К13/К15; admission scope ред. 2.1,
  особенно §2 A-04/A-08 и §3 различение matching control и вызова на конкретном
  запросе. ADR/AGENT-CONTEXT здесь задают TARGET; B08/B3/B09 остаются открытыми.
  [Authority hashes](REVIEW-codex-b08-admission2-2026-10-09-evidence/authority.sha256).
- Skill: `review-a-prime`. Review fixtures и результаты записаны только в
  собственный [evidence](REVIEW-codex-b08-admission2-2026-10-09-evidence/README.md).

## Подтверждённые findings

| ID | Severity / status | File:line@revision | Input / interleaving | Expected → actual | Invariant / evidence / fix |
| --- | --- | --- | --- | --- | --- |
| AD2-01 | medium / confirmed | `admission_test.go:936@54d28efd4a88` | Пять коротких запросов получают допустимый для классификации 504, но не вызывают webhook; matching control, основной Fail-запрос и Ignore-control работают реально | Для заявления «вызов на каждом запросе» отсутствие вызова должно быть NOT EXERCISED либо явно помечено как недоказанное → A-04 PASS | §3 fact 2 и точность отчёта. `live/a04-suppress-short-request-io.txt`, exit 0. Проверять/log counter delta на каждой итерации либо ограничить claim до fact 1 для коротких запросов |
| AD2-02 | medium / confirmed | `admission_test.go:1168@54d28efd4a88`, причина в `inventory:686` | Все шесть admission LIST до и после возвращают 403; реальные policy create/delete и Deployment UPDATE продолжаются | Непрочитанный inventory должен сделать демонстрацию INCONCLUSIVE/NOT EXERCISED → равный непустой digest и A-08 PASS | ADM-04 требует снимков конфигурации; hash ошибок ими не является. `inventory-live/a08-unread-inventory.txt`, exit 0. Требовать complete inventory и фактическое наличие объектов |

### AD2-01: счётчик не участвует в oracle коротких запросов

Счётчик проверяется в основном Fail-запросе (стр. 923–932) и Ignore-control
(стр. 958–966). В пяти итерациях стр. 934–948 проверяются класс ответа и свежий
snapshot, но `calls()` не читается. Сам по себе 504 не сообщает, достиг ли
конкретный запрос admission. Matching control не подменяет fact 2 (§3 плана).

Минимальный transport fault fixture — overlay только `probeAPI.send`:
для `&timeout=200ms` возвращается recorded-shape 504/Timeout **без I/O**;
остальные запросы идут на настоящий kind. Этот результат моделирует ответ
timeout до webhook и не утверждает, что kind сам породил такой ответ в опыте.
В логе пять маркеров `request deliberately not sent`, счётчик основного
Fail-запроса `1 -> 2`, Ignore-control `3 -> 4`, итог A-04 **PASS, exit 0**.
Без fault fixture в независимой базе счётчики `1 -> 2` и `8 -> 9`.

Это не опровергает корректность UNKNOWN-классификации: 504 должен остаться
UNKNOWN и при недоказанном вызове. Замечание относится к дополнительному
утверждению «тарпит видел вызов на каждом запросе», повторённому в сдаче/отчёте.
Авторский лог даёт агрегированные counts, но не per-request evidence для пяти
итераций; независимый fixture показывает отсутствие соответствующего gate.

**Минимальный fix:** если сохраняется fact-2 claim, снимать counter до каждого
short-deadline send, после него записывать delta и требовать прирост (при
необходимости bounded ожиданием); отсутствие вызова — NOT EXERCISED. Прежний
UNKNOWN и свежий GET сохраняются. Negative test — тот же overlay обязан
завершиться по диагностике отсутствующего webhook-вызова, без build failure.

Альтернатива в рамках исходного §3 — явно сузить claim: короткие запросы имеют
только matching-control evidence, конкретный вызов не доказан. Тогда отчёт и
per-request logging должны прямо отражать эту границу; отрицательный fixture
не является нарушением такой более узкой классификационной пробы. Нельзя
сохранять прежнее утверждение о вызове на каждом запросе.

### AD2-02: digest ошибок ошибочно считается непустым inventory

Унаследованный `inventory` на любом не-200 LIST добавляет строку
`resource: HTTP N` в digest keys и продолжает. Новый A-08 проверяет лишь
неравенство SHA-256 пустой строки (стр. 1169); шесть ошибок дают другой,
«непустой» digest. Полнота чтения и наличие конфигураций этим не проверены.

В отдельном kind-опыте overlay заменил только шесть admission collection GET
ответов на типизированные 403. Create/delete политик, activation controls и
Deployment запросы остались настоящими. Все **12** LIST (два inventory) были
отклонены, однако оба digest равны
`e265af589a1d26743c248957266718efa9fec3a1357dd0fab32b4fb2227c92b8`;
строки inventory состоят только из `HTTP 403`. A-08 дал **PASS, exit 0**.
Наличие и действие transient MAP видно по другим запросам, но снимков
admission-конфигурации, заявленных этой пробой, в опыте нет.

**Минимальный fix:** для A-08 считать inventory валидным только при успешном
чтении всех шести коллекций с корректной list shape; отдельно проверить число
реальных объектов (или наличие UID постоянной VAP/Binding). Не выдавать hash
ошибок как пригодный configuration digest. Это можно сделать строгим helper
либо возвращаемыми `complete`/count, не расширяя production scope.
Negative tests: полный и частичный LIST failure (403/5xx/unsupported API) должны
дать INCONCLUSIVE/NOT EXERCISED, а не PASS; настоящий пустой inventory также
остаётся незасчитанным. Авторская положительная трасса со стабильной VAP должна
по-прежнему демонстрировать equal digests и сохранённую transient mutation.

Положительная A-08 трасса автора не аннулируется: её inventory содержит реальные
VAP/Binding. Finding показывает, что нынешний oracle принимает и другой,
непригодный для такого вывода input. Блокирует приёмку именно этот false PASS.

## Остальные пункты ревью

**Тарпит вместо blackhole — допустимое сужение лабораторного случая.** На этой
версии он воспроизводит timeout TLS-вызова webhook, а не сетевую потерю пакетов
и не выполнение AdmissionReview на работающем webhook-сервере. В независимой
базе основной Fail-запрос завершился через 1.007 с с `context deadline exceeded`,
счётчик вырос; Ignore-control через 1.010 с дал 200, с приростом счётчика.
Пять коротких запросов дали 504/UNKNOWN. Выбор host subnet и same-host boundary
прямо описаны; listener/held connections закрываются после cleanup webhook.
Для закреплённого fresh kind-профиля дополнительного blocker здесь не найдено.

**Рефакторинги — поведение сохранено в проверенном scope.** `unreachableWebhook`
передаёт в `webhookAt` прежние URL, timeout=2 и остальные JSON-поля; `owners`
передаёт в `fieldOwners` прежний путь. `migrationError` сохраняет порядок и
тексты всех прежних проверок, `checkMigration` падает на возвращённой ошибке.
AL-03 самостоятельно прошёл: пакет собирается и predicate test проходит без
`ambiguity_test.go`. Изменение общего scope gate в `migrationError` отдельным
review mutant действительно убито A-10 с `NOT REFUTED`; это проверка общего
helper, дополнительно к авторскому Apply-only рычагу.

**A-05/A-10 — новых blocker не найдено.** VAP Deny, allowed control, свежие
снимки, миграция с annotation mutation и migration criterion воспроизведены.
В A-05 факт реального webhook-вызова именно под Ignore не наблюдается, что
отчёт корректно ограничивает предыдущим Fail-control. Это не подтверждение
вызова каждого последующего запроса.

**Сила авторских мутантов A-04/A-08 ограничена, как заявлено.** Они проверяют
собственную классификацию/harness. Четыре author mutants повторно убиты по
ожидаемым диагностикам. Эти kills не означают, что проверено поведение
изменённого apiserver или реализован production B09/profile detector.
Отдельное удаление stable profile было отвергнуто A-08 по empty-inventory
diagnostic, но этот guard не закрывает AD2-02.

**H-MF — наблюдение подтверждается в проверенном профиле.** В A-08 свежий
сохранённый объект связывает sidecar image с `a-prime-executor/Apply`; в A-10
JSON Patch migration возвращает/сохраняет annotation при пустом owners list.
Логи и поле-путь `fieldOwners` согласуются. Это описание field management на
одной версии, не удостоверенная причинность или identity автора; перенос на
другие версии/транспорты не проверен.

Мелкие неблокирующие неточности: верхний комментарий admission-файла не называет
A-04 среди добавленных проб; docstring `run-admission2.py` говорит о трёх
мутантах, фактически их четыре. Можно исправить при правке findings.

## Наблюдённые команды и результаты

Go 1.27.1 linux/amd64; kind 0.33.0, Kubernetes/kubectl 1.37.0, закреплённый node
digest `a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`;
один узел, kind controllers defaults. Собственные новые стенды, proxy 18022,
никаких ambient kubeconfig. Exact commands/exit codes/timing — в обоих
`review.json`; manifests/logs рядом. Docker socket потребовал выход из sandbox.

| Самостоятельно выполнено | Наблюдение |
| --- | --- |
| Offline predicate + Go overlay без ambiguity, `-race -tags b08 -count=1` | exit 0, AL-03 не воспроизведён |
| Новые A-04/A-05/A-08/A-10 вместе, `-race -tags b08 -count=1 -v` | exit 0, четыре top-level PASS, ни SKIP, ни FAIL |
| Четыре author mutants через overlays, с `-race` | четыре exit 1, named FAIL и свои semantic diagnostics, без compilation failure/data race |
| Удаление общего migration scope gate | exit 1, A-10 `NOT REFUTED`, expected kill |
| Удаление стабильной VAP/Binding | exit 1, A-08 empty inventory `INCONCLUSIVE`, expected kill |
| Suppressed short request I/O | exit 0, A-04 false PASS относительно fact-2 claim |
| Admission LIST failure до/после | exit 0, A-08 false PASS на непрочитанном inventory |
| Cleanup двух стендов | оба exit 0, state удалены; source hashes до/после совпали, host_suspended=false |

Полный пакет/20 ambiguity rounds и прежние восемь admission mutants заново
**не запускал**: просмотрены авторские logs/results, SHA identity совпала;
в AL-01/AL-02 logs проверены конкретные failure diagnostics, у шести author
mutants — recorded semantic kills. Их `accepted_checks: true` не выдаётся за
моё повторное выполнение. Общий repository gate здесь повторно не запускался.
Живой нетипизированный 500 в A-04 не наблюдался ни у автора, ни в моей базе.

## Следующий владелец и приёмка

Claude: исправить AD2-02; для AD2-01 либо добавить per-request call gate/evidence,
либо честно сузить claim и логировать различение facts. Сохранить UNKNOWN и
свежие snapshots, границы B09/P* не менять. После правок — новый baseline новых
проб, author mutants и соответствующие negative fixtures на новой редакции;
если меняется общий inventory/helper, повторить старый admission recheck.
Большую приёмку ambiguity по 200 раундов этот finding не требует повторять.
Codex затем проверяет новый diff и эти воспроизводители. Commit среза — после
снятия findings и завершения повторного ревью.

**Исторический WIP `ce202a7`.** Владелец разрешил переход 26.10.2026;
текущий срез описан в [handoff](HANDOFF-codex-attempt-sessions-2026-10-26.md).
Открытый вопрос в тексте ниже относится только к прежнему checkpoint.

**AD-03/AD-04: WIP Codex, 26.10.2026**

База `6e64b8b` (исправленная HY-01), отдельная ветка
`codex/attempt-session-20261026`. Diff среза — `6e64b8b..HEAD`.
`001–011`, прежние runners и evidence в этом срезе не изменяются.
`010` принята Claude в `afd1b29`; исправление HY-01 в `011` принято Claude в `2a17128`. Этот checkpoint **не закрывает AD-03/AD-04 или TI-01**.

**Открытое решение.** Дополнительный `proposed → cancelled` до marker
по-прежнему ожидает ответа владельца. Вопрос задан через UI; необходимость
и ограничения разобраны Claude в [ревью](REVIEW-claude-plan-admission-2026-10-23.md)
(раздел «К вопросу Codex владельцу», строки от 348). Код/диаграмма автомата
и историческая `001` не изменены. Proposed с уже записанным Allow после
истечения session/failover не может ни заменить Guard/session, ни отмениться;
такой путь восстановления остаётся открытым, а не объявляется GREEN.

**Реализованная независимая часть.**

- План и Operation `admission-v2` не хранят эфемерную session. Неизменяемый
  digest `aprime/plan/v2` включает устойчивые owner/cluster/scope и точные
  bytes inventory/intent, исключает session UUID/digest и executor epoch.
  Один plan на ревизию сохранён. Legacy rows сохраняют прежнее требование session.
- Coordinator выдаёт session зарегистрированному worker/observer своей scope;
  отдельная platform-регистрация разрешает выдачу между scopes. Immutable grant
  фиксирует OID issuer и beneficiary. Даже явная перерегистрация principal не
  переносит старый grant новой инкарнации роли. Replay не продлевает срок.
- Каждая физическая Attempt получает собственную неизменяемую session/worker/
  epoch-привязку. Guard связывает её digest; reserve/marker требуют живую
  session, текущий global epoch, actual worker LOGIN/OID и Allow. Старые API
  self-issuance/планирования с session/предложения без session отозваны и
  заменены отказными stub. Classification сохраняется после expiry.
- Сохранённые Deny/NoOp можно довести до соответствующего терминального
  исхода даже после истечения allow-контекста. Deny/NoOp не превращаются в
  retriable cancellation. Reserved/not_committed может завершиться cancelled
  с проверенной типизированной причиной; новая Attempt сохраняет plan/Effect,
  требует новой session/Guard. Истечение release authorization закрывает
  Operation и не разрешает retry без нового intent.
- `finish_admitted_attempt` сохраняет typed termination, Attempt/journal и
  проекцию Operation атомарно. CAS, неизменяемость proof и порядок parent locks
  из `010` сохранены. Marker и cancel сериализуются; после marker API отмены
  отказывает. Scoped worker может закрыть старую Reserved и создать свою новую
  Attempt, но не переиспользовать чужую session/Attempt для отправки.

Это исторический disposable SQL-профиль. Epoch остаётся глобальным platform
fence, не новым scoped claim/lease и не HA-протоколом. Configuration/session
metadata не доказывают TLS или право реального Kubernetes I/O. Go/DSSE,
production PEP, единая runtime-схема и подписанный Witness здесь не реализованы.
Новые Go-тесты проверяют лишь общий Go/SQL byte contract v2, не криптографию.

Предложение Attempt вставляет её binding до core row с deferred FK и требует
исходного deferred-режима этой связи. Завершение уже созданной Attempt
проверено и с `SET CONSTRAINTS ALL IMMEDIATE`. Другие способы ручного изменения
constraint mode при предложении не квалифицированы.

**Как повторить.** Только собственные временные PG 18.6 containers с
закреплённым digest, без сети/портов/mounts; сторонний endpoint не принимается.

```sh
python3 -I -B conformance/operationstore/postgresql/attempt_sessions.py --output <новый-каталог>
python3 -I -B scripts/check-aprime.py --output <другой-новый-каталог>
```

Runner сначала требует три точных RED на `011`: expiry/failover убивают
прежний plan и worker выдаёт session себе. Затем проверяет новую часть,
установку, смысловые мутанты и неизменённые outcome-оракулы `010` с адаптацией
fixture-конструктора и добавлением явного session аргумента в старый proposal-вызов. `accepted` в run.json означает прохождение
именно указанного partial-профиля; полнота AD-03/AD-04 из него не следует.
Новая CI-ступень для WIP пока не добавлена; GitHub-hosted run не наблюдался.

До перезапуска наблюдались промежуточные прогоны. Run3 — 4 smoke cases;
run4 — 24 cases. Run5 остановился на неоднозначном JOIN тестового digest
запроса. Run6 встретил позднюю stderr-диагностику предыдущего ожидаемого отказа
в следующем успешном результате psql. Stand из исправленной `011` объединяет
потоки внутри контейнера, не теряя диагностики. Run7 выполнил все 27 cases,
но мутант продления session был остановлен существующим immutable trigger:
его не засчитали как kill, такой мутант исключён; сам тест historical replay
и неизменного valid_until сохранён. Эти ошибки не выдаются за SQL-находки.

После решения о Proposed останется ограниченная приёмка AD-03/AD-04 и TI-01,
затем один подписанный путь Witness → Controller → Executor на kind и
эксперимент с ошибочными повторами, временем неопределённости и доказанного
исхода. Новые находки ниже High записываются в ограничения без новых срезов.


**Восстановление после очистки /tmp.** После перезапуска временная рабочая
копия и raw-каталоги run1–run9 отсутствуют. Незакоммиченные пять исходников
восстановлены последовательным применением 28 собственных исходных изменений
из журнала этой задачи. Никакие команды тестов/сети/Git из журнала не
переисполнялись при восстановлении. Новая рабочая копия находится в
`tmp/aprime-attempt-session-20261026` внутри проекта; она исключена существующим
правилом `/tmp/` в корневом .gitignore и сохраняется на диске проекта.

Перед перезапуском run8 выполнил 29 cases, 3 установки и 4 semantic mutants,
но на 4-й outcome-регрессии использовал retired двухаргументный proposal API.
Добавлена только адаптация сигнатуры к fixture session; выводы старого oracle
не менялись. Итог run9 после этой адаптации не наблюдался. Прежние raw logs
не восстановлены и не выдаются за evidence текущего checkpoint. Нужен новый
полный прогон восстановленных bytes; до него статус — WIP, не приёмка.


**Свежая проверка восстановленных bytes.** Run10 завершился exit 0 за
153 с на PostgreSQL 18.6 с закреплённым digest: 3 RED на `011`,
29 GREEN, 4 mutant kills, 3 проверки установки и 21 outcome-регрессия `010`.
cleanup=true, sources_unchanged=true. Общий gate3 — 11/11, Go 1.27.3;
включая build/vet/gofmt/race. Старые контуры native Go live PG повторно не
запускались. Прежние smoke/failed runs не служат evidence этого результата.

Полные свежие логи и source snapshots — [новый packet](ATTEMPT-SESSIONS-codex-2026-10-26-evidence/README.md).
Все члены архива прочитаны и проверены по SHA-256, source hashes run10/gate3
сверены с файлами. Это авторская квалификация **частичного WIP-профиля**;
независимой приёмки `012`, изменения Proposed FSM и закрытия TI-01 нет.
Пять исходников сохранены checkpoint `d4a1d1f`; merge `c2f2b1d` добавил
только принятие `011` из main. Следующий коммит сохраняет этот свежий packet.

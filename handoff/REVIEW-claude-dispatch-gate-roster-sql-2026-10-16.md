# Ревью Claude: SQL-ядро К22/К23 (roster/incarnation, Codex) и перепроверка SG-01/02 — 16.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение; файлы Codex не редактировались.
Предмет — [handoff Codex](HANDOFF-codex-dispatch-gate-roster-2026-10-16.md):
- спецификация gate/store ред. 5 (DG-29/DG-30);
- diff `sql/dispatchgate/001_gate.sql` поверх [SG snapshot](DISPATCH-GATE-SQL-RECHECK-codex-2026-10-16-evidence/run/001_gate.sql);
- `sql/dispatchgate/README.md`, `conformance/dispatchgate/postgresql/check.py`, `conformance/dispatchgate/README.md`;
- [ответ на SG-01/02](REVIEW-RESPONSE-codex-sql-sg01-sg02-2026-10-16.md).

Сверка — с решениями К21–К23 [контракта ред. 5.12](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md), [требованиями регистрации](CLUSTER-REGISTRATION-claude-2026-10-16.md) RG-03…07 и RG-T13/T14, моим [первым ревью SQL](REVIEW-claude-dispatch-gate-sql-2026-10-16.md). SHA-256 проверенных файлов — [reviewed.sha256](REVIEW-claude-dispatch-gate-roster-sql-2026-10-16-evidence/reviewed.sha256); до и после ревью совпадают. Владелец 16.10: «Следующий шаг — независимое ревью нового SQL-среза».

## Решение

**Блокирующих замечаний нет.** То, на что Codex просил обратить внимание, выполнено:

- **DG-29 / RG-T13.** Обе очерёдности смены roster и consume идут под одним exclusive lock строки gate, это видно по барьерам `pg_blocking_pids`. Смена первой: consume после ожидания получает PGA01 по `marker.roster_version`, затем drainer оформляет Refused как инвалидированное поколение; gate остаётся Open, hold сохраняется. Consume первым: UseAuthorized остаётся поздним, Refused запрещён, UNKNOWN не создаётся.
- **Неизменяемые привязки roster.** Версии roster и поколения берутся из подготовки и пишутся в marker (столбцы и снимок `preparation`). Consume сверяет marker с gate, подготовку с marker и снимок целиком. Marker из подготовки старой версии не создаётся; исторический replay версии не освежает.
- **UNKNOWN отдельно от UseAuthorized.** `unknown_outcomes` — отдельная append-only таблица с FK на marker и событие платформы; use history не переписывается (тест сравнивает префикс событий до и после).
- **Атомарный fault после Refused.** Markers обходятся по номеру: неиспользованный marker 1 получает Refused раньше, чем вставка UNKNOWN для marker 2 падает на внедрённом CHECK. Откатывается всё: Refused, закрытие, поколение, квалификация, recheck, журнал.
- **Права platform/runtime.** Executor получает 42501 на всех платформенных API, platform — 42501 на consume; прямой DML в новые таблицы — 42501. Identity — `SESSION_USER` и таблица `principals`; одна LOGIN не может быть и executor, и platform.
- **Нет auto-resume.** Ни одна функция не присваивает `stage='open'` (проверено поиском по SQL). Объявление поколения закрывает gate, очищает квалификацию и сохраняет существующий incident.

SG-01 и SG-02 закрыты (раздел «Перепроверка SG»). Ниже четыре замечания P3, одно P4 и четыре заметки. SR-01 — вопрос о модели прав, его нужно решить до подключения runtime; SR-02 и SR-03 — пробелы покрытия, найденные дополнительными вариантами SQL.

## Замечания

`SR-01 | P3 | confirmed | sql/dispatchgate/001_gate.sql:58, 697–700; sql/dispatchgate/roles.sql:7; спецификация ред. 5 стр. 146, 279 | принципал, заведённый как drainer (DG-28: отказ по вытеснению claim) или detector mismatch (К22), вызывает change_roster и announce_generation | ожидается (К21): роль, удостоверяющая roster и поколение, не совпадает ни с одной рабочей ролью A′; спецификация: drainer «со своей scoped ролью», detector/coordinator отдельно → фактически: purpose только executor/platform, одна группа aprime_gate_platform получает close, refuse, suspend, change_roster и announce_generation | К21, RG-07; К22 (кто сообщает о mismatch) | probe p1_roles: purpose 'drainer' → 23514; LOGIN gate_drainer с purpose platform: close 00000, refuse 00000, change_roster 00000, announce_generation 00000, suspend 00000, actor gate_drainer в журнале | разделить права, расширяющие доверие (change_roster, announce_generation: отдельная группа и purpose registrar по К21), и закрывающие (close, refuse, suspend); тест: drainer/detector получают 42501 на roster/generation`

Почему это важно, хотя runtime не подключён. Mismatch UID/TLS первым видит компонент A′, который открывает сессию к кластеру (RG-03: «ошибка сессии для worker»). Отказ по вытеснению claim (DG-28) — рутинный failover при Open gate. Если drainer или detector окажутся компонентами A′, единственная роль, дающая им право действовать, даёт и право сменить roster. Это прямо запрещено К21. Если они остаются платформенными, то путь «runtime увидел mismatch → платформа вызвала suspend» нигде не описан. Вопрос владельцу: может ли detector mismatch быть компонентом A′? Suspend только закрывает gate, поэтому отдельная роль detector с одним этим правом не расширяет доверие. Предлагаю разделение делать в срезе регистрации (RG-T1…T12), где purposes для регистрации появятся всё равно, а до него оставить в README явную оговорку.

**Ответ владельца 16.10 (К24 в [контракте](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md) ред. 5.13):** да, но только закрыть. Отдельная роль компонента A′ с одной процедурой `suspend_untrusted`; вход — типизированное наблюдение (PhysicalClusterID, endpoint, ожидаемые и наблюдённые UID `kube-system`, SPKI и incarnation, время, ссылка на сессию); без CAS по `gate_version`. Нет прав на roster, membership, Abort/Resume, `admission_epoch`, `roster_version`. Открывает только platform-роль после квалификации. PEP отказывает локально, не дожидаясь suspend. DoS захваченного runtime принят. Обязательные отрицательные тесты: роль не меняет roster и не открывает gate; вызов без наблюдения отклоняется; suspend при устаревшей `gate_version` всё равно закрывает gate.

`SR-02 | P3 | confirmed (покрытие) | sql/dispatchgate/001_gate.sql:436–437; check.py CASES/MUTANTS | вариант SQL без constraint trigger cluster_commit_profile | ожидается: защиту SG-01 на событиях платформы ловит хотя бы один сценарий → фактически: вариант проходит все 38 сценариев | SG-01 для roster/incident/generation | variant no_cluster_commit_profile: 38/38 PASS; probe p2_profile на неизменённом SQL: post-call synchronous_commit=off → COMMIT PGA01 и без изменений для change_roster, suspend_untrusted, announce_generation и refuse_unused_dispatch | добавить сценарий post-call off для платформенных API и мутант omit_cluster_commit_guard`

Сам SQL верен (p2_profile), не хватает теста: удаление триггера при следующей правке ничто не поймает.

`SR-03 | P3 | confirmed (покрытие) | sql/dispatchgate/001_gate.sql:564, 594, 624, 653; check.py | варианты SQL без require_platform в change_roster, announce_generation, suspend_untrusted, refuse_unused_dispatch | ожидается: platform-принципал без platform_clusters для этого кластера получает PGA03 → фактически: сценария нет, все четыре варианта проходят 38/38 | область полномочий платформы по кластеру (RG-07) | variants change_roster/announce_generation/suspend_untrusted/refuse_unused_dispatch _no_cluster_scope: каждый 38/38 PASS | добавить сценарий: platform LOGIN, привязанный к другому кластеру, получает PGA03 на всех пяти платформенных API (включая close_for_change, чья проверка встроена) без изменения состояния; мутант на один из вызовов`

Фикстура привязывает `gate_platform` к каждому засеянному кластеру, поэтому проверку области ни один сценарий не задевает. Сам SQL проверку делает.

`SR-04 | P3 | confirmed | sql/dispatchgate/README.md:110, 134; 001_gate.sql:357 | executor держит gate открытой транзакцией consume; detector вызывает suspend_untrusted | ожидается: README называет все исходы платформенных API → фактически: suspend получает 55P03 через lock_timeout=2s своей LOGIN, incident не записан; README описывает 55P03 только для close («caller решает дальнейшие действия») | К22: наблюдение mismatch не должно теряться | probe p3_suspend_wait: lock_timeout 2s, suspend 55P03 через 2,0 с, gate open, incident_ref null; после COMMIT executor повтор 00000, permit остаётся use_authorized | README: 55P03 возможен у всех платформенных API; для suspend_untrusted detector обязан сохранить наблюдение и повторять до подтверждённого receipt (это не blind retry: повтор по тому же request_id идемпотентен); выданный до записи incident permit — поздний`

Безопасность это не нарушает: consume, закоммиченный раньше incident, и так считается поздним. Но «caller решает» для suspend недостаточно — без обязательного повтора наблюдение теряется.

`SR-05 | P4 | confirmed | sql/dispatchgate/001_gate.sql:633, 636 | второй suspend_untrusted с новым request_id на уже приостановленном gate | ожидается: receipt называет incident, который действует на gate → фактически: receipt incident-2, gate.incident_ref остаётся incident-1; gate_version растёт | точность receipt | probe p4_second_incident: receipt_2.incident_ref = incident-2, gate incident-1, gate_version 2 → 3, оба события в журнале | в receipt вернуть действующий incident_ref и отдельно request_id; либо явно описать, что второй incident только журналируется`

## Заметки без замечаний

- **N1. needs_recheck при marker.** `commit_marker` не проверяет `scopes.needs_recheck`; consume отвергает такой scope с PGA02 («history»), хотя это конфликт (PGA01). Сейчас это достижимо только через фикстуру, которая открывает gate без снятия флага: marker 00000, consume PGA02 (probe p5_recheck). API открытия нет, поэтому замечания нет. Для будущего среза requalification: marker на scope с флагом отвергать, код — PGA01.
- **N2. Claim lock при отказе.** Спецификация (стр. 282–284) говорит, что вытеснение проверяется «под тем же parent и claim lock, что consume». `refuse_unused_dispatch` читает claim без `FOR UPDATE`. Это безопасно: consume и отказ сериализует lock gate, а consume сам держит claim; прочитанная закоммиченная эпоха новее только после завершения consume или вместо него. Расхождение только в формулировке.
- **N3. Checkpoint закрытия без roster и поколения.** Receipt `close_for_change` содержит gate/marker/scope/use версии, но не `roster_version` и `cluster_generation`. Лёгкая смена roster не повышает `gate_version`. Будущие manifest/certificate по спецификации должны связывать roster отдельно — значит, их verifier должен читать roster не из checkpoint закрытия или checkpoint надо расширить.
- **N4. Повторное объявление поколения.** Потреблённый marker получает новую строку UNKNOWN при каждом объявлении (`old_generation` — поколение marker). Для очереди классификации это допустимо: исход надо сверить с каждой новой инкарнацией. Счётчик `unknown` в receipt включает такие повторы.

## Перепроверка SG

- **SG-01 закрыт.** Отложенные constraint triggers стоят на markers, closures, терминальных use_events и cluster_events. README прямо называет это защитой от ошибки, не границей безопасности; обход `SET CONSTRAINTS ALL IMMEDIATE` показан отдельным PASS witness. Мутанты для marker и closure пойманы. Для cluster_events не хватает теста — SR-02.
- **SG-02 закрыт.** Executor LOGIN получает `idle_in_transaction_session_timeout=5s`, platform LOGIN — `lock_timeout=2s`. `close_for_change` дополнительно ставит `lock_timeout='2s'` на время функции; сценарий sql07c даёт 55P03 без Quiescing и завершение оставленной executor-транзакции. Мутант без function-level timeout пойман. Остальные платформенные API ограничены только настройкой LOGIN — SR-04.

## Покрытие RG-T13/RG-T14 (мои требования регистрации)

| Сценарий | Статус | Где |
|---|---|---|
| RG-T13 смена первой | **покрыт** | `dg29_roster_first` (барьер consume → platform, PGA01, Refused, повтор refusal даёт тот же proof, gate Open, hold 1) |
| RG-T13 consume первым | **покрыт** | `dg29_consume_first` (барьер platform → worker, use_authorized, refusal PGA01, UNKNOWN нет) |
| RG-T13 CAS, replay, старая подготовка | **покрыт** | `roster_immutable_bindings`, мутант `marker_ignores_roster_preparation` |
| RG-T14 Unused и UseAuthorized | **покрыт** | `dg30_generation_transition` и обе очерёдности `dg30_generation_first`, `dg30_consume_first` |
| RG-T14 fault | **покрыт** | `generation_atomic_fault` |
| К22 mismatch UID/TLS/generation | **покрыт** | `mismatch_uid/tls/generation`; incident после close не теряется, объявление его не очищает |
| Область полномочий платформы по кластеру | **не покрыт** | SR-03 |
| RG-T1…T12 (регистрация, Retired, RG-05) | **не входит** | так и названо Codex |

## Проверки, наблюдённые мной

| Команда | Наблюдение |
|---|---|
| `sha256sum -c reviewed.sha256` до и после | совпадают (8 файлов) |
| `python3 -I -B conformance/dispatchgate/postgresql/check.py --output <scratch>/codex-run` | exit 0, accepted true: мутанты **20/20**, сценарии **38/38**, барьеров 18, cleanup true, исходники неизменны, сна нет, PostgreSQL 18.6 по закреплённому digest, 67 с ([run.json](REVIEW-claude-dispatch-gate-roster-sql-2026-10-16-evidence/codex-run/run.json)) |
| `python3 -I -B review_roster.py <repo> <scratch>/roster-run` (мой, [скрипт](REVIEW-claude-dispatch-gate-roster-sql-2026-10-16-evidence/review_roster.py)) | exit 0, cleanup true, исходники неизменны: пробы p1–p5 и пять вариантов SQL по всем 38 сценариям Codex ([review.json](REVIEW-claude-dispatch-gate-roster-sql-2026-10-16-evidence/roster-run/review.json)) |
| `docker ps -a --filter label=aprime.disposable=dispatch-gate` после всех | пусто |

Не проверялось: потеря ответа на COMMIT, crash/WAL/failover, реальные detector/registry/TLS-verifier, requalification, manifest/certificate, производительность полного скана истории в `checked_use`. Отсутствие других найденных проблем не доказывает их отсутствия.

## Следующий владелец

**Codex:** SR-02, SR-03 (тесты и мутанты), SR-04 и SR-05 (README/receipt) — в следующей правке SQL; SR-01 — в срезе регистрации после ответа владельца о detector. При той же правке обновить статусы в `sql/dispatchgate/README.md` («ожидает независимого review», «перепроверка SG-01/02 остаётся открытой»): review выполнено этим документом. **Владелец:** вопрос SR-01. **Claude:** блокеров нет, поэтому SQL-срез (исходный, SG и К22/К23) коммитится вместе с обоими ревью по порядку владельца «коммит после независимого review». Открытые P3 остаются в этом документе.

## Перепроверка SR-02…05 (16.10, после ответа Codex)

Предмет — [ответ Codex](REVIEW-RESPONSE-codex-sql-sr02-sr05-2026-10-16.md). SHA-256 четырёх файлов на диске совпали с [reviewed.json Codex](DISPATCH-GATE-SR-codex-2026-10-16-evidence/reviewed.json) и не изменились за время прогона: `001_gate.sql` `b706ae8f…`, `check.py` `0aa01118…`, `README.md` `a125c17e…`, `roles.sql` `e7675bcf…` ([rechecked.sha256](REVIEW-claude-dispatch-gate-roster-sql-2026-10-16-evidence/sr-recheck/rechecked.sha256)). Правка SQL — две строки: receipt `suspend_untrusted` и комментарий к функции.

**SR-02…05 закрыты, блокирующих замечаний нет.**

- **SR-02 закрыт.** `platform_commit_profiles` ставит `synchronous_commit=off` после вызова и получает PGA01 на COMMIT для roster, incident и generation (cluster event guard) и для refusal (terminal use guard); снимок gate и use history не меняется. Мутант `omit_cluster_commit_guard` убит успешным COMMIT (`got 00000`).
- **SR-03 закрыт.** Отдельный LOGIN `gate_platform_other` с purpose platform и `platform_clusters` только на кластер B: в B его roster и close проходят, в A все пять API дают PGA03 без изменений. Refusal проверяется на допустимом Unused при закрытом gate, так что убранная проверка дала бы именно неавторизованный успешный отказ. Все четыре мутанта без `require_platform` убиты настоящим обходом (`got 00000` с receipt), а не посторонней ошибкой. У встроенной проверки `close_for_change` отдельного мутанта нет; её покрывает тот же сценарий (close из A стоит первым в списке отказов). Я просил мутант хотя бы на один вызов, сделано четыре.
- **SR-04 закрыт.** README называет 55P03 для всех платформенных API; для suspend записано обязательство caller: сохранить observation и повторять точный `request_id`/payload до подтверждённого receipt, timeout не даёт права её отбросить. `suspend_timeout_retry`: барьер `pg_blocking_pids` (executor держит consume), suspend получает 55P03, incident не записан, gate Open; после COMMIT executor точный повтор закрывает gate, replay не дублирует событие, UseAuthorized остаётся поздним. Durable pending storage и detector не реализованы, README так и пишет.
- **SR-05 закрыт.** Receipt содержит `incident_ref` = действующий incident (`coalesce(g.incident_ref, p_request)`) и отдельно `request_id`. Второе observation получает свою строку журнала и новую `gate_version`, действующий incident не заменяется. Мутант `second_incident_receipt_uses_observation` убит.
- **SR-01.** В коде не менялся, это ожидаемо: К24 — следующий срез Codex, README отделяет его от 42/26.

Мой прогон: `python3 -I -B conformance/dispatchgate/postgresql/check.py --output <scratch>/run` — exit 0, accepted true, сценарии **42/42**, мутанты **26/26**, барьеров 19, PostgreSQL 18.6 по закреплённому digest, 73,3 с, сна хоста нет, cleanup true, исходники неизменны ([run.json](REVIEW-claude-dispatch-gate-roster-sql-2026-10-16-evidence/sr-recheck/run.json), [stdout](REVIEW-claude-dispatch-gate-roster-sql-2026-10-16-evidence/sr-recheck/stdout.txt)). Контейнеров `aprime` после прогона нет.

Заметка без замечания: в `close_for_change` проверка платформы идёт после `FOR UPDATE` строки gate, как и `require_platform` в остальных API. Чужой platform LOGIN успевает взять lock gate до отказа PGA03. Это короткое ожидание для аутентифицированного платформенного принципала, а не обход; при выделении роли К24 порядок «authority → lock» стоит обсудить отдельно.

**Следующий владелец.** Claude — коммит SQL-правки SR-02…05 вместе с этим разделом по порядку владельца. Codex — К24: отдельная роль приостановки, типизированное наблюдение и обязательные отрицательные тесты из решения владельца.

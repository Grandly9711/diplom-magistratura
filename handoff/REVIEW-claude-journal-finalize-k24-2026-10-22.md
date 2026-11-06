**Независимое ревью Claude: 002 / 003 / К24 и Go/PG writes — 22.10.2026**

Ревизия: `c04e7ed`, чистый снимок `git archive`. SQL и Go в scope не менялись
с `45512a8`. Применён `review-a-prime`. Ревью read-only: SQL, Go, runners и
прежние evidence не изменены. Воспроизведения лежат в
[evidence](REVIEW-claude-journal-finalize-k24-2026-10-22-evidence/): там скрипты
поверх закоммиченных стендов `finalize.py` и `check_suspender.py`, транскрипты
сессий и `results.json`. Стенд: PostgreSQL 18.6, контейнер
`postgres@sha256:afc7e2d…` без сети, cleanup подтверждён. Запуск:
`python3 -I -B <script> <snapshot> <out>`.

**Оговорка о собственном срезе.** FW-01 и FW-02 проходят через триггер R2
(`effect_attempt_verdict_proof`) из `001`, а это мой срез от 16.10.2026.
Для `failed_no_effect` проверки 003 не применяются, поэтому дефект — моя
недоработка в 001, а не регрессия Codex.

Формат: `ID | severity | status | место@c04e7ed | вход | ожидалось → фактически | инвариант | воспроизведение | исправление`.

**Подтверждённые замечания**

- FW-01 | P1 | confirmed | `sql/operationstore/001_attempt_invariants.sql:125`,
  `003_witness_finalize.sql:185` | observation request и Witness evidence
  выданы, пока Attempt был `proposed`, то есть до dispatch-маркера; затем
  `reserved → executing (may_have_been_sent)` | отказ → (a) `no_effect_proven`
  закрывает Attempt как `failed_no_effect`, и INSERT retry того же Effect
  принимается; (b) `currently_absent` даёт `applied|reconciled_absent`;
  (c) `matches` даёт `applied|succeeded` | I14 (повтор только при доказанном
  отсутствии эффекта **этой** отправки), verdict-specific proof | сценарии
  `pre_dispatch_no_effect_retry`, `pre_dispatch_absence`, `pre_dispatch_match`
  | evidence принимается, только если `r.issued_at` позже перехода в текущее
  состояние: `attempt_transitions.at_time` для `seq = state_version` и
  `to_state` = текущее состояние. В R2 — относительно перехода в
  `executing`/`verifying`/`reconciling`, в 003 — относительно
  `p_expected_state`/`p_expected_version`. Оба времени — серверные
  `statement_timestamp()` одной БД. Дополнительно
  `issue_observation_request` должен отказывать Attempt до отправки.
  Регрессия — эти три сценария с отказом 23514.
- FW-02 | P1 | confirmed | `001:104–134`, `003:185–188` | Witness evidence о
  другом Deployment того же кластера (другой `resource_id`): Controller сам
  выбирает resource при выдаче challenge, а `submit_evidence` сверяет его
  только с request | отказ → `applied|succeeded` в 003 и `failed_no_effect`
  в R2 | доказательство точной цели (`WITNESS-FINALIZATION-STORE-BOUNDARY` §4,
  adversarial case «wrong target») | `foreign_resource`,
  `foreign_resource_no_effect` | в R2 и в 003 соединить
  `effects e ON e.effect_id = a.effect_id` и требовать
  `ve.resource_id = e.resource_id`. Это же проверять в
  `issue_observation_request`. Регрессия — оба сценария с отказом.

**Требуют решения владельца (plausible—needs test)**

- FW-03 | P2 | plausible | `003:206` | `ve.expected_digest = 'desired-v1'`,
  а `effects.target_digest = 'target-v1'`; finalize даёт `succeeded`, и весь
  GREEN-набор 003 проходит при таком расхождении | ожидаемое Witness
  состояние никак не связано с Effect/plan | `foreign_digest` | определить,
  с каким полем Effect/plan сравнивается `expected_digest`, и добавить сравнение
  вместе с отрицательным тестом. Пока соответствие полей не определено, это
  не подтверждённый дефект.
- FW-04 | P2 | plausible | `003:185` | (a) выбрано старое `matches`, хотя
  позже получено `currently_absent` той же попытки; (b) возраст evidence
  превышает `evidence_max_age_ms` (для binding это правило 22.09) → оба
  `applied` | свежесть итогового verdict | `older_selected`, `stale_evidence`
  | принять политику: последний ответ, отсутствие более позднего
  противоречащего ответа и/или окно свежести. Для начальной финализации,
  в отличие от replay, оформить это строкой FZ рядом с FZ-19.

**Не воспроизведено / не дефект**

- FW-05 | — | not a defect | `evidence_signature_valid` (28.09) не проверяет
  `not_after` ключа при использовании (`expired_key` → `applied`). Истечение
  окна не равно отзыву: подпись, проверенная в окне, остаётся верной, а отзыв
  снимает силу через `status`. Предлагаю зафиксировать это явно в комментарии.
- K24-01 | — | not reproduced | `sql/dispatchgate/001_gate.sql:278…654`,
  `002_suspender.sql:104` | гипотеза: API берёт `FOR UPDATE` gate раньше
  проверки `session_user`, поэтому чужой LOGIN мог бы после PGA03 удерживать
  gate другого кластера в незакрытой транзакции | `repro_k24.py`: для
  suspender другого кластера, unmapped suspender и platform другого кластера
  NOWAIT-проба gate даёт `00000` сразу после PGA03, а легитимный suspend
  проходит за ≤0,01 с. Причина: PostgreSQL выполняет `AbortTransaction` при
  ошибке и снимает блокировки до клиентского ROLLBACK. Ограничение: проверены
  только отказы; удержание блокировки успешным собственным вызовом — это
  принятый в К24 DoS.

**002 и Go/PG writes.** У `002` подтверждённых замечаний нет. Есть PK
`(attempt_id, seq)` и FK на Attempt; предшественник проверяется под row lock
UPDATE; у runtime нет DELETE/TRUNCATE (bootstrap 12.09, строка 176). Go-адаптеры
`initialwriter`/`uncertaintywriter`/`uncertaintyport`, сервис
`usecases/uncertainty` и SQL `conformance/{initialattempt,uncertainattempt}/writer.sql`
подтверждённых замечаний не имеют. Профиль транзакции задан до вызова, ошибки
после COMMIT консервативно помечаются `ErrUnconfirmed`, повтора нет, а lease и
CAS перепроверяются после последней DML. Вопрос дизайна (P3): из-за правила
«retired registrations may not» Attempt `executing/may_have_been_sent` на
retired-кластере навсегда остаётся в Executing. Это безопасно, потому что
повтор закрыт, но путь к attention/hold не описан.

**Наблюдавшиеся проверки (чистый снимок `c04e7ed`):**
- `go build`, `go vet`, `gofmt -l`, `go test -race ./...` и govulncheck
  v1.9.0 — exit 0;
- `run.py` для `attemptpg`, `finalizationpg`, `initialpg`, `uncertainpg`,
  `uncertaintyflowpg` — все `accepted: true`, exit 0;
- воспроизведения выше — 9 сценариев 001/003 и 3 сценария К24.

Исторические Python-runners `finalize.py`/`journal.py`/`check_suspender.py`
целиком не перезапускались.

**Не проверено:** криптография (её нет в scope), реальный Witness, потеря
TCP/crash, TLA+, GitHub-hosted CI.

**Следующий владелец.** FW-01/FW-02 в `001` исправляю я (R2 — мой срез), после
согласования с Codex формы общего предиката. Изменения 003 вносит Codex.
FW-03/FW-04 решает владелец. Пока FW-01/FW-02 открыты, заявления «verdict
выводится из доказательства этой попытки» для 001/003 нужно ограничить.

**Дополнение 22.10.** Часть FW-01/FW-02, относящаяся к R2 из `001`, исправлена
аддитивной миграцией `004` ([handoff](HANDOFF-claude-witness-evidence-binding-2026-10-22.md)).
Её ещё должен независимо проверить Codex. Выбранный proof в `003` остаётся открытым.

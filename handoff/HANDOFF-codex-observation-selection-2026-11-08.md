# Typed Observation selection/CAS — 08.11.2026

Codex один, реализация и саморевью по указанию владельца; общий аудит и
независимая приёмка отложены. База `f400b29b`, реализация `9fd7d38f`, self-review fix `7d4996ac`.
Старые evidence, SQL 001–016 и зависимости не менялись.

**TESTED:** actual signed Executor Create → независимый signed Witness GET →
typed observed-current-absence proposal → повторная проверка под PostgreSQL
locks → immutable selection metadata + per-Attempt head/version CAS.
Новая `017` не меняет Attempt/Operation outcome, budgets/holds или binding.
Прежний collection-only запрет terminal finalization сохранён.

[Implementation profile](ADR-2026-11-08-OBSERVATION-SELECTION.md),
[контракт и запуск](../conformance/observationselection/README.md),
[evidence](OBSERVATION-SELECTION-codex-2026-11-08-evidence/README.md).

## Реализация

`application/observationselection` создаёт opaque Proposal только после actual
signature/body/context/freshness проверки через общий observationmatch.Assess.
Kind — `observed_current_absence/v1`; present fields_match/unbound не даёт
такого предложения. Retained Expected/template копируются; публичный Details
не является recording capability. Нулевой proposal отказывает.

`aprime-observation-select` получает строгий отдельный request со stable
SelectionID и CAS Conditions: Attempt state/version, Operation version, current
FenceEpoch и previous SelectionVersion. Controller bootstrap содержит собственный
DB certificate и внешний pinned Witness trust, без Witness/Kube key.

Record начинает новый READ COMMITTED transaction. Adapter загружает locked
snapshot и вызывает настоящее приложение/crypto повторно, сравнивая весь binding
с frozen proposal. Новый pending, invalid и даже новый valid round не подменяет
старый proposal. SQL затем повторяет metadata CAS/ID/digest/freshness проверки.
Parent lock order совпадает с существующими admitted wrappers: head → Operation
→ plan, затем Attempt NO KEY UPDATE → evidence UPDATE → key/trust/store/fence/
epoch SHARE. KEY SHARE от нового issuer не вызывает lock-upgrade deadlock.

Immutable selection event и отдельный per-Attempt selection head/version
фиксируются атомарно. Один expected head допускает только одну запись. Current
coordinator fence/lease отличается от historical Attempt epoch в signed challenge;
новый coordinator может рассматривать старое evidence с новым current epoch pin.
SQL labels не являются криптографией; `valid` не заменяет actual verification,
а новый `invalid` отказывает. Последние сроки key/lease проверяются перед записью.

Receipt подтверждает COMMIT metadata, без terminal verdict или будущей usability.
При lost COMMIT reply нет receipt/retry; scoped stable-ID lookup возвращает лишь
историческую запись. Следующий consumer обязан заново проверить current evidence,
selection и CAS. Missing lookup не доказывает rollback in-flight transaction.

## Наблюдавшиеся проверки

`isolation-final`: **21/21**, cleanup=true. Ordinary cached Debian Docker, без Alpine
и downloads. Go 1.27.3, PG 18.6, OpenSSL 3.5.7, kind 0.33.0 / Kubernetes 1.37.0;
actual process/node image IDs, tool hashes и binary hashes в reports.

- Present fields не создают absence proposal. Actual signed 404 создаёт selection
  version=1, оставляя полные Attempt/Operation rows неизменными. Genuine Go valid
  check плюс selection record всё равно дают collection-only finalize refusal.
- Replay старого command/head не увеличивает version. Новый issued pending
  после Prepare блокирует Record. Wrong Witness signature с forged DB valid
  отказывает. Новый authentic absence допускает новое предложение; новый valid
  round не может молча заменить уже frozen proposal.
- Два real Go drivers готовят proposals на одном head: ровно один COMMIT/event.
  Platform epoch change после Prepare, неверный Operation version, новый invalid
  check и изменение Attempt state/CAS дают отказ без дополнительной записи.
- SQL metadata CAS проверен отдельно от Go. Только отключение его clause реально
  проваливает тот же named `selection-CAS-refusal-missing` oracle; mutant transaction
  откатывается, функция восстанавливается, штатный CAS снова даёт 40001.
- Forced late selection-head failure подтверждён actual PG ERROR после INSERT
  immutable event: обе записи/versions откатываются, нет success acknowledgement.
- Test-PKI proxy увидел настоящий backend COMMIT completion и скрыл только его
  ответ. Production process завершился ошибкой без receipt; stable-ID lookup
  нашёл committed selection version=4. Это actual lost response, не synthetic flag.
- Пока приложение paused в locked callback, новый issuer реально ждёт по
  pg_blocking_pids. Selection COMMIT завершает запись, затем issuer проходит.
  Запись становится historical при более позднем round; terminal permit не выдан.
- Actual audit: один runtime Create 201 и шесть exact Witness GET без
  resourceVersion=0: 200/404/404/404/404/404. Конечные Attempt/Operation —
  indeterminate; retained use/hold/consumption сохранились, terminal proof count=0,
  Pod отсутствуют. Runtime не имеет прямых ACL на новые tables.

`mutations-run1`: **6/6** named Go failures: locked re-verification, version CAS,
current coordinator epoch, frozen binding, template pin и absence-only typing.
Actual SQL CAS/isolation mutants — два отдельных semantic RED. Compile/setup ошибки не считаются.
`root-checks`: build/vet/race exit 0, **41 packages PASS**, 1798 test pass events;
gofmt чист. Один Groovy runtime SKIP. General historical gate / govulncheck /
независимое ревью не запускались.

Все 198 final live source inputs совпали с implementation revision; 203 snapshots
сохранены. Public protocol bytes, requests/CAS conditions, callback races, full
SQL/PG logs и mutation sources включены. Нет private keys/kubeconfig/binaries.
Read-only cleanup подтвердил отсутствие пяти owned runtime/PG label sets,
пяти kind nodes, десяти networks и шести temporary directories.

## Саморевью и границы

`live-run1` выявил ошибку адаптера: при Exec mode pgx передавал []byte JSON как
bytea, SQL отвергал token '\\'. Исправлено передачей текста JSON. Это wiring
failure, не semantic RED защиты. `live-run2` остановился на корректном ACL:
global epoch rotation требует admit_platform, scoped coordinator недостаточен.
Fixture исправлен; права не ослаблялись. `live-run3` и `live-final` прошли 20/20; последний усиливает прямые
audit/retained-state assertions и сохраняет binary hashes. Предварительные
неуспехи сохранены отдельно и не объявляются accepted.

Позднее саморевью выявило boundary gap: Go использует READ COMMITTED, но прямой
SQL caller мог выбрать старый transaction snapshot при REPEATABLE READ. Fix
`7d4996ac` явно требует READ COMMITTED в shared selection context. Actual RR и
SERIALIZABLE отказы проверены; снятие guard проваливает named isolation oracle.
Итоговый isolation-final прошёл 21/21. Go bytes не менялись после root-checks.

Срез реализует typed proposal и transactional selection barrier. Он не закрывает
FW-03/FW-04 целиком и не реализует terminal classification/ResourceBinding/
outcome attestation. Следующий безопасный срез — verdict-specific consumer
наблюдённого отсутствия с новым proof contract, повторной actual verification и
currentness/CAS под terminal transaction. До этого прежний запрет 013 сохранён.

Global fence остаётся historical one-store profile, не scoped reconciliation
claim/HA и не fence от полного rollback DB. Clock health, current root distribution,
полные observation/recovery budgets, Create incarnation/causality, Controller /
CRD/Argo и production qualification остаются OPEN. 404 не даёт historical
NO_EFFECT или same-Effect retry; fields_match не устанавливает ownership.

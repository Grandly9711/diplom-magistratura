# Qualified observed-absence terminal consumer — 08.11.2026

Codex один, реализация и саморевью по указанию владельца. Общий аудит и
независимая приёмка отложены. База `14cacde3`, реализация `c00d0cb3`.
SQL sources 001–017, исторические packets и зависимости не менялись.

**TESTED:** current selected actual signed 404 → independent terminal recheck
под PostgreSQL locks/CAS → verifying → **reconciled_absent** с атомарным journal,
Operation projection и двумя proof records. Один qualified verdict реализован;
historical NO_EFFECT, success/ownership и внешняя attestation не выводятся.

[Implementation profile](ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.md),
[контракт и запуск](../conformance/absencefinalization/README.md),
[evidence](OBSERVED-ABSENCE-codex-2026-11-08-evidence/README.md).

## Реализация

Новый application/absencefinalization consumer получает retained work, stable
command ID, selection ID и current Conditions. Authorize создаёт opaque object
после настоящей DSSE/body/context/freshness проверки. Finalize повторяет всё
под новым READ COMMITTED transaction. Exact selected binding/head/round и
original Attempt/Operation versions должны совпасть; новый current coordinator
epoch допускает старое Attempt evidence только при новом current epoch pin.

`aprime-observation-finalize` использует отдельный Controller DB certificate и
externally pinned Witness trust; нет Kube credential, Witness key или signer.
Caller не передаёт желаемый verdict. Current absence выводит только
reconciled_absent; present fields_match/unbound не даёт такой authorization.

Новая `018` вызывает существующий 017 locked context, сохраняя parent order и
Attempt NO KEY UPDATE до конца UPDATE. Row-lock upgrade при queued issuer с FK
KEY SHARE не выполняется. SQL повторяет exact selection/head/round, CAS, current
trust/key/fence/lease и expiry, затем фиксирует state/version, journal, Operation
projection, qualified row и selected legacy proof в одной транзакции.

После новой actual application verification SQL переиспользует exact current
valid check либо записывает Controller assertion атомарно с terminal command.
DB check/terminal row сами не являются криптографией или trusted external outcome.
Скомпрометированный Controller DB credential не заменяет будущую независимую
verdict-specific проверку в attestation/PEP consumer.

018 заменяет implementation trigger 013 только узким исключением: exact
reconciled_absent proof, уже qualified новым immutable record в той же transaction.
Raw old collection API, включая selected + genuine valid, по-прежнему отказывает
до qualified completion. Historical profiles сохраняют прежнюю семантику;
источники старых migrations/packets не переписываются. Old exact replay остаётся
историческим фактом, не новой авторизацией.

Receipt подтверждает database COMMIT, не signed attestation. Lost COMMIT reply
возвращает error без receipt; stable command lookup восстанавливает historical
proof metadata. Missing lookup не доказывает rollback in-flight. Retry/hold
release/budget refund/ResourceBinding/Kube mutation этим consumer не выдаются.

## Наблюдавшиеся проверки

`live-run2`: **17/17**, cleanup=true. Ordinary cached Debian Docker без Alpine
и downloads. Runtime Go 1.27.3 / OpenSSL 3.5.7 / PG 18.6, kind 0.33.0 /
Kubernetes 1.37.0; actual image/node/tool/binary hashes в reports.

- Raw old finalize selected + real Go valid получает collection-only отказ,
  полная projection остаётся прежней. New loader отвергает RR/SERIALIZABLE.
- New pending после Authorize, forged current selection + wrong Witness signature
  + forged DB valid, новый valid selection, wrong Operation CAS, current epoch
  change и новый invalid check не дают terminal transition.
- Forced late selected-proof INSERT error подтверждён actual PG ERROR после
  state/journal/Operation/qualified row write. Все projection/proof/check counts
  атомарно откатываются, success acknowledgement отсутствует.
- SQL terminal CAS имеет отдельный named oracle. Удаление только clause реально
  приводит к `terminal-CAS-refusal-missing`; mutant terminal transaction целиком
  откатывается, исходная function восстанавливается.
- Пока conformance driver paused в locked verification callback, новый issuer
  действительно ждёт по pg_blocking_pids. Terminal COMMIT проходит без deadlock;
  queued issuer затем получает scope/phase отказ и не создаёт новый round.
- Три actual Attempts завершены: normal qualified driver, production CLI success
  и production CLI с реальной потерей backend COMMIT completion. В последнем
  stdout пуст, process error, historical lookup подтверждает committed version=4.
- В каждом случае Attempt reconciled_absent, Operation failed/ReconciledAbsent,
  один terminal selected proof, сохранён use_authorized/hold=1 и consumed budgets.
  Повтор terminal command не даёт нового перехода или permission.
- Runtime не имеет прямых ACL на qualified table. Actual audit: три runtime Create
  201 и шесть exact Witness GET 404 без resourceVersion=0. Дополнительной runtime
  mutation и Pod нет; workload имеет replicas=0, rollout/image pull не проверялись.

`mutations-run1`: **6/6** named Go failures: locked terminal recheck, original
recorded version, full recorded binding, actual signature, absence-only typing
и current coordinator epoch. SQL terminal CAS mutant — отдельный semantic RED;
compile/setup ошибки не считаются. `root-checks-final`: build/vet/race exit 0,
**41 packages PASS**, 1815 test pass events; gofmt чист. Один Groovy runtime SKIP.
General historical gate / govulncheck / независимое ревью не запускались.

Все 205 final live inputs совпали с implementation commit; сохранены 210 snapshots.
Public signed bytes/retained requests/CAS и terminal projections, actual audit,
SQL/PG logs, mutant sources и cleanup включены. Private keys/operator kubeconfig/
binaries отсутствуют. Отсутствие двух owned runtime/PG label sets, двух kind nodes,
четырёх networks и трёх temporary directories подтверждено отдельно.

## Саморевью и пределы

Первый run дошёл до late-proof rollback и SQL semantic RED, но остановился перед
queued terminal COMMIT: исторический signature-check API write-once отвергал
повторный valid. Исправление: после actual re-verification reuse exact current
valid; при отсутствии создать check внутри terminal SQL transaction. Первый run
не принят, сохранён с cleanup=true. Это wiring/protocol integration failure, не
unsafe-acceptance RED. Финальный run прошёл queued terminal, normal production
receipt и real COMMIT-loss recovery.

FW-03/FW-04 в целом не закрыты: qualified current absence реализована, но Create
incarnation/causality, success/full-spec/Pod proofs и owned Update/adoption OPEN.
Current absence не доказывает отсутствие исторического эффекта; same-Effect
retry запрещён. Holds/spend остаются conservative до отдельного protocol.
Global fence — historical one-store profile, не scoped HA/restore fence.
Clock health, current root distribution, observation/recovery budget integration
и Controller/CRD/Argo qualification также OPEN.

Следующий безопасный срез — verdict-specific сборка externally verifiable outcome
из qualified terminal proof и independently retained CI/request context с новой
проверкой exact Witness bytes. KMS/DSSE publication и offline verifier должны
получить собственные proof/negative tests; database receipt их не подменяет.

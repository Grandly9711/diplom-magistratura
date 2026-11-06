# Scoped SQL records → Go finalization read document

Codex, 17.10.2026, implement-a-prime + авторская проверка по review-a-prime.
База **7b43290**, срез **не закоммичен**. Независимой приёмки Claude нет.

## Реализовано

Новый [projection.sql](../conformance/finalizationstore/postgresql/projection.sql)
накладывается на неизменённый scoped authority prototype. Actual LOGIN checks
остаются в прежнем SECURITY DEFINER API; новый STABLE API собирает существующий
codec v1 из отдельных scalar rows и retained metadata subdocuments. Целиком
готовый read document в БД больше не хранится. Accepted Intent независим от
Plan; Attempt projection независима от journal; proof/check references и digests
читаются раздельно. Original actor/epoch, operation/effect/attempt CAS и committed
time результата не заменяются текущим claim или current versions.

[Go fixture tool](../conformance/readprojection/fixture/main.go) строит expected
values через domain proposals, а не SQL или Replay. Его UUIDs исходные, не
aliases к opaque IDs. psql читает под настоящими LOGIN, после чего отдельный
локальный Go process применяет неизменённые codec + QueryService и сравнивает
полный snapshot с expected proposal. Это проверка SQL assembly, не Go DB adapter.

Описание schema, profile, групп и ограничений:
[conformance/readprojection](../conformance/readprojection/README.md).

## Приёмка run3

**7 GREEN groups, 1 ожидаемый semantic RED, 14/14 mutants.** PG 18.6 Debian
x86_64, прежний pinned image
`sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`.
**232 SQL calls, 57 вызовов Go checker, 21.654 с**, source bytes неизменны,
host sleep не обнаружен, контейнер и volumes удалены. Семь groups не являются
семью независимыми статистическими прогонами.

- documents: 6 work fixtures, по current/missing ID — 12 views. Empty Effect,
  pending/success, owned Update с прежним FailedNoEffect, closed/superseded/
  retired + absence, другая область с теми же local work IDs и WorkerID.
- authority: разные настоящие LOGIN и scoped grants, неверный store/profile/
  parent/epoch, прямой SELECT и SET ROLE owner. Denial не выдаёт document.
- три damage controls: raw accepted Intent, checked digest и checked proof ref.
  Go query отказывает с нулевым результатом; SQL read не исправляет данные.
- claim replacement: после takeover старый key и forged new worker отказывают;
  настоящий new-holder epoch 8 получает completion original worker epoch 7.
- concurrent completion: pg_blocking_pids подтверждает barrier после context
  до operator commit. STABLE read — Effect v4/journal 4/Verifying/no completion;
  fresh read — полный v5/succeeded/completion. VOLATILE mutant — hybrid
  v4/journal 5/succeeded/completion, SQLSTATE 00000; Go Replay его отвергает.

Raw inventory всех **15 tables** фиксируется независимо от runtime filter,
с raw lease expiry (все leases 2000 года). Чтение не меняет records и не renew.
Run3 проверяет **22 server receipts**: actual prosrc hash, volatility, owner,
SECURITY DEFINER, search_path, отсутствие PUBLIC EXECUTE и runtime EXECUTE.

Run1 — 6 groups/14 mutants/27.044 с, до паузы; run2 — 7/14/28.953 с после
добавления takeover. Run3 усилен self-review и server receipts. Все три версии
сохранены без перезаписи, source snapshots закреплены SHA. Run1/2 не содержали
реальных checker crashes: их receipts также сверены; текущая приёмка — run3.

## Авторское ревью SP-01

**SP-01 | P3 | confirmed → fixed | projection.py Probe.verify на run2.**
Injected CompletedProcess с exit 2/`panic:` или exit 1/file IO error попадал в
OracleFailure «complete original projection required». Отрицательный сценарий
мог принять это за найденный SQL mutant. Expected: SetupFailure, приёмка
прерывается; actual: semantic failure. Это ошибка runner, не наблюдённый crash
самого Go checker и не SQL authorization defect.

`review-before` сохраняет два RED и три положительных controls. Исправление:
необычный exit/panic/race/timeout и неизвестный diagnostic → SetupFailure;
semantic refusals ограничены decode/query/proposal mismatch. Успех требует
точного `verified <case>` и пустого stderr. `review-after` — 5/5. Тот же дефект
повторно воспроизведён на frozen run2 (`review-before-replay`, два RED), без
Docker и без настоящего Go crash: подменены только subprocess return values.

Self-review дополнительно проверил full journal против selected-only mutation,
separate accepted context, original actor/CAS, precise int64, исходные UID/RV,
scoped duplicate IDs, отсутствие repair на damage и порядок server barrier.
Нового подтверждённого дефекта в этом объёме не найдено. Это не независимое
ревью и не утверждение об отсутствии всех ошибок.

## Общие проверки и evidence

`go build -buildvcs=false ./...`, `go vet -buildvcs=false ./...`, `gofmt -l .`
— отдельные exit 0, output пуст. Общий `go test -buildvcs=false -race -count=1
-json ./...` — exit 0, **16 test packages PASS**. Новый fixture command compiled
и реально запускался в SQL runner, unit tests у него нет. Единственный test
SKIP — прежний `TestGroovyRuntimePreservesShellCommand`.

```sh
python3 -I -B conformance/finalizationstore/postgresql/projection.py --output <новый каталог>
python3 -I -B handoff/SQL-PROJECTION-codex-2026-10-17-evidence/audit.py
```

[Run3](SQL-PROJECTION-codex-2026-10-17-evidence/run3/run.json),
[сверка](SQL-PROJECTION-codex-2026-10-17-evidence/checks.json),
[hybrid](SQL-PROJECTION-codex-2026-10-17-evidence/run3/mutant_volatile_snapshot/case.json),
[takeover](SQL-PROJECTION-codex-2026-10-17-evidence/run3/green_claim_replaced/case.json).
Auditor сверяет exact sources/diffs, actual SQLSTATE/LOGINs, server API receipts,
Go exit/diagnostics/data, independent fixture expectations и full inventories.
Он заново воспроизводит SP-01 before/after на frozen/current runner без DB.
Новый output этим фиксированным auditor автоматически не принимается.

## Что остаётся TARGET

Это conformance overlay, не новая production SQL base. Нет actual Go DB driver,
SQL-backed finalizationstore.Factory/Run, write/claim/finalization protocol,
runtime registration/roster/generation, C5 binding/release, подписей/nonce/trust
или Argo. Старые production schemas и чужой WIP не менялись. Store transport
в контейнере trust, не mTLS. CommittedAt здесь PostgreSQL microseconds;
JSONB не сохраняет signed bytes и ранее потерянные duplicate keys.

Command parent/scope/identity разрешаются по composite work chain, которая
должна быть immutable у будущего writer. Coherent rewriting всех фактов вне
этой границы read/Replay не выявляет. Дополнительные nullable/default columns
overlay не выдаются за окончательные production constraints. Нельзя использовать
прочитанный результат для retry/dispatch/release или считать его аттестацией.

Следующий безопасный срез: настоящий read-only Go DB adapter к этому API,
затем unchanged reusable Run с реальными credentials и fixture hooks.

# Joined Executor PEP evidence — Codex, 07.11.2026

Один автор, саморевью. Общий аудит и независимая приёмка отложены владельцем.
База `597aae1e`, реализация `679c74c1`. Только новый пакет; прежние evidence,
operationstore 001–014, dispatchgate 001–003 и зависимости сохранены.

[Контракт и команды](../../conformance/executorjoin/README.md),
[handoff и ограничения](../HANDOFF-codex-executor-join-2026-11-07.md).

Профиль соединяет actual SQL admission/Guard/session/plan/Attempt и бюджетные
счета с gate и реальным Go PEP. Полный normal path использует отдельные Go
Authorizer/intake/Guard/Executor processes, Ed25519 DSSE, OpenSSL и mTLS. Producer
и coordinator вызывают настоящие LOGIN-scoped SQL API через local fixture.
Operator enrollment/Open/current policy/preflight всё ещё fixtures, API — Python,
**не Kubernetes**. Signed policy loader и production composition ещё OPEN.

| Артефакт | Статус и наблюдение |
|---|---|
| `root-go/` | build/vet/race exit 0, 38 packages PASS, gofmt пустой |
| `live-run1/` | FAILED: internal Docker network не опубликовала запрошенный порт; cleanup=true |
| `live-run2/` | FAILED: историческая роль pipeline_executor уже существует; выбран отдельный pipeline_pep_executor |
| `live-run3/` | FAILED: SELECT FOR SHARE потребовал бы UPDATE на gate identity; вместо такого grant добавлен private gate-owner lock helper |
| `live-run4/` | FAILED: SQL variable/column epoch ambiguity, исправлена qualification |
| `live-run5/` | FAILED после 3 controls: append-only observation отвергла fixture UPDATE; заменено настоящим clock expiry |
| `live-run6/` | FAILED после 5 controls: workload coordinator не global platform; fixture вызывает настоящий admit_platform |
| `live-run7/` | **NOT ACCEPTED как весь профиль:** runner PASS 19/19, но неверный SNI return мог сорвать handshake раньше PEP recheck |
| `live-run8/` | **ACCEPTED автором:** 19/19, actual completed mTLS + new primary-query probe, cleanup=true |
| `mutant-*-run1/`, `mutations.json` | Два named RED на ранней marker API shape; не итоговый набор |
| `mutant-*-run2/`, `mutations-final.json` | 2/2 named behavioral RED на финальной API, каждый после полного passing positive control |
| `sources/`, `source-manifest.json` | Exact current source snapshots/hashes, совпадают с sourceDigests финального run8 |
| `cleanup.json` | Read-only проверка отсутствия owned Docker containers/networks |
| `packet-manifest.json` | Хэши файлов нового пакета, кроме самого manifest |

Неуспешные исходные reports сохраняют свои реальные значения и не объявляются
зелёными. Во всех cleanup=true. Run1 был до добавления structured error field;
причина видна в Docker inspect output `{}` для NetworkSettings.Ports. В run7
`passed:true` не считается приёмкой ошибочного post-TLS oracle; это уточнение
основано на наблюдавшемся TypeError callback. Только run8 используется для
итоговой таблицы 19/19.

Root environment: GOTOOLCHAIN=local, GOPROXY=off, GOSUMDB=off,
GOMODCACHE=/tmp/aprime-pg-modcache, GOCACHE=/tmp/diplom-go-cache. Единственный
named SKIP в `root-go/race.stdout` — `TestGroovyRuntimePreservesShellCommand`:
нет Groovy runtime. Пакеты без test files — не live evidence. Общий historical
gate/govulncheck не запускался.

Финальный report содержит versions/image IDs, binary digest, public protocol
requests, exact URI/body digest, process exit/stdout/stderr, primary stateReads,
producer/coordinator SQL session transcripts, sourceDigests и tlsProbe.
`tlsProbe` подтверждает TLSv1.3 с client cert, появление snapshot SQL после
SNI-hook, committed use и zero HTTP. Count — **вхождения SQL в log**, не количество
успешных queries: ERROR STATEMENT может продублировать LOG той же попытки.

Marker fault проверяет rollback уже выполненных изменений при ошибке последней
association insert, затем positive retry. Marker/close races имеют реальный
pg_blocking_pids barrier. Lost COMMIT cases используют owned TLS-terminating
PG fault proxy и раздельно обрывают marker/consume completion. Это fault
injection с test PKI, не hostile-network MITM proof и не crash-durability gate.

Raw forged Controller metadata — отдельный отрицательный fixture: Go Authorizer/
intake/Guard намеренно обходятся их DB API с плохой подписью. Это не successful
crypto admission. Настоящий PEP независимо отклоняет подпись до consume; marker
и оба консервативных charges остаются. Budget exhaustion/replay не создают
нового debit. HTTP 201 не финализирует Operation, которая остаётся indeterminate.

Mutants устанавливаются только в новые disposable databases из отдельных
modified SQL strings. Они снимают joined-link callback или последний consumed
budget check. Для detection требуется named AssertionError
`actual-attempt-bypassed-PEP` / `actual-budget-bypassed-PEP`, один запрещённый
owned HTTP запрос, passing full positive control и cleanup=true. Все setup,
compile, transport и unrelated failures исключаются.

Public inputs/SQL/logs содержат frozen release/artifact bytes, public keys,
request/target/reference IDs и пути уже удалённых test keys. Приватные PEM,
client keys и signer keys в пакет не включены. Signer keys никогда не
монтировались в runtime processes. Временные credentials/volumes удалены.
Expected intake Context удерживается отдельно от прочитанных frozen bytes.
Generated current-policy file — operator assertion, не production trust loader.
